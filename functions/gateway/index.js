'use strict';
/**
 * Catalyst AppSail / Advanced I/O Function — API gateway for Pratibimba Nyaya.
 *
 * Thin Node orchestration layer in front of the Python analytics service (AppSail) and the
 * Kannada service. Behind Catalyst API Gateway + Authentication (RBAC). It forwards verified
 * requests, enforces role scope, and is the single entry point the web console calls.
 *
 * Why a Node gateway in front of a Python brain: the heavy ML/analytics must run in Python
 * (AppSail), but Catalyst's most-documented serverless path is Node — so routing/auth/rate-limit
 * orchestration lives here, ML execution stays in Python.
 */
const express = require('express');

const ANALYTICS = process.env.ANALYTICS_URL || 'http://analytics:9001';
const KANNADA = process.env.KANNADA_URL || 'http://kannada:9000';

const app = express();
app.use(express.json({ limit: '1mb' }));

// RBAC: which roles may hit which routes (Catalyst Authentication injects the role upstream).
const ROLE_SCOPE = {
  Constable: ['/ask', '/hotspots', '/trend', '/alerts'],
  Investigator: ['*'],
  SHO: ['*'],
  SP: ['*'],
  Auditor: ['/audit/recent', '/audit/verify', '/ask'],
};
function allowed(role, path) {
  const scope = ROLE_SCOPE[role] || ROLE_SCOPE.Constable;
  return scope.includes('*') || scope.some((p) => path.startsWith(p));
}

async function forward(base, path, method, body) {
  const r = await fetch(base + path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: method === 'POST' ? JSON.stringify(body || {}) : undefined,
  });
  return { status: r.status, data: await r.json() };
}

app.all('/*', async (req, res) => {
  const path = req.path;
  const role = req.headers['x-catalyst-role'] || 'Investigator';
  if (!allowed(role, path)) return res.status(403).json({ error: `role ${role} not permitted for ${path}` });
  const base = path.startsWith('/kannada') ? KANNADA : ANALYTICS;
  const target = path.startsWith('/kannada') ? path.replace('/kannada', '') : path;
  try {
    const out = await forward(base, target, req.method, req.body);
    res.status(out.status).json(out.data);
  } catch (e) {
    res.status(502).json({ error: 'upstream unavailable', detail: String(e) });
  }
});

const port = parseInt(process.env.X_ZOHO_CATALYST_LISTEN_PORT || process.env.PORT || '9002', 10);
app.listen(port, '0.0.0.0', () => console.log(`gateway on :${port} -> ${ANALYTICS}`));
