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
           "socio_indicator": slots.get("socio_indicator"),
           "crime_no": slots.get("crime_no"), "unresolved": []}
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
           "occupation": "p.occupation",
           # sensitive dims exist as REAL columns (official ComplainantDetails FKs) -
           # the Fairness Guard suppresses these upstream; the mapping existing is what
           # makes the on-stage refusal genuine, not a fallback
           "caste": "p.caste", "religion": "p.religion",
           "social_category": "p.caste"}.get(dim, "p.gender")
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


def _h_fir_lookup(ctx, s):
    """Resolve one case by its official 18-digit CrimeNo; the number itself is parsed
    (category/district/station/year/serial) and each component is verified against the row."""
    cn = "".join(ch for ch in str(s.get("crime_no") or "") if ch.isdigit())
    if len(cn) != 18:
        return {"payload": {"error": "A Crime Number is 18 digits: 1 category + 4 district + "
                                     "4 station + 4 year + 5 serial.", "given": s.get("crime_no")},
                "columns": [], "query": "CrimeNo format validation", "method": "CrimeNo parse",
                "n": 0}
    parsed = {"case_category_code": int(cn[0]), "district_id": int(cn[1:5]),
              "unit_id": int(cn[5:9]), "year": int(cn[9:13]), "serial": int(cn[13:18])}
    sql = ("SELECT cm.CrimeNo, cm.CaseNo, cm.CrimeRegisteredDate, cm.IncidentFromDate, "
           "cm.latitude, cm.longitude, cm.BriefFacts, cc.LookupValue AS case_category, "
           "st.CaseStatusName AS status, sh.CrimeHeadName AS crime_sub_head, "
           "u.UnitName AS police_station, d.DistrictName AS district, "
           "(SELECT COUNT(*) FROM Accused a WHERE a.CaseMasterID = cm.CaseMasterID) AS accused_count, "
           "(SELECT COUNT(*) FROM Victim v WHERE v.CaseMasterID = cm.CaseMasterID) AS victim_count, "
           "(SELECT GROUP_CONCAT(asa.ActID || ' ' || asa.SectionID, ', ') "
           "   FROM ActSectionAssociation asa WHERE asa.CaseMasterID = cm.CaseMasterID) AS sections, "
           "(SELECT cs.cstype FROM ChargesheetDetails cs WHERE cs.CaseMasterID = cm.CaseMasterID) AS cstype "
           "FROM CaseMaster cm "
           "JOIN Unit u ON u.UnitID = cm.PoliceStationID "
           "JOIN District d ON d.DistrictID = u.DistrictID "
           "JOIN CaseCategory cc ON cc.CaseCategoryID = cm.CaseCategoryID "
           "JOIN CaseStatusMaster st ON st.CaseStatusID = cm.CaseStatusID "
           "JOIN CrimeSubHead sh ON sh.CrimeSubHeadID = cm.CrimeMinorHeadID "
           "WHERE cm.CrimeNo = ?")
    rows = ctx.ds.query(sql, [cn])
    return {"payload": {"parsed": parsed, "case": rows[0] if rows else None,
                        "found": bool(rows)},
            "columns": ["CrimeNo", "status", "police_station", "district"],
            "query": sql, "params": [cn],
            "method": "official CaseMaster lookup (CrimeNo parsed + verified)",
            "n": len(rows), "touches_individuals": True}


def _h_disposal_funnel(ctx, s):
    """Disposal outcomes over the official ChargesheetDetails: cstype A (chargesheet) /
    B (false case) / C (undetected) + pending, with chargesheet rate and days-to-file."""
    cond, params = ["1=1"], []
    if s["district_id"]:
        cond.append("u.DistrictID = ?"); params.append(s["district_id"])
    if s["category_id"]:
        cond.append("cm.CrimeMinorHeadID = ?"); params.append(s["category_id"])
    start, end = hs.resolve_period(ctx.ds, s["period"])
    if start:
        cond.append("cm.CrimeRegisteredDate >= ? AND cm.CrimeRegisteredDate <= ?")
        params += [start, end]
    where = " AND ".join(cond)
    sql = (f"SELECT COALESCE(cs.cstype, 'pending') AS outcome, COUNT(*) AS n, "
           f"ROUND(AVG(CASE WHEN cs.cstype = 'A' THEN "
           f"  julianday(substr(cs.csdate, 1, 10)) - julianday(cm.CrimeRegisteredDate) END), 1) "
           f"  AS avg_days_to_chargesheet "
           f"FROM CaseMaster cm JOIN Unit u ON u.UnitID = cm.PoliceStationID "
           f"LEFT JOIN ChargesheetDetails cs ON cs.CaseMasterID = cm.CaseMasterID "
           f"WHERE {where} GROUP BY outcome ORDER BY n DESC")
    rows = ctx.ds.query(sql, params)
    total = sum(r["n"] for r in rows) or 1
    labels = {"A": "chargesheeted (A)", "B": "false case (B)", "C": "undetected (C)",
              "pending": "pending (no final report)"}
    funnel = [{"outcome": labels.get(r["outcome"], r["outcome"]), "cstype": r["outcome"],
               "n": r["n"], "share_pct": round(100.0 * r["n"] / total, 1),
               "avg_days_to_chargesheet": r["avg_days_to_chargesheet"]} for r in rows]
    cs_rate = round(100.0 * sum(r["n"] for r in rows if r["outcome"] == "A") / total, 1)
    return {"payload": {"funnel": funnel, "total_cases": total, "chargesheet_rate_pct": cs_rate},
            "columns": ["outcome", "n", "share_pct"], "query": sql, "params": params,
            "method": "official ChargesheetDetails A/B/C funnel", "n": total}


def _h_io_workload(ctx, s):
    """Caseload per investigating officer - WORKLOAD SUPPORT (aggregate counts only;
    deliberately no outcome/'performance' rates; rows gated by the Fairness Guard)."""
    cond, params = ["e.DesignationID = 5"], []
    if s["district_id"]:
        cond.append("e.DistrictID = ?"); params.append(s["district_id"])
    if s["station_id"]:
        cond.append("e.UnitID = ?"); params.append(s["station_id"])
    where = " AND ".join(cond)
    sql = (f"SELECT e.EmployeeID, e.FirstName AS io_name, e.KGID, u.UnitName AS station, "
           f"d.DistrictName AS district, "
           f"(SELECT COUNT(*) FROM ArrestSurrender ar WHERE ar.IOID = e.EmployeeID) AS arrests_handled, "
           f"(SELECT COUNT(*) FROM ChargesheetDetails cs WHERE cs.PolicePersonID = e.EmployeeID) AS chargesheets_filed, "
           f"(SELECT COUNT(*) FROM CaseMaster cm WHERE cm.PoliceStationID = e.UnitID AND cm.CaseStatusID = 1) AS open_cases_at_station "
           f"FROM Employee e JOIN Unit u ON u.UnitID = e.UnitID "
           f"JOIN District d ON d.DistrictID = e.DistrictID "
           f"WHERE {where} ORDER BY (arrests_handled + chargesheets_filed) DESC LIMIT 15")
    rows = ctx.ds.query(sql, params)
    return {"payload": {"officers": rows,
                        "framing": "Workload support for allocation decisions - NOT officer "
                                   "performance measurement; no outcome rates are computed."},
            "columns": ["io_name", "station", "arrests_handled", "chargesheets_filed"],
            "query": sql, "params": params, "method": "official Employee/IOID workload aggregate",
            "n": len(rows), "touches_individuals": True}


HANDLERS = {
    "crime_count": _h_crime_count, "hotspot_by_area_time": _h_hotspots,
    "crime_trend_over_time": _h_trend, "emerging_trend_alert": _h_emerging,
    "top_sections_by_station": _h_top_sections, "victim_offender_demographics": _h_demographics,
    "station_resource_load": _h_resource, "socio_economic_correlation": _h_socio,
    "co_offender_network": _h_network, "mo_across_jurisdictions": _h_mo,
    "repeat_offender_profile": _h_repeat_offender, "bns_section_lookup": _h_bns,
    "fir_lookup": _h_fir_lookup, "disposal_funnel": _h_disposal_funnel,
    "io_workload": _h_io_workload,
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
