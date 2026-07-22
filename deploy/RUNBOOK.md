# Catalyst Deployment Runbook — Pratibimba Nyaya (Team Aurora)

You run the authenticated CLI; paste the output back and I troubleshoot. Every command and config
key below was verified against **docs.catalyst.zoho.com (2026-06-09)** and adversarially re-checked.
Spots that can only be confirmed in *your* Console are marked **⚠ CAPTURE** — copy what you see and
send it to me; do not let me guess them.

> **Project identity (captured 2026-06-15):** DC = **IN** · Project = **Aurora** (ID
> `47830000000013048`) · Org / `CATALYST-ORG` = `60073648836`. Keep the accounts URL, the org, the
> QuickML host, and the token's `api_domain` all on **IN** or calls fail. `catalyst login` → choose
> `in`; create the Self Client at `api-console.zoho.in`.

---

## 0 · What deploys where

| Component | Repo path | Catalyst service |
|---|---|---|
| Analytics brain (FastAPI, Python) | `services/analytics` | **AppSail** (custom Docker, 2048 MB) |
| Kannada NLP (FastAPI, Python) | `services/kannada` | **AppSail** (custom Docker) — optional for v1 |
| API gateway (Express, Node) | `functions/gateway` | **Serverless Function** (Advanced I/O) |
| Web console (React/Vite) | `web` | **Web Client Hosting** |
| 60k FIR dataset + ER outputs | `data-generator` / `deploy` | **Data Store** (ZCQL) |
| Qwen 2.5 14B router/narrator | — | **QuickML** LLM Serving |
| Keep-warm + nightly refresh | — | **Cron** (Job Scheduling) |

---

## 1 · Cheat sheet — the things that are easy to type wrong

These are the verified forms. The ✗ versions will error.

| Do this ✓ | Not this ✗ | Why |
|---|---|---|
| `catalyst functions:setup` | `catalyst functions:init` | `functions:init` does not exist |
| `catalyst appsail:add` | `catalyst add appsail` | colon subcommand |
| `catalyst functions:shell` | `catalyst shell` | colon subcommand |
| import config key `table_identifier` | `table` | the JSON key is `table_identifier` |
| `Authorization: Zoho-oauthtoken <tok>` | `Bearer <tok>` | QuickML is not OAuth-Bearer |
| `LIMIT {offset},{value}` (offset first) | `LIMIT value OFFSET offset` | ZCQL LIMIT is offset-first |
| custom-Docker env vars → **Console** | `app-config.json` | no app-config.json for container images |
| logs → **Console › Deployments** | `catalyst logs` | there is no `catalyst logs` command |

Hard limits already designed around: ZCQL **300 rows / 20 cols / 4 JOINs** per query · AppSail
**2048 MB**, **10 s** startup-to-listening, **30 s**/request, scale-to-zero after 5 min · QuickML
**max 4096** output tokens, **10** endpoints · Function **30 s**, **128–512 MB**.

---

## 2 · Prerequisites (once)

```bash
node -v                                   # need >= 18 (we use global fetch in the gateway)
npm view zcatalyst-cli version            # note the latest (was 1.25.1)
npm install -g zcatalyst-cli              # the CLI (sudo if needed)
catalyst --version

catalyst login                            # consent Y/N → choose DC: in → browser → Accept
# headless later if needed:  catalyst token:generate   (use --token <tok> on any command)

docker buildx version                     # Docker Desktop has buildx; we cross-build linux/amd64
```
**⚠ CAPTURE:** paste the output of `catalyst --version` and `catalyst login` (the project/DC it lands on).

---

## 3 · Initialize the project

From the repo root. `catalyst init` writes/owns `catalyst.json`; a starter is committed (functions +
client). Add AppSail and the gateway interactively so the CLI writes the bits that are image-only in
the docs (the `appsail` block keys, the exact Node stack string).

```bash
catalyst init                 # select Functions + Client + AppSail; link to your existing project
catalyst appsail:add          # runtime type = "Docker Image"; name it: analytics
catalyst functions:setup      # type = Advanced I/O; stack = Node 20  (see §6)
```
**⚠ CAPTURE:** after these, send me the generated **`catalyst.json`** (esp. the `appsail` block) and
**`functions/gateway/catalyst-config.json`** (esp. the exact `stack` string — node18 vs node20 vs
nodejs18). I'll reconcile our committed versions to match what your CLI writes.

---

## 4 · Data Store — create tables + load the OFFICIAL-schema dataset (2026-07 remap)

Full column→type tables are in **[`datastore_schema.md`](datastore_schema.md)** — now the
**official KSP ER schema (36 tables)**: 26 official + 7 labeled `supp_*`/extension tables +
`link_edge` + the 2 ER outputs. The analytics engine derives its logical tables from these at
warm-up via `services/analytics/schema_adapter.py`. Summary:

```bash
# (a) generate data, build SQLite, run entity resolution (dual-mode; extended is persisted),
#     export the ER tables to CSV
(cd data-generator && python3 generate.py)
(cd services/analytics && python3 load_db.py && python3 entity_resolution.py --write)
python3 deploy/export_er_csv.py

# (b) create the 36 tables in the Console (Data Store › New Table) using datastore_schema.md
#     — do NOT add ROWID/CREATEDTIME (auto); use plain scalar types, no Foreign-Key type;
#     BIT-ish columns (Active, IsAccused, ...) are 1/0 strings -> VarChar.

# (c) import every table to PRODUCTION (no 5k dev cap); dry-run first
DRY_RUN=1 bash deploy/import_datastore.sh        # review the 36 commands
bash deploy/import_datastore.sh                  # actually import
```
**⚠ CAPTURE:** if any import is rejected (bad date / empty Int / boolean), send the error — the fix
is usually "make that column VarChar and re-import" (the snapshot re-types in SQLite anyway).
Verify in the Console: `CaseMaster` ≈ 60k · `Accused` ≈ 61k · `ActSectionAssociation` ≈ 139k ·
`ComplainantDetails` = 60k · `entity_alias` ≈ 61k.

---

## 5 · Analytics AppSail (the brain)

Cross-build amd64 → deploy from the **local** image (the CLI cannot pull a remote registry).

```bash
# build linux/amd64 (Apple Silicon MUST cross-build) and --load into the local docker registry
docker buildx build --platform linux/amd64 -f services/analytics/Dockerfile.catalyst \
    -t pratibimba-analytics:latest --load .

# deploy that local image to AppSail
catalyst deploy appsail --name analytics --source docker://pratibimba-analytics:latest --port 9000
```
Then in the **Console › AppSail › analytics › Configuration**:
- **Memory = 2048 MB** (⚠ confirm 2048 is in the dropdown).
- **Environment variables:** `DATA_SOURCE=datastore`. (Leave `QWEN_URL` unset for now → mock router.)

Warm-up now pages **36 tables / ~460k rows** through ZCQL (~1,550 round-trips) and then runs
`schema_adapter.derive()` — budget **several minutes** for the first warm-up; `/health` reports
`warming` throughout and the keep-warm Cron (§10) makes it a once-per-instance cost.

Verify (cold start runs the Data Store snapshot in the background; `/health` answers instantly):
```bash
curl https://<analytics-appsail-host>/health     # -> {"status":"warming",...} then "ready"
```
**⚠ CAPTURE:** the AppSail host URL + the `/health` JSON (warming→ready). If it stays "warming" or
returns "error", send me the `error` field and the Console › Deployments log — that's the snapshot
loader talking to ZCQL, and I'll adjust `catalyst_loader.TABLE_COLUMNS` to your real columns.

---

## 6 · Gateway function (the front door)

```bash
cd functions/gateway && npm install && cd ../..    # installs express + zcatalyst-sdk-node
catalyst deploy --only functions:gateway
```
- If deploy rejects `stack: "node18"` in `catalyst-config.json`, set it to the exact string the CLI
  wrote in §3 (Node 20). We need Node ≥18 for global `fetch`.
- In **Console › Functions › gateway › Configuration**, set env vars:
  `ANALYTICS_URL=https://<analytics-appsail-host>` and (if deployed) `KANNADA_URL=...`.

Verify:
```bash
curl https://<project>.development.catalystserverless.com/server/gateway/health
```
**⚠ CAPTURE:** the gateway base URL (you'll feed it to the web build in §9).

---

## 7 · API Gateway routing (so the SPA hits one clean origin)

```bash
catalyst apig:enable
catalyst pull                                  # fetch the REAL catalyst-user-rules.json schema
# edit catalyst-user-rules.json: route  /api/{path:(.*)}  ->  Advanced I/O function "gateway"
catalyst deploy --only apig
```
Remember: **AppSail is not a valid gateway target** — that's why /api routes to the *gateway
function*, which forwards to AppSail. **⚠ CAPTURE:** paste the pulled `catalyst-user-rules.json` and
I'll write the exact rule (the field names are image-only in the docs).

---

## 8 · QuickML — Qwen 2.5 14B Instruct  (✅ contract captured; adapter built)

The console capture is **done** (project Aurora, IN DC). The model is already served. The verified
contract is now baked into `nl-routing/llm_client.py` (`QuickMLClient`) — no more code needed; you
just supply a token (or self-client creds) and flip env vars.

```
Endpoint : POST https://api.catalyst.zoho.in/quickml/v2/project/47830000000013048/llm/chat
Headers  : CATALYST-ORG: 60073648836
           Authorization: Zoho-oauthtoken <access-token>     (NOT Bearer; no X-QUICKML-ENDPOINT-KEY)
Body     : {"prompt","system_prompt","model","temperature","top_p","top_k","max_tokens"}
           REQUIRED: prompt, model, max_tokens, temperature, top_p, top_k (only system_prompt is
           optional). Omitting any yields 400 LESS_THAN_MIN_OCCURANCE "zoho-inputstream" — that
           error means a required JSON field is missing, NOT a transport/body problem (verified
           live 2026-07-20; body validation runs before auth, so it appears even with a bad token).
Model id : crm-di-qwen_text_14b-fp8-it
Reply    : {"response":"<text>","usage":{...}}                (text is the top-level "response")
```

**(a) Mint a server-to-server token.** Create a Self Client at **api-console.zoho.in** (Self Client →
Client Secret → scope `QuickML.deployment.READ`), then:
```bash
curl -X POST 'https://accounts.zoho.in/oauth/v2/token' \
  -d 'client_id=<SELF_CLIENT_ID>' -d 'client_secret=<SELF_CLIENT_SECRET>' \
  -d 'grant_type=client_credentials' -d 'scope=QuickML.deployment.READ'
# -> {"access_token":"...","expires_in":3600,...}   (1h, no refresh; if missing_org_info add -d 'soid=<service>.<zsoid>')
```

**(b) Smoke-test the endpoint** (paste the access_token):
```bash
curl -X POST 'https://api.catalyst.zoho.in/quickml/v2/project/47830000000013048/llm/chat' \
  -H 'Authorization: Zoho-oauthtoken <access_token>' -H 'CATALYST-ORG: 60073648836' \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"Reply with the single word OK.","model":"crm-di-qwen_text_14b-fp8-it","temperature":0.0,"top_p":0.9,"top_k":50,"max_tokens":2048}'
# max_tokens is the TOTAL context budget (input+output): a tiny prompt still templates to ~213
# input tokens, so max_tokens:50 500s with "Input token length exceeds model's maximum context
# length". Use 2048 (what QuickMLClient defaults to).
```

**(c) Real routing-accuracy number** (the headline metric — replaces the mock 100%):
```bash
# quick run with the 1h token:
python3 nl-routing/run_eval.py --client quickml \
  --url https://api.catalyst.zoho.in/quickml/v2/project/47830000000013048/llm/chat \
  --org 60073648836 --token <access_token>
# ...or auto-minting (no expiry to babysit):
python3 nl-routing/run_eval.py --client quickml --url <same> --org 60073648836 \
  --client-id <id> --client-secret <secret>
```

**(d) Flip the live service mock → real** — set these env vars on the analytics AppSail (Console ›
Configuration): `QWEN_URL=<endpoint>`, `QUICKML_ORG=60073648836`, and either `QUICKML_TOKEN=<token>`
or `QUICKML_CLIENT_ID` + `QUICKML_CLIENT_SECRET` (auto-mint, recommended for the cloud).
`/health` will then report `"router":"qwen"`.

**⚠ CAPTURE:** just send me the output of (b) and (c) — the smoke-test reply and the eval table. If
Qwen wraps its JSON in prose/code-fences and routing accuracy looks low, tell me and I'll tighten the
parser / router prompt.

---

## 9 · Web console

```bash
cp web/env.production.example web/.env.production    # set VITE_API_BASE = the §6 gateway base URL
(cd web && npm install && npm run build)             # -> web/dist (client-package.json rides along from public/)
catalyst deploy --only client
```
**⚠ CAPTURE:** the published web URL. Open it; the console should answer live (mock router until §8).
If a hard refresh on a deep view 404s, tell me — I'll switch the SPA to hash routing (the
`404:index.html` fallback is an inference, not documented behavior; our tabbed UI likely doesn't
need it).

---

## 10 · Cost control — idle burn and the demo toggle

**The $250 wallet drains even with zero visitors.** The cost is *idle compute*, not traffic:
a keep-warm cron plus always-on containers means you pay 24/7 whether or not a judge ever loads
the page. Default posture between rehearsals is **everything asleep**; arm it only for a run.

### Demo OFF — standby (do this between rehearsals; ~zero compute)
1. **Disable the keep-warm cron** (Console › Job Scheduling › Cron › toggle the job off). This is
   the #1 drain — its whole job is to defeat scale-to-zero. With it off, AppSail idles down after
   ~5 min and stops billing compute.
2. **Stop the Kannada AppSail services** you are not actively rehearsing: `kannada-mt`,
   `kannada-asr`, `kannada-tts` are ML model servers (the heaviest compute). Bilingual **text** is
   already frozen into `demo_cache.json` and baked into every answer, so none of the three needs to
   run for the console to show Kannada. Only **live voice** (ASR/TTS) needs them up.
3. **Suspend the QuickML (Qwen) endpoint** if `QWEN_URL` is unset — the recommended config is the
   **mock router**, in which case a running LLM-serving endpoint is pure waste.
4. **Rehearse for free with the frontend demo toggle** (below) — it replays the frozen cache and
   never calls the backend, so you can run the whole primary flow with everything asleep.

### Demo ON — arm (~15 min before a rehearsal or the live run)
1. Redeploy / start the AppSail services you need (at minimum `analytics`; add the Kannada trio
   only for live voice). See §9.
2. **Enable the keep-warm cron** so the first warm-up (~several min, 36 tables / ~460k rows) is paid
   once and `/health` stays `ready` through the demo. Build it in **Console › Job Scheduling ›
   Cron** (the SDK webhook+cron pairing is not doc-confirmed, so use the builder):
   - Target: **invoke a third-party URL** (webhook), **GET** `https://<analytics-appsail-host>/health`
     — or target type **AppSail** pointed at the analytics service.
   - Schedule (cron expression, 5 fields): `0/4 * * * *` → every 4 minutes (beats the 5-min idle
     shutdown). Optionally window it to the demo hours, e.g. `0/4 9-18 * * *`, so it can't silently
     re-arm the 24/7 drain if you forget to disable it.
3. Turn the **frontend toggle to LIVE** (below) so the console actually exercises the backend.
4. **After the run, immediately redo Demo OFF.** The single most expensive mistake is leaving the
   cron armed overnight.

### Frontend demo toggle (front-end only, no rebuild)
The header carries a `● DEMO / ○ LIVE` pill (top-right, next to the status light):
- **DEMO** — every cache-backed endpoint replays `web/public/demo_cache.json`; the backend is never
  called, so Catalyst can stay scaled to zero. Use for all practice, screenshots, and venue-wifi
  insurance. The status dot shows amber "cached" so it's honestly labelled as replayed, not live.
- **LIVE** — the console calls the real backend (requires the AppSail services up).
- Also settable without the button: append `?demo=1` (or `?demo=0`) to the URL once — it persists —
  or bake it in with `VITE_DEMO=1` at build (which pins DEMO on and disables the button).

  ⚠ The direct-query panels (hotspots/trend/alerts/network/resource/correlate) have no cache entry,
  so in DEMO mode with the backend down they stay inert. The primary flow — Ask, Browse/Overview,
  feed, co-pilot, absconder, audit — is fully covered offline.

---

## 11 · Go to Production

First deploy can only go **Dev → Prod** and ships everything; it grants **$250** wallet credit.
Console › Deployments › **Deploy to Production** › Yes, Proceed (a payment method must be set first).
Re-create env vars/crons in Production (Prod is read-only for resource *creation* — configure in Dev,
then promote).

---

## 12 · Troubleshooting map

| Symptom | Likely cause | Action |
|---|---|---|
| `/health` stuck on `warming` | snapshot loader slow/looping on ZCQL | Console › Deployments log; send me the `error` field |
| `/health` = `error` | column mismatch vs `TABLE_COLUMNS`, or SDK init | send the error; I patch `catalyst_loader` |
| AppSail deploy "image platform" error | built arm64 | rebuild with `--platform linux/amd64` |
| Function 500 immediately | called `app.listen()` / wrong stack string | we use `module.exports = app`; fix `stack` |
| QuickML 401 | used `Bearer` / token expired (1 h) / DC mismatch | use `Zoho-oauthtoken`; re-mint; same DC |
| QuickML 400 `LESS_THAN_MIN_OCCURANCE` (`zoho-inputstream`) | a required body field is missing (temperature/top_p/top_k are required) | send all six required fields (§8) |
| import wrote only 5000 rows | forgot `--production` | re-import with `--production` |
| No `catalyst logs` | there isn't one | Console › Deployments; `catalyst <cmd> --verbose` for deploy-time |

---

### **⚠ CAPTURE** items still needed to finish the wiring
1. `catalyst.json` `appsail` block + `catalyst-config.json` `stack` string (§3)
2. analytics AppSail host + `/health` JSON (§5)
3. gateway base URL (§6)
4. pulled `catalyst-user-rules.json` (§7)
5. ~~QuickML endpoint + body shape~~ ✅ **CAPTURED** — adapter built (`QuickMLClient`); just send the §8(b) smoke-test + §8(c) eval output.
