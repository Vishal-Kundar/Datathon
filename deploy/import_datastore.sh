#!/usr/bin/env bash
# import_datastore.sh — load every table into the Catalyst Data Store (production, no row cap).
#
# Prereqs (see deploy/datastore_schema.md):
#   1. catalyst login   (and the 36 tables already created in the Console with the documented columns)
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
  # "State:$RAW/State.csv"          # imported 2026-07-08 (jobid 54963000000030001) — re-run would duplicate
  "District:$RAW/District.csv"
  "UnitType:$RAW/UnitType.csv"
  "Unit:$RAW/Unit.csv"
  "Rank:$RAW/Rank.csv"
  "Designation:$RAW/Designation.csv"
  "Employee:$RAW/Employee.csv"
  "Court:$RAW/Court.csv"
  "CaseCategory:$RAW/CaseCategory.csv"
  "GravityOffence:$RAW/GravityOffence.csv"
  "CaseStatusMaster:$RAW/CaseStatusMaster.csv"
  "CasteMaster:$RAW/CasteMaster.csv"
  "ReligionMaster:$RAW/ReligionMaster.csv"
  "OccupationMaster:$RAW/OccupationMaster.csv"
  "CrimeHead:$RAW/CrimeHead.csv"
  "CrimeSubHead:$RAW/CrimeSubHead.csv"
  "Act:$RAW/Act.csv"
  "Section:$RAW/Section.csv"
  "CrimeHeadActSection:$RAW/CrimeHeadActSection.csv"
  "CaseMaster:$RAW/CaseMaster.csv"
  "ComplainantDetails:$RAW/ComplainantDetails.csv"
  "Victim:$RAW/Victim.csv"
  "Accused:$RAW/Accused.csv"
  "ActSectionAssociation:$RAW/ActSectionAssociation.csv"
  "ArrestSurrender:$RAW/ArrestSurrender.csv"
  "ChargesheetDetails:$RAW/ChargesheetDetails.csv"
  "supp_gender:$RAW/supp_gender.csv"
  "supp_unit_geo:$RAW/supp_unit_geo.csv"
  "supp_district_info:$RAW/supp_district_info.csv"
  "supp_socioeconomic:$RAW/supp_socioeconomic.csv"
  "supp_statute:$RAW/supp_statute.csv"
  "accused_extension:$RAW/accused_extension.csv"
  "supp_case_meta:$RAW/supp_case_meta.csv"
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
    # NB: the CLI prompts per table (bucket picker + report y/N) and breaks on piped stdin
    # ("Too many arguments" on non-TTY input) — answer interactively: Enter, then Enter.
    "${cmd[@]}"
  fi
done
echo "done."
