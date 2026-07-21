"""
api.py — the Analytics brain as a FastAPI service for Zoho Catalyst AppSail (Python).

Endpoints:
  GET  /health                                   -> always 200: {status: ready|warming|error, ...}
  POST /ask         {question, lang}             -> full NL pipeline (router->verify->fairness->trust->audit)
  POST /execute     {template_id, slots}         -> routed call (Node layer routes, we verify)
  GET  /hotspots    ?district&category&period    -> grid + DBSCAN cells
  GET  /trend       ?district&category
  GET  /alerts      ?category                     -> emerging red-zone alerts
  GET  /network/{person}                          -> ego-network for the graph view
  GET  /resource    ?district   · GET /correlate ?category&indicator
  GET  /copilot     ?accused    · GET /absconder ?district
  GET  /audit/recent  · GET /audit/verify

AppSail lifecycle (verified limits — see deploy/RUNBOOK.md):
  * The port (X_ZOHO_CATALYST_LISTEN_PORT, default 9000) must be LISTENING within 10s of start,
    so we bind first and build state in a BACKGROUND THREAD. /health answers immediately with
    {status:"warming"} and data endpoints return 503 until the snapshot/graph are ready.
  * Each request must finish in 30s, so the heavy load NEVER happens inside a request.
  * Scale-to-zero after 5min idle -> a Catalyst Cron pings /health to keep one instance warm.

Data source (env DATA_SOURCE):
  * "sqlite"    (default) — read a baked crime.db (generator CSVs -> load_db.py -> ER --write).
                Used for local dev and the demo image; warm-up is near-instant.
  * "datastore" — snapshot the Catalyst Data Store into SQLite via catalyst_loader at warm-up,
                then run the identical engine on the snapshot. This is the cloud/production path.

Router: Qwen via QuickML if QWEN_URL is set, else the offline mock, so the service runs anywhere.
"""
from __future__ import annotations
import os
import threading
import traceback

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

import db as dbmod
import hotspots as hs
import trends as tr
import socioeconomic as se
import network as net
import query_engine as qe
import trust as trustmod
import fairness as fair
import officer_workflow as ow
from audit import AuditLog
from pipeline import Pipeline
from llm_client import get_client

_HERE = os.path.dirname(__file__)
DB_PATH = os.environ.get("CRIME_DB", os.path.join(_HERE, "data", "crime.db"))
AUDIT_PATH = os.environ.get("AUDIT_DB", os.path.join(_HERE, "data", "audit.db"))
DATA_SOURCE = os.environ.get("DATA_SOURCE", "sqlite").lower()   # sqlite | datastore

app = FastAPI(title="Pratibimba Analytics", version="0.2.0")

# warm-up state (built in a background thread; guarded by _lock)
_ds = None
_ctx = None
_pipe = None
_audit = None
_status = "warming"          # warming | ready | error
_error = None
_lock = threading.Lock()


def _make_llm_client():
    """Choose the router/narrator backend from env:
      QWEN_URL + QUICKML_ORG  -> real Qwen via Catalyst QuickML (Zoho REST shape)
      QWEN_URL (no org)       -> a generic OpenAI-compatible endpoint
      neither                 -> the offline mock router (so the service runs anywhere)."""
    url = os.environ.get("QWEN_URL")
    if url and os.environ.get("QUICKML_ORG"):
        return get_client("quickml", url=url, org=os.environ["QUICKML_ORG"],
                          model=os.environ.get("QWEN_MODEL", ""),
                          token=os.environ.get("QUICKML_TOKEN", ""),
                          client_id=os.environ.get("QUICKML_CLIENT_ID", ""),
                          client_secret=os.environ.get("QUICKML_CLIENT_SECRET", ""),
                          accounts_url=os.environ.get("QUICKML_ACCOUNTS_URL", "https://accounts.zoho.in"),
                          environment=os.environ.get("QUICKML_ENV", ""))
    if url:
        return get_client("openai", url=url, model=os.environ.get("QWEN_MODEL", "qwen2.5-14b-instruct"),
                          api_key=os.environ.get("QWEN_KEY", ""))
    return get_client("mock")


def _build_state(app_sdk=None) -> None:
    """Heavy init: materialise the SQLite the engine reads (from CSVs or the Data Store), then
    build the query context, audit log and NL pipeline. Runs once, in a background thread.
    In datastore mode `app_sdk` is the CatalystApp built from the FIRST incoming request's
    platform headers (the SDK cannot authenticate outside a request context — proven live
    2026-07-10: initialize() at boot raises 'Catalyst headers are empty')."""
    global _ds, _ctx, _pipe, _audit, _status, _error
    try:
        if DATA_SOURCE == "datastore":
            import catalyst_loader
            counts = catalyst_loader.snapshot_to_sqlite(app_sdk, DB_PATH)
            print("[warmup] Data Store snapshot ->", DB_PATH, counts, flush=True)
        else:
            if not os.path.exists(DB_PATH):
                raise RuntimeError("DATA_SOURCE=sqlite but %s is missing (run load_db.py + "
                                   "entity_resolution.py --write, or bake it into the image)" % DB_PATH)

        ds = dbmod.DataStore(DB_PATH)
        ctx = qe.DataContext(ds)
        ctx.graph()                                              # force the graph build now, not on first /ask
        audit = AuditLog(AUDIT_PATH)
        client = _make_llm_client()
        # Hand the WARMED context to the pipeline. Without this it built its own and rebuilt
        # the graph inside the first /ask.
        pipe = Pipeline(ds, client=client, audit=audit, ctx=ctx)
        # scikit-learn imports lazily on the first DBSCAN call, which put ~6 s of module
        # import inside the first hotspot request (measured: 6.80 s cold vs 0.61 s warm).
        # Pay it here, in the background thread, where there is no 30 s ceiling.
        try:
            hs.dbscan_clusters(ds, None, None, None, None)
        except Exception as e:
            print("[warmup] hotspot pre-warm skipped: %s: %s" % (type(e).__name__, e), flush=True)

        with _lock:
            _ds, _ctx, _audit, _pipe, _status, _error = ds, ctx, audit, pipe, "ready", None
        print("[warmup] ready (source=%s)" % DATA_SOURCE, flush=True)
    except Exception as e:                                       # surface, don't crash the server
        with _lock:
            _status, _error = "error", "%s: %s" % (type(e).__name__, e)
        print("[warmup] FAILED:", _error, flush=True)
        traceback.print_exc()


@app.on_event("startup")
def _startup() -> None:
    global _status
    if DATA_SOURCE == "datastore":
        # SDK auth needs an incoming request's Catalyst headers; wait for the first one
        # (the keep-warm cron's GET /health doubles as the trigger after any restart).
        with _lock:
            _status = "waiting-first-request"
    else:
        # spawn and return immediately so the socket starts serving within the 10s window
        threading.Thread(target=_build_state, name="warmup", daemon=True).start()


# Live load counters. /health must keep returning 200 (the AppSail probe and the keep-warm
# cron both depend on it), but a bare 200 is what made the 2026-07-21 outage invisible: the
# container was saturated for minutes, every real request was burning the gateway's 30 s
# budget, and /health still answered "ready" in under half a second. Reporting depth here
# costs nothing and makes that state observable without changing the contract.
_inflight = 0
_slow_requests = 0
_counter_lock = threading.Lock()
SLOW_REQUEST_S = 5.0


@app.middleware("http")
async def _track_load(request, call_next):
    global _inflight, _slow_requests
    if request.url.path == "/health":            # never let the probe count itself
        return await call_next(request)
    import time as _time
    with _counter_lock:
        _inflight += 1
    t0 = _time.perf_counter()
    try:
        return await call_next(request)
    finally:
        dt = _time.perf_counter() - t0
        with _counter_lock:
            _inflight -= 1
            if dt >= SLOW_REQUEST_S:
                _slow_requests += 1


@app.middleware("http")
async def _kickoff_warmup(request, call_next):
    """First request carrying Catalyst platform headers wins: build the SDK app from it and
    launch the Data Store snapshot in the background. No-op in sqlite mode / once started."""
    global _status
    if DATA_SOURCE == "datastore" and _status == "waiting-first-request":
        with _lock:
            if _status == "waiting-first-request":
                try:
                    import zcatalyst_sdk
                    app_sdk = zcatalyst_sdk.initialize(scope="admin", req=request)
                    _status = "warming"
                    threading.Thread(target=_build_state, args=(app_sdk,),
                                     name="warmup", daemon=True).start()
                except Exception as e:   # headers absent/insufficient — stay waiting, visibly
                    print("[warmup] SDK init from request failed: %s: %s" % (type(e).__name__, e),
                          flush=True)
    return await call_next(request)


def _ready():
    """Return (ds, ctx, pipe, audit) or raise 503 while warming / 500 on warm-up failure."""
    with _lock:
        if _status == "ready":
            return _ds, _ctx, _pipe, _audit
        if _status == "error":
            raise HTTPException(503, {"status": "error", "detail": _error})
    raise HTTPException(503, {"status": "warming", "detail": "analytics snapshot/graph still loading"})


class Ask(BaseModel):
    question: str
    lang: str = "en"


class Execute(BaseModel):
    template_id: str
    slots: dict = {}


@app.get("/health")
def health():
    # ALWAYS 200 so the AppSail probe + the keep-warm Cron succeed even mid-warmup.
    # `inflight` / `slow_requests` are the honest part: status alone said "ready" throughout
    # a twelve-minute outage. A monitor should alert on inflight staying high, not on status.
    with _counter_lock:
        inflight, slow = _inflight, _slow_requests
    return {"status": _status, "error": _error, "source": DATA_SOURCE,
            "db": os.path.basename(DB_PATH),
            "router": "qwen" if os.environ.get("QWEN_URL") else "mock",
            "inflight": inflight, "slow_requests": slow,
            "saturated": inflight >= 4}


@app.post("/ask")
def ask(req: Ask):
    _, _, pipe, _ = _ready()
    return pipe.answer(req.question, req.lang)


@app.post("/execute")
def execute(req: Execute):
    ds, ctx, _, audit = _ready()
    result = qe.execute(ctx, req.template_id, req.slots)
    wrapped = trustmod.wrap(ds, result, "", "en")
    if wrapped.get("supported") and not wrapped.get("needs_disambiguation"):
        wrapped = fair.apply(wrapped, fair.assess(result))
    return wrapped


@app.get("/hotspots")
def hotspots(district: str = None, category: str = None, period: str = None, time_of_day: str = None):
    ds, _, _, _ = _ready()
    return {"grid_cells": hs.grid_hotspots(ds, district, category, period, time_of_day),
            "clusters": hs.dbscan_clusters(ds, district, category, period, time_of_day),
            "districts": hs.district_drilldown(ds, category, period)}


@app.get("/trend")
def trend(district: str = None, category: str = None):
    ds, _, _, _ = _ready()
    return {"series": tr.monthly_series(ds, district, category)}


@app.get("/alerts")
def alerts(category: str = None):
    ds, _, _, _ = _ready()
    return {"alerts": tr.emerging_alerts(ds, category)}


@app.get("/network/{person}")
def network_ego(person: str):
    _, ctx, _, _ = _ready()
    return net.ego_network(ctx.graph(), person, radius=1)


@app.get("/resource")
def resource(district: str = None):
    ds, _, _, _ = _ready()
    return {"stations": se.resource_load(ds, district)}


@app.get("/correlate")
def correlate(category: str = None, indicator: str = "youth_unemployment_pct"):
    ds, _, _, _ = _ready()
    try:
        return se.correlate(ds, category, indicator)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/copilot")
def copilot(accused: str, as_of: str = None):
    _, ctx, _, _ = _ready()
    return ow.chargesheet_copilot(ctx, accused, as_of, demo_live_clock=True)


@app.get("/absconder")
def absconder(district: str):
    _, ctx, _, _ = _ready()
    return ow.absconder_brief(ctx, district)


@app.get("/feed")
def feed(k: int = 30):
    """Latest registered cases for the console's live-feed ticker (CrimeNo + labels only)."""
    ds, _, _, _ = _ready()
    rows = ds.query(
        "SELECT f.fir_id, f.registered_ts, f.event_ts, c.name AS category, d.name AS district, "
        "s.name AS station FROM fir f "
        "JOIN master_crime_category c ON c.category_id = f.category_id "
        "JOIN master_district d ON d.district_id = f.district_id "
        "JOIN master_police_station s ON s.station_id = f.station_id "
        "ORDER BY f.registered_ts DESC LIMIT ?", [min(int(k), 100)])
    return {"feed": rows}


@app.get("/audit/recent")
def audit_recent(k: int = 10):
    _, _, _, audit = _ready()
    return {"recent": audit.recent(k)}


@app.get("/audit/verify")
def audit_verify():
    _, _, _, audit = _ready()
    return audit.verify()


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("X_ZOHO_CATALYST_LISTEN_PORT", os.environ.get("PORT", 9001)))
    uvicorn.run(app, host="0.0.0.0", port=port)
