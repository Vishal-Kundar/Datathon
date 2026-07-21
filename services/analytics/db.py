"""
db.py — DataStore: a thin query layer over the crime data.

Local impl is SQLite, loaded from the generator CSVs. This is the stand-in for Catalyst
Data Store: the analytics templates issue parameterized queries through this interface, so
swapping in a ZCQL-backed adapter later changes ONLY this file, not the templates. SQLite SQL
is a close superset of ZCQL (SELECT/JOIN/aggregations), which keeps the templates portable.
"""
from __future__ import annotations
import csv
import os
import sqlite3
from typing import Any, Dict, List, Optional, Sequence

# OFFICIAL-schema tables loaded into the queryable store (the ER ground-truth file is
# deliberately EXCLUDED). The logical tables the templates read (fir, person_raw, master_*)
# are DERIVED from these by schema_adapter.derive() at build/snapshot time.
QUERYABLE_TABLES = [
    # official ER tables
    "State", "District", "UnitType", "Unit", "Rank", "Designation", "Employee", "Court",
    "CaseCategory", "GravityOffence", "CaseStatusMaster", "CasteMaster", "ReligionMaster",
    "OccupationMaster", "CrimeHead", "CrimeSubHead", "Act", "Section", "CrimeHeadActSection",
    "CaseMaster", "ComplainantDetails", "Victim", "Accused", "ActSectionAssociation",
    "ArrestSurrender", "ChargesheetDetails",
    # clearly-labeled supplementals (see docs/REMAP_AND_FINISH_PLAN_2026-07.md)
    "supp_gender", "supp_unit_geo", "supp_district_info", "supp_socioeconomic",
    "supp_statute", "accused_extension", "supp_case_meta",
    # derived analytics layer
    "link_edge",
]

# column-name -> SQLite type affinity (so aggregations/sorting work); default TEXT
_REAL = {"lat", "lng", "latitude", "longitude", "centroid_lat", "centroid_lng",
         "area_sq_km", "urbanization_pct", "literacy_pct", "per_capita_income_idx",
         "youth_unemployment_pct", "data_quality_score", "weight", "match_score",
         "resolution_confidence", "score", "rate_per_capita"}
_INT = {"population", "population_year", "sanctioned_strength", "current_strength",
        "age_stated", "incident_count", "n_records",
        # official-schema id/int columns (empty CSV cells load as NULL)
        "StateID", "DistrictID", "UnitID", "UnitTypeID", "TypeID", "ParentUnit",
        "NationalityID", "RankID", "DesignationID", "EmployeeID", "GenderID", "BloodGroupID",
        "CourtID", "CaseCategoryID", "GravityOffenceID", "CaseStatusID", "CasteID",
        "caste_master_id", "ReligionID", "OccupationID", "CrimeHeadID", "CrimeSubHeadID",
        "SeqID", "Hierarchy", "SortOrder", "CaseMasterID", "PolicePersonID",
        "PoliceStationID", "CrimeMajorHeadID", "CrimeMinorHeadID", "ComplainantID",
        "VictimMasterID", "AccusedMasterID", "AgeYear", "ActOrderID", "SectionOrderID",
        "ArrestSurrenderID", "ArrestSurrenderTypeID", "ArrestSurrenderStateId",
        "ArrestSurrenderDistrictId", "IOID", "CSID"}


def _col_type(col: str) -> str:
    if col in _REAL:
        return "REAL"
    if col in _INT:
        return "INTEGER"
    return "TEXT"


def build(csv_dir: str, db_path: str, tables: Sequence[str] = QUERYABLE_TABLES) -> dict:
    if os.path.exists(db_path):
        os.remove(db_path)
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    con = sqlite3.connect(db_path)
    counts = {}
    for table in tables:
        path = os.path.join(csv_dir, table + ".csv")
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as f:
            reader = csv.reader(f)
            header = next(reader)
            cols_sql = ", ".join(f'"{c}" {_col_type(c)}' for c in header)
            con.execute(f'CREATE TABLE "{table}" ({cols_sql})')
            real_idx = [i for i, c in enumerate(header) if _col_type(c) == "REAL"]
            int_idx = [i for i, c in enumerate(header) if _col_type(c) == "INTEGER"]
            ph = ", ".join("?" * len(header))
            rows = []
            n = 0
            for row in reader:
                row = list(row)
                for i in real_idx:
                    row[i] = float(row[i]) if row[i] not in ("", None) else None
                for i in int_idx:
                    row[i] = int(float(row[i])) if row[i] not in ("", None) else None
                rows.append(row)
                n += 1
                if len(rows) >= 5000:
                    con.executemany(f'INSERT INTO "{table}" VALUES ({ph})', rows)
                    rows = []
            if rows:
                con.executemany(f'INSERT INTO "{table}" VALUES ({ph})', rows)
            counts[table] = n
    # derive the logical tables (fir, person_raw, master_*) from the official ones
    import schema_adapter
    derived = schema_adapter.derive(con)
    counts.update(derived)
    _create_indexes(con)
    con.commit()
    con.close()
    return counts


# Every column a template JOINs ON, for any table big enough for a scan to hurt.
#
# WHY THIS LIST IS LONG NOW: the join TARGETS were unindexed while the join SOURCES were
# indexed, so SQLite drove the outer loop off the source index and then FULL-SCANNED the
# target once per row. Measured 2026-07-21 on 60k FIRs, victim_offender_demographics:
#
#   SEARCH p USING INDEX ix_pr_role (role=?)
#   SCAN f                      <-- 60,000-row scan for each of ~57,000 victim rows
#
# That is ~3.4 billion row comparisons for ONE request; it had not finished after ten
# minutes locally, and in production it burned the whole 30 s gateway budget, pinned the
# container's CPU, and starved every other request until the platform restarted it. The
# missing entry was `fir(fir_id)` - the central table's own key.
#
# io_workload was the same shape: three correlated subqueries per employee against
# ArrestSurrender / ChargesheetDetails / CaseMaster, none of them indexed on the correlated
# column, so ~887 employees x three full scans of 15k/43k/60k rows.
#
# An index on a 60k-row table costs well under a second to build and a few MB on disk, and
# this runs inside the background warm-up thread where there is no 30 s limit. Both the
# baked-SQLite path (db.build) and the Catalyst Data Store snapshot path
# (catalyst_loader.snapshot_to_sqlite) call _create_indexes, so this fixes production too.
_INDEXES = [
    # --- derived analytics layer (the logical tables the templates read) ---
    'CREATE INDEX IF NOT EXISTS ix_fir_id ON fir(fir_id)',           # was missing: the hot one
    'CREATE INDEX IF NOT EXISTS ix_fir_district ON fir(district_id)',
    'CREATE INDEX IF NOT EXISTS ix_fir_station ON fir(station_id)',
    'CREATE INDEX IF NOT EXISTS ix_fir_category ON fir(category_id)',
    'CREATE INDEX IF NOT EXISTS ix_fir_event ON fir(event_ts)',
    'CREATE INDEX IF NOT EXISTS ix_fir_registered ON fir(registered_ts)',
    'CREATE INDEX IF NOT EXISTS ix_fsec_fir ON fir_section(fir_id)',
    'CREATE INDEX IF NOT EXISTS ix_fsec_sec ON fir_section(section_id)',
    'CREATE INDEX IF NOT EXISTS ix_pr_fir ON person_raw(fir_id)',
    'CREATE INDEX IF NOT EXISTS ix_pr_role ON person_raw(role)',
    'CREATE INDEX IF NOT EXISTS ix_pr_raw ON person_raw(raw_person_id)',
    'CREATE INDEX IF NOT EXISTS ix_le_src ON link_edge(src_canonical_id)',
    'CREATE INDEX IF NOT EXISTS ix_le_dst ON link_edge(dst_canonical_id)',
    'CREATE INDEX IF NOT EXISTS ix_alias_raw2 ON entity_alias(raw_person_id)',
    'CREATE INDEX IF NOT EXISTS ix_alias_canon2 ON entity_alias(canonical_id)',
    'CREATE INDEX IF NOT EXISTS ix_ce_canon ON canonical_entity(canonical_id)',
    # --- official-schema tables (the S1-S3 remap); CaseMasterID is the spine ---
    'CREATE INDEX IF NOT EXISTS ix_cm_id ON CaseMaster(CaseMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_cm_station ON CaseMaster(PoliceStationID)',
    'CREATE INDEX IF NOT EXISTS ix_cm_category ON CaseMaster(CaseCategoryID)',
    'CREATE INDEX IF NOT EXISTS ix_cm_status ON CaseMaster(CaseStatusID)',
    'CREATE INDEX IF NOT EXISTS ix_cm_minorhead ON CaseMaster(CrimeMinorHeadID)',
    'CREATE INDEX IF NOT EXISTS ix_cs_case ON ChargesheetDetails(CaseMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_cs_officer ON ChargesheetDetails(PolicePersonID)',
    'CREATE INDEX IF NOT EXISTS ix_acc_case ON Accused(CaseMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_acc_id ON Accused(AccusedMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_vic_case ON Victim(CaseMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_comp_case ON ComplainantDetails(CaseMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_as_case ON ArrestSurrender(CaseMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_as_io ON ArrestSurrender(IOID)',
    'CREATE INDEX IF NOT EXISTS ix_asa_case ON ActSectionAssociation(CaseMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_unit_id ON Unit(UnitID)',
    'CREATE INDEX IF NOT EXISTS ix_unit_district ON Unit(DistrictID)',
    'CREATE INDEX IF NOT EXISTS ix_district_id ON District(DistrictID)',
    'CREATE INDEX IF NOT EXISTS ix_emp_unit ON Employee(UnitID)',
    'CREATE INDEX IF NOT EXISTS ix_emp_district ON Employee(DistrictID)',
    'CREATE INDEX IF NOT EXISTS ix_emp_designation ON Employee(DesignationID)',
    'CREATE INDEX IF NOT EXISTS ix_ext_accused ON accused_extension(AccusedMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_meta_case ON supp_case_meta(CaseMasterID)',
    'CREATE INDEX IF NOT EXISTS ix_ugeo_unit ON supp_unit_geo(UnitID)',
    'CREATE INDEX IF NOT EXISTS ix_dinfo_district ON supp_district_info(DistrictID)',
    'CREATE INDEX IF NOT EXISTS ix_csh_head ON CrimeSubHead(CrimeSubHeadID)',
    'CREATE INDEX IF NOT EXISTS ix_cc_id ON CaseCategory(CaseCategoryID)',
    'CREATE INDEX IF NOT EXISTS ix_csm_id ON CaseStatusMaster(CaseStatusID)',
]


def _create_indexes(con) -> None:
    """Create every index that applies to the tables actually present.

    Some entries legitimately do not apply (the sqlite demo build and the Data Store snapshot
    carry different table sets), so a missing table is skipped rather than fatal. The counts
    are printed because a SILENT skip is how the fir(fir_id) gap survived: an index list that
    swallows all errors looks identical whether it created forty indexes or none.
    """
    made = skipped = 0
    for stmt in _INDEXES:
        try:
            con.execute(stmt)
            made += 1
        except sqlite3.OperationalError as e:
            skipped += 1
            if "no such table" not in str(e).lower():
                print("[db] index skipped: %s (%s)" % (stmt, e), flush=True)
    print("[db] indexes: %d created/present, %d skipped (absent tables)" % (made, skipped),
          flush=True)


class DataStore:
    """Parameterized read access. Mirror this interface for a ZCQL-backed Catalyst adapter."""

    def __init__(self, db_path: str):
        # check_same_thread=False: the connection is built in the warm-up thread and used
        # from FastAPI's threadpool workers. Serve-time access is READ-ONLY, so this is safe.
        self.con = sqlite3.connect(db_path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row

    def query(self, sql: str, params: Sequence[Any] = ()) -> List[Dict]:
        cur = self.con.execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]

    def one(self, sql: str, params: Sequence[Any] = ()) -> Optional[Dict]:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: Sequence[Any] = ()):
        row = self.con.execute(sql, tuple(params)).fetchone()
        return row[0] if row else None

    def close(self) -> None:
        self.con.close()
