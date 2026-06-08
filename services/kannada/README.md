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

## Real models (verified serving recipes)

| role | model | path | RAM | notes |
|---|---|---|---|---|
| MT | IndicTrans2 dist-200M, **CTranslate2 int8** | ungated BPCC dist tarballs | ~1.0–1.3 GB (both dirs) | IndicTransToolkit preprocessing **mandatory**; codes `kan_Knda`/`eng_Latn` |
| ASR | `vasista22/whisper-kannada-small`, faster-whisper int8 | converted at build | ~0.6 GB | Apache-2.0, not gated; 16 kHz mono |
| TTS | `facebook/mms-tts-kan` (VITS) | baked | ~0.4 GB | <1 s/sentence; **CC-BY-NC** (PoC-ok); IndicF5 too heavy for AppSail |
| NER | `ai4bharat/IndicNER`, **ONNX int8** | exported at build | ~0.4 GB | **gated** → `HF_TOKEN` at build only; PER/ORG/LOC |

Implemented in `backends/real.py`; models baked via `scripts/fetch_models.sh` (+ `export_ner_onnx.py`).

## Deploy to AppSail (honors the hard limits)

AppSail facts that shape this: **2 GB RAM ceiling**, **10 s startup window**, **30 s request
timeout**, **scale-to-zero after 5 min idle (no min-instances)**, **max 5 services/project**,
**linux/amd64 only**, **no persistent FS**.

1. Cross-build a **lean per-role image** (bake only that service's models):
   ```bash
   docker buildx build --platform linux/amd64 -f Dockerfile.real \
     --build-arg ROLES="mt ner" --secret id=hf,env=HF_TOKEN -t kannada-mt-ner:latest --load .
   ```
   Recommended split (fits 5-service cap): **[mt ner]** + **[asr]** + **[tts]**, each requesting the **2048 MB** tier.
2. Deploy via Catalyst CLI (`catalyst deploy appsail --source docker://… --port 9000`) or console (Docker Hub/ECR/GCR).
3. Models are baked in + `HF_HUB_OFFLINE=1`; `app.py` lazy-loads in a background thread so the
   socket binds within 10 s. **Keep warm with a Catalyst Cron pinging `/health`** (<5 min interval) —
   there is no min-instances setting.
4. Run `benchmark.py --url https://<appsail-host>` — **that** number decides live-voice vs pre-cached-flourish.
