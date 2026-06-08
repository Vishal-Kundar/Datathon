#!/usr/bin/env python3
"""
Export ai4bharat/IndicNER to ONNX int8 (build-time; bake the result into the image so the
runtime container needs no HF token or network). IndicNER is a GATED repo — accept its terms
on huggingface.co with vkundar@gmail.com and export HF_TOKEN before running.

Usage: HF_TOKEN=hf_xxx python export_ner_onnx.py /models/indicner_onnx_int8
"""
import os
import sys

from transformers import AutoTokenizer
from optimum.onnxruntime import ORTModelForTokenClassification, ORTQuantizer
from optimum.onnxruntime.configuration import AutoQuantizationConfig

# IndicNER's released config sometimes shows LABEL_0..6; the fixed Naamapadam BIO order is:
ID2LABEL = {0: "O", 1: "B-PER", 2: "I-PER", 3: "B-ORG", 4: "I-ORG", 5: "B-LOC", 6: "I-LOC"}


def main(out_dir: str):
    token = os.environ.get("HF_TOKEN")
    if not token:
        sys.exit("HF_TOKEN not set — IndicNER is gated. Accept terms + export a read token.")
    tmp = out_dir + "_fp32"
    model = ORTModelForTokenClassification.from_pretrained("ai4bharat/IndicNER", export=True, token=token)
    if any(str(v).startswith("LABEL_") for v in model.config.id2label.values()):
        model.config.id2label = ID2LABEL
        model.config.label2id = {v: k for k, v in ID2LABEL.items()}
    model.save_pretrained(tmp)
    AutoTokenizer.from_pretrained("ai4bharat/IndicNER", token=token).save_pretrained(out_dir)

    quantizer = ORTQuantizer.from_pretrained(tmp)
    # use .avx512_vnni() instead of .avx2() if the AppSail host CPU has VNNI
    qconfig = AutoQuantizationConfig.avx2(is_static=False, per_channel=False)
    quantizer.quantize(save_dir=out_dir, quantization_config=qconfig)
    print(f"Wrote ONNX int8 NER to {out_dir} (model_quantized.onnx)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/models/indicner_onnx_int8")
