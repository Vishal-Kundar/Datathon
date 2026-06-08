"""
query_engine.py — execute a routed (template_id, slots) against verified handlers.

This is the "Verified Query Surface": the NL router (nl-routing/) only PICKS a template_id and
fills slots; here each template maps to ONE vetted handler that runs a parameterized query (or an
app-layer computation for geo/graph, which Data Store can't do) and returns the rows PLUS the exact
query/method + provenance. No free-form query is ever executed. The trust layer (trust.py) then
wraps the result with confidence + caveats.

Slot values arrive as canonical names ("Bengaluru Urban", "Chain snatching"); we resolve them to
ids against the master tables and flag anything unresolved (-> disambiguation upstream).
"""
from __future__ import annotations
import os
from typing import Dict, List, Optional

import db as dbmod
import hotspots as hs
import trends as tr
import socioeconomic as se
import network as net

_HERE = os.path.dirname(__file__)


class DataContext:
    """Loads master lookups once; lazily builds + caches the link graph."""
    def __init__(self, ds: "dbmod.DataStore"):
        self.ds = ds
        self.district_by_name = {}
        self.category_by_name = {}
        for r in ds.query("SELECT district_id, name FROM master_district"):
            self.district_by_name[r["name"].lower()] = r["district_id"]
        for r in ds.query("SELECT category_id, name FROM master_crime_category"):
            self.category_by_name[r["name"].lower()] = r["category_id"]
        self.station_by_name = {}
        for r in ds.query("SELECT station_id, name FROM master_police_station"):
            self.station_by_name[r["name"].lower()] = r["station_id"]
        self._graph = None
        self._eig = None

    def graph(self):
        if self._graph is None:
            self._graph = net.build_graph(self.ds)
        return self._graph

    def eigenvector(self):
        if self._eig is None:
            import networkx as nx
            try:
                self._eig = nx.eigenvector_centrality_numpy(self.graph(), weight="weight")
            except Exception:
                self._eig = {}
        return self._eig

    def district_id(self, name):
        if not name:
            return None
        return self.district_by_name.get(str(name).lower())

    def category_id(self, name):
        if not name:
            return None
        return self.category_by_name.get(str(name).lower())

    def station_id(self, name):
        if not name:
            return None
        n = str(name).lower()
        if n in self.station_by_name:
            return self.station_by_name[n]
        for sn, sid in self.station_by_name.items():     # loose contains-match
            if n in sn or sn in n:
                return sid
        return None


def _resolve(ctx, slots) -> Dict:
    """Map slot names -> ids; collect unresolved names for upstream disambiguation."""
    out = {"raw": slots, "district_id": None, "category_id": None, "station_id": None,
           "period": slots.get("period"), "person": slots.get("person"),
           "time_of_day": slots.get("time_of_day"), "section": slots.get("section"),
           "demographic_dim": slots.get("demographic_dim"), "role": slots.get("role"),
           "socio_indicator": slots.get("socio_indicator"), "unresolved": []}
    if slots.get("district"):
        out["district_id"] = ctx.district_id(slots["district"])
        if not out["district_id"]:
            out["unresolved"].append(("district", slots["district"]))
    if slots.get("category"):
        out["category_id"] = ctx.category_id(slots["category"])
        if not out["category_id"]:
            out["unresolved"].append(("category", slots["category"]))
    if slots.get("station"):
        out["station_id"] = ctx.station_id(slots["station"])
    return out


# ---- handlers (each returns {payload, columns, query, method, n, touches_individuals}) ----
def _h_crime_count(ctx, s):
    cond, params = ["1=1"], []
    if s["category_id"]:
        cond.append("category_id=?"); params.append(s["category_id"])
    if s["district_id"]:
        cond.append("district_id=?"); params.append(s["district_id"])
    start, end = hs.resolve_period(ctx.ds, s["period"])
    if start:
        cond.append("event_ts>=? AND event_ts<=?"); params += [start, end + " 23:59"]
    sql = f"SELECT COUNT(*) n FROM fir WHERE {' AND '.join(cond)}"
    n = ctx.ds.scalar(sql, params)
    return {"payload": {"count": n}, "columns": ["count"], "query": sql, "params": params,
            "method": "ZCQL aggregate (COUNT)", "n": n}


def _h_hotspots(ctx, s):
    cells = hs.grid_hotspots(ctx.ds, s["district_id"], s["category_id"], s["period"], s["time_of_day"])
    clusters = hs.dbscan_clusters(ctx.ds, s["district_id"], s["category_id"], s["period"], s["time_of_day"])
    return {"payload": {"grid_cells": cells, "clusters": clusters}, "columns": ["lat", "lng", "count"],
            "query": "grid-bin + DBSCAN(haversine) over fir.lat/lng (app-layer; Data Store has no GIS)",
            "method": "app-layer geospatial", "n": sum(c["count"] for c in cells)}


def _h_trend(ctx, s):
    series = tr.monthly_series(ctx.ds, s["district_id"], s["category_id"])
    return {"payload": {"series": series}, "columns": ["month", "count"],
            "query": "SELECT substr(event_ts,1,7), COUNT(*) ... GROUP BY month",
            "method": "ZCQL time-series", "n": sum(p["count"] for p in series)}


def _h_emerging(ctx, s):
    alerts = tr.emerging_alerts(ctx.ds, s["category_id"])
    return {"payload": {"alerts": alerts}, "columns": ["district_id", "category_id", "z_score"],
            "query": "monthly counts vs per-series baseline (mean + k*std)",
            "method": "statistical anomaly (z-score)", "n": len(alerts)}


def _h_top_sections(ctx, s):
    cond, params = ["1=1"], []
    if s["station_id"]:
        cond.append("f.station_id=?"); params.append(s["station_id"])
    if s["district_id"]:
        cond.append("f.district_id=?"); params.append(s["district_id"])
    sql = (f"SELECT sec.statute, sec.code, sec.title, COUNT(*) n FROM fir f "
           f"JOIN fir_section fs ON fs.fir_id=f.fir_id JOIN master_statute_section sec "
           f"ON sec.section_id=fs.section_id WHERE {' AND '.join(cond)} "
           f"GROUP BY sec.section_id ORDER BY n DESC LIMIT 10")
    rows = ctx.ds.query(sql, params)
    return {"payload": {"sections": rows}, "columns": ["statute", "code", "title", "n"],
            "query": sql, "params": params, "method": "ZCQL JOIN + GROUP BY", "n": len(rows)}


def _h_demographics(ctx, s):
    role = s["role"] or "victim"
    dim = s["demographic_dim"] or "gender"
    col = {"gender": "p.gender", "age_band": "CAST(p.age_stated/10 AS INT)*10",
           "occupation": "p.occupation"}.get(dim, "p.gender")
    cond, params = ["p.role=?"], [role]
    if s["category_id"]:
        cond.append("f.category_id=?"); params.append(s["category_id"])
    if s["district_id"]:
        cond.append("f.district_id=?"); params.append(s["district_id"])
    sql = (f"SELECT {col} bucket, COUNT(*) n FROM person_raw p JOIN fir f ON f.fir_id=p.fir_id "
           f"WHERE {' AND '.join(cond)} GROUP BY bucket ORDER BY n DESC")
    rows = ctx.ds.query(sql, params)
    return {"payload": {"dimension": dim, "role": role, "buckets": rows},
            "columns": ["bucket", "n"], "query": sql, "params": params,
            "method": "ZCQL JOIN + GROUP BY", "n": sum(r["n"] for r in rows),
            "touches_individuals": True}


def _h_resource(ctx, s):
    rows = se.resource_load(ctx.ds, s["district_id"])
    return {"payload": {"stations": rows}, "columns": ["station", "cases_per_officer"],
            "query": "cases per station / current_strength", "method": "ZCQL aggregate + ratio",
            "n": len(rows)}


def _h_socio(ctx, s):
    indicator = s["socio_indicator"] or "youth_unemployment_pct"
    res = se.correlate(ctx.ds, s["category_id"], indicator)
    return {"payload": res, "columns": ["district", "indicator_value", "crime_rate"],
            "query": f"per-district crime rate vs {indicator}; Pearson r",
            "method": "correlation", "n": res["n_districts"]}


def _h_network(ctx, s):
    person = s["person"]
    if not person:
        eig = ctx.eigenvector()
        kp = net.key_players(ctx.graph(), 10, betweenness_k=0) if not eig else \
            sorted(({"id": n, "eigenvector": round(v, 4)} for n, v in eig.items()),
                   key=lambda x: x["eigenvector"], reverse=True)[:10]
        return {"payload": {"key_players": kp}, "columns": ["id", "eigenvector"],
                "query": "eigenvector centrality over the link graph", "method": "graph centrality",
                "n": len(kp), "touches_individuals": True}
    ego = net.ego_network(ctx.graph(), person, radius=1)
    return {"payload": ego, "columns": ["nodes", "edges"],
            "query": f"ego-network(radius=1) around {person} over link_edge",
            "method": "app-layer graph (networkx)", "n": ego.get("n_nodes", 0),
            "touches_individuals": True}


def _h_mo(ctx, s):
    cond, params = ["mo_text != ''"], []
    if s["category_id"]:
        cond.append("category_id=?"); params.append(s["category_id"])
    sql = (f"SELECT mo_text, COUNT(*) n, GROUP_CONCAT(DISTINCT district_id) districts "
           f"FROM fir WHERE {' AND '.join(cond)} GROUP BY mo_text ORDER BY n DESC LIMIT 10")
    rows = ctx.ds.query(sql, params)
    return {"payload": {"mo_clusters": rows}, "columns": ["mo_text", "n", "districts"],
            "query": sql, "params": params, "method": "ZCQL MO grouping across jurisdictions",
            "n": len(rows)}


def _h_repeat_offender(ctx, s):
    person = s["person"]
    if not person:
        # repeat offenders in an area: names appearing in multiple offender records
        cond, params = ["p.role IN ('offender','co_accused')"], []
        if s["district_id"]:
            cond.append("f.district_id=?"); params.append(s["district_id"])
        if s["category_id"]:
            cond.append("f.category_id=?"); params.append(s["category_id"])
        sql = (f"SELECT p.name, COUNT(DISTINCT p.fir_id) cases FROM person_raw p "
               f"JOIN fir f ON f.fir_id=p.fir_id WHERE {' AND '.join(cond)} "
               f"GROUP BY p.name HAVING cases>1 ORDER BY cases DESC LIMIT 15")
        rows = ctx.ds.query(sql, params)
        return {"payload": {"repeat_offenders": rows}, "columns": ["name", "cases"], "query": sql,
                "params": params, "method": "ZCQL GROUP BY (note: pre-entity-resolution name match)",
                "n": len(rows), "touches_individuals": True}
    sql = ("SELECT f.fir_id, f.event_ts, f.category_id, f.district_id, p.role FROM person_raw p "
           "JOIN fir f ON f.fir_id=p.fir_id WHERE p.name LIKE ? ORDER BY f.event_ts DESC LIMIT 50")
    rows = ctx.ds.query(sql, ["%" + person + "%"])
    return {"payload": {"person": person, "history": rows}, "columns": ["fir_id", "event_ts", "category_id"],
            "query": sql, "params": ["%" + person + "%"], "method": "ZCQL person history",
            "n": len(rows), "touches_individuals": True}


def _h_bns(ctx, s):
    sec = s["section"] or ""
    code = "".join(ch for ch in sec if ch.isdigit() or ch.isalpha()).upper()
    # match by code; if "IPC 420" given, find IPC row + its BNS equivalent
    rows = ctx.ds.query(
        "SELECT statute, code, title, ipc_equivalent, bns_equivalent, cognizable, limitation_days "
        "FROM master_statute_section WHERE UPPER(code)=? OR UPPER(code)=?",
        [code.replace("IPC", "").replace("BNS", ""), code])
    return {"payload": {"matches": rows, "query_text": sec}, "columns": ["statute", "code", "title"],
            "query": "SELECT ... FROM master_statute_section WHERE code=?",
            "method": "statute lookup (RAG path in prod)", "n": len(rows)}


HANDLERS = {
    "crime_count": _h_crime_count, "hotspot_by_area_time": _h_hotspots,
    "crime_trend_over_time": _h_trend, "emerging_trend_alert": _h_emerging,
    "top_sections_by_station": _h_top_sections, "victim_offender_demographics": _h_demographics,
    "station_resource_load": _h_resource, "socio_economic_correlation": _h_socio,
    "co_offender_network": _h_network, "mo_across_jurisdictions": _h_mo,
    "repeat_offender_profile": _h_repeat_offender, "bns_section_lookup": _h_bns,
}


def execute(ctx: DataContext, template_id: str, slots: Dict) -> Dict:
    if template_id == "OUT_OF_SCOPE" or template_id not in HANDLERS:
        return {"template_id": template_id, "supported": False,
                "message": "Not answerable from verified crime-analytics templates."}
    resolved = _resolve(ctx, slots)
    if resolved["unresolved"]:
        return {"template_id": template_id, "supported": True, "needs_disambiguation": True,
                "unresolved": resolved["unresolved"]}
    out = HANDLERS[template_id](ctx, resolved)
    out["template_id"] = template_id
    out["supported"] = True
    out["resolved_slots"] = {k: v for k, v in resolved.items() if k != "raw" and v}
    return out
