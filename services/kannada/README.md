# Kannada NLP Service (AppSail, CPU)

Self-hosted AI4Bharat Kannada↔English NLP for Pratibimba Nyaya, packaged as a Docker
image for **Zoho Catalyst AppSail** (CPU-only). One image, deployed as 1..N services.

## Why it's built this way

Catalyst's QuickML LLM serving only offers Qwen 2.5 (no custom uploads), and Zia has no
confirmed Kannada speech/translation — so we self-host the open-source AI4Bharat stack on
AppSail. AppSail is **CPU-only with a per-container memory ceiling**, so a single fat
"Kannada" container is risky; this service loads only the roles you give it.

## Roles & config (env)

| env | default | meaning |
|---|---|---|
| `KANNADA_ROLES` | `mt,asr,tts,ner` | which models this instance loads |
| `KANNADA_IMPL` | `mock` | `mock` (stub, instant) or `real` (AI4Bharat models) |
| `KANNADA_EAGER` | `0` | `1` = load models at startup (warm demo instances) |
| `KANNADA_MOCK_LATENCY_MS` | `0` | simulate CPU latency in mock mode (rehearse the "thinking" UI) |
| `PORT` | `9000` | bind port (AppSail injects this) |

**Recommended split** (respects the memory ceiling):
- Service A — `KANNADA_ROLES=mt,ner` (IndicTrans2-dist + IndicNER; small, **synchronous**, fast)
- Service B — `KANNADA_ROLES=asr` (IndicConformer / faster-whisper; isolated)
- Service C — `KANNADA_ROLES=tts` (IndicF5 / VITS; isolated)

## Endpoints

`GET /health` · `POST /warmup` · `POST /translate {text,src,tgt}` · `POST /ner {text,lang}`
· `POST /asr {audio_b64,sample_rate,lang}` · `POST /tts {text,lang}` → `{audio_b64}`

## Run locally (mock — no models, no GPU)

```bash
pip install fastapi "uvicorn[standard]" pydantic
python app.py                      # http://localhost:9000
python benchmark.py --url http://localhost:9000
```

The mock keeps the whole platform buildable before the models are deployed, and powers the
network-optional **DEMO MODE**.

## The de-risk benchmark (the point of Week 1)

`benchmark.py` measures cold + warm latency per endpoint and the full voice round-trip on
**real CPU hardware** (run it against the deployed AppSail instance). Decision rule:

> If the live voice round-trip blows the demo budget on real models → voice becomes a
> **pre-cached flourish**, and **typed-Kannada (MT-only, fast)** is the live path.

## Deploy to AppSail

1. `KANNADA_IMPL=real`, uncomment the per-role real deps in `requirements.txt`, and
   (recommended) bake weights into the image to avoid cold-start downloads.
2. Build & push the OCI image (or `.tar`); deploy via Catalyst CLI/console as a custom runtime.
3. Set env per service (roles, eager), configure memory, and enable a warm/min instance for
   the demo. Run `benchmark.py` against the live host — **that** number drives the voice decision.

> Real-model wiring (exact HF ids, IndicTransToolkit preprocessing, CTranslate2 int8, audio
> sample rates) lands in `backends/real.py`, finalized from the serving-recipes research.
