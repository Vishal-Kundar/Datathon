"""
Kannada NLP microservice for Pratibimba Nyaya — runs on Zoho Catalyst AppSail (Docker, CPU).

The SAME image deploys as 1..N AppSail services; KANNADA_ROLES controls which models
each instance loads (e.g. MT+NER together, ASR alone, TTS alone) to respect the CPU
memory ceiling. KANNADA_IMPL=mock|real selects stub vs AI4Bharat models.

Endpoints:
  GET  /health        -> loaded roles + readiness
  POST /translate     -> {text, src, tgt} -> {translation, ms}
  POST /ner           -> {text, lang}      -> {entities, ms}
  POST /asr           -> {audio_b64, sample_rate, lang} -> {transcript, ms}
  POST /tts           -> {text, lang}      -> {audio_b64, sample_rate, ms}
  POST /warmup        -> loads all configured roles (call before a demo)
"""
from __future__ import annotations
import base64
import os
import time
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from backends import make_backends

app = FastAPI(title="Pratibimba Kannada NLP", version="0.1.0")

ROLES = os.environ.get("KANNADA_ROLES", "mt,asr,tts,ner").split(",")
IMPL = os.environ.get("KANNADA_IMPL", "mock")
_backends = make_backends()


def _get(role: str):
    b = _backends.get(role)
    if b is None:
        raise HTTPException(503, f"role '{role}' not loaded on this instance (KANNADA_ROLES={ROLES})")
    if not b.ready():
        b.load()
    return b


@app.on_event("startup")
def _startup():
    # AppSail requires the server to be LISTENING within 10s of container start, so model
    # loading must NOT block startup. Warm up in a BACKGROUND THREAD; /health reports readiness.
    if os.environ.get("KANNADA_EAGER", "0") == "1":
        import threading

        def _warm():
            for b in _backends.values():
                try:
                    b.load()
                except Exception as e:  # noqa: BLE001
                    import logging
                    logging.exception("warmup failed for %s: %s", getattr(b, "role", "?"), e)

        threading.Thread(target=_warm, daemon=True).start()


# ---- request/response models ----------------------------------------------------
class TranslateReq(BaseModel):
    text: str
    src: str = "kn"
    tgt: str = "en"

class NerReq(BaseModel):
    text: str
    lang: str = "kn"

class AsrReq(BaseModel):
    audio_b64: str
    sample_rate: int = 16000
    lang: str = "kn"

class TtsReq(BaseModel):
    text: str
    lang: str = "kn"


# ---- endpoints ------------------------------------------------------------------
@app.get("/health")
def health():
    return {
        "impl": IMPL,
        "roles": list(_backends.keys()),
        "ready": {r: b.ready() for r, b in _backends.items()},
    }


@app.post("/warmup")
def warmup():
    t0 = time.time()
    for b in _backends.values():
        if not b.ready():
            b.load()
    return {"warmed": list(_backends.keys()), "ms": round((time.time() - t0) * 1000, 1)}


@app.post("/translate")
def translate(req: TranslateReq):
    b = _get("mt")
    t0 = time.time()
    out = b.translate(req.text, req.src, req.tgt)
    return {"translation": out, "src": req.src, "tgt": req.tgt, "ms": round((time.time() - t0) * 1000, 1)}


@app.post("/ner")
def ner(req: NerReq):
    b = _get("ner")
    t0 = time.time()
    ents = b.extract(req.text, req.lang)
    return {"entities": ents, "ms": round((time.time() - t0) * 1000, 1)}


@app.post("/asr")
def asr(req: AsrReq):
    b = _get("asr")
    try:
        audio = base64.b64decode(req.audio_b64)
    except Exception:
        raise HTTPException(400, "audio_b64 is not valid base64")
    t0 = time.time()
    text = b.transcribe(audio, req.sample_rate, req.lang)
    return {"transcript": text, "ms": round((time.time() - t0) * 1000, 1)}


@app.post("/tts")
def tts(req: TtsReq):
    b = _get("tts")
    t0 = time.time()
    wav = b.synthesize(req.text, req.lang)
    return {
        "audio_b64": base64.b64encode(wav).decode(),
        "format": "wav",
        "ms": round((time.time() - t0) * 1000, 1),
    }


if __name__ == "__main__":
    import uvicorn
    # Catalyst AppSail injects X_ZOHO_CATALYST_LISTEN_PORT; bind 0.0.0.0 within 10s of start.
    port = int(os.environ.get("X_ZOHO_CATALYST_LISTEN_PORT", os.environ.get("PORT", 9000)))
    uvicorn.run(app, host="0.0.0.0", port=port)
