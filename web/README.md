# Pratibimba Console (React + Vite)

The demo surface for KSP judges. Bilingual NL query bar, the **Trust Layer** on every answer,
hotspot map (MapLibre + OSM), trend charts (ECharts), criminal-network graph (Cytoscape), the
**Chargesheet Co-pilot** with a live BNSS limitation clock, and the **tamper-evident Audit Trail**.

Verified: `npm run build` succeeds (591 modules).

## Run

```bash
cd web
npm install
npm run dev        # http://localhost:5173  (proxies /api -> analytics service on :9001)
```

Start the analytics service first so the console has data:
```bash
cd ../services/analytics && python3 load_db.py && python3 api.py
```

## Views

- **Ask (NL)** — type/click a question → routed → verified answer. The Trust panel shows the
  answer, confidence band + reasons, caveats, fairness actions, the executed query + sample rows,
  and the audit reference. Hotspot → map; trend → chart; network → graph; else → table.
  Ambiguous questions render the disambiguation prompt (it refuses to guess).
- **Chargesheet Co-pilot** — enter an accused name → canonical identity, prior record, co-accused,
  suggested IPC→BNS sections, and a colour-coded limitation clock (OVERDUE / due / on track).
- **Audit Trail** — recent queries + a CHAIN INTACT / TAMPERING DETECTED verdict.

## Config / deploy

- `VITE_API_BASE` overrides the API base (default `/api`, proxied to `:9001` in dev).
- Maps use open OSM tiles (no Google Maps — avoids the Catalyst 3rd-party-where-equivalent-exists risk).
- Build (`npm run build`) → `dist/`, deploy to **Catalyst Web Client Hosting** behind API Gateway.
- Bundle is ~760 kB gzip (viz libs); code-split later if needed.
