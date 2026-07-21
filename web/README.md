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

- **Overview** (default) — four standing answers computed on load (spike alerts, disposal funnel,
  12-month trend, station load) plus a statewide hotspot map on the stage. The console never opens
  as a blank canvas that only rewards a visitor who already knows what to type. Every panel runs
  through `/execute`, so no model is involved and the frozen demo cache covers all of them offline.
- **Browse all 15** — the entire capability surface as runnable cards, generated from
  `nl-routing/templates.json` itself so it cannot drift from the router. Tap a card to run that
  template directly, bypassing the LLM. This is the anti-hallucination argument made visible: the
  answerable set is finite and enumerable, which a text-to-SQL system cannot show you.
  `fir_lookup` and `repeat_offender_profile` require an explicit input rather than running on a
  tap; the latter emits individual-level output and must stay behind the human-confirmation gate.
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
- **Asset URLs must stay relative.** Catalyst serves this client under `/app/`, so `vite.config.js`
  pins `base: './'` and runtime fetches of files in `public/` resolve against `document.baseURI`
  (see `DEMO_CACHE_URL` in `src/api.js`). An absolute `/demo_cache.json` silently 404s in prod.
- **Bundle:** ~57 kB gzip on the critical path (React + app shell). MapLibre, ECharts and
  Cytoscape are code-split into `src/viz/` chunks that load on first visualization and are
  prefetched during idle time. Previously all three shipped in a single 760 kB gzip chunk,
  which on a phone was several seconds of blank screen before React could mount.

## Responsive

One breakpoint set, verified by measurement at 360 / 390 / 740 / 768 / 1920 px:

- **≤ 980 px** — single column; the dossier leads and the dark stage follows it. An idle stage
  collapses to the ticker + red-zone strip, so the ask bar is the first thing on screen.
  `.layout` uses `minmax(0, …)` tracks: a grid item's automatic minimum is its *min-content*
  width, and the nowrap FIR ticker's min-content is ~33,000 px, which used to inflate the page
  to 33,318 px of sideways scroll on a 375 px screen.
- **≤ 640 px** — short tab labels, stacked ask bar, example chips on one scrollable row,
  safe-area insets for notched devices.
- **`pointer: coarse`** — 44 px minimum touch targets, no sticky hover states, cooperative map
  gestures so a one-finger drag scrolls the page instead of panning the map.
