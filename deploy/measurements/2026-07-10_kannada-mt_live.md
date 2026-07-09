# Kannada MT — live AppSail benchmark (RECORDED)

- **When:** 2026-07-10 (IST), first deploy day
- **Instance:** `kannada-mt` AppSail, Catalyst project Aurora, **Development** env, IN DC
  (2048 MB, `KANNADA_ROLES=mt`, image `kannada-mt:latest` 1.92 GB, IndicTrans2 dist-200M CT2 int8)
- **Measured from:** CONSTELLATION-M (Windows, home broadband) via `services/kannada/benchmark.py`
  — numbers include real network RTT, i.e. what a demo audience experiences.
- **Method:** cold = first post-warmup call; warm = p50/p95 over the script's repeat loop.

| endpoint | cold (ms) | warm p50 (ms) | warm p95 (ms) |
|---|---|---|---|
| /translate kn→en | 327 | 317 | 328 |
| /translate en→kn | 967 | 823 | 858 |

Correctness spot-check (same session): en→kn "How many theft cases were registered in Mysuru?"
→ "ಮೈಸೂರಿನಲ್ಲಿ ಎಷ್ಟು ಕಳ್ಳತನದ ಪ್ರಕರಣಗಳು ದಾಖಲಾಗಿವೆ?" (326 ms server-reported).

**Q4 decision input:** typed-Kannada live path is viable (sub-second both directions).
Voice round-trip verdict pends the asr/tts service benchmarks.

Caveats: scale-to-zero cold start (container boot + eager model load, ~30 s) is NOT in this
table — it applies after >5 min idle and is mitigated by the keep-warm cron (RUNBOOK §10).
Benchmark script hit HTTP 503 on /asr against this MT-only instance (expected; script
predates per-role service split).
