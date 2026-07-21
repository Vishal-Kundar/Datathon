"""
socioeconomic.py — PS2 "Socio-Economic Correlation" (the *why* behind the *where*) and
station resource-load (decision-support for allocation).

Correlation overlays per-district crime rate with a socio-economic indicator. It reports the
Pearson r AS A CORRELATION ONLY — explicitly NOT causation, and crime is REPORTED crime.
"""
from __future__ import annotations
import argparse
import math
import os
from typing import Dict, List, Optional

import db as dbmod

_HERE = os.path.dirname(__file__)

INDICATORS = {"urbanization_pct", "literacy_pct", "per_capita_income_idx",
              "youth_unemployment_pct", "population"}


def _pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    vx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    vy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return cov / (vx * vy) if vx and vy else 0.0


def correlate(ds, category: Optional[str] = None,
              indicator: str = "youth_unemployment_pct", per_capita: bool = True) -> Dict:
    if indicator not in INDICATORS:           # column name can't be a bound param -> allow-list it
        raise ValueError(f"unknown indicator '{indicator}'; allowed: {sorted(INDICATORS)}")
    cond, params = ["1=1"], []
    if category:
        cond.append("f.category_id = ?"); params.append(category)
    rows = ds.query(
        f"SELECT f.district_id, d.name, COUNT(*) n, "
        f"  se.{indicator} ind, se.population pop "
        f"FROM fir f JOIN master_district d ON f.district_id=d.district_id "
        f"JOIN master_socioeconomic se ON f.district_id=se.district_id "
        f"WHERE {' AND '.join(cond)} GROUP BY f.district_id", params)
    points = []
    for r in rows:
        rate = (r["n"] / r["pop"] * 100000) if (per_capita and r["pop"]) else r["n"]
        points.append({"district": r["name"], "crime_rate": round(rate, 2),
                       "indicator_value": r["ind"], "count": r["n"]})
    rcoef = _pearson([p["indicator_value"] for p in points], [p["crime_rate"] for p in points])
    return {"indicator": indicator, "category": category, "per_capita": per_capita,
            "pearson_r": round(rcoef, 3), "n_districts": len(points),
            "interpretation": _interpret(rcoef),
            "caveat": "Correlation, NOT causation; over REPORTED crime (reporting varies by area).",
            "points": sorted(points, key=lambda p: p["indicator_value"])}


def _interpret(r):
    a = abs(r)
    strength = ("negligible" if a < 0.2 else "weak" if a < 0.4 else
                "moderate" if a < 0.6 else "strong" if a < 0.8 else "very strong")
    return f"{strength} {'positive' if r >= 0 else 'negative'} correlation"


def resource_load(ds, district: Optional[str] = None, top_n: int = 15) -> List[Dict]:
    cond, params = ["1=1"], []
    if district:
        cond.append("s.district_id = ?"); params.append(district)
    rows = ds.query(
        f"SELECT s.station_id, s.name, s.district_id, s.current_strength cs, "
        f"  (SELECT COUNT(*) FROM fir f WHERE f.station_id=s.station_id) cases "
        f"FROM master_police_station s WHERE {' AND '.join(cond)}", params)
    out = []
    for r in rows:
        cs = r["cs"] or 1
        out.append({"station_id": r["station_id"], "station": r["name"],
                    "district_id": r["district_id"], "current_strength": r["cs"],
                    "cases": r["cases"], "cases_per_officer": round(r["cases"] / cs, 1)})
    out.sort(key=lambda x: x["cases_per_officer"], reverse=True)
    return out[:top_n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(_HERE, "data", "crime.db"))
    args = ap.parse_args()
    ds = dbmod.DataStore(args.db)
    print("== Correlation: property-crime rate vs youth unemployment (per 100k) ==")
    for cat in [4, 6, None]:  # 4=Chain snatching, 6=House burglary (CrimeSubHeadID)
        c = correlate(ds, cat, "youth_unemployment_pct")
        print(f"  {str(cat):12s} pearson_r={c['pearson_r']:+.3f}  ({c['interpretation']})")
    print("\n== Resource load: most-overloaded stations (cases/officer) ==")
    for r in resource_load(ds)[:8]:
        print(f"  {r['station']:20s} {r['district_id']!s:6s} cases={r['cases']:<5} "
              f"officers={r['current_strength']:<4} per_officer={r['cases_per_officer']}")
    ds.close()


if __name__ == "__main__":
    main()
