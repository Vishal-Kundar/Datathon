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


_INDEXES = [
    'CREATE INDEX ix_fir_district ON fir(district_id)',
    'CREATE INDEX ix_fir_station ON fir(station_id)',
    'CREATE INDEX ix_fir_category ON fir(category_id)',
    'CREATE INDEX ix_fir_event ON fir(event_ts)',
    'CREATE INDEX ix_fsec_fir ON fir_section(fir_id)',
    'CREATE INDEX ix_fsec_sec ON fir_section(section_id)',
    'CREATE INDEX ix_pr_fir ON person_raw(fir_id)',
    'CREATE INDEX ix_pr_role ON person_raw(role)',
    'CREATE INDEX ix_le_src ON link_edge(src_canonical_id)',
    'CREATE INDEX ix_le_dst ON link_edge(dst_canonical_id)',
]


def _create_indexes(con) -> None:
    for stmt in _INDEXES:
        try:
            con.execute(stmt)
        except sqlite3.OperationalError:
            pass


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
