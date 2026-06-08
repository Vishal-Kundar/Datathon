# Data Model — Pratibimba Nyaya

**Status:** v0.1 (our design — the organizers' schema/master tables are not yet released). Built to **remap cleanly** to the official CCTNS-style schema when it drops (see *Remapping* at the end).

**Target store:** Catalyst **Data Store** — queried via **ZCQL** (proprietary SQL-like; JOINs supported), OLAP for aggregations, Catalyst Search for full-text. **No native GIS** → all geospatial math is computed in the app layer (AppSail/Functions) over plain `lat`/`lng` columns.

**Design principles**
1. **Dirty data is a first-class citizen** — the schema deliberately *allows* the mess the CAG/CCTNS audits document (one person under many IDs, events logged out of order, partial PII) so our entity-resolution and data-quality features visibly earn their place.
2. **Raw is immutable; canonical is derived.** Ingested person records are never edited; resolution produces a *separate*, reversible canonical layer.
3. **Every analytic is reproducible & auditable** — query templates and an append-only audit log are part of the data model, not bolted on.
4. **Sensitive attributes are quarantined** — caste/community/religion live in an access-gated column group, excluded from spatial/predictive scoring by default; available only to the Fairness Guard for bias auditing.

---

## Entity overview

```
master_district ──1:N── master_police_station ──1:N── fir ──1:N── fir_section ──N:1── master_statute_section
      │                                                  │
      │1:1                                               │1:N
master_socioeconomic                                 person_raw ──N:1── canonical_entity
                                                          │                   │
                                                   entity_alias (reversible)  │
                                                                              │
                                  link_edge (src_canonical_id, dst_canonical_id, type, weight)
master_crime_category ──referenced by── fir
Derived/ops: hotspot_snapshot · network_snapshot · trend_baseline · mo_cluster
Platform:   query_template_registry · audit_log · app_user / role_permission
```

---

## Master / reference tables

### `master_district`
| column | type | notes |
|---|---|---|
| district_id | PK | e.g. `BLR-U` |
| name | text | "Bengaluru Urban" |
| region | text | revenue division (Bengaluru, Mysuru, Belagavi, Kalaburagi) |
| police_range | text | KSP range |
| centroid_lat, centroid_lng | float | for map default focus |

### `master_police_station`
| column | type | notes |
|---|---|---|
| station_id | PK | |
| name | text | |
| district_id | FK → master_district | |
| lat, lng | float | station location (geo is app-layer) |
| jurisdiction_type | enum | urban / rural / commissionerate |
| sanctioned_strength, current_strength | int | drives resource-allocation analytics |

### `master_socioeconomic` (per district — powers PS2 "Socio-Economic Correlation")
| column | type | notes |
|---|---|---|
| district_id | PK/FK | |
| population | int | |
| area_sq_km | float | for density |
| urbanization_pct | float | |
| literacy_pct | float | |
| per_capita_income_idx | float | proxy index |
| youth_unemployment_pct | float | criminological correlate |
| population_year | int | source vintage |

### `master_crime_category`
| column | type | notes |
|---|---|---|
| category_id | PK | |
| name | text | "Chain snatching", "Burglary", "NDPS", "Cyber fraud" |
| group | enum | body / property / women-&-children / economic / cyber / NDPS / other |
| is_heinous | bool | interacts with NCRB Principal-Offence undercount note |

### `master_statute_section` (IPC ↔ BNS mapping — powers BNS assistant + chargesheet co-pilot)
| column | type | notes |
|---|---|---|
| section_id | PK | |
| statute | enum | `IPC` / `BNS` / `BNSS` / `BSA` |
| code | text | "420", "303(2)" |
| title | text | offence description |
| ipc_equivalent | text | for BNS rows: the old IPC code |
| bns_equivalent | text | for IPC rows: the new BNS code |
| cognizable | bool | |
| limitation_days | int? | feeds the BNSS limitation clock (chargesheet 60/90-day) |

---

## Core operational tables

### `fir` (the incident — central table)
| column | type | notes |
|---|---|---|
| fir_id | PK | "BLR-U/UPS/2025/00123" |
| station_id | FK | |
| district_id | FK | denormalized for fast district rollups |
| **registered_ts** | datetime | when the FIR was filed |
| **event_ts** | datetime | when the crime occurred — **kept separate** so out-of-order data is honored and temporal analytics order on `event_ts` (and spatial output can be framed *reported-not-occurred*) |
| category_id | FK → master_crime_category | |
| narrative_text | text | FIR body (English + Kannada/Kanglish — realistic prose) |
| narrative_lang | enum | en / kn / mixed |
| lat, lng | float | incident location (nullable — dirtiness) |
| place_text | text | free-text location (messy) |
| mo_text | text | modus operandi description |
| status | enum | under_investigation / chargesheeted / closed_undetected / disposed |
| disposition | enum? | conviction / acquittal / pending / — (realistic pendency) |
| source_batch, source_record_id | text | provenance for remap + audit |
| data_quality_score | float 0–1 | computed: completeness + consistency + recency + dup-risk |

### `fir_section` (M:N — a FIR cites many sections)
| column | type | notes |
|---|---|---|
| id | PK | |
| fir_id | FK | |
| section_id | FK → master_statute_section | |
| is_primary | bool | the lead offence (mirrors NCRB principal-offence logic, but we keep ALL → multi-offence analytics is a differentiator) |

### `person_raw` (IMMUTABLE — the same real person may appear many times)
| column | type | notes |
|---|---|---|
| raw_person_id | PK | |
| fir_id | FK | |
| role | enum | offender / victim / complainant / witness / co_accused |
| name | text | |
| name_translit | text | romanized form (for Indic-aware matching) |
| alias_text | text | "alias …" |
| dob | date? | often missing/wrong |
| age_stated | int? | |
| gender | enum | |
| address_text | text | messy |
| phone_masked | text | hashed/masked; **shared phones are common** (do NOT auto-merge on phone alone) |
| gov_id_masked | text | masked Aadhaar/voter etc. |
| occupation | text | |
| **sensitive_attrs** | json (access-gated) | caste/community/religion — quarantined; bias-audit only |
| source_record_id | text | |
| data_quality_score | float 0–1 | |

### `canonical_entity` (DERIVED — one row per resolved real person)
| column | type | notes |
|---|---|---|
| canonical_id | PK | |
| best_name, best_name_translit | text | golden record |
| dob_est | date? | |
| gender | enum | |
| golden_attrs | json | merged best-known fields |
| resolution_confidence | float 0–1 | |
| review_status | enum | auto / human_confirmed / disputed |

### `entity_alias` (the reversible bridge raw ↔ canonical — provenance-preserving)
| column | type | notes |
|---|---|---|
| id | PK | |
| canonical_id | FK | |
| raw_person_id | FK | |
| match_method | enum | deterministic / fuzzy / phonetic_indic / manual |
| match_keys | json | which keys agreed (name+dob, gov_id, …) |
| match_score | float 0–1 | |
| status | enum | auto / needs_review / confirmed / rejected |
| resolved_by, resolved_ts | text/datetime | human reviewer audit |

> **ER discipline (legal must-fix):** auto-merge requires **≥2 independent strong keys**; phone is a *suggestion-only* key (shared in India); matching uses **Indic-aware** transliteration-normalized comparison (IndicXlit + edit distance), not English Soundex. A merge never auto-populates an individual accusatory view without human sign-off (DPDP §8 accuracy duty). All merges reversible.

### `link_edge` (criminal network — powers link analysis)
| column | type | notes |
|---|---|---|
| id | PK | |
| src_canonical_id, dst_canonical_id | FK | |
| edge_type | enum | co_arrest / co_accused / shared_phone / co_location / kinship |
| weight | float | strength/frequency |
| evidence_fir_ids | json[] | the FIRs supporting this edge (provenance) |
| first_seen_ts, last_seen_ts | datetime | |

---

## Derived / ops tables (Cron-precomputed nightly — keeps reads within function limits)

- **`hotspot_snapshot`** — `grid_id, area_label, district_id, window (e.g. 2025-Q3 / weekday-night), category_id, incident_count, rate_per_capita, score, computed_ts`. Computed in AppSail (haversine grid + STKDE/DBSCAN).
- **`trend_baseline`** — `district_id, category_id, period, historical_mean, std`. Drives **Emerging-Trend Alerts** (flag when current period > mean + k·std → "red-zone").
- **`network_snapshot`** — precomputed centrality (degree/betweenness) + Louvain community per canonical_id, per region; for fast graph render.
- **`mo_cluster`** — `cluster_id, label, member_fir_ids, top_terms` from AutoML/embedding clustering of `mo_text`; powers MO-across-jurisdictions.

## Platform tables

### `query_template_registry` (the allow-list that BOUNDS the NL layer)
| column | type | notes |
|---|---|---|
| template_id | PK | |
| name, description | text | |
| family | enum | pattern / hotspot_temporal / network / profiling / resource / socio_economic / officer_workflow |
| example_questions | json[] | EN + KN, for routing + eval |
| slots_schema | json | typed slots + validators (district, date_range, section, category, entity…) |
| allowed_columns | json[] | hard allow-list |
| zcql_builder_ref | text | code reference to the unit-tested builder |
| fairness_flag | bool | requires the Bias Guard state before returning |
| limitations_text | text | shown in the Trust Layer |
| version | int | |

### `audit_log` (append-only, hash-chained — tamper-evident provenance)
| column | type | notes |
|---|---|---|
| seq | PK (monotonic) | |
| ts | datetime | |
| user_id, role | text | |
| raw_question, detected_lang | text | |
| chosen_template_id, bound_params | text/json | |
| executed_zcql | text | the exact query run |
| result_row_count, result_hash | int/text | |
| confidence | float | |
| pii_masked_flag, fairness_action | bool/enum | e.g. `suppressed` / `downgraded` / `none` |
| prev_hash, row_hash | text | SHA-256 chain (assists a BSA §63(4) certificate; not standalone evidence) |

### `app_user` / `role_permission` (RBAC; complements Catalyst Authentication)
Roles (collapsed to 5 demoable): **Constable**, **Investigator (IO)**, **SHO**, **SP/DySP**, **Auditor**. Permissions gate: which template families, which districts, PII unmasking, and sensitive-attribute access.

---

## Deliberate dirtiness (so ER & data-quality features are real)
The generator injects, at measured rates: duplicate `person_raw` rows for the same real person (name variants, transliteration spelling, partial/missing DOB); **shared phones** across unrelated people; `event_ts` after `registered_ts` or implausible ordering; missing `lat/lng` / messy `place_text`; multi-offence FIRs (to demo the NCRB-undercount fix); a realistic **detected/undetected** ratio and pendency. Each row gets a `data_quality_score` that flows into answer confidence.

## Remapping to the official schema (when released)
- Keep `source_batch` / `source_record_id` on every ingested row so official IDs map 1:1.
- A thin **adapter layer** (in `data-generator/` and the ingest Functions) maps official column names → these logical names; ZCQL templates reference *logical* names via a small column-map indirection, so only the adapter changes, not the ~30 templates.
- Master tables (`district`, `station`, `statute_section`, `crime_category`) are the most likely to be provided directly — designed to accept their values as-is.
