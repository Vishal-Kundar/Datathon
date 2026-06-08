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

export const api = {
  health: () => jget('/health'),
  ask: (question, lang = 'en') => jpost('/ask', { question, lang }),
  execute: (template_id, slots) => jpost('/execute', { template_id, slots }),
  hotspots: (q = {}) => jget('/hotspots' + qs(q)),
  trend: (q = {}) => jget('/trend' + qs(q)),
  alerts: (q = {}) => jget('/alerts' + qs(q)),
  network: (person) => jget('/network/' + encodeURIComponent(person)),
  copilot: (accused, as_of) => jget('/copilot' + qs({ accused, as_of })),
  absconder: (district) => jget('/absconder' + qs({ district })),
  resource: (q = {}) => jget('/resource' + qs(q)),
  correlate: (q = {}) => jget('/correlate' + qs(q)),
  auditRecent: (k = 10) => jget('/audit/recent?k=' + k),
  auditVerify: () => jget('/audit/verify'),
}

function qs(obj) {
  const p = Object.entries(obj).filter(([, v]) => v != null && v !== '')
  return p.length ? '?' + p.map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&') : ''
}
