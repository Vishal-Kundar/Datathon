# Catalyst Data Store — schema & import

How to create the 11 tables in the Catalyst Data Store and load the synthetic dataset into them.
Verified against docs.catalyst.zoho.com (2026-06-09). Companion to [`RUNBOOK.md`](RUNBOOK.md).

## Key facts that shaped this schema

- **Every table auto-gets** `ROWID` (the primary key), `CREATORID`, `CREATEDTIME`, `MODIFIEDTIME`.
  You do **not** create those. (They're why the snapshot loader selects explicit columns, never
  `SELECT *` — `fir` has 18 cols + 4 system = 22 > the ZCQL 20-column cap.)
- **No Foreign-Key column type is used.** Our analytics runs on a SQLite *snapshot* (the loader
  pulls each table independently), so relationships are plain natural-key columns and joins happen
  in the snapshot, not in live ZCQL. This makes imports trivial straight inserts (no `fk_mapping`).
  *(If you later want live ZCQL JOINs across Data Store tables, add FK relationships then — not
  required for this build, and ZCQL allows max 4 JOIN clauses / 1 condition each.)*
- **Native `Date` / `DateTime` types exist** (`YYYY-MM-DD` / `YYYY-MM-DD HH:MM:SS`). We use them
  for timestamps. **Import escape hatch:** if a bulk import rejects any value (a malformed date, an
  empty `Int`, a non-`TRUE/FALSE` boolean), just declare that column **VarChar** and re-import —
  the analytics snapshot re-types every column in SQLite regardless, so nothing downstream breaks.
- **Table names**: alphanumeric + underscore, no leading digit (ours all comply).
- **Dev import cap = 5,000 rows/table**; use `--production` (no cap) or the Bulk Write job for 60k.

Column types: **VarChar** ≤255 · **Text** ≤10,000 · **Int** 4-byte · **BigInt** 8-byte ·
**Double** · **Boolean** · **Date** · **DateTime**.

---

## Master / reference tables

### `master_district`
| column | type | | column | type |
|---|---|---|---|---|
| district_id | VarChar | | police_range | VarChar |
| name | VarChar | | centroid_lat | Double |
| region | VarChar | | centroid_lng | Double |

### `master_socioeconomic`
| column | type | | column | type |
|---|---|---|---|---|
| district_id | VarChar | | per_capita_income_idx | Double |
| population | Int | | youth_unemployment_pct | Double |
| area_sq_km | Double | | population_year | Int |
| urbanization_pct | Double | | literacy_pct | Double |

### `master_police_station`
| column | type | | column | type |
|---|---|---|---|---|
| station_id | VarChar | | jurisdiction_type | VarChar |
| name | VarChar | | sanctioned_strength | Int |
| district_id | VarChar | | current_strength | Int |
| lat | Double | | lng | Double |

### `master_crime_category`
| column | type | notes |
|---|---|---|
| category_id | VarChar | |
| name | VarChar | |
| is_heinous | VarChar | boolean-ish; VarChar avoids `TRUE/FALSE` import friction |

> The CSV also has a `group` column. **Skip it** — `group` is a ZCQL/SQL reserved word and no
> template uses it. (If you must, create it as `crime_group`.)

### `master_statute_section`
| column | type | | column | type |
|---|---|---|---|---|
| section_id | VarChar | | bns_equivalent | VarChar |
| statute | VarChar | | cognizable | VarChar |
| code | VarChar | | limitation_days | VarChar |
| title | VarChar | | | |
| ipc_equivalent | VarChar | | | |

> `limitation_days` is **VarChar** on purpose — it is sometimes blank, and the co-pilot already
> string-checks it (`.isdigit()`).

---

## Core operational tables

### `fir` (18 columns — at the 20-col ZCQL ceiling once you add SELECT'd system cols)
| column | type | | column | type |
|---|---|---|---|---|
| fir_id | VarChar | | place_text | Text |
| station_id | VarChar | | mo_text | Text |
| district_id | VarChar | | status | VarChar |
| registered_ts | DateTime | | disposition | VarChar |
| event_ts | DateTime | | source_batch | VarChar |
| category_id | VarChar | | source_record_id | VarChar |
| narrative_text | Text | | data_quality_score | Double |
| narrative_lang | VarChar | | demo_tag | VarChar |
| lat | Double | | lng | Double |

### `fir_section`
| column | type | notes |
|---|---|---|
| id | VarChar | |
| fir_id | VarChar | |
| section_id | VarChar | |
| is_primary | VarChar | boolean-ish → VarChar |

### `person_raw` (16 columns)
| column | type | | column | type |
|---|---|---|---|---|
| raw_person_id | VarChar | | phone_masked | VarChar |
| fir_id | VarChar | | gov_id_masked | VarChar |
| role | VarChar | | occupation | VarChar |
| name | VarChar | | sensitive_attrs | Text |
| name_translit | VarChar | | source_record_id | VarChar |
| alias_text | VarChar | | data_quality_score | Double |
| dob | VarChar | | age_stated | Int |
| gender | VarChar | | address_text | Text |

> `dob` is **VarChar** (often missing/partial — the "dirty data" the ER feature earns its keep on).

### `link_edge`
| column | type | | column | type |
|---|---|---|---|---|
| id | VarChar | | weight | Double |
| src_canonical_id | VarChar | | evidence_fir_ids | Text |
| dst_canonical_id | VarChar | | first_seen_ts | DateTime |
| edge_type | VarChar | | last_seen_ts | DateTime |

---

## Entity-resolution outputs (computed offline, imported like any table)

Entity resolution is **not** re-run in the cloud (it took ~214s on 123k persons). Run it once
locally (`entity_resolution.py --write`), export the two tables to CSV
(`deploy/export_er_csv.py`), and import them so warm-up just snapshots them.

### `entity_alias`
| column | type |
|---|---|
| raw_person_id | VarChar |
| canonical_id | VarChar |

### `canonical_entity`
| column | type |
|---|---|
| canonical_id | VarChar |
| best_name | VarChar |
| n_records | Int |

---

## Loading the data

1. Generate data + build the SQLite + persist ER, then export the ER CSVs:
   ```bash
   (cd data-generator && python3 generate.py)                       # -> data-generator/output/*.csv
   (cd services/analytics && python3 load_db.py && python3 entity_resolution.py --write)
   python3 deploy/export_er_csv.py                                  # -> deploy/datastore_csv/{entity_alias,canonical_entity}.csv
   ```
2. Create the 11 tables in the Console (Data Store → New Table) using the columns above.
3. Import every table (production, no row cap) — ordered helper:
   ```bash
   bash deploy/import_datastore.sh            # runs `catalyst ds:import ... --production` per table
   ```
   The first CSV row must be the header (it is). The CLI auto-uploads each CSV to the project's
   Stratus bucket and runs the bulk-write job.

> **Upsert / re-import** (optional): pass a config file whose table key is **`table_identifier`**
> (NOT `table`):
> ```json
> { "table_identifier": "fir", "operation": "upsert", "find_by": "fir_id" }
> ```
> `catalyst ds:import data-generator/output/fir.csv --config deploy/import/fir.upsert.json --production`
