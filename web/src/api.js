// API client for the analytics service. Dev: Vite proxies /api -> :9001.
const BASE = import.meta.env.VITE_API_BASE || '/api'

async function jget(path) {
  const r = await fetch(BASE + path)
  if (!r.ok) throw new Error(`${path} -> ${r.status}`)
  return r.json()
}
async function jpost(path, body) {
  const r = await fetch(BASE + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error(`${path} -> ${r.status}`)
  return r.json()
}

// DEMO MODE: if the API/network is unavailable (or VITE_DEMO=1), serve the pre-frozen demo cache
// so the live finale cannot hard-fail on venue wifi.
// The URL must be RELATIVE to the document: Catalyst Web Hosting serves this client under
// /app/, so the old absolute '/demo_cache.json' resolved to the domain root and returned 404
// in production (verified live 2026-07-21) - i.e. the offline safety net was dead exactly
// where it matters. Resolving against document.baseURI works at /app/, at the root, and in dev.
const DEMO_CACHE_URL = new URL('demo_cache.json', document.baseURI).href
// Memoize the PROMISE, not the value. The old version cached the resolved value, so N
// concurrent callers each fired their own fetch of the same 60 kB file and whichever
// finished LAST won the assignment; a single failure among them replaced good data with
// {} for everyone after it. Boot now fans out eight calls at once (health, feed, alerts,
// the stage map and four Overview panels), which made that race easy to hit.
let _demoPromise = null
function demoCache() {
  if (!_demoPromise) {
    _demoPromise = fetch(DEMO_CACHE_URL)
      .then(r => { if (!r.ok) throw new Error(`demo_cache.json -> ${r.status}`); return r.json() })
      .catch(e => {
        console.warn('[demo-cache] unavailable, live API is the only source:', e.message)
        return {}
      })
  }
  return _demoPromise
}
// DEMO MODE toggle — the cost switch. In demo mode every cache-backed endpoint replays
// demo_cache.json and NEVER calls the backend, so the Catalyst AppSail containers can stay
// scaled to zero (no compute billed) during rehearsals. Three ways to turn it on, in order of
// precedence: build-time VITE_DEMO=1 (forces on, immovable); a runtime localStorage flag set by
// the header toggle or api.setDemo(); or a one-time ?demo=1 / ?demo=0 in the URL, which is
// persisted to localStorage so it survives navigation. Flip it OFF for the live run.
const DEMO_KEY = 'pn_force_demo'
const BUILD_DEMO = import.meta.env.VITE_DEMO === '1'
function _lsGet() { try { return localStorage.getItem(DEMO_KEY) === '1' } catch { return false } }
function _lsSet(on) { try { on ? localStorage.setItem(DEMO_KEY, '1') : localStorage.removeItem(DEMO_KEY) } catch { /* private mode */ } }
// Honour an explicit ?demo= in the URL once, persisting the choice; do it at load so it wins
// before the first fetch fires.
try {
  const p = new URLSearchParams(location.search).get('demo')
  if (p === '1' || p === 'true') _lsSet(true)
  else if (p === '0' || p === 'false') _lsSet(false)
} catch { /* no window during build */ }
function forceDemo() { return BUILD_DEMO || _lsGet() }

// Mark anything served from the frozen cache. Each endpoint falls back INDEPENDENTLY, so a
// single connection-level indicator lies: /health can answer live while /execute is replaying
// a recording, and the UI would show a healthy light above a stale number. For a product whose
// claim is that it never gives a silent wrong answer, "this is recorded, not live" has to
// travel with the answer itself. Shallow copy so the shared cache object is never mutated.
function tagCached(v) {
  return v && typeof v === 'object' && !Array.isArray(v) ? { ...v, _cached: true } : v
}
async function withFallback(liveFn, cacheFn) {
  if (forceDemo()) { const c = await demoCache(); return tagCached(cacheFn(c)) }
  try { return await liveFn() } catch (e) {
    const c = await demoCache(); const v = cacheFn(c)
    if (v) return tagCached(v)
    throw e
  }
}

// Template execution is CPU-bound analytics over 60k rows in a single container, so these
// calls are queued app-wide rather than fired in parallel. Measured against production
// 2026-07-21: fifteen /execute calls in sequence saturated the analytics service until even
// /feed timed out at the gateway's 30 s ceiling, while /health kept answering "ready" in
// under half a second (it returns 200 unconditionally by design, so neither the platform
// probe nor the keep-warm cron can see this state). A page that fires five heavy queries on
// load would reproduce it on demo day with judges refreshing.
// Cost of the queue: worst-case latency is additive, bounded by the 30 s gateway timeout per
// call, and a failed call falls back to the frozen cache immediately.
let _chain = Promise.resolve()
function serialized(fn) {
  const next = _chain.then(fn, fn)
  _chain = next.then(() => {}, () => {})
  return next
}

export const api = {
  // Demo-mode control for the header toggle. isDemo() reflects the live state; setDemo(on)
  // persists it (build-time VITE_DEMO=1 pins it on and setDemo cannot override that).
  isDemo: () => forceDemo(),
  setDemo: (on) => _lsSet(!!on),
  demoLocked: () => BUILD_DEMO,
  health: () => withFallback(() => jget('/health'), c => c.health || { status: 'demo', router: 'demo-cache' }),
  ask: (question) => withFallback(() => jpost('/ask', { question, lang: 'en' }), c => (c.ask || {})[question]),
  // /execute skips the router entirely: the caller has already chosen the template, so no
  // LLM is involved. Offline it prefers the purpose-built `execute` block frozen from
  // production (web/scripts/freeze_execute_cache.mjs), then falls back to scanning the
  // frozen /ask answers for one carrying the same template_id.
  execute: (template_id, slots) => serialized(() => withFallback(
    () => jpost('/execute', { template_id, slots }),
    // Scan for a matching frozen answer, but NEVER return a suppressed one: a template whose only
    // /ask example is a Fairness-Guard refusal (e.g. the caste demographics question) would
    // otherwise surface that refusal as if it were this template's normal result.
    c => (c.execute || {})[template_id] ||
         Object.values(c.ask || {}).find(a => a && a.template_id === template_id && !a.suppressed))),
  hotspots: (q = {}) => jget('/hotspots' + qs(q)),
  trend: (q = {}) => jget('/trend' + qs(q)),
  alerts: (q = {}) => jget('/alerts' + qs(q)),
  network: (person) => jget('/network/' + encodeURIComponent(person)),
  copilot: (accused) => withFallback(() => jget('/copilot' + qs({ accused })),
    c => (c.copilot_examples || {})[accused] || Object.values(c.copilot_examples || {})[0]),
  absconder: (district) => withFallback(() => jget('/absconder' + qs({ district })),
    c => (c.absconder || {})[district]),
  resource: (q = {}) => jget('/resource' + qs(q)),
  correlate: (q = {}) => jget('/correlate' + qs(q)),
  feed: () => withFallback(() => jget('/feed'), c => ({ feed: c.feed || [] })),
  auditRecent: (k = 10) => withFallback(() => jget('/audit/recent?k=' + k), c => c.audit && { recent: c.audit.recent }),
  auditVerify: () => withFallback(() => jget('/audit/verify'), c => c.audit && c.audit.verify),
}

function qs(obj) {
  const p = Object.entries(obj).filter(([, v]) => v != null && v !== '')
  return p.length ? '?' + p.map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&') : ''
}
