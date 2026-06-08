"""
Mock backends — no heavy models. Deterministic and fast, with OPTIONAL simulated
latency (env KANNADA_MOCK_LATENCY_MS) so we can rehearse the staged "thinking" UI
and DEMO MODE timing without the real models.

These keep the entire platform (NL routing, web console, voice loop wiring) buildable
and testable before the AI4Bharat models are deployed to AppSail.
"""
from __future__ import annotations
import io
import math
import os
import re
import struct
import time
import wave
from typing import List, Dict

from .base import MTBackend, ASRBackend, TTSBackend, NERBackend


def _sim_latency(default_ms: int = 0):
    ms = int(os.environ.get("KANNADA_MOCK_LATENCY_MS", str(default_ms)))
    if ms > 0:
        time.sleep(ms / 1000.0)


# A tiny EN<->KN phrasebook so the mock produces *recognizable* output for demo phrases.
_EN_KN = {
    "show chain snatching hotspots": "ಚೈನ್ ಸ್ನ್ಯಾಚಿಂಗ್ ಹಾಟ್‌ಸ್ಪಾಟ್‌ಗಳನ್ನು ತೋರಿಸಿ",
    "how many thefts last month": "ಕಳೆದ ತಿಂಗಳು ಎಷ್ಟು ಕಳ್ಳತನಗಳು",
    "show the network around this gang": "ಈ ಗ್ಯಾಂಗ್ ಸುತ್ತಲಿನ ಜಾಲವನ್ನು ತೋರಿಸಿ",
    "low confidence": "ಕಡಿಮೆ ವಿಶ್ವಾಸ",
    "here are the results": "ಇಲ್ಲಿ ಫಲಿತಾಂಶಗಳಿವೆ",
}
_KN_EN = {v: k for k, v in _EN_KN.items()}


class MockMT(MTBackend):
    def __init__(self):
        self._ready = False

    def load(self):
        _sim_latency(0)
        self._ready = True

    def ready(self):
        return self._ready

    def translate(self, text: str, src: str, tgt: str) -> str:
        _sim_latency(40)  # IndicTrans2-dist int8 is ~tens of ms/sentence on CPU
        key = text.strip().lower()
        if src == "en" and tgt == "kn":
            return _EN_KN.get(key, f"[kn:mock] {text}")
        if src == "kn" and tgt == "en":
            return _KN_EN.get(text.strip(), f"[en:mock] {text}")
        return text


class MockASR(ASRBackend):
    def __init__(self):
        self._ready = False

    def load(self):
        _sim_latency(0)
        self._ready = True

    def ready(self):
        return self._ready

    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000, lang: str = "kn") -> str:
        _sim_latency(900)  # ASR on CPU is the slow hop; simulate ~1s for a short utterance
        # deterministic stub; real ASR fills this in
        return "ಚೈನ್ ಸ್ನ್ಯಾಚಿಂಗ್ ಹಾಟ್‌ಸ್ಪಾಟ್‌ಗಳನ್ನು ತೋರಿಸಿ"


class MockTTS(TTSBackend):
    def __init__(self):
        self._ready = False

    def load(self):
        _sim_latency(0)
        self._ready = True

    def ready(self):
        return self._ready

    def synthesize(self, text: str, lang: str = "kn") -> bytes:
        _sim_latency(500)
        # generate a short sine tone WAV so the audio pipeline is testable end-to-end
        sr = 22050
        dur = min(1.5, 0.25 + 0.03 * len(text))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            for i in range(int(sr * dur)):
                val = int(12000 * math.sin(2 * math.pi * 330 * i / sr))
                w.writeframes(struct.pack("<h", val))
        return buf.getvalue()


# crude entity heuristics for the mock (real IndicNER replaces this)
_SECTION_RE = re.compile(r"\b(?:IPC|BNS|BNSS|sec(?:tion)?\.?)\s*\d+[A-Z]?\b", re.I)
_NUM_RE = re.compile(r"\b\d{2,}\b")


class MockNER(NERBackend):
    def __init__(self):
        self._ready = False

    def load(self):
        _sim_latency(0)
        self._ready = True

    def ready(self):
        return self._ready

    def extract(self, text: str, lang: str = "kn") -> List[Dict]:
        _sim_latency(30)
        out: List[Dict] = []
        for m in _SECTION_RE.finditer(text):
            out.append({"text": m.group(), "label": "LAW", "start": m.start(), "end": m.end()})
        # capitalized tokens as crude PER/LOC (English side); real model handles Kannada script
        for m in re.finditer(r"\b[A-Z][a-z]{2,}\b", text):
            out.append({"text": m.group(), "label": "NAME_OR_PLACE", "start": m.start(), "end": m.end()})
        return out


BACKENDS = {"mt": MockMT, "asr": MockASR, "tts": MockTTS, "ner": MockNER}
