#!/usr/bin/env python3
"""
generate.py — CLI for the synthetic Karnataka crime data generator.

Examples:
    python generate.py                       # default: 60k FIRs, ~18k individuals
    python generate.py --firs 5000 --seed 7  # quick smaller run
    python generate.py --out ./output        # choose output dir

Output: CSVs (one per table) + summary.json in the output directory.
Deterministic for a given --seed.
"""
import argparse
import os
import time
from datetime import datetime

from generator import Config, CrimeDataGenerator


def main():
    ap = argparse.ArgumentParser(description="Synthetic Karnataka crime data generator (dirty-by-design).")
    ap.add_argument("--firs", type=int, default=60_000, help="number of FIRs to generate")
    ap.add_argument("--individuals", type=int, default=18_000, help="size of the true-person population")
    ap.add_argument("--seed", type=int, default=42, help="RNG seed (deterministic output)")
    ap.add_argument("--out", type=str, default=os.path.join(os.path.dirname(__file__), "output"),
                    help="output directory")
    ap.add_argument("--start", type=str, default="2023-01-01", help="event date range start (YYYY-MM-DD)")
    ap.add_argument("--end", type=str, default="2025-12-31", help="event date range end (YYYY-MM-DD)")
    args = ap.parse_args()

    cfg = Config(
        seed=args.seed, num_firs=args.firs, num_individuals=args.individuals,
        output_dir=args.out,
        date_start=datetime.strptime(args.start, "%Y-%m-%d"),
        date_end=datetime.strptime(args.end, "%Y-%m-%d"),
    )

    t0 = time.time()
    gen = CrimeDataGenerator(cfg)
    gen.generate()
    gen.write()
    summary = gen._write_summary()
    dt = time.time() - t0

    # ASCII-only output: Windows consoles decode as cp1252 and crash on emoji/arrows
    print(f"\nOK Generated in {dt:.1f}s  ->  {os.path.abspath(cfg.output_dir)}")
    print("   Tables:")
    for tname, n in summary["counts"].items():
        print(f"     {tname:28s} {n:>8,}")
    print(f"   Avg FIR data-quality   : {summary['avg_fir_data_quality']}")
    print(f"   Duplicate person rows  : {summary['duplicate_person_records (ER target)']:,} "
          f"(entity-resolution target)")
    g = summary["gang_scenario"]
    print(f"   Planted gang kingpin   : {g['kingpin_tid']}  (shared phone {g['shared_phone_masked']})")


if __name__ == "__main__":
    main()
