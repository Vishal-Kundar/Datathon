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
  done
  echo "  NOTE: each tarball extracts a dir containing a fairseq model + CT2 dir(s) + vocab/."
  echo "  Point KANNADA_MT_EN_INDIC_DIR / KANNADA_MT_INDIC_EN_DIR at the CT2 checkpoint dir"
  echo "  (the one with model.bin + a vocab/ holding model.SRC & model.TGT). Delete the"
  echo "  fairseq .pt and any fp32 CT2 dir to shrink the image."
fi

if [[ " $ROLES " == *" asr "* ]]; then
  echo "== ASR: vasista22/whisper-kannada-small -> CTranslate2 int8 =="
  ct2-transformers-converter --model vasista22/whisper-kannada-small \
    --output_dir "$MODELS/whisper-kannada-small-ct2" \
    --copy_files tokenizer.json preprocessor_config.json --quantization int8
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
