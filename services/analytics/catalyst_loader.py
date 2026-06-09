"""
catalyst_loader.py — materialise a local SQLite snapshot of the Catalyst Data Store so the
verified analytics engine (entity resolution outputs, network, hotspots, trends, all templates)
runs UNCHANGED on the snapshot. This is the real "swap": db.DataStore keeps reading SQLite; only
the SOURCE of that SQLite changes — generator CSVs (local/demo) vs the Data Store (cloud).

Why a snapshot, not live ZCQL for analytics
-------------------------------------------
ZCQL caps every SELECT at 300 rows / 20 columns. Entity resolution scans ~123k person_raw rows;
the graph + hotspot grid scan ~60k FIRs. Those are full-table reads — the 300-row cap is not
built for them. So at warm-up we pull each table ONCE into SQLite and run everything locally.
This is exactly the data model's "Cron-precomputed nightly snapshots" design, and it keeps every
read inside Catalyst's limits.

Entity resolution is NOT re-run at warm-up (it took ~214s on 123k persons). Instead it runs
offline (entity_resolution.py --write) and its canonical_entity + entity_alias tables are imported
into the Data Store alongside the raw tables; warm-up snapshots them like any other table. Cold
start stays cheap.

Runtime: paged ZCQL pulls ~190k rows over ~640 round-trips. Run snapshot_to_sqlite() in a
BACKGROUND THREAD after the port is bound (AppSail 10s startup rule) — never inside a request
(30s cap). See api.py.
"""
from __future__ import annotations
import os
import sqlite3
from typing import Dict, List, Optional, Sequence

import db as dbmod   # reuse _col_type + _create_indexes so the snapshot schema == the CSV schema

ZCQL_PAGE = 300       # ZCQL hard per-SELECT row cap == our page size

# Exact column lists per table. System columns (ROWID, CREATORID, CREATEDTIME, MODIFIEDTIME) are
# EXCLUDED — Catalyst auto-adds them and SELECT * would push wide tables (fir = 18 cols + 4 = 22)
# past ZCQL's 20-column cap. These mirror data-generator/generator.py write() field order, so the
# snapshot SQLite is the exact schema the engine already runs on locally.
TABLE_COLUMNS: Dict[str, List[str]] = {
    "master_district": ["district_id", "name", "region", "police_range", "centroid_lat", "centroid_lng"],
    "master_socioeconomic": ["district_id", "population", "area_sq_km", "urbanization_pct",
                             "literacy_pct", "per_capita_income_idx", "youth_unemployment_pct", "population_year"],
    "master_police_station": ["station_id", "name", "district_id", "lat", "lng",
                              "jurisdiction_type", "sanctioned_strength", "current_strength"],
    # 'group' is a ZCQL/SQL reserved word and no template selects it -> omitted from the snapshot.
    # (Create the Data Store column as `crime_group` if you ever need it; the engine uses id + name.)
    "master_crime_category": ["category_id", "name", "is_heinous"],
    "master_statute_section": ["section_id", "statute", "code", "title", "ipc_equivalent",
                               "bns_equivalent", "cognizable", "limitation_days"],
    "fir": ["fir_id", "station_id", "district_id", "registered_ts", "event_ts", "category_id",
            "narrative_text", "narrative_lang", "lat", "lng", "place_text", "mo_text",
            "status", "disposition", "source_batch", "source_record_id", "data_quality_score", "demo_tag"],
    "fir_section": ["id", "fir_id", "section_id", "is_primary"],
    "person_raw": ["raw_person_id", "fir_id", "role", "name", "name_translit", "alias_text",
                   "dob", "age_stated", "gender", "address_text", "phone_masked", "gov_id_masked",
                   "occupation", "sensitive_attrs", "source_record_id", "data_quality_score"],
    "link_edge": ["id", "src_canonical_id", "dst_canonical_id", "edge_type", "weight",
                  "evidence_fir_ids", "first_seen_ts", "last_seen_ts"],
    # ER outputs — produced offline (entity_resolution.py --write) and imported into Data Store.
    "entity_alias": ["raw_person_id", "canonical_id"],
    "canonical_entity": ["canonical_id", "best_name", "n_records"],
}

# Snapshot everything the engine reads: the queryable raw tables + the ER outputs.
SNAPSHOT_TABLES: List[str] = list(dbmod.QUERYABLE_TABLES) + ["entity_alias", "canonical_entity"]


def _page_table(zcql, table: str, columns: List[str], page: int = ZCQL_PAGE) -> List[list]:
    """Pull an entire Data Store table via paged ZCQL (offset-first LIMIT, stable ROWID order).
    Returns rows as value-lists in `columns` order."""
    collist = ", ".join(columns)
    off, out = 0, []
    while True:
        rows = zcql.execute_query("SELECT %s FROM %s ORDER BY ROWID LIMIT %d,%d"
                                  % (collist, table, off, page))
        if not rows:
            break
        for r in rows:
            cols = r.get(table, r) if isinstance(r, dict) else r   # rows are nested by table name
            out.append([cols.get(c) for c in columns])
        if len(rows) < page:
            break
        off += page
    return out


def snapshot_to_sqlite(app, db_path: str, tables: Optional[Sequence[str]] = None) -> Dict[str, int]:
    """Materialise the Data Store into a fresh SQLite DB at db_path. `app` is an initialised
    zcatalyst_sdk app (use scope='admin' at warm-up). Returns {table: row_count}.

    The typing/index logic is borrowed from db.build() so the snapshot is indistinguishable from
    the CSV-built DB the templates were verified against."""
    tables = list(tables or SNAPSHOT_TABLES)
    zcql = app.zcql()
    if os.path.exists(db_path):
        os.remove(db_path)
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    con = sqlite3.connect(db_path)
    counts: Dict[str, int] = {}
    for table in tables:
        columns = TABLE_COLUMNS.get(table)
        if not columns:
            continue
        rows = _page_table(zcql, table, columns)
        cols_sql = ", ".join('"%s" %s' % (c, dbmod._col_type(c)) for c in columns)
        con.execute('CREATE TABLE "%s" (%s)' % (table, cols_sql))
        real_idx = [i for i, c in enumerate(columns) if dbmod._col_type(c) == "REAL"]
        int_idx = [i for i, c in enumerate(columns) if dbmod._col_type(c) == "INTEGER"]
        norm = []
        for row in rows:
            row = list(row)
            for i in real_idx:
                row[i] = float(row[i]) if row[i] not in ("", None) else None
            for i in int_idx:
                row[i] = int(float(row[i])) if row[i] not in ("", None) else None
            norm.append(row)
        ph = ", ".join("?" * len(columns))
        con.executemany('INSERT INTO "%s" VALUES (%s)' % (table, ph), norm)
        counts[table] = len(norm)
    dbmod._create_indexes(con)
    # ER-output indexes (entity_resolution.persist creates these locally; mirror them here)
    for stmt in ('CREATE INDEX ix_alias_raw ON entity_alias(raw_person_id)',
                 'CREATE INDEX ix_alias_canon ON entity_alias(canonical_id)'):
        try:
            con.execute(stmt)
        except sqlite3.OperationalError:
            pass
    con.commit()
    con.close()
    return counts
