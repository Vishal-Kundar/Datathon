# Catalyst Data Store — schema & import (OFFICIAL KSP schema, 2026-07 remap)

How to create the 36 tables in the Catalyst Data Store and load the synthetic dataset.
Companion to [`RUNBOOK.md`](RUNBOOK.md). Supersedes the v0.1 11-table layout;
the analytics engine derives its logical tables from these via
`services/analytics/schema_adapter.py` at snapshot time.

## Key facts that shaped this schema

- **Every table auto-gets** `ROWID`, `CREATORID`, `CREATEDTIME`, `MODIFIEDTIME` — do not create those.
  `CaseMaster` has 18 columns (+4 system = 22 > the ZCQL 20-column cap), so the snapshot
  loader selects explicit columns, never `SELECT *`.
- **No Foreign-Key column type is used.** Analytics runs on a SQLite snapshot; relationships
  are plain columns and joins happen in the snapshot, not live ZCQL.
- **Import escape hatch:** if a bulk import rejects a value (malformed date, empty Int,
  non-TRUE/FALSE boolean), declare that column **VarChar** and re-import — the snapshot
  re-types every column in SQLite regardless.
- **BIT columns** (`Active`, `PhysicallyChallenged`, `IsAccused`, ...) are emitted as `1`/`0`
  strings -> declare **VarChar** (avoids TRUE/FALSE import friction).
- **Dev import cap = 5,000 rows/table**; use `--production` for the 60k dataset.
- `GenderID` has **no master in the official doc** (plan R6): `supp_gender` is our 3-row convention.
- Row counts at default scale: CaseMaster 60,000 · Accused ~61k · Victim ~57k ·
  ComplainantDetails 60,000 · ActSectionAssociation ~139k · ChargesheetDetails ~43k ·
  ArrestSurrender ~16k · Employee ~900 · link_edge ~26k.


## Official ER tables (Police_FIR_ER_Diagram.pdf, exact column names)

### `State`
| column | type | column | type |
|---|---|---|---|
| StateID | Int | StateName | VarChar |
| NationalityID | Int | Active | VarChar |

### `District`
| column | type | column | type |
|---|---|---|---|
| DistrictID | Int | DistrictName | VarChar |
| StateID | Int | Active | VarChar |

### `UnitType`
| column | type | column | type |
|---|---|---|---|
| UnitTypeID | Int | UnitTypeName | VarChar |
| CityDistState | VarChar | Hierarchy | Int |
| Active | VarChar |  |  |

### `Unit`
| column | type | column | type |
|---|---|---|---|
| UnitID | Int | UnitName | VarChar |
| TypeID | Int | ParentUnit | Int |
| NationalityID | Int | StateID | Int |
| DistrictID | Int | Active | VarChar |

### `Rank`
| column | type | column | type |
|---|---|---|---|
| RankID | Int | RankName | VarChar |
| Hierarchy | Int | Active | VarChar |

### `Designation`
| column | type | column | type |
|---|---|---|---|
| DesignationID | Int | DesignationName | VarChar |
| Active | VarChar | SortOrder | Int |

### `Employee`
| column | type | column | type |
|---|---|---|---|
| EmployeeID | Int | DistrictID | Int |
| UnitID | Int | RankID | Int |
| DesignationID | Int | KGID | VarChar |
| FirstName | VarChar | EmployeeDOB | VarChar |
| GenderID | Int | BloodGroupID | Int |
| PhysicallyChallenged | VarChar | AppointmentDate | VarChar |

### `Court`
| column | type | column | type |
|---|---|---|---|
| CourtID | Int | CourtName | VarChar |
| DistrictID | Int | StateID | Int |
| Active | VarChar |  |  |

### `CaseCategory`
| column | type | column | type |
|---|---|---|---|
| CaseCategoryID | Int | LookupValue | VarChar |

### `GravityOffence`
| column | type | column | type |
|---|---|---|---|
| GravityOffenceID | Int | LookupValue | VarChar |

### `CaseStatusMaster`
| column | type | column | type |
|---|---|---|---|
| CaseStatusID | Int | CaseStatusName | VarChar |

### `CasteMaster`
| column | type | column | type |
|---|---|---|---|
| caste_master_id | Int | caste_master_name | VarChar |

### `ReligionMaster`
| column | type | column | type |
|---|---|---|---|
| ReligionID | Int | ReligionName | VarChar |

### `OccupationMaster`
| column | type | column | type |
|---|---|---|---|
| OccupationID | Int | OccupationName | VarChar |

### `CrimeHead`
| column | type | column | type |
|---|---|---|---|
| CrimeHeadID | Int | CrimeGroupName | VarChar |
| Active | VarChar |  |  |

### `CrimeSubHead`
| column | type | column | type |
|---|---|---|---|
| CrimeSubHeadID | Int | CrimeHeadID | Int |
| CrimeHeadName | VarChar | SeqID | Int |

### `Act`
| column | type | column | type |
|---|---|---|---|
| ActCode | VarChar | ActDescription | VarChar |
| ShortName | VarChar | Active | VarChar |

### `Section`
| column | type | column | type |
|---|---|---|---|
| ActCode | VarChar | SectionCode | VarChar |
| SectionDescription | VarChar | Active | VarChar |

### `CrimeHeadActSection`
| column | type | column | type |
|---|---|---|---|
| CrimeHeadID | Int | ActCode | VarChar |
| SectionCode | VarChar |  |  |

### `CaseMaster`
| column | type | column | type |
|---|---|---|---|
| CaseMasterID | Int | CrimeNo | VarChar |
| CaseNo | VarChar | CrimeRegisteredDate | VarChar |
| PolicePersonID | Int | PoliceStationID | Int |
| CaseCategoryID | Int | GravityOffenceID | Int |
| CrimeMajorHeadID | Int | CrimeMinorHeadID | Int |
| CaseStatusID | Int | CourtID | Int |
| IncidentFromDate | VarChar | IncidentToDate | VarChar |
| InfoReceivedPSDate | VarChar | latitude | Double |
| longitude | Double | BriefFacts | Text |

### `ComplainantDetails`
| column | type | column | type |
|---|---|---|---|
| ComplainantID | Int | CaseMasterID | Int |
| ComplainantName | VarChar | AgeYear | Int |
| OccupationID | Int | ReligionID | Int |
| CasteID | Int | GenderID | Int |

### `Victim`
| column | type | column | type |
|---|---|---|---|
| VictimMasterID | Int | CaseMasterID | Int |
| VictimName | VarChar | AgeYear | Int |
| GenderID | Int | VictimPolice | VarChar |

### `Accused`
| column | type | column | type |
|---|---|---|---|
| AccusedMasterID | Int | CaseMasterID | Int |
| AccusedName | VarChar | AgeYear | Int |
| GenderID | Int | PersonID | VarChar |

### `ActSectionAssociation`
| column | type | column | type |
|---|---|---|---|
| CaseMasterID | Int | ActID | VarChar |
| SectionID | VarChar | ActOrderID | Int |
| SectionOrderID | Int |  |  |

### `ArrestSurrender`
| column | type | column | type |
|---|---|---|---|
| ArrestSurrenderID | Int | CaseMasterID | Int |
| ArrestSurrenderTypeID | Int | ArrestSurrenderDate | VarChar |
| ArrestSurrenderStateId | Int | ArrestSurrenderDistrictId | Int |
| PoliceStationID | Int | IOID | Int |
| CourtID | Int | AccusedMasterID | Int |
| IsAccused | VarChar | IsComplainantAccused | VarChar |

### `ChargesheetDetails`
| column | type | column | type |
|---|---|---|---|
| CSID | Int | CaseMasterID | Int |
| csdate | VarChar | cstype | VarChar |
| PolicePersonID | Int |  |  |


## Supplemental tables (clearly labeled; fields the released excerpt does not define)

### `supp_gender`
| column | type | column | type |
|---|---|---|---|
| GenderID | Int | GenderName | VarChar |

### `supp_unit_geo`
| column | type | column | type |
|---|---|---|---|
| UnitID | Int | lat | Double |
| lng | Double | jurisdiction_type | VarChar |

### `supp_district_info`
| column | type | column | type |
|---|---|---|---|
| DistrictID | Int | LegacyID | VarChar |
| Region | VarChar | PoliceRange | VarChar |
| centroid_lat | Double | centroid_lng | Double |

### `supp_socioeconomic`
| column | type | column | type |
|---|---|---|---|
| DistrictID | Int | population | Int |
| area_sq_km | Double | urbanization_pct | Double |
| literacy_pct | Double | per_capita_income_idx | Double |
| youth_unemployment_pct | Double | population_year | Int |

### `supp_statute`
| column | type | column | type |
|---|---|---|---|
| section_id | VarChar | ActCode | VarChar |
| SectionCode | VarChar | statute | VarChar |
| code | VarChar | title | VarChar |
| ipc_equivalent | VarChar | bns_equivalent | VarChar |
| cognizable | VarChar | limitation_days | VarChar |

### `accused_extension`
| column | type | column | type |
|---|---|---|---|
| AccusedMasterID | Int | FatherName | VarChar |
| AddressText | Text | PhoneMasked | VarChar |
| DOB | VarChar |  |  |

### `supp_case_meta`
| column | type | column | type |
|---|---|---|---|
| CaseMasterID | Int | demo_tag | VarChar |
| narrative_lang | VarChar | source_batch | VarChar |
| source_record_id | VarChar |  |  |


## Derived analytics layer (computed offline, imported like any table)

### `link_edge`
| column | type | column | type |
|---|---|---|---|
| id | VarChar | src_canonical_id | VarChar |
| dst_canonical_id | VarChar | edge_type | VarChar |
| weight | Double | evidence_fir_ids | Text |
| first_seen_ts | VarChar | last_seen_ts | VarChar |

### `entity_alias`
| column | type | column | type |
|---|---|---|---|
| raw_person_id | VarChar | canonical_id | VarChar |

### `canonical_entity`
| column | type | column | type |
|---|---|---|---|
| canonical_id | VarChar | best_name | VarChar |
| n_records | Int |  |  |

## Loading the data

```bash
# 1. generate + build SQLite + persist ER (extended mode) + export the ER CSVs
(cd data-generator && python3 generate.py)
(cd services/analytics && python3 load_db.py && python3 entity_resolution.py --write)
python3 deploy/export_er_csv.py
# 2. create the tables in the Console (Data Store -> New Table) using the columns above
# 3. import everything (production, no row cap); dry-run first
DRY_RUN=1 bash deploy/import_datastore.sh
bash deploy/import_datastore.sh
```

> **Upsert / re-import** (optional): config key is **`table_identifier`** (NOT `table`):
> `{ "table_identifier": "CaseMaster", "operation": "upsert", "find_by": "CrimeNo" }`
