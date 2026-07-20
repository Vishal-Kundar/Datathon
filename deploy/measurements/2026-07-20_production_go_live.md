# Production go-live — measured 2026-07-20 (IST), PRODUCTION environment

Environment: Zoho Catalyst project Aurora (org 60073648836, project 47830000000013048), IN DC.
Everything below measured against the **Production** environment from CONSTELLATION-M (curl),
immediately after the Dev→Prod promotion. Dev state promoted was the Jul 10 build (HEAD f9e9682).

## Promotion (Console › Settings › Environments › Deployments)

| Deployment | Contents | Result |
|---|---|---|
| `S5 promote appsail gateway web client` (09:36 AM) | Serverless 3/3: gateway function + 4 AppSail services + security rule. CloudScale excluded deliberately (660k-row Data Store already live in prod; diff must not touch it). | Completed. Diff: 6 additions, 0 updates, 0 deletes. Diff generation ~7 min (UI spinner goes stale; the bell notification is the truth). Deployment itself ~1 min. |
| `S5b web client hosting to production` (10:25 AM) | CloudScale only — diff showed **Data Store: 0 changes** and exactly 1 addition (Web Client Hosting v0.0.1). The web client is a CloudScale component; `catalyst deploy` CLI only targets Development, so console promotion is the ONLY path to prod hosting. | Completed. Client live at first poll (10:34). |

## Production URLs (read from console — AppSail host ID is NOT the org ID)

- analytics: https://analytics-50042930243.catalystappsail.in
- kannada-mt: https://kannada-mt-50042930243.catalystappsail.in
- kannada-asr: https://kannada-asr-50042930243.catalystappsail.in
- kannada-tts: https://kannada-tts-50042930243.catalystappsail.in
- gateway: https://aurora-60073648836.catalystserverless.in/server/gateway/
- web console: https://aurora-60073648836.catalystserverless.in/app/index.html

## Production config applied (env vars do NOT carry over in promotion; memory/exec settings DO)

- Each AppSail service: 2048 MB / 256 MB disk / port 9000 (carried over automatically).
- analytics: `DATA_SOURCE=datastore` (console Add Variable; first save silently dropped the value —
  the value column in the table is the check).
- kannada-mt/asr/tts: `KANNADA_ROLES=mt|asr|tts`.
- gateway (Functions → Configuration has per-environment variable scopes): Production scope
  `ANALYTICS_URL` / `KANNADA_URL` pointing at the prod AppSail hosts above.

## First production warm-up (the 660k-row snapshot)

- Trigger: first `GET /server/gateway/health` at **10:13 IST** → `{"status":"warming","source":"datastore"}`.
- `status:"ready"` observed at **10:21 IST** → **warm-up ≤ 8 minutes** (36 tables, ~660k rows,
  ~1,550 ZCQL calls). Poll cadence was coarse; true figure is likely 5–8 min.
- Router still `mock` (QuickML env vars intentionally deferred — flipping them restarts the service
  and reruns the warm-up).

## Live production answers (real data, via gateway)

- `/feed?k=3`: real FIRs (official CCTNS-style IDs, Bengaluru Urban / Vijayapura, real stations).
- `/ask` "What is the disposal funnel for Bengaluru City?" → **15,314 cases**, chargesheet 24.8%,
  undetected (C) 41.2%, pending 28.5%, false (B) 5.5%; full provenance SQL + confidence "high".
  (Dev's empty-snapshot "1 cases" anomaly is absent in prod — it was a dev-data artifact.)
- Kannada MT via gateway `/kannada/translate` (en→kn): correct translation in **543 ms** warm.
- Health: mt ready ~2 min after cold start; asr ready ~4 min; tts slowest (torch VITS load).

## Keep-warm crons (Job Scheduling › Cron › Pre-defined, created in DEV, firing at PROD URLs)

Prod is read-only for resource creation, and the CloudScale→Cron builder has a **60-minute minimum**
for periodic schedules — useless against 5-min scale-to-zero. The **Job Scheduling** service's
pre-defined cron accepts real cron expressions:

| Cron | Job | Target | Schedule |
|---|---|---|---|
| keepwarm_analytics | ping_analytics | analytics /health | `0/4 * * * *` |
| keepwarm_mt | ping_mt | kannada-mt /health | `0/4 * * * *` |
| keepwarm_asr | ping_asr | kannada-asr /health | `0/4 * * * *` |
| keepwarm_tts | ping_tts | kannada-tts /health | `0/4 * * * *` |

All Webhook/GET via job pool `keepwarmpool` (Webhook type, capacity 5), Asia/Kolkata, enabled.
Cron names allow underscores only; job pool names allow alphanumerics only.
Cost: 4 always-warm 2 GB instances ≈ ₹15–16/day at ₹0.08/GB-hr — delete the crons after the event.

## Caveats

- The 4-min ping keeps instances resident; analytics' snapshot survives while the instance lives.
  A platform restart still costs the ≤8-min warm-up — the cron turns that into a once-per-restart
  event instead of once-per-5-min-idle.
- ~~QuickML routing eval and `router:"qwen"` flip are pending~~ **DONE 2026-07-20 12:36 IST** —
  see `2026-07-20_quickml_smoke.md`: 93.9% routing accuracy on real Qwen, production now runs
  `router:"qwen"` with 1.4–2.2 s warm NL latency.
