#!/usr/bin/env bash
# import_datastore.sh — load every table into the Catalyst Data Store (production, no row cap).
#
# Prereqs (see deploy/datastore_schema.md):
#   1. catalyst login   (and the 11 tables already created in the Console with the documented columns)
#   2. data generated + ER exported:
#        (cd data-generator && python3 generate.py)
#        (cd services/analytics && python3 load_db.py && python3 entity_resolution.py --write)
#        python3 deploy/export_er_csv.py
#
# Each `catalyst ds:import` auto-uploads the CSV to the project Stratus bucket and runs a bulk-write
# job. --production removes the 5,000-row dev cap. Re-running inserts duplicates unless you switch to
# an upsert config (see datastore_schema.md) — drop/recreate the table in the Console to reload clean.
#
# Usage:  bash deploy/import_datastore.sh            # imports to PRODUCTION
#         DRY_RUN=1 bash deploy/import_datastore.sh  # print the commands only
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RAW="$ROOT/data-generator/output"          # generator CSVs
ER="$ROOT/deploy/datastore_csv"            # exported ER CSVs
FLAGS="--production"

# table : csv-path  (masters first, then operational, then ER outputs)
ROWS=(
  "master_district:$RAW/master_district.csv"
  "master_socioeconomic:$RAW/master_socioeconomic.csv"
  "master_police_station:$RAW/master_police_station.csv"
  "master_crime_category:$RAW/master_crime_category.csv"
  "master_statute_section:$RAW/master_statute_section.csv"
  "fir:$RAW/fir.csv"
  "fir_section:$RAW/fir_section.csv"
  "person_raw:$RAW/person_raw.csv"
  "link_edge:$RAW/link_edge.csv"
  "entity_alias:$ER/entity_alias.csv"
  "canonical_entity:$ER/canonical_entity.csv"
)

for row in "${ROWS[@]}"; do
  table="${row%%:*}"; csv="${row#*:}"
  if [[ ! -f "$csv" ]]; then
    echo "!! missing CSV for $table -> $csv  (skipping)"; continue
  fi
  cmd=(catalyst ds:import "$csv" --table "$table" $FLAGS)
  echo ">> ${cmd[*]}"
  if [[ "${DRY_RUN:-0}" != "1" ]]; then
    "${cmd[@]}"
  fi
done
echo "done."
