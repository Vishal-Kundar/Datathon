#!/usr/bin/env python3
"""
export_er_csv.py — export the entity-resolution outputs (canonical_entity + entity_alias) from the
local SQLite into CSVs, so they can be imported into the Catalyst Data Store like any other table.

Entity resolution runs offline (services/analytics/entity_resolution.py --write writes these two
tables into crime.db). The cloud never re-runs ER; it just snapshots these tables at warm-up. This
script bridges the two: SQLite -> CSV -> `catalyst ds:import`.

Usage:
  python3 deploy/export_er_csv.py [--db services/analytics/data/crime.db] [--out deploy/datastore_csv]
"""
import argparse
import csv
import os
import sqlite3
import sys

TABLES = {
    "entity_alias": ["raw_person_id", "canonical_id"],
    "canonical_entity": ["canonical_id", "best_name", "n_records"],
}


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(here)
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(root, "services", "analytics", "data", "crime.db"))
    ap.add_argument("--out", default=os.path.join(here, "datastore_csv"))
    args = ap.parse_args()

    if not os.path.exists(args.db):
        sys.exit("DB not found: %s\nRun: (cd services/analytics && python3 load_db.py && "
                 "python3 entity_resolution.py --write)" % args.db)
    os.makedirs(args.out, exist_ok=True)
    con = sqlite3.connect(args.db)
    for table, cols in TABLES.items():
        try:
            rows = con.execute("SELECT %s FROM %s" % (", ".join(cols), table)).fetchall()
        except sqlite3.OperationalError:
            sys.exit("Table %s missing — run entity_resolution.py --write first." % table)
        path = os.path.join(args.out, table + ".csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        print("wrote %-18s %7d rows -> %s" % (table, len(rows), path))
    con.close()


if __name__ == "__main__":
    main()
