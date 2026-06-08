# 40-Day Plan (stress-tested; English-core-first, voice-as-flourish)

Submission due 2026-07-26. Re-scoped after a 3-critic adversarial review (solo-dev feasibility,
demo-day physics, skeptical-cop/legal). A complete winning core is demoable even if voice/AutoML slip.

| Week | Goal | Demoable artifact | Status |
|---|---|---|---|
| **1** (Jun 8–14) | De-risk the killers: data generator, Kannada-on-CPU, NL routing, no-GIS geo | dirty 60k dataset; Kannada service (mock+real+benchmark); routing harness | **DONE (ahead)** |
| **2** (Jun 15–21) | Data foundation + dirty-data engine + geo | SQLite DataStore; **ER F1 0.978**; hotspots; entity resolution vs ground truth | **DONE** |
| **3** (Jun 22–28) | English core end-to-end: templates → ZCQL → Trust Layer | full NL→trusted-answer pipeline (router→verify→fairness→trust→audit) | **DONE** |
| **4** (Jun 29–Jul 5) | Web app MVP + FREEZE scope | React console (builds): Ask + Trust + map/graph/charts | **DONE** |
| **5** (Jul 6–12) | Kannada + voice on top (Week-1 findings); typed-Kannada fallback | speak→visualize→spoken answer | code wired; needs AppSail deploy for live latency |
| **6** (Jul 13–19) | Differentiators: Fairness Guard (suppresses), PII redaction, audit UI, legal RAG, court-PDF | bias guard kills a biased answer; audit chain; co-pilot | **mostly DONE** (RAG/PII redaction + SmartBrowz PDF remain) |
| **7** (Jul 20–26) | Production-grade + DEMO MODE + rehearse; ~30 templates | fail-safe finale + measured accuracy report | DEMO MODE **DONE**; expand templates + rehearse |

## Remaining (priority order)
1. Deploy to Catalyst: cross-build amd64 images; load synthetic data into Data Store via a ZCQL adapter
   (`db.DataStore` swap); deploy analytics/kannada/gateway/web; run `benchmark.py` + `run_eval.py` for
   the real-hardware numbers.
2. Expand the template catalog from ~13 → ~30 (all five PS2 families) with unit tests.
3. PII redaction (IndicNER/Zia) before display/LLM; QuickML RAG over IPC→BNS + SOP PDFs; SmartBrowz
   court-PDF export embedding query+provenance+confidence+audit hash.
4. Full Kannada voice loop on AppSail (async ASR/TTS, pre-cached demo audio, transcript-confirm).
5. Rehearse the demo on venue-class hardware; finalize the pre-recorded backup.

## User actions
Ask organizers for the schema/master tables (unblocks the ZCQL adapter + remap). Attend Zoho Catalyst
workshops. Claim/monitor Catalyst credits (keep-warm pinger has a cost).
