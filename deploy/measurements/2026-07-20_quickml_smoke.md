# QuickML §8 smoke test + routing eval — measured 2026-07-20 (IST), QuickML serving (IN DC)

Endpoint: `POST https://api.catalyst.zoho.in/quickml/v2/project/47830000000013048/llm/chat`
Auth: Self Client client-credentials token (`QuickML.deployment.READ`), header `Zoho-oauthtoken` + `CATALYST-ORG: 60073648836`. Run from CONSTELLATION-M (curl, PowerShell).

## Result (§8b) — PASS

```json
{"usage":{"completion_tokens":1,"prompt_tokens":213,"total_tokens":214},
 "model":"crm-di-qwen_text_14b-fp8-it","created_time":1784530093.716,
 "total_time":50.65,"response":"OK"}
```

- `total_time` 50.65 s = cold start of the serving endpoint (first call after idle). Warm-call
  latency to be read from the §8c eval run.
- Prompt "Reply with the single word OK." templates to **213 input tokens** — the chat template
  overhead alone is ~200 tokens; budget for it.

## Contract corrections discovered en route (runbook updated)

1. **Required body fields**: `prompt`, `model`, `max_tokens`, `temperature`, `top_p`, `top_k` —
   all six mandatory; only `system_prompt` optional. Missing any → 400
   `LESS_THAN_MIN_OCCURANCE` naming `zoho-inputstream` (the whole body), which reads like a
   transport problem but is field validation. Body validation runs BEFORE auth (reproducible
   with a dummy token — that's how this was debugged without touching credentials).
2. **`max_tokens` is the TOTAL context budget** (input+output): `max_tokens:50` → 500
   `Input token length (213) exceeds model's maximum context length (50)`. Use 2048
   (the `QuickMLClient` default). Confirms the note in `nl-routing/llm_client.py`.
3. `QuickMLClient` was already correct on both counts — no code change; only the runbook's
   hand-written curl was under-specified.

## Routing eval (§8c) — real Qwen 2.5 14B via QuickML, 49-question eval set

```
Routing accuracy        : 93.9%  (46/49)
  - en                  : 94.6%  (35/37)
  - kn                  : 91.7%  (11/12)
Slot recall (non-OOS)   : 81.5%  (53/65)
OUT_OF_SCOPE handling   : 100.0% (4/4)
Disambiguation fired    : 13/49
Confidence calibration  : correct 0.89 vs wrong 0.33
```

Misroutes (3):
- "case load per officer in Mysuru district" → `io_workload` (expected `station_resource_load`) —
  semantically adjacent templates; disambiguation-worthy, not a hallucination.
- "ಬೆಂಗಳೂರಿನಲ್ಲಿ ರಾತ್ರಿ ಕಳ್ಳತನ ಹಾಟ್‌ಸ್ಪಾಟ್‌ಗಳು ಎಲ್ಲಿವ" → OUT_OF_SCOPE (expected `hotspot_by_area_time`) —
  Kannada false-negative to OOS (safe failure mode: refuses rather than fabricates).
- "is crime going up" → OUT_OF_SCOPE (expected `crime_trend_over_time`) — ultra-terse query with
  no slots; also a safe failure mode.

Headline: **93.9% real-LLM routing accuracy (94.6% en / 91.7% kn), 100% OOS, calibration
0.89-vs-0.33** — replaces the offline mock's 100%. All 3 misroutes fail SAFE (2 to OUT_OF_SCOPE,
1 to an adjacent template); none invent data.

## Status

- §8a token mint: PASS (client-credentials, no `soid` needed).
- §8b smoke: PASS (above).
- §8c routing eval: PASS (above).
- §8d prod env-var flip: pending (add QWEN_URL / QUICKML_ORG / QUICKML_CLIENT_ID /
  QUICKML_CLIENT_SECRET to prod analytics AppSail; restarts service → ≤8-min warm-up reruns,
  next keep-warm ping auto-triggers it; then verify `/health` shows `router:"qwen"`).
