'use strict';
/**
 * Catalyst Serverless Function (Advanced I/O, Node) — API gateway for Pratibimba Nyaya.
 *
 * CONTRACT (the #1 thing that breaks an Express function on Catalyst): build the Express app and
 * end the file with `module.exports = app;` — do NOT call app.listen(). The Catalyst runtime
 * invokes the exported app. It is reached at:
 *   https://<project>.catalystserverless.com/server/gateway/<your-route>
 * (dev domain inserts `.development.` before catalystserverless.com).
 *
 * WHY a Node function in front of a Python brain: ML/analytics run in Python on AppSail, but
 * AppSail is NOT a valid API-Gateway target — only Functions/Web-Client are. So this function is
 * the single entry point the SPA calls; it enforces RBAC and forwards to the analytics + Kannada
 * AppSail services SERVER-TO-SERVER (their URLs come from env vars set in the Console).
 *
 * RBAC uses Catalyst Authentication: getCurrentUser().role_details.role_name. Locally (no Catalyst
 * auth, SDK absent) it falls back to the x-catalyst-role header so the stack still runs off-platform.
 */
const express = require('express');
let catalyst = null;
try { catalyst = require('zcatalyst-sdk-node'); } catch (e) { /* local/demo: SDK not installed */ }

// AppSail service URLs (set these in the Catalyst Console Configuration for the gateway function).
const ANALYTICS = process.env.ANALYTICS_URL || 'http://localhost:9001';
const KANNADA = process.env.KANNADA_URL || 'http://localhost:9000';

const app = express();
app.use(express.json({ limit: '1mb' }));

// Which roles may hit which route prefixes. Roles come from Catalyst Authentication (assign at
// signup via custom user validation's role_identifier).
const ROLE_SCOPE = {
  Constable: ['/ask', '/hotspots', '/trend', '/alerts'],
  Investigator: ['*'],
  SHO: ['*'],
  SP: ['*'],
  Auditor: ['/audit', '/ask'],
};
function allowed(role, path) {
  const scope = ROLE_SCOPE[role] || ROLE_SCOPE.Constable;
  return scope.includes('*') || scope.some((p) => path.startsWith(p));
}

// Resolve the caller's role from Catalyst Authentication; fall back to the dev header off-platform.
async function resolveRole(req) {
  if (catalyst) {
    try {
      const appSdk = catalyst.initialize(req, { scope: 'user' }); // Express/Advanced I/O: pass req
      const user = await appSdk.userManagement().getCurrentUser();
      const role = user && user.role_details && user.role_details.role_name;
      if (role) return role;
    } catch (e) { /* unauthenticated / local — fall through */ }
  }
  return req.headers['x-catalyst-role'] || 'Investigator';
}

async function forward(base, path, method, body) {
  const r = await fetch(base + path, {                 // Node 18+ global fetch
    method,
    headers: { 'Content-Type': 'application/json' },
    body: method === 'POST' ? JSON.stringify(body || {}) : undefined,
  });
  const text = await r.text();
  let data;
  try { data = JSON.parse(text); } catch (e) { data = { raw: text }; }
  return { status: r.status, data };
}

app.all('/*', async (req, res) => {
  const path = req.path;
  const role = await resolveRole(req);
  if (!allowed(role, path)) {
    return res.status(403).json({ error: `role ${role} not permitted for ${path}` });
  }
  const toKannada = path.startsWith('/kannada');
  const base = toKannada ? KANNADA : ANALYTICS;
  const target = toKannada ? path.replace('/kannada', '') : path;
  try {
    const out = await forward(base, target, req.method, req.body);
    res.status(out.status).json(out.data);
  } catch (e) {
    res.status(502).json({ error: 'upstream unavailable', detail: String(e) });
  }
});

// Advanced I/O contract: export the app; the Catalyst runtime invokes it. NEVER app.listen() here.
module.exports = app;

// Local dev convenience only: `node index.js` starts a listener so the gateway is testable
// off-platform. require.main guard ensures Catalyst never hits this branch.
if (require.main === module) {
  const port = parseInt(process.env.PORT || '9002', 10);
  app.listen(port, '0.0.0.0', () => console.log(`[dev] gateway on :${port} -> ${ANALYTICS}`));
}
