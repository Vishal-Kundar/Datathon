#!/usr/bin/env python3
"""
load_db.py — build the local SQLite DataStore from the generator CSVs.

    python3 load_db.py                       # ../../data-generator/output -> ./data/crime.db
    python3 load_db.py --csv <dir> --db <path>
"""
from __future__ import annotations
import argparse
import os
import time

import db as dbmod

_HERE = os.path.dirname(__file__)
DEFAULT_CSV = os.path.join(_HERE, "..", "..", "data-generator", "output")
DEFAULT_DB = os.path.join(_HERE, "data", "crime.db")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=DEFAULT_CSV)
    ap.add_argument("--db", default=DEFAULT_DB)
    args = ap.parse_args()

    if not os.path.isdir(args.csv):
        raise SystemExit(f"CSV dir not found: {args.csv}\nRun the data generator first "
                         f"(cd data-generator && python3 generate.py).")
    t0 = time.time()
    counts = dbmod.build(args.csv, args.db)
    print(f"Built {args.db} in {time.time()-t0:.1f}s")
    for t, n in counts.items():
        print(f"  {t:26s} {n:>8,}")


if __name__ == "__main__":
    main()
