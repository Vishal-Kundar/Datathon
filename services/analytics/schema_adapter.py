"""
schema_adapter.py — derive the verified engine's LOGICAL tables from the OFFICIAL KSP schema.

This is the remap seam (docs/REMAP_AND_FINISH_PLAN_2026-07.md, strategy (b)): the Data Store
and the generator speak the official Police-FIR-System ER schema; at snapshot time this module
materialises the logical tables every verified template already runs on (fir, fir_section,
person_raw, master_*) as plain SQLite tables derived from the official ones. The engine, the
trust layer, the tests and the web payloads run UNCHANGED.

Lineage (surfaced in the Trust panel per answer):
  fir                    <- CaseMaster JOIN Unit (+ supp_case_meta); MO mined from BriefFacts;
                            data_quality_score derived from observable missingness
  fir_section            <- ActSectionAssociation JOIN CaseMaster
  person_raw             <- Accused (+ accused_extension) UNION Victim UNION ComplainantDetails
                            (complainant rows carry caste/religion/occupation NAMES - the
                            official sensitive columns, decoded once for the Fairness Guard)
  master_district        <- District + supp_district_info
  master_police_station  <- Unit(TypeID=5) + supp_unit_geo; staffing = COUNT(Employee)
  master_crime_category  <- CrimeSubHead JOIN CrimeHead
  master_statute_section <- supp_statute (IPC<->BNS map has no official home)
  master_socioeconomic   <- supp_socioeconomic

Notes anchored to the plan's risk register:
  R2: the official schema has no MO column; mo_text is mined from the narrative text.
  R6: GenderID has no official master; decoded via the 3-row supp_gender convention (1/2/3).
  Extension fields (dob/phone/address on accused) come from accused_extension - the clearly
  labeled supplemental table; entity_resolution.py owns the official-vs-extended mode split.
"""
from __future__ import annotations
import sqlite3

# tables this module owns (dropped + rebuilt on every derive)
DERIVED_TABLES = [
    "fir", "fir_section", "person_raw",
    "master_district", "master_police_station", "master_crime_category",
    "master_statute_section", "master_socioeconomic",
]

# lineage strings for the Trust panel (template answers cite these)
LINEAGE = {
    "fir": "fir <- CaseMaster JOIN Unit (MO mined from BriefFacts)",
    "fir_section": "fir_section <- ActSectionAssociation JOIN CaseMaster",
    "person_raw": "person_raw <- Accused(+extension) UNION Victim UNION ComplainantDetails",
    "master_district": "master_district <- District + supp_district_info",
    "master_police_station": "master_police_station <- Unit + supp_unit_geo; staffing=COUNT(Employee)",
    "master_crime_category": "master_crime_category <- CrimeSubHead JOIN CrimeHead",
    "master_statute_section": "master_statute_section <- supp_statute (IPC<->BNS supplement)",
    "master_socioeconomic": "master_socioeconomic <- supp_socioeconomic (supplement)",
}

_MO_MARK = "Modus operandi: "

_DDL = f"""
CREATE TABLE fir AS
SELECT
  cm.CrimeNo                                   AS fir_id,
  cm.CaseMasterID                              AS case_master_id,
  cm.PoliceStationID                           AS station_id,
  u.DistrictID                                 AS district_id,
  cm.CrimeRegisteredDate || ' 00:00:00'        AS registered_ts,
  cm.IncidentFromDate                          AS event_ts,
  cm.CrimeMinorHeadID                          AS category_id,
  cm.BriefFacts                                AS narrative_text,
  COALESCE(meta.narrative_lang, '')            AS narrative_lang,
  cm.latitude                                  AS lat,
  cm.longitude                                 AS lng,
  ''                                           AS place_text,
  CASE WHEN instr(cm.BriefFacts, '{_MO_MARK}') > 0
       THEN substr(substr(cm.BriefFacts, instr(cm.BriefFacts, '{_MO_MARK}') + {len(_MO_MARK)}),
                   1,
                   instr(substr(cm.BriefFacts, instr(cm.BriefFacts, '{_MO_MARK}') + {len(_MO_MARK)}), '.') - 1)
       ELSE '' END                             AS mo_text,
  CASE cm.CaseStatusID
       WHEN 1 THEN 'under_investigation' WHEN 2 THEN 'chargesheeted'
       WHEN 3 THEN 'closed_undetected'   WHEN 4 THEN 'disposed'
       ELSE 'closed_false' END                 AS status,
  ''                                           AS disposition,
  COALESCE(meta.source_batch, '')              AS source_batch,
  COALESCE(meta.source_record_id, cm.CrimeNo)  AS source_record_id,
  ROUND(MAX(0.2, 1.0
      - (CASE WHEN cm.latitude IS NULL THEN 0.15 ELSE 0 END)
      - (CASE WHEN cm.IncidentFromDate > cm.CrimeRegisteredDate || ' 23:59:59'
              THEN 0.25 ELSE 0 END)), 3)       AS data_quality_score,
  COALESCE(meta.demo_tag, '')                  AS demo_tag
FROM CaseMaster cm
JOIN Unit u ON u.UnitID = cm.PoliceStationID
LEFT JOIN supp_case_meta meta ON meta.CaseMasterID = cm.CaseMasterID;

CREATE TABLE fir_section AS
SELECT
  cm.CrimeNo || '-S' || asa.SectionOrderID     AS id,
  cm.CrimeNo                                   AS fir_id,
  asa.ActID || '-' || asa.SectionID            AS section_id,
  CASE WHEN asa.SectionOrderID = 1 THEN 'True' ELSE 'False' END AS is_primary
FROM ActSectionAssociation asa
JOIN CaseMaster cm ON cm.CaseMasterID = asa.CaseMasterID;

CREATE TABLE person_raw AS
SELECT
  'A' || a.AccusedMasterID                     AS raw_person_id,
  cm.CrimeNo                                   AS fir_id,
  CASE WHEN a.PersonID = 'A1' THEN 'offender' ELSE 'co_accused' END AS role,
  a.AccusedName                                AS name,
  COALESCE(ext.DOB, '')                        AS dob,
  a.AgeYear                                    AS age_stated,
  CASE a.GenderID WHEN 1 THEN 'M' WHEN 2 THEN 'F' ELSE 'T' END AS gender,
  COALESCE(ext.AddressText, '')                AS address_text,
  COALESCE(ext.PhoneMasked, '')                AS phone_masked,
  ''                                           AS occupation,
  ''                                           AS caste,
  ''                                           AS religion
FROM Accused a
JOIN CaseMaster cm ON cm.CaseMasterID = a.CaseMasterID
LEFT JOIN accused_extension ext ON ext.AccusedMasterID = a.AccusedMasterID
UNION ALL
SELECT
  'V' || v.VictimMasterID, cm.CrimeNo, 'victim', v.VictimName,
  '', v.AgeYear,
  CASE v.GenderID WHEN 1 THEN 'M' WHEN 2 THEN 'F' ELSE 'T' END,
  '', '', '', '', ''
FROM Victim v
JOIN CaseMaster cm ON cm.CaseMasterID = v.CaseMasterID
UNION ALL
SELECT
  'C' || c.ComplainantID, cm.CrimeNo, 'complainant', c.ComplainantName,
  '', c.AgeYear,
  CASE c.GenderID WHEN 1 THEN 'M' WHEN 2 THEN 'F' ELSE 'T' END,
  '', '',
  COALESCE(om.OccupationName, ''),
  COALESCE(cma.caste_master_name, ''),
  COALESCE(rm.ReligionName, '')
FROM ComplainantDetails c
JOIN CaseMaster cm ON cm.CaseMasterID = c.CaseMasterID
LEFT JOIN OccupationMaster om ON om.OccupationID = c.OccupationID
LEFT JOIN CasteMaster cma ON cma.caste_master_id = c.CasteID
LEFT JOIN ReligionMaster rm ON rm.ReligionID = c.ReligionID;

CREATE TABLE master_district AS
SELECT
  d.DistrictID                                 AS district_id,
  d.DistrictName                               AS name,
  COALESCE(i.Region, '')                       AS region,
  COALESCE(i.PoliceRange, '')                  AS police_range,
  i.centroid_lat, i.centroid_lng,
  COALESCE(i.LegacyID, '')                     AS legacy_id
FROM District d
LEFT JOIN supp_district_info i ON i.DistrictID = d.DistrictID;

CREATE TABLE master_police_station AS
SELECT
  u.UnitID                                     AS station_id,
  REPLACE(u.UnitName, ' Police Station', '')   AS name,
  u.DistrictID                                 AS district_id,
  g.lat, g.lng, g.jurisdiction_type,
  (SELECT COUNT(*) FROM Employee e WHERE e.UnitID = u.UnitID) AS current_strength,
  (SELECT COUNT(*) FROM Employee e WHERE e.UnitID = u.UnitID) AS sanctioned_strength
FROM Unit u
JOIN supp_unit_geo g ON g.UnitID = u.UnitID
WHERE u.TypeID = 5;

CREATE TABLE master_crime_category AS
SELECT
  s.CrimeSubHeadID                             AS category_id,
  s.CrimeHeadName                              AS name,
  h.CrimeGroupName                             AS crime_group,
  s.CrimeHeadID                                AS crime_head_id
FROM CrimeSubHead s
JOIN CrimeHead h ON h.CrimeHeadID = s.CrimeHeadID;

CREATE TABLE master_statute_section AS
SELECT
  section_id, statute, code, title, ipc_equivalent, bns_equivalent,
  cognizable, limitation_days,
  ActCode                                      AS act_code,
  SectionCode                                  AS section_code
FROM supp_statute;

CREATE TABLE master_socioeconomic AS
SELECT
  DistrictID                                   AS district_id,
  population, area_sq_km, urbanization_pct, literacy_pct,
  per_capita_income_idx, youth_unemployment_pct, population_year
FROM supp_socioeconomic;
"""

_ADAPTER_INDEXES = [
    "CREATE INDEX IF NOT EXISTS ix_fir_district ON fir(district_id)",
    "CREATE INDEX IF NOT EXISTS ix_fir_station ON fir(station_id)",
    "CREATE INDEX IF NOT EXISTS ix_fir_category ON fir(category_id)",
    "CREATE INDEX IF NOT EXISTS ix_fir_event ON fir(event_ts)",
    "CREATE INDEX IF NOT EXISTS ix_fsec_fir ON fir_section(fir_id)",
    "CREATE INDEX IF NOT EXISTS ix_fsec_sec ON fir_section(section_id)",
    "CREATE INDEX IF NOT EXISTS ix_pr_fir ON person_raw(fir_id)",
    "CREATE INDEX IF NOT EXISTS ix_pr_role ON person_raw(role)",
]

REQUIRED_OFFICIAL = [
    "CaseMaster", "Unit", "ActSectionAssociation", "Accused", "Victim",
    "ComplainantDetails", "OccupationMaster", "CasteMaster", "ReligionMaster",
    "District", "CrimeSubHead", "CrimeHead", "Employee",
    "supp_case_meta", "supp_district_info", "supp_unit_geo",
    "supp_statute", "supp_socioeconomic", "accused_extension",
]


def derive(con: sqlite3.Connection) -> dict:
    """Rebuild the logical tables from the official ones present in `con`.
    Returns {logical_table: row_count}. Raises if an official table is missing."""
    have = {r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table','view')")}
    missing = [t for t in REQUIRED_OFFICIAL if t not in have]
    if missing:
        raise RuntimeError(f"schema_adapter: official tables missing from snapshot: {missing}")
    for t in DERIVED_TABLES:
        con.execute(f'DROP TABLE IF EXISTS "{t}"')
    con.executescript(_DDL)
    for stmt in _ADAPTER_INDEXES:
        con.execute(stmt)
    con.commit()
    return {t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            for t in DERIVED_TABLES}
