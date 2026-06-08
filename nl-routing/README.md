# NL Routing & Eval Harness

The **template-anchored** natural-language layer — and the Week-1 harness that measures whether
it's reliable enough to ship. This is our structural defense against the documented text-to-SQL
collapse (~10% on real schemas, where wrong queries run clean and *silently lie*).

## The idea

The LLM (Qwen 2.5 14B on Catalyst QuickML) is **not** allowed to write queries. It only:
1. **classifies** a question into exactly one `template_id` from [`templates.json`](templates.json), and
2. **fills typed slots** (district, category, period, person, …) as strict JSON.

Each template maps to ONE hand-written, unit-tested ZCQL builder (built next, in the analytics
service). Low confidence or an ambiguous slot → it asks instead of guessing. So the model's error
surface shrinks from "any SQL" to "pick 1 of ~13 + fill slots" — and every wrong route is *visible*
(the executed query is shown), never silent.

## Files

| file | role |
|---|---|
| `templates.json` | the verified template catalog — **shared source of truth** for this eval and the Node runtime |
| `router_prompt.py` | builds the strict-JSON routing prompt from the catalog |
| `eval_set.jsonl` | 41 labeled EN/KN questions (incl. ambiguous + out-of-scope) |
| `llm_client.py` | pluggable LLM: `mock` (offline rule-based) / `openai` (OpenAI-compatible, incl. Catalyst QuickML) |
| `run_eval.py` | scores routing accuracy, slot recall, OOS handling, disambiguation, confidence calibration |

## Run

```bash
python3 run_eval.py                      # offline mock router (validates the harness)
# the number that matters — real Qwen via Catalyst QuickML LLM serving:
python3 run_eval.py --client openai --url <quickml-endpoint> --model qwen2.5-14b-instruct --key <key>
```

## What the metrics mean (and the decision they drive)

- **Routing accuracy** (overall + by language): does Qwen pick the right template? If Kannada lags
  English, route Kannada through MT→English first (already the architecture).
- **Slot recall**: are the typed slots extracted correctly?
- **OUT_OF_SCOPE handling**: does it *refuse* off-domain questions instead of forcing a wrong route?
- **Confidence calibration** (mean confidence on correct vs wrong): the critic's warning — the
  LLM's self-reported confidence is *untrusted* until we see correct ≫ wrong here. If it isn't,
  we calibrate against this labeled set and tune the disambiguation threshold.

> Decision rule: if real-Qwen routing accuracy is high and confidence is calibrated → template-anchored
> NL is safe to build on. If a family routes poorly, add examples / split the template — coverage
> grows by adding *tested* templates, never by loosening the model.

Mock baseline (harness self-test): 100% routing, 92.7% slot recall, 100% OOS.
