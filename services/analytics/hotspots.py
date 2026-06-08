"""
hotspots.py — geospatial + spatiotemporal hotspots (PS2 "Advanced Visualization").

Data Store has NO GIS, so all geo is computed here in the app layer over lat/lng:
  - grid binning -> heat cells for the map
  - DBSCAN (haversine) -> tight incident clusters (e.g. a snatching corridor)
  - district -> station drill-down
  - PER-CAPITA normalization using the socio-economic table (the fairness base-rate; raw counts
    are reporting-weighted, not risk — surfaced explicitly per the bias critique)

period resolves RELATIVE TO THE DATA's latest event (data is synthetic 2023-2025).
"""
from __future__ import annotations
import argparse
import math
import os
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import db as dbmod

_HERE = os.path.dirname(__file__)


def resolve_period(ds: "dbmod.DataStore", period: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """Return (start_iso, end_iso) for a period phrase, relative to the data's max event_ts."""
    if not period:
        return (None, None)
    maxts = ds.scalar("SELECT MAX(event_ts) FROM fir") or "2025-12-31 23:59"
    end = datetime.strptime(maxts[:10], "%Y-%m-%d")
    p = period.lower().strip()
    if p in ("last_month", "last month"):
        return ((end - timedelta(days=30)).strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))
    if p in ("last_quarter", "last quarter"):
        return ((end - timedelta(days=92)).strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))
    if p in ("last_year", "last year"):
        return ((end - timedelta(days=365)).strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))
    if len(p) == 4 and p.isdigit():
        return (f"{p}-01-01", f"{p}-12-31")
    if "-q" in p:  # YYYY-Qn
        yr, q = p.split("-q")
        m0 = (int(q) - 1) * 3 + 1
        return (f"{yr}-{m0:02d}-01", f"{yr}-{m0+2:02d}-28")
    return (None, None)


def _where(ds, district, category, period, time_of_day, alias: str = ""):
    a = alias  # "" for single-table queries, "f." when joined
    cond, params = [f"{a}lat IS NOT NULL"], []
    if district:
        cond.append(f"{a}district_id = ?"); params.append(district)
    if category:
        cond.append(f"{a}category_id = ?"); params.append(category)
    start, end = resolve_period(ds, period)
    if start:
        cond.append(f"{a}event_ts >= ? AND {a}event_ts <= ?"); params += [start, end + " 23:59"]
    if time_of_day == "night":
        cond.append(f"(CAST(substr({a}event_ts,12,2) AS INT) >= 18 OR CAST(substr({a}event_ts,12,2) AS INT) < 5)")
    elif time_of_day == "day":
        cond.append(f"(CAST(substr({a}event_ts,12,2) AS INT) >= 5 AND CAST(substr({a}event_ts,12,2) AS INT) < 18)")
    return " AND ".join(cond), params


def grid_hotspots(ds, district=None, category=None, period=None, time_of_day=None,
                  cell_deg: float = 0.01, top_n: int = 15) -> List[Dict]:
    """Heat cells (~1.1km) ranked by incident count."""
    where, params = _where(ds, district, category, period, time_of_day)
    rows = ds.query(f"SELECT lat, lng FROM fir WHERE {where}", params)
    cells: Dict[Tuple[int, int], int] = defaultdict(int)
    for r in rows:
        key = (round(r["lat"] / cell_deg), round(r["lng"] / cell_deg))
        cells[key] += 1
    ranked = sorted(cells.items(), key=lambda kv: kv[1], reverse=True)[:top_n]
    return [{"lat": round(k[0] * cell_deg, 4), "lng": round(k[1] * cell_deg, 4),
             "count": c} for k, c in ranked]


def dbscan_clusters(ds, district=None, category=None, period=None, time_of_day=None,
                    eps_km: float = 0.5, min_samples: int = 6, top_n: int = 10) -> List[Dict]:
    """Tight incident clusters via DBSCAN on haversine distance (e.g. a snatching corridor)."""
    try:
        import numpy as np
        from sklearn.cluster import DBSCAN
    except Exception:
        return []  # sklearn not present -> caller falls back to grid_hotspots
    where, params = _where(ds, district, category, period, time_of_day)
    rows = ds.query(f"SELECT lat, lng FROM fir WHERE {where}", params)
    if len(rows) < min_samples:
        return []
    pts = np.radians(np.array([[r["lat"], r["lng"]] for r in rows]))
    db = DBSCAN(eps=eps_km / 6371.0, min_samples=min_samples, metric="haversine").fit(pts)
    clusters = defaultdict(list)
    for lab, r in zip(db.labels_, rows):
        if lab != -1:
            clusters[lab].append(r)
    out = []
    for lab, members in clusters.items():
        clat = sum(m["lat"] for m in members) / len(members)
        clng = sum(m["lng"] for m in members) / len(members)
        out.append({"cluster": int(lab), "lat": round(clat, 4), "lng": round(clng, 4),
                    "count": len(members)})
    out.sort(key=lambda c: c["count"], reverse=True)
    return out[:top_n]


def district_drilldown(ds, category=None, period=None, per_capita=True) -> List[Dict]:
    """Per-district counts (+ per-capita base-rate). Raw count is reporting-weighted, NOT risk."""
    where, params = _where(ds, None, category, period, None, alias="f.")
    where = where.replace("f.lat IS NOT NULL", "1=1")  # drilldown counts don't require geo
    rows = ds.query(
        f"SELECT f.district_id, d.name, COUNT(*) n, "
        f"       (SELECT population FROM master_socioeconomic se WHERE se.district_id=f.district_id) pop "
        f"FROM fir f JOIN master_district d ON f.district_id=d.district_id "
        f"WHERE {where} GROUP BY f.district_id ORDER BY n DESC", params)
    out = []
    for r in rows:
        item = {"district_id": r["district_id"], "district": r["name"], "count": r["n"]}
        if per_capita and r["pop"]:
            item["per_100k"] = round(r["n"] / r["pop"] * 100000, 2)
        out.append(item)
    return out


def stations_in_district(ds, district, category=None, period=None, top_n=15) -> List[Dict]:
    where, params = _where(ds, district, category, period, None, alias="f.")
    where = where.replace("f.lat IS NOT NULL", "1=1")
    return ds.query(
        f"SELECT f.station_id, s.name, COUNT(*) n FROM fir f "
        f"JOIN master_police_station s ON f.station_id=s.station_id "
        f"WHERE {where} GROUP BY f.station_id ORDER BY n DESC LIMIT {int(top_n)}", params)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(_HERE, "data", "crime.db"))
    args = ap.parse_args()
    ds = dbmod.DataStore(args.db)
    print("== District drill-down: Chain snatching, last_quarter (count vs per-100k) ==")
    for r in district_drilldown(ds, "CAT-CHAIN", "last_quarter")[:6]:
        print(f"  {r['district']:18s} count={r['count']:<5} per100k={r.get('per_100k','-')}")
    print("\n== Grid hotspots: Chain snatching in BLR-U, last_quarter ==")
    for h in grid_hotspots(ds, "BLR-U", "CAT-CHAIN", "last_quarter")[:8]:
        print(f"  ({h['lat']}, {h['lng']})  count={h['count']}")
    print("\n== DBSCAN clusters: Chain snatching in BLR-U, 2025 (incl. gang spree) ==")
    cl = dbscan_clusters(ds, "BLR-U", "CAT-CHAIN", "2025")
    for c in cl[:5]:
        print(f"  cluster {c['cluster']}: ({c['lat']},{c['lng']}) count={c['count']}")
    print("\n== Stations in BLR-U (chain snatching) ==")
    for s in stations_in_district(ds, "BLR-U", "CAT-CHAIN")[:6]:
        print(f"  {s['name']:22s} {s['n']}")
    ds.close()


if __name__ == "__main__":
    main()
