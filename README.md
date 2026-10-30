# Pratibimba Nyaya — *Reflection of Justice*

**Team Aurora · KSP Datathon 2026 (Karnataka State Police × Hack2skill × Zoho Catalyst)**

A Catalyst-native **Crime Intelligence & Analytical Platform** for the Karnataka State Police that turns fragmented, Excel-bound crime records into a multilingual (English/Kannada), trustworthy intelligence layer — *that never gives a silent wrong answer.*

> **Problem statement:** PS2 — AI-Driven Crime Analytics & Visualization Platform, with a conversational natural-language layer (the merged Image-#2 brief). Primary user: the **State Crime Records Bureau (SCRB)**; secondary: front-line investigators (IO/SHO) and DySP/SP command.

---

## The one idea

Every other team will demo a chatbot that confidently makes things up, or a dashboard that looks pretty on clean data. We win by doing the opposite:

1. **Template-anchored NL (anti-hallucination by construction).** The LLM (Qwen 2.5 14B on Catalyst QuickML) **never writes a query**. It only *classifies* a question into one of ~25–30 hand-written, unit-tested ZCQL analytics templates and fills typed slots. This makes the industry's #1 failure mode — text-to-SQL collapsing to ~10% accuracy on real schemas — *impossible*.
2. **Trust Layer on every answer.** Narrative + the exact query run + sample source rows + a calibrated confidence + plain-language *"this may be wrong because…"* caveats + an immutable audit reference. A human stays in the loop on low confidence.
3. **Kannada that actually works, end to end** — self-hosted AI4Bharat models (IndicTrans2 / IndicConformer / IndicF5 / IndicNER) on Catalyst AppSail. Ask by voice in Kannada, see the map/graph update, hear the verified answer back.
4. **Responsible prediction.** The brief asks for predictive risk scoring; we deliver it wrapped in a **Fairness/Bias Guard** that base-rate-normalizes, frames output as *reported-not-occurred* decision-support, and can *suppress* a biased answer — turning the PredPol/ShotSpotter cautionary tale into our credibility.

## What it does (PS2 coverage)

- **Advanced visualization** — interactive geospatial maps, district→station drill-down, spatiotemporal hotspots, emerging-trend "red-zone" alerts.
- **Criminological network & link analysis** — suspect/victim/location graphs, repeat-offender tracking with MO across jurisdictions, hidden-association detection.
- **Sociological & predictive dashboards** — socio-economic correlation ("the *why* behind the *where*"), guarded predictive risk scoring, anomaly detection.
- **One shared "officer-workflow engine"** surfacing real daily tools — hero: a **case-diary / chargesheet co-pilot** (resolve the accused → prior FIRs & co-accused network → suggest BNS sections → BNSS limitation clock → provenance-stamped draft), plus an absconder/patrol brief and a BNS-section assistant.

## Architecture (100% Zoho Catalyst)

```
React SPA (Web Client Hosting)  ── MapLibre · deck.gl · Cytoscape.js · ECharts
        │  API Gateway · Authentication (RBAC)
        ▼
Circuits  ──orchestrates──►  Serverless Functions (Node: API/orchestration)
        │                                   │
        ▼                                   ▼
QuickML — Qwen 2.5 14B            AppSail (Docker, Python, CPU)
(router + narrator only)          ├─ Kannada: IndicTrans2 / IndicConformer / IndicF5 / IndicNER
                                  ├─ Geo: STKDE / DBSCAN (no GIS in Data Store → app-layer)
                                  ├─ Network: networkx (centrality, communities)
                                  ├─ Entity resolution (Indic-aware) + data-quality scoring
                                  └─ ML: anomaly / risk scoring + AutoML MO clustering
        │
        ▼
Data Store (ZCQL + OLAP) · Stratus (blobs) · Cache · NoSQL · QuickML RAG (IPC↔BNS/SOP)
SmartBrowz (court-PDF) · Cron (nightly hotspot/graph precompute) · Push (alerts)
```

See [`docs/`](docs/) for the full architecture, the 40-day plan, and the data model.

## Repository layout

| Path | What |
|---|---|
| `docs/` | Architecture, 40-day plan, data model, PS2 coverage |
| `data-generator/` | Realistic, *dirty-by-design* synthetic Karnataka crime data generator (Python) |
| `services/kannada/` | AppSail Docker service: Kannada MT / ASR / TTS / NER |
| `services/analytics/` | AppSail Docker service: geo, network, entity resolution, ML |
| `functions/` | Catalyst Serverless Functions (Node.js): API + agent orchestration |
| `web/` | React single-page app (the console) |

## Status (verified, runnable today)

A full vertical slice works end-to-end on synthetic data. See [`docs/02-40-day-plan.md`](docs/02-40-day-plan.md) and [`docs/04-pitch-and-demo.md`](docs/04-pitch-and-demo.md).

| Component | State | Headline result |
|---|---|---|
| Synthetic Karnataka data generator | ✅ | 60k FIRs, dirty-by-design, planted gang |
| Analytics brain (ER/network/hotspots/trends/socio) | ✅ verified | **ER F1 0.978**; kingpin rank #1 |
| Template-anchored NL + Trust + Fairness + Audit | ✅ verified | suppresses bias; audit chain intact |
| Chargesheet co-pilot (officer workflow) | ✅ verified | canonical identity + BNSS clock |
| Web console (React) | ✅ builds | Ask + map/graph/charts + co-pilot + audit |
| DEMO MODE (network-optional) | ✅ | frozen demo cache fallback |
| Kannada service (mock + real recipes) | ✅ code / ⏳ AppSail | benchmark-ready |
| NL routing harness | ✅ verified | **93.9% submitted benchmark** · earlier 41-question QuickML eval: 97.6% (EN 96.8% · KN 100% · 100% OOS) |
| Node API gateway | ✅ code | RBAC route-scope |

### Run the demo locally
```bash
# 1. data
cd data-generator && python3 generate.py && cd ..
# 2. analytics brain (build DB, resolve entities, freeze demo cache)
cd services/analytics && python3 load_db.py && python3 entity_resolution.py --write \
  && python3 build_demo_cache.py && python3 api.py &     # http://localhost:9001
# 3. console
cd ../../web && npm install && npm run dev                # http://localhost:5173
```
Verify any claim: `python3 services/analytics/{entity_resolution,network,hotspots,trends,pipeline}.py`

## Stance on ethics & law

This is **decision-support, not automated decision-making.** Spatial output reflects *reported* crime, not where crime occurs. Entity-resolution merges never auto-populate an individual accusatory view without human sign-off. Provenance is tamper-*evident* and *assists* a Bharatiya Sakshya Adhiniyam §63(4) certificate — it is not, by itself, court evidence. Sensitive attributes are access-gated and excluded from spatial scoring.

*Prototype uses synthetic data; real CCTNS/ICJS integration would occur under State authorisation, within the State's environment.*

## Third-party assets

The bundled Noto Sans Kannada fonts, `web/public/fonts/noto-sans-kannada-400-kannada.woff2`
and `web/public/fonts/noto-sans-kannada-400-latin.woff2`, are copyright 2022 The Noto
Project Authors and licensed under the [SIL Open Font License 1.1](web/public/fonts/OFL.txt),
not the repository's MIT license. Third-party dependencies and separately downloaded
model weights retain their respective upstream licenses.
