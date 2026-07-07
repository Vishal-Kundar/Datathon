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
let _demo = null
async function demoCache() {
  if (_demo === null) {
    try { _demo = await (await fetch('/demo_cache.json')).json() } catch { _demo = {} }
  }
  return _demo
}
const FORCE_DEMO = import.meta.env.VITE_DEMO === '1'
async function withFallback(liveFn, cacheFn) {
  if (FORCE_DEMO) { const c = await demoCache(); return cacheFn(c) }
  try { return await liveFn() } catch (e) { const c = await demoCache(); const v = cacheFn(c); if (v) return v; throw e }
}

export const api = {
  health: () => withFallback(() => jget('/health'), c => c.health || { status: 'demo', router: 'demo-cache' }),
  ask: (question) => withFallback(() => jpost('/ask', { question, lang: 'en' }), c => (c.ask || {})[question]),
  execute: (template_id, slots) => jpost('/execute', { template_id, slots }),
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
