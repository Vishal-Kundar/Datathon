# Kannada voice pipeline — live AppSail benchmark + Q4 decision (RECORDED)

- **When:** 2026-07-10 (IST)
- **Instances:** `kannada-asr`, `kannada-tts`, `kannada-mt` AppSails (Aurora, Development env,
  IN DC, 2048 MB each, per-role images 1.91 / 2.63 / 1.92 GB)
- **Measured from:** CONSTELLATION-M (home broadband) — includes real network RTT.

## Endpoint benchmarks (`benchmark.py`)

| endpoint | instance | cold (ms) | warm p50 (ms) | warm p95 (ms) |
|---|---|---|---|---|
| /asr (1 s utterance) | kannada-asr | 617 | 293 | 297 |
| /translate kn→en | kannada-mt | 327 | 317 | 328 |
| /translate en→kn | kannada-mt | 967 | 823 | 858 |

## Full voice loop, live over the wire (TTS → ASR → MT×2, real 5.6 s Kannada utterance)

| leg | run 1 (cold-polluted) | run 2 (warm) |
|---|---|---|
| /tts synth | 4,719 | 3,554 |
| /asr transcribe | 6,514 | 6,559 |
| /translate kn→en | 11,103 (scale-to-zero boot) | 373 |
| /translate en→kn | 517 | 471 |
| **round-trip** | **22,854** | **10,957** |

Semantic fidelity held: spoken "ಮೈಸೂರಿನಲ್ಲಿ ಎಷ್ಟು ಕಳ್ಳತನ ಪ್ರಕರಣಗಳು ದಾಖಲಾಗಿವೆ" →
"how many burglaries have been reported in mysore" / "How many cases of theft have been
registered in Marisur?" (one place-name drift on the noisier pass).

## Q4 DECISION (per the pre-approved gate)

Voice round-trip ≈ **11 s warm** (+ NL-routing + Qwen + query ⇒ 13–15 s on stage) blows the
live-demo budget. **Typed-Kannada (MT-only, sub-second) is the LIVE path; voice is a
pre-cached flourish** shown once with honest narration (CPU-only serverless stack). The
recorded numbers above go on the slide; nothing about voice is risked live.

Notes: scale-to-zero cold start visibly costs ~10 s per idle service (run 1's MT leg) —
keep-warm crons (RUNBOOK §10) are mandatory for demo/judging windows. benchmark.py's /tts
case originally sent English text to the Kannada-only VITS (HTTP 500) — fixed to SAMPLE_KN.
