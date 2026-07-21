"""
real.py — AI4Bharat model backends, wired from verified CPU serving recipes.

Heavy ML imports live INSIDE load() (not at module top) so this module imports cleanly
even when the deps/models aren't present (the factory then falls back to mock). Models are
expected to be BAKED INTO THE IMAGE (AppSail has no persistent FS, a 10s startup window, and
a 2GB ceiling) and pointed to via env vars; nothing is downloaded at request time.

Serving choices (forced by AppSail's CPU-only, 2GB, 30s-request limits):
  MT  : IndicTrans2 distilled-200M, CTranslate2 int8, IndicTransToolkit preprocessing
  ASR : vasista22/whisper-kannada-small via faster-whisper CT2 int8
  TTS : facebook/mms-tts-kan (VITS) — IndicF5 is too heavy (2.5-4GB, >30s) for AppSail
  NER : ai4bharat/IndicNER (mBERT) via ONNX int8 (or torch dynamic-int8 fallback)
"""
from __future__ import annotations
import io
import os
import re
from typing import List, Dict

from .base import MTBackend, ASRBackend, TTSBackend, NERBackend

# FLORES-style language codes IndicTrans2 expects (NOT iso 'kn'/'en')
_LANG = {"kn": "kan_Knda", "en": "eng_Latn"}

# model locations (baked into the image; override via env)
MT_EN_INDIC_DIR = os.environ.get("KANNADA_MT_EN_INDIC_DIR", "/models/en-indic")
MT_INDIC_EN_DIR = os.environ.get("KANNADA_MT_INDIC_EN_DIR", "/models/indic-en")
ASR_DIR = os.environ.get("KANNADA_ASR_DIR", "/models/whisper-kannada-small-ct2")
TTS_MODEL = os.environ.get("KANNADA_TTS_MODEL", "/models/mms-tts-kan")
NER_DIR = os.environ.get("KANNADA_NER_DIR", "/models/indicner_onnx_int8")
CT2_THREADS = int(os.environ.get("CT2_THREADS", os.environ.get("OMP_NUM_THREADS", "2")))


# ---------------------------------------------------------------- MT (IndicTrans2 / CT2)
class _CT2Engine:
    """One unidirectional CTranslate2 IndicTrans2 engine (int8, CPU)."""
    def __init__(self, ct2_dir: str):
        import ctranslate2
        import sentencepiece as spm
        vocab = os.path.join(ct2_dir, "vocab")
        self.tr = ctranslate2.Translator(ct2_dir, device="cpu", compute_type="int8",
                                         inter_threads=1, intra_threads=CT2_THREADS)
        self.sp_src = spm.SentencePieceProcessor(model_file=os.path.join(vocab, "model.SRC"))
        self.sp_tgt = spm.SentencePieceProcessor(model_file=os.path.join(vocab, "model.TGT"))

    _TAG = re.compile(r"^[a-z]{3}_[A-Za-z]{4}$")   # FLORES tags, e.g. eng_Latn / kan_Knda

    def run(self, ip, sents, src_lang, tgt_lang, beam_size=5):
        proc = ip.preprocess_batch(sents, src_lang=src_lang, tgt_lang=tgt_lang)   # MANDATORY
        # preprocess embeds "src_tag tgt_tag body" as plain text. SPM shreds the tags into
        # sub-pieces, which breaks en->indic (decoder degenerates to quote junk — found by
        # the 2026-07-09 container proof). The tags are full atomic entries in the CT2
        # vocabulary, so keep them whole and SPM-encode only the sentence body.
        toks = []
        for s in proc:
            src_tag, tgt_tag, body = s.split(" ", 2)
            toks.append([src_tag, tgt_tag] + self.sp_src.encode(body, out_type=str))
        res = self.tr.translate_batch(toks, max_batch_size=9216, batch_type="tokens",
                                      max_input_length=160, max_decoding_length=256, beam_size=beam_size)
        out = [self.sp_tgt.decode([t for t in r.hypotheses[0] if not self._TAG.match(t)])
               for r in res]
        return ip.postprocess_batch(out, lang=tgt_lang)                           # MANDATORY


class RealMT(MTBackend):
    def __init__(self):
        self._ready = False
        self._en2x = None
        self._x2en = None
        self._ip = None

    def load(self):
        from IndicTransToolkit.processor import IndicProcessor
        self._ip = IndicProcessor(inference=True)
        self._en2x = _CT2Engine(MT_EN_INDIC_DIR)   # English -> Indic
        self._x2en = _CT2Engine(MT_INDIC_EN_DIR)   # Indic -> English
        self._ready = True

    def ready(self):
        return self._ready

    def translate(self, text: str, src: str, tgt: str) -> str:
        src_l, tgt_l = _LANG.get(src, src), _LANG.get(tgt, tgt)
        eng = self._en2x if src == "en" else self._x2en
        return eng.run(self._ip, [text], src_l, tgt_l)[0]


# ---------------------------------------------------------------- ASR (faster-whisper int8)
class RealASR(ASRBackend):
    def __init__(self):
        self._ready = False
        self._model = None

    def load(self):
        from faster_whisper import WhisperModel
        self._model = WhisperModel(ASR_DIR, device="cpu", compute_type="int8",
                                   cpu_threads=CT2_THREADS, num_workers=1, local_files_only=True)
        self._ready = True

    def ready(self):
        return self._ready

    def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000, lang: str = "kn") -> str:
        # faster-whisper decodes WAV/containers via PyAV; pass a file-like object
        segments, _info = self._model.transcribe(
            io.BytesIO(audio_bytes), language=lang, task="transcribe",
            beam_size=1, vad_filter=True, condition_on_previous_text=False, temperature=0.0)
        return "".join(seg.text for seg in segments).strip()


# ---------------------------------------------------------------- TTS (mms-tts-kan / VITS)
class RealTTS(TTSBackend):
    def __init__(self):
        self._ready = False
        self._model = None
        self._tok = None
        self._sr = 16000

    def load(self):
        import torch
        from transformers import VitsModel, AutoTokenizer
        torch.set_num_threads(CT2_THREADS)
        self._torch = torch
        self._model = VitsModel.from_pretrained(TTS_MODEL)
        self._model.eval()
        self._tok = AutoTokenizer.from_pretrained(TTS_MODEL)
        self._sr = int(self._model.config.sampling_rate)
        self._ready = True

    def ready(self):
        return self._ready

    def synthesize(self, text: str, lang: str = "kn") -> bytes:
        import soundfile as sf
        inputs = self._tok(text, return_tensors="pt")
        with self._torch.no_grad():
            wav = self._model(**inputs).waveform  # (1, T) float32
        buf = io.BytesIO()
        sf.write(buf, wav.squeeze().cpu().numpy(), samplerate=self._sr, format="WAV")
        return buf.getvalue()


# ---------------------------------------------------------------- NER (IndicNER, ONNX int8)
_ID2LABEL = {0: "O", 1: "B-PER", 2: "I-PER", 3: "B-ORG", 4: "I-ORG", 5: "B-LOC", 6: "I-LOC"}


class RealNER(NERBackend):
    def __init__(self):
        self._ready = False
        self._pipe = None

    def load(self):
        from transformers import AutoTokenizer, pipeline
        if os.path.isdir(NER_DIR):
            # preferred: pre-built ONNX int8 artifacts baked into the image (no HF token at runtime)
            from optimum.onnxruntime import ORTModelForTokenClassification
            tok = AutoTokenizer.from_pretrained(NER_DIR)
            model = ORTModelForTokenClassification.from_pretrained(NER_DIR, file_name="model_quantized.onnx")
        else:
            # fallback: HF torch + dynamic int8 (needs HF_TOKEN; mBERT base id2label fix applied)
            import torch
            from transformers import AutoModelForTokenClassification
            token = os.environ.get("HF_TOKEN")
            tok = AutoTokenizer.from_pretrained("ai4bharat/IndicNER", token=token)
            model = AutoModelForTokenClassification.from_pretrained("ai4bharat/IndicNER", token=token)
            if any(v.startswith("LABEL_") for v in model.config.id2label.values()):
                model.config.id2label = _ID2LABEL
                model.config.label2id = {v: k for k, v in _ID2LABEL.items()}
            model = torch.quantization.quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8)
            model.eval()
        self._pipe = pipeline("token-classification", model=model, tokenizer=tok,
                              aggregation_strategy="simple", device=-1)
        self._ready = True

    def ready(self):
        return self._ready

    def extract(self, text: str, lang: str = "kn") -> List[Dict]:
        out = []
        for e in self._pipe(text):
            out.append({"text": e.get("word", ""), "label": e.get("entity_group", ""),
                        "start": int(e.get("start", 0)), "end": int(e.get("end", 0)),
                        "score": float(e.get("score", 0.0))})
        return out


BACKENDS = {"mt": RealMT, "asr": RealASR, "tts": RealTTS, "ner": RealNER}
