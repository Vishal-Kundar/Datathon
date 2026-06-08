"""
Backend interfaces for the Kannada NLP service.

Four roles, each loadable independently so the SAME image can be deployed as
separate AppSail containers (MT+NER together, ASR alone, TTS alone) to respect
the CPU/memory ceiling — or run together locally for development.

Two implementations select via env KANNADA_IMPL:
  - "mock" (default): no heavy models; deterministic, fast — for integration,
    DEMO MODE, and CI.
  - "real": the AI4Bharat models (IndicTrans2 / IndicConformer / IndicF5 / IndicNER),
    finalized from verified serving recipes.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import List, Dict


class Backend(ABC):
    role: str = "base"

    @abstractmethod
    def load(self) -> None:
        """Load model weights into memory (called once at container start / warm-up)."""

    @abstractmethod
    def ready(self) -> bool:
        """True once weights are loaded and the backend can serve."""


class MTBackend(Backend):
    role = "mt"

    @abstractmethod
    def translate(self, text: str, src: str, tgt: str) -> str:
        """Translate `text` from src lang ('kn'|'en') to tgt lang. Returns translated text."""


class ASRBackend(Backend):
    role = "asr"

    @abstractmethod
    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000, lang: str = "kn") -> str:
        """Transcribe speech audio (WAV/PCM bytes) to text in `lang`."""


class TTSBackend(Backend):
    role = "tts"

    @abstractmethod
    def synthesize(self, text: str, lang: str = "kn") -> bytes:
        """Synthesize `text` to speech; returns WAV audio bytes."""


class NERBackend(Backend):
    role = "ner"

    @abstractmethod
    def extract(self, text: str, lang: str = "kn") -> List[Dict]:
        """Extract entities; returns [{text, label, start, end}, ...]."""
