#!/usr/bin/env python3
"""
build_demo_cache.py — pre-run the entire demo script through the verified pipeline and freeze the
results to web/public/demo_cache.json. The web console falls back to this when the API/network is
unavailable, so the live finale CANNOT hard-fail on venue wifi (the demo-day critic's #1 ask).

    python3 build_demo_cache.py
"""
from __future__ import annotations
import json
import os

import db as dbmod
import query_engine as qe
import officer_workflow as ow
import trust
import fairness
from audit import AuditLog
from pipeline import Pipeline

_HERE = os.path.dirname(__file__)
OUT = os.path.join(_HERE, "..", "..", "web", "public", "demo_cache.json")

DEMO_QUESTIONS = [
    "show chain snatching hotspots in Mysuru last quarter",
    "trend of cybercrime in Bengaluru over the last year",
    "show the network around TID002251",
    "which stations are overloaded in Bengaluru",
    "what is the BNS equivalent of IPC 420",
    "correlate property crime with youth unemployment across districts",
    "how many thefts in Bengaluru last month",
    "where is chain snatching spiking right now",
    "chargesheet rate by district",            # official cstype A/B/C funnel
    "show me FIR 104010010202500001",          # CrimeNo lookup (official id parsed live)
    "caste breakdown of NDPS accused in Kalaburagi",   # Fairness Guard suppression (official column)
    "show crime in Bangalore",                 # disambiguation
    "will Ramesh commit a crime next week",    # out of scope
]


def main():
    ds = dbmod.DataStore(os.path.join(_HERE, "data", "crime.db"))
    audit = AuditLog(os.path.join(_HERE, "data", "audit.db"))
    pipe = Pipeline(ds, audit=audit)
    ctx = pipe.ctx

    ask = {q: pipe.answer(q) for q in DEMO_QUESTIONS}

    # hero co-pilot (believable canonical) with a live limitation clock
    import datetime as dt
    row = ds.one("SELECT canonical_id, best_name FROM canonical_entity WHERE n_records BETWEEN 4 AND 7 "
                 "ORDER BY n_records DESC LIMIT 1") if ds.scalar(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='canonical_entity'") else None
    copilot = None
    if row:
        cp0 = ow.chargesheet_copilot(ctx, row["best_name"], canonical_id=row["canonical_id"])
        as_of = (dt.datetime.strptime(cp0["limitation_clock"]["registered"], "%Y-%m-%d")
                 + dt.timedelta(days=40)).strftime("%Y-%m-%d") if cp0.get("found") else None
        copilot = ow.chargesheet_copilot(ctx, row["best_name"], as_of=as_of, canonical_id=row["canonical_id"])

    feed = ds.query(
        "SELECT f.fir_id, f.registered_ts, c.name AS category, d.name AS district, s.name AS station "
        "FROM fir f JOIN master_crime_category c ON c.category_id = f.category_id "
        "JOIN master_district d ON d.district_id = f.district_id "
        "JOIN master_police_station s ON s.station_id = f.station_id "
        "ORDER BY f.registered_ts DESC LIMIT 30")
    cache = {
        "generated_for": "Pratibimba Nyaya demo (network-optional fallback)",
        "health": {"status": "ok", "router": "demo-cache"},
        "feed": feed,
        "ask": ask,
        "copilot_examples": {row["best_name"]: copilot} if copilot else {},
        "absconder": {"Bengaluru Urban": ow.absconder_brief(ctx, "Bengaluru Urban")},
        "audit": {"recent": audit.recent(20), "verify": audit.verify()},
    }
    # Preserve the `execute` block: it is owned by web/scripts/freeze_execute_cache.mjs (frozen from
    # production, keyed by template_id, powering Browse/Overview offline). This builder only owns the
    # `ask` block, so a naive full-file write here would silently DROP the execute cache. Merge, don't
    # clobber.
    execute = {}
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as _old:
                prev = json.load(_old)
            if isinstance(prev.get("execute"), dict):
                execute = prev["execute"]
        except (ValueError, OSError):
            pass

    # Backfill Kannada onto frozen entries. They were frozen from an older production build with no
    # answer_kn, so Browse/Overload OFFLINE showed English in Kannada mode. Re-derive the Kannada
    # narrative from each entry's OWN payload (no re-query, so the frozen prod numbers are reused
    # verbatim); setdefault means a future re-freeze that already carries answer_kn is left alone.
    for entry in execute.values():
        if not (isinstance(entry, dict) and entry.get("supported")
                and not entry.get("needs_disambiguation") and not entry.get("suppressed")):
            continue
        res = {"template_id": entry.get("template_id"),
               "payload": entry.get("payload", {}) or {},
               "resolved_slots": (entry.get("provenance", {}) or {}).get("resolved_slots", {}),
               "n": (entry.get("provenance", {}) or {}).get("n")}
        try:
            # guard, not setdefault: setdefault would still compute the narrative/caveats on a
            # re-freeze where the fields already exist, only to discard them
            if "answer_kn" not in entry:
                entry["answer_kn"] = trust._narrative_kn(res)
            if "caveats_kn" not in entry:
                entry["caveats_kn"] = trust.caveats_kn(res)
            # also the 🛡 fairness notes, if the entry carries them and re-assessment lines up
            fz = entry.get("fairness")
            if isinstance(fz, dict) and fz.get("reasons") and not fz.get("reasons_kn"):
                re_assess = fairness.assess(res)
                if len(re_assess.get("reasons_kn", [])) == len(fz["reasons"]):
                    fz["reasons_kn"] = re_assess["reasons_kn"]
        except Exception:                                    # frozen payload shape drift -> keep EN
            pass

    # victim_offender_demographics is NOT in the frozen execute block, so offline Browse fell back to
    # scanning the `ask` answers for a matching template_id — and the ONLY such answer is the caste
    # suppression, so clicking "victim/offender demographics" offline showed a refusal instead of a
    # breakdown. Provide a real, non-sensitive (age_band) entry so the fallback finds this first.
    vod = qe.execute(ctx, "victim_offender_demographics", {"demographic_dim": "age_band"})
    execute["victim_offender_demographics"] = fairness.apply(
        trust.wrap(ds, vod, "", "en"), fairness.assess(vod))

    cache["execute"] = execute
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=1, default=str)
    kb = os.path.getsize(OUT) / 1024
    print(f"Wrote {OUT} ({kb:.0f} KB): {len(ask)} answers, "
          f"{'1 co-pilot, ' if copilot else ''}absconder, audit ({cache['audit']['verify']['entries']} entries)")
    ds.close(); audit.close()


if __name__ == "__main__":
    main()
