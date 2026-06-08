# Synthetic Karnataka Crime Data Generator

Generates a realistic, **dirty-by-design** synthetic crime dataset for Pratibimba Nyaya,
matching [`../docs/03-data-model.md`](../docs/03-data-model.md). Pure Python standard
library (3.9+) — no installs, runs offline, deterministic for a given seed.

> We use synthetic data because the organizers release only the schema/master-table
> structures (real KSP data is sensitive). This generator is built to be *replaced*
> by the official schema via a thin adapter — see "Remapping" in the data-model doc.

## Run

```bash
cd data-generator
python3 generate.py                         # default: 60k FIRs, ~18k individuals
python3 generate.py --firs 5000 --seed 7    # smaller, different seed
python3 generate.py --out ./output          # output directory
```

Outputs CSVs (one per table) + `summary.json` into `./output/`.

## What makes it realistic (so it survives a veteran officer's eye)

- **Real Karnataka geography** — 17 districts with approximate centroids, population,
  urbanization, literacy, income proxy, youth unemployment; real-ish police stations
  (Bengaluru/Mysuru/Mangaluru named; others Town/Rural/Extension).
- **Kannada-grounded people** — name pools in Kannada script + transliteration; offenders
  skew the way real crime data does.
- **Kanglish FIR narratives** — hand-written templates per crime type, in English and
  code-mixed Kannada, the way FIRs actually read.
- **Real seasonality** — property crime spikes during Dasara / Deepavali / Sankranti;
  night bias per crime type.
- **Indicative IPC→BNS (2023) mapping** + special Acts (IT Act, NDPS), with limitation-day
  hints for the BNSS chargesheet clock.
- **Socio-economic table per district** — powers PS2's "why behind the where."

## The deliberate dirt (so entity-resolution & data-quality features are *real*)

| Injected mess | Why it matters |
|---|---|
| Same person under many `raw_person_id`s, with **transliteration spelling drift** | The core entity-resolution target (CCTNS/CAG-documented) |
| **Shared phones** across unrelated people / gang members | Phone must NOT be a blind auto-merge key |
| Missing DOB / address / lat-lng | Drives the per-record `data_quality_score` → answer confidence |
| **Out-of-order timestamps** (`event_ts` after `registered_ts`) | Mirrors the CAG "arrests logged before FIR" finding |
| **Multi-offence FIRs** (all sections kept) | Fixes the NCRB Principal-Offence undercount |
| Realistic detected/undetected + pendency | Looks like real CCTNS, not a clean toy |
| Occasional PII leaked into narrative text | Powers the PII-redaction demo |

## Planted gang scenario (for the network demo)

A 10-person chain-snatching gang in Bengaluru Urban with co-accused / shared-phone /
kinship / co-location edges and a **clear high-centrality kingpin**, plus a ~22-FIR
snatching spree at one station — so the link-analysis graph shows one obvious central
node instead of a hairball. The kingpin TID + shared phone are printed in `summary.json`.

## Ground-truth file for evaluation

`_validation_entity_truth.csv` maps each `raw_person_id` → its true individual. This is
**hidden truth** (never shown to the platform) used to measure entity-resolution
precision/recall later. Do not load it into the queryable Data Store.

## Output tables

`master_district`, `master_socioeconomic`, `master_police_station`, `master_crime_category`,
`master_statute_section`, `fir`, `fir_section`, `person_raw`, `link_edge`,
`_validation_entity_truth`, `summary.json`.

## Tuning

All knobs live in `Config` (`generator.py`) and CLI flags: counts, date range, seed,
and the dirtiness rates (`p_name_variant`, `p_missing_dob`, `p_bad_ordering`,
`shared_phone_group_frac`, `repeat_offender_frac`, …).
