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

# tables loaded into the queryable store (the ER ground-truth file is deliberately EXCLUDED)
QUERYABLE_TABLES = [
    "master_district", "master_socioeconomic", "master_police_station",
    "master_crime_category", "master_statute_section",
    "fir", "fir_section", "person_raw", "link_edge",
]

# column-name -> SQLite type affinity (so aggregations/sorting work); default TEXT
_REAL = {"lat", "lng", "centroid_lat", "centroid_lng", "area_sq_km", "urbanization_pct",
         "literacy_pct", "per_capita_income_idx", "youth_unemployment_pct",
         "data_quality_score", "weight", "match_score", "resolution_confidence", "score",
         "rate_per_capita"}
_INT = {"population", "population_year", "sanctioned_strength", "current_strength",
        "age_stated", "incident_count", "n_records"}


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
        self.con = sqlite3.connect(db_path)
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
