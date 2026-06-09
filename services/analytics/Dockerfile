# Analytics brain — DEMO image for Zoho Catalyst AppSail (Python, CPU). linux/amd64.
#
# This image bakes a prebuilt SQLite (DATA_SOURCE=sqlite) so it runs standalone with zero external
# deps — ideal for local dev and a network-independent demo. For the PRODUCTION image that reads
# the Catalyst Data Store instead, see ./Dockerfile.catalyst (DATA_SOURCE=datastore, no baked DB).
#
#   docker buildx build --platform linux/amd64 -f services/analytics/Dockerfile -t pratibimba-analytics-demo --load .
#
# Build context = repo root (needs services/analytics, nl-routing, and a prebuilt SQLite DB).
# Prereq: generate data + build the DB + persist entity resolution first:
#   (cd data-generator && python3 generate.py)
#   (cd services/analytics && python3 load_db.py && python3 entity_resolution.py --write)
# crime.db is then baked into the image (AppSail has no persistent FS).

FROM --platform=linux/amd64 python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 OMP_NUM_THREADS=2 DATA_SOURCE=sqlite
WORKDIR /app

COPY services/analytics/requirements.txt .
RUN pip install -r requirements.txt

COPY nl-routing/ /app/nl-routing/
COPY services/analytics/ /app/
# bake the prebuilt DB (built via load_db.py before the image build)
COPY services/analytics/data/crime.db /app/data/crime.db

EXPOSE 9001
CMD ["python", "-u", "api.py"]
