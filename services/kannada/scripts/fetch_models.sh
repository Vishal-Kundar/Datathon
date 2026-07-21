#!/usr/bin/env bash
# Bake the Kannada models into the image at BUILD time (AppSail has no persistent FS and a
# 10s startup window — never download at runtime). Run from the build stage.
#
# Usage: MODELS=/models ./scripts/fetch_models.sh [roles]
#   roles: space-separated subset of "mt asr tts ner" (default: all) — bake only what this
#          image's service needs, to keep the image small (cold-start cost).
set -euo pipefail
MODELS="${MODELS:-/models}"
ROLES="${*:-mt asr tts ner}"
mkdir -p "$MODELS"
echo "Baking models [$ROLES] into $MODELS"

if [[ " $ROLES " == *" mt "* ]]; then
  echo "== MT: IndicTrans2 distilled (BPCC dist tarballs, CT2-ready; HF auth required since 2026-07) =="
  cd "$MODELS"
  auth=()
  [[ -n "${HF_TOKEN:-}" ]] && auth=(--header="Authorization: Bearer ${HF_TOKEN}")
  for pair in en-indic indic-en; do
    wget -q "${auth[@]}" "https://huggingface.co/datasets/ai4bharat/BPCC/resolve/main/additional/${pair}-dist.tar.gz"
    tar -xzf "${pair}-dist.tar.gz"
    rm -f "${pair}-dist.tar.gz"
    # Keep ONLY the int8 CT2 checkpoint (with its vocab/), at the exact path backends/real.py
    # expects (/models/<pair>). The tarball also ships a fairseq .pt (~2.6 GB) and an fp16 CT2
    # dir (~0.4 GB) we never serve — deleting them here is what keeps the image ~1 GB not ~7.
    mv "${pair}-dist/ct2_int8_model" "${pair}"
    # the tarballs are ASYMMETRIC: indic-en's int8 dir contains vocab/, en-indic's SPM files
    # ship only inside fairseq_model/vocab — rescue them before the fairseq dir is deleted
    [[ -d "${pair}/vocab" ]] || mv "${pair}-dist/fairseq_model/vocab" "${pair}/vocab"
    rm -rf "${pair}-dist"
    [[ -f "${pair}/model.bin" && -f "${pair}/vocab/model.SRC" && -f "${pair}/vocab/model.TGT" ]] \
      || { echo "!! ${pair}: unexpected tarball layout (missing model.bin or SPM vocab)"; exit 1; }
  done
fi

if [[ " $ROLES " == *" asr "* ]]; then
  echo "== ASR: vasista22/whisper-kannada-small -> CTranslate2 int8 =="
  # the repo predates consolidated tokenizer.json (slow-tokenizer files only), so don't
  # --copy_files it; synthesize it from the slow tokenizer afterwards (faster-whisper needs it)
  ct2-transformers-converter --model vasista22/whisper-kannada-small \
    --output_dir "$MODELS/whisper-kannada-small-ct2" \
    --copy_files preprocessor_config.json --quantization int8
  python - "$MODELS/whisper-kannada-small-ct2" <<'PY'
import sys
from transformers import AutoTokenizer
AutoTokenizer.from_pretrained("vasista22/whisper-kannada-small").save_pretrained(sys.argv[1])
PY
  [[ -f "$MODELS/whisper-kannada-small-ct2/tokenizer.json" ]] \
    || { echo "!! asr: tokenizer.json was not produced"; exit 1; }
fi

if [[ " $ROLES " == *" tts "* ]]; then
  echo "== TTS: facebook/mms-tts-kan (VITS) =="
  python - "$MODELS/mms-tts-kan" <<'PY'
import sys
from transformers import VitsModel, AutoTokenizer
out = sys.argv[1]
VitsModel.from_pretrained("facebook/mms-tts-kan").save_pretrained(out)
AutoTokenizer.from_pretrained("facebook/mms-tts-kan").save_pretrained(out)
print("saved", out)
PY
fi

if [[ " $ROLES " == *" ner "* ]]; then
  echo "== NER: ai4bharat/IndicNER -> ONNX int8 (GATED: requires HF_TOKEN) =="
  python "$(dirname "$0")/export_ner_onnx.py" "$MODELS/indicner_onnx_int8"
fi

echo "Done. Set HF_HUB_OFFLINE=1 at runtime so nothing is fetched on cold start."
