# Analytics brain for Zoho Catalyst AppSail (Python, CPU). linux/amd64.
#
#   docker buildx build --platform linux/amd64 -f services/analytics/Dockerfile -t pratibimba-analytics .
#
# Build context = repo root (needs services/analytics, nl-routing, and a prebuilt SQLite DB).
# Prereq: generate data + build the DB first:
#   (cd data-generator && python3 generate.py)
#   (cd services/analytics && python3 load_db.py)
# crime.db is then baked into the image (AppSail has no persistent FS).
#
# NOTE: this local build uses SQLite as the Data Store stand-in. For the real Catalyst Data Store,
# swap db.DataStore for a ZCQL-backed adapter (same interface) — templates are unchanged.

FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 OMP_NUM_THREADS=2
WORKDIR /app

COPY services/analytics/requirements.txt .
RUN pip install -r requirements.txt

COPY nl-routing/ /app/nl-routing/
COPY services/analytics/ /app/
# bake the prebuilt DB (built via load_db.py before the image build)
COPY services/analytics/data/crime.db /app/data/crime.db

EXPOSE 9001
CMD ["python", "-u", "api.py"]
