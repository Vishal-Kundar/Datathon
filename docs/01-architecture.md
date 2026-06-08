# Architecture — Pratibimba Nyaya (100% Zoho Catalyst)

```
React SPA  ──────────────  Catalyst Web Client Hosting (open OSM tiles, no Google Maps)
   │
API Gateway + Authentication (RBAC: Constable/Investigator/SHO/SP/Auditor)
   │
Node gateway (functions/)  ── routing/auth/rate-limit; forwards to:
   ├──────────────────────────────┐
Qwen 2.5 14B (QuickML LLM Serving) │   AppSail (Docker, Python, CPU)
  router + narrator ONLY           │   ├─ analytics: ER, network(networkx), hotspots(DBSCAN/grid),
  (never authors a query)          │   │   trends, socio, trust, fairness, audit, officer workflow
                                   │   └─ kannada: IndicTrans2 (MT) · whisper-kannada (ASR) ·
                                   │       mms-tts-kan (TTS) · IndicNER  (all int8, self-hosted)
   ▼
Data Store (ZCQL + OLAP)  ·  Stratus (audio/PDF/audit snapshots)  ·  Cache  ·  NoSQL
QuickML RAG (IPC↔BNS / SOP, separate from analytics)  ·  SmartBrowz (court-PDF)
Cron (nightly hotspot/graph/ER snapshots)  ·  Push (red-zone alerts)
```

## The three load-bearing ideas
1. **Template-anchored NL** — the LLM classifies a question into one of ~13 verified ZCQL templates and
   fills typed slots; it cannot author SQL. Kills the ~10%-on-real-schemas failure by construction.
2. **Trust Layer** — every answer carries the executed query + source rows + a calibrated confidence +
   plain-language caveats + an audit ref. Numbers are deterministic (never LLM-generated).
3. **Self-hosted Kannada on CPU** — AI4Bharat models (int8) on AppSail, since QuickML serves only Qwen
   and Zia has no confirmed Kannada speech/translation.

## Hard Catalyst limits this respects (verified)
QuickML LLM serving = Qwen 2.5 only (no custom upload). AppSail: **2 GB/instance, 10s startup, 30s
request, scale-to-zero (Cron keep-warm), ≤5 services, linux/amd64, no persistent FS** → int8 models,
bind-then-lazy-load, models baked in. Data Store = ZCQL (no GIS) → geo/graph computed in the app layer;
heavy work precomputed by Cron into snapshot tables.

Detail: [`03-data-model.md`](03-data-model.md) · component code under `services/`, `web/`, `functions/`.
Full design rationale + the adversarial stress-test that shaped it: see the project memory.
