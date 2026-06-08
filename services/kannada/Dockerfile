# Kannada NLP service for Zoho Catalyst AppSail (custom Docker/OCI runtime, CPU-only).
#
# Build one image; deploy it as multiple AppSail services with different KANNADA_ROLES.
# In mock mode this image is tiny and starts instantly (great for integration/DEMO MODE).
# This is the MOCK/DEV image (tiny, instant start). For the real AI4Bharat models, use
# Dockerfile.real (cross-built for linux/amd64, models baked in, per-role).

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models/hf \
    KANNADA_IMPL=mock \
    KANNADA_ROLES=mt,asr,tts,ner

WORKDIR /app

# system deps for audio (soundfile/libsndfile) — needed only for real ASR/TTS
RUN apt-get update && apt-get install -y --no-install-recommends \
        libsndfile1 ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# OPTIONAL (real mode): bake weights so the container is warm-on-start, not download-on-first-request.
# RUN python -m scripts.fetch_models   # (added once real backends are wired)

# AppSail provides the port via env; bind 0.0.0.0. Confirmed port var set from deploy recipe.
EXPOSE 9000
CMD ["python", "app.py"]
