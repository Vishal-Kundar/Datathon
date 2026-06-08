"""
trends.py — crime trend over time + emerging-trend (spike) detection.

PS2 "Emerging Trend Alerts (red-zone)": flag a (district, category) whose latest period is
anomalously high vs its own historical baseline (mean + k*std). Framed as decision-support over
REPORTED incidents — a spike means more REPORTING/activity surfaced, not proven risk.
"""
from __future__ import annotations
import argparse
import math
import os
from collections import defaultdict
from typing import Dict, List, Optional

import db as dbmod

_HERE = os.path.dirname(__file__)


def monthly_series(ds, district=None, category=None) -> List[Dict]:
    cond, params = ["1=1"], []
    if district:
        cond.append("district_id = ?"); params.append(district)
    if category:
        cond.append("category_id = ?"); params.append(category)
    rows = ds.query(
        f"SELECT substr(event_ts,1,7) ym, COUNT(*) n FROM fir "
        f"WHERE {' AND '.join(cond)} GROUP BY ym ORDER BY ym", params)
    return [{"month": r["ym"], "count": r["n"]} for r in rows if r["ym"]]


def emerging_alerts(ds, category=None, k: float = 2.0, min_history: int = 6,
                    min_count: int = 8) -> List[Dict]:
    """Flag (district[,category]) whose latest month exceeds mean + k*std of prior months."""
    cond, params = ["event_ts IS NOT NULL"], []
    if category:
        cond.append("category_id = ?"); params.append(category)
    rows = ds.query(
        f"SELECT district_id, category_id, substr(event_ts,1,7) ym, COUNT(*) n FROM fir "
        f"WHERE {' AND '.join(cond)} GROUP BY district_id, category_id, ym", params)
    series: Dict[tuple, Dict[str, int]] = defaultdict(dict)
    months = set()
    for r in rows:
        if r["ym"]:
            series[(r["district_id"], r["category_id"])][r["ym"]] = r["n"]
            months.add(r["ym"])
    if not months:
        return []
    latest = max(months)
    alerts = []
    for (dist, cat), m in series.items():
        hist = [m[mo] for mo in sorted(m) if mo < latest]
        cur = m.get(latest, 0)
        if len(hist) < min_history or cur < min_count:
            continue
        mean = sum(hist) / len(hist)
        std = math.sqrt(sum((x - mean) ** 2 for x in hist) / len(hist)) or 1.0
        z = (cur - mean) / std
        if z >= k:
            alerts.append({"district_id": dist, "category_id": cat, "month": latest,
                           "current": cur, "baseline_mean": round(mean, 1),
                           "z_score": round(z, 2),
                           "severity": "red" if z >= 3 else "amber"})
    alerts.sort(key=lambda a: a["z_score"], reverse=True)
    return alerts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(_HERE, "data", "crime.db"))
    args = ap.parse_args()
    ds = dbmod.DataStore(args.db)
    print("== Cybercrime trend in Bengaluru Urban (monthly) ==")
    s = monthly_series(ds, "BLR-U", "CAT-CYBER")
    for r in s[-6:]:
        bar = "#" * (r["count"] // 2)
        print(f"  {r['month']}  {r['count']:>4}  {bar}")
    print("\n== Emerging-trend (red-zone) alerts — latest month vs baseline ==")
    alerts = emerging_alerts(ds, k=1.8)
    if not alerts:
        print("  (none above threshold)")
    for a in alerts[:10]:
        print(f"  [{a['severity'].upper():5s}] {a['district_id']:6s} {a['category_id']:12s} "
              f"{a['month']}: {a['current']} vs mean {a['baseline_mean']} (z={a['z_score']})")
    ds.close()


if __name__ == "__main__":
    main()
