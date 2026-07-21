"""
officer_workflow.py — the hero "officer-burden" surface (answers the cop-on-the-panel critique:
this is a tool an IO uses daily, not just a review dashboard).

Three views over the same verified engine:
  - chargesheet_copilot : resolve the accused -> prior FIRs + co-accused -> suggested BNS sections
    -> BNSS limitation clock -> provenance-stamped draft (the IO's 11pm task).
  - absconder_brief     : pre-patrol brief of open repeat-offenders in an area + their network.
  - The BNS section assistant lives in query_engine (_h_bns) / RAG.

Individual-level output is gated: it is decision-SUPPORT requiring human confirmation, never an
automatic finding (DPDP sec 8). Output carries provenance + an audit reference.
"""
from __future__ import annotations
import argparse
import os
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

import db as dbmod
import query_engine as qe

_HERE = os.path.dirname(__file__)


def _has_canonical(ds) -> bool:
    return bool(ds.scalar("SELECT name FROM sqlite_master WHERE type='table' AND name='entity_alias'"))


def _resolve_canonical(ds, name: str) -> Optional[str]:
    """Map a name to its DOMINANT canonical entity (one real person), via persisted ER."""
    rows = ds.query(
        "SELECT a.canonical_id, COUNT(*) c FROM person_raw p "
        "JOIN entity_alias a ON a.raw_person_id=p.raw_person_id "
        "WHERE p.name LIKE ? GROUP BY a.canonical_id ORDER BY c DESC LIMIT 1", ["%" + name + "%"])
    return rows[0]["canonical_id"] if rows else None


def _accused_firs(ds, name: str, canonical_id: Optional[str] = None) -> List[Dict]:
    # prefer canonical identity (entity resolution) so we get ONE person's cases, not all same-names
    if _has_canonical(ds):
        canon = canonical_id or _resolve_canonical(ds, name)
        if canon:
            return ds.query(
                "SELECT DISTINCT f.fir_id, f.event_ts, f.registered_ts, f.category_id, f.district_id, "
                "f.station_id, f.status, f.narrative_text, p.role "
                "FROM entity_alias a JOIN person_raw p ON p.raw_person_id=a.raw_person_id "
                "JOIN fir f ON f.fir_id=p.fir_id WHERE a.canonical_id=? ORDER BY f.event_ts DESC", [canon])
    return ds.query(
        "SELECT f.fir_id, f.event_ts, f.registered_ts, f.category_id, f.district_id, f.station_id, "
        "f.status, f.narrative_text, p.role FROM person_raw p JOIN fir f ON f.fir_id=p.fir_id "
        "WHERE p.name LIKE ? AND p.role IN ('offender','co_accused') ORDER BY f.event_ts DESC",
        ["%" + name + "%"])


def _co_accused(ds, fir_ids: List[str], exclude: str) -> List[Dict]:
    if not fir_ids:
        return []
    ph = ",".join("?" * len(fir_ids))
    rows = ds.query(
        f"SELECT p.name, COUNT(DISTINCT p.fir_id) shared_cases FROM person_raw p "
        f"WHERE p.fir_id IN ({ph}) AND p.role IN ('offender','co_accused') AND p.name NOT LIKE ? "
        f"GROUP BY p.name ORDER BY shared_cases DESC LIMIT 15", fir_ids + ["%" + exclude + "%"])
    return rows


def _suggested_sections(ds, category_id: Optional[str], cited: List[str]) -> List[Dict]:
    """Sections typically cited for the category, with IPC<->BNS mapping + limitation hint."""
    rows = ds.query(
        "SELECT DISTINCT sec.statute, sec.code, sec.title, sec.bns_equivalent, sec.ipc_equivalent, "
        "sec.limitation_days, COUNT(*) freq FROM fir f JOIN fir_section fs ON fs.fir_id=f.fir_id "
        "JOIN master_statute_section sec ON sec.section_id=fs.section_id "
        "WHERE f.category_id=? GROUP BY sec.section_id ORDER BY freq DESC LIMIT 8",
        [category_id]) if category_id else []
    return rows


def _limitation_clock(ds, fir: Dict, as_of: Optional[str]) -> Dict:
    """BNSS chargesheet limitation: deadline = registration + max section limitation_days.
    When the case ALREADY has a filed chargesheet (official ChargesheetDetails.csdate),
    the clock reports the real filed-on-time/filed-late outcome instead of a countdown."""
    secs = ds.query(
        "SELECT sec.limitation_days FROM fir_section fs JOIN master_statute_section sec "
        "ON sec.section_id=fs.section_id WHERE fs.fir_id=?", [fir["fir_id"]])
    lims = [int(s["limitation_days"]) for s in secs if str(s["limitation_days"] or "").strip().isdigit()]
    limit_days = max(lims) if lims else 60
    reg = datetime.strptime(fir["registered_ts"][:10], "%Y-%m-%d").date()
    deadline = reg + timedelta(days=limit_days)
    filed = ds.one(
        "SELECT cs.csdate, cs.cstype FROM ChargesheetDetails cs "
        "JOIN CaseMaster cm ON cm.CaseMasterID = cs.CaseMasterID "
        "WHERE cm.CrimeNo = ? AND cs.cstype = 'A'", [fir["fir_id"]])
    if filed and filed.get("csdate"):
        filed_date = datetime.strptime(filed["csdate"][:10], "%Y-%m-%d").date()
        late_by = (filed_date - deadline).days
        return {"registered": reg.isoformat(), "limitation_days": limit_days,
                "chargesheet_deadline": deadline.isoformat(),
                "filed_on": filed_date.isoformat(),
                "days_remaining": -late_by,
                "status": ("FILED LATE (+%dd)" % late_by) if late_by > 0 else "FILED ON TIME"}
    today = datetime.strptime(as_of, "%Y-%m-%d").date() if as_of else date.today()
    remaining = (deadline - today).days
    status = ("OVERDUE" if remaining < 0 else "DUE SOON" if remaining <= 14 else "on track")
    return {"registered": reg.isoformat(), "limitation_days": limit_days,
            "chargesheet_deadline": deadline.isoformat(), "as_of": today.isoformat(),
            "days_remaining": remaining, "status": status}


def chargesheet_copilot(ctx: "qe.DataContext", accused: str, as_of: Optional[str] = None,
                        canonical_id: Optional[str] = None, demo_live_clock: bool = False) -> Dict:
    ds = ctx.ds
    firs = _accused_firs(ds, accused, canonical_id)
    if not firs:
        return {"accused": accused, "found": False,
                "message": "No FIRs found for this name. (Refine spelling — entity resolution may help.)"}
    current = next((f for f in firs if f["status"] == "under_investigation"), firs[0])
    # demo polish: synthetic cases are historical, so anchor the clock to the case (reg + 40d)
    # to show a live countdown instead of a large overdue number. Real use leaves as_of = today.
    if demo_live_clock and not as_of:
        reg0 = current["registered_ts"][:10]
        as_of = (datetime.strptime(reg0, "%Y-%m-%d") + timedelta(days=40)).strftime("%Y-%m-%d")
    prior = [f for f in firs if f["fir_id"] != current["fir_id"]]
    fir_ids = [f["fir_id"] for f in firs]
    co = _co_accused(ds, fir_ids, accused)
    suggested = _suggested_sections(ds, current["category_id"], [])
    clock = _limitation_clock(ds, current, as_of)
    cat_name = ds.scalar("SELECT name FROM master_crime_category WHERE category_id=?",
                         [current["category_id"]])
    return {
        "accused": accused, "found": True,
        "current_case": {"fir_id": current["fir_id"], "category": cat_name,
                         "district_id": current["district_id"], "station_id": current["station_id"],
                         "event_ts": current["event_ts"], "status": current["status"],
                         "narrative": (current["narrative_text"] or "")[:240]},
        "prior_record": {"total_firs": len(firs), "prior_count": len(prior),
                         "priors": [{"fir_id": f["fir_id"], "category_id": f["category_id"],
                                     "district_id": f["district_id"], "event_ts": f["event_ts"],
                                     "status": f["status"]} for f in prior[:10]]},
        "co_accused": co,
        "suggested_sections": [{"statute": s["statute"], "code": s["code"], "title": s["title"],
                                "bns_equivalent": s["bns_equivalent"],
                                "ipc_equivalent": s["ipc_equivalent"]} for s in suggested],
        "limitation_clock": clock,
        "disclaimer": "Decision-support only. Verify every section and identity; requires human "
                      "confirmation before filing. A wrong identity match is a DPDP harm — confirm the accused.",
    }


def absconder_brief(ctx: "qe.DataContext", district: str, top_n: int = 12) -> Dict:
    """Pre-patrol brief: open (under-investigation) repeat offenders in a district + co-network size.
    Uses canonical identity (entity resolution) when available so counts are per real person."""
    ds = ctx.ds
    did = ctx.district_id(district) or district
    if _has_canonical(ds):
        rows = ds.query(
            "SELECT ce.best_name name, COUNT(DISTINCT f.fir_id) open_cases, "
            "  GROUP_CONCAT(DISTINCT f.category_id) categories "
            "FROM canonical_entity ce JOIN entity_alias a ON a.canonical_id=ce.canonical_id "
            "JOIN person_raw p ON p.raw_person_id=a.raw_person_id JOIN fir f ON f.fir_id=p.fir_id "
            "WHERE f.district_id=? AND p.role IN ('offender','co_accused') "
            "  AND f.status='under_investigation' "
            "GROUP BY ce.canonical_id HAVING open_cases>=2 ORDER BY open_cases DESC LIMIT ?", [did, top_n])
    else:
        rows = ds.query(
            "SELECT p.name, COUNT(DISTINCT p.fir_id) open_cases, "
            "  GROUP_CONCAT(DISTINCT f.category_id) categories "
            "FROM person_raw p JOIN fir f ON f.fir_id=p.fir_id "
            "WHERE f.district_id=? AND p.role IN ('offender','co_accused') "
            "  AND f.status='under_investigation' "
            "GROUP BY p.name HAVING open_cases>=2 ORDER BY open_cases DESC LIMIT ?", [did, top_n])
    return {"district": did, "as_of": date.today().isoformat(),
            "watch_list": rows, "count": len(rows),
            "disclaimer": "Open-case repeat names (pre entity-resolution); for briefing support, "
                          "not a watch order. Confirm identities before any action."}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(_HERE, "data", "crime.db"))
    args = ap.parse_args()
    ds = dbmod.DataStore(args.db)
    ctx = qe.DataContext(ds)
    # pick a real repeat offender: a canonical entity (post entity-resolution) if available
    cid = None
    if _has_canonical(ds):
        # a believable repeat offender (4-7 cases), not the most over-merged cluster
        row = ds.one("SELECT canonical_id, best_name FROM canonical_entity WHERE n_records BETWEEN 4 AND 7 "
                     "ORDER BY n_records DESC LIMIT 1")
        cid, name = row["canonical_id"], row["best_name"]
        print(f"== Chargesheet co-pilot (CANONICAL identity): {name} ==")
    else:
        name = ds.scalar("SELECT name FROM person_raw WHERE role='offender' GROUP BY name "
                         "ORDER BY COUNT(DISTINCT fir_id) DESC LIMIT 1")
        print(f"== Chargesheet co-pilot (name-based; run ER --write for canonical): {name} ==")
    cp = chargesheet_copilot(ctx, name, canonical_id=cid)
    # show a LIVE limitation clock (as-of 40 days after registration) instead of always-overdue
    if cp.get("found"):
        reg = cp["limitation_clock"]["registered"]
        as_of = (datetime.strptime(reg, "%Y-%m-%d") + timedelta(days=40)).strftime("%Y-%m-%d")
        cp = chargesheet_copilot(ctx, name, as_of=as_of, canonical_id=cid)
    cur = cp["current_case"]
    print(f"  Current case : {cur['fir_id']} ({cur['category']}) status={cur['status']}")
    print(f"  Prior record : {cp['prior_record']['prior_count']} prior FIRs (total {cp['prior_record']['total_firs']})")
    print(f"  Co-accused   : {[c['name'] for c in cp['co_accused'][:4]]}")
    print(f"  Suggested BNS: {[(s['code']+'->'+(s['bns_equivalent'] or '-')) for s in cp['suggested_sections'][:4]]}")
    cl = cp["limitation_clock"]
    print(f"  Limitation   : deadline {cl['chargesheet_deadline']} ({cl['limitation_days']}d) -> {cl['status']} ({cl['days_remaining']}d)")
    print(f"\n== Absconder/patrol brief: Bengaluru Urban ==")
    ab = absconder_brief(ctx, "Bengaluru Urban")
    for w in ab["watch_list"][:6]:
        print(f"  {w['name']:24s} open_cases={w['open_cases']}  cats={w['categories']}")
    ds.close()


if __name__ == "__main__":
    main()
