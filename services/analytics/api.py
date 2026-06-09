"""
api.py — the Analytics brain as a FastAPI service for Zoho Catalyst AppSail (Python).

Endpoints:
  GET  /health
  POST /ask         {question, lang}            -> full NL pipeline (router->verify->fairness->trust->audit)
  POST /execute     {template_id, slots}        -> routed call (Node layer does routing, we verify)
  GET  /hotspots    ?district&category&period   -> grid + DBSCAN cells
  GET  /trend       ?district&category
  GET  /alerts      ?category                    -> emerging red-zone alerts
  GET  /network/{person}                         -> ego-network for Cytoscape
  GET  /resource    ?district
  GET  /correlate   ?category&indicator
  GET  /audit/recent  · GET /audit/verify

Router: Qwen via QuickML if QWEN_URL is set, else the offline mock (so the service runs anywhere).
Heavy precompute (entity resolution, graph) is cached in-process; in production a Cron job
refreshes snapshots. Binds 0.0.0.0 on X_ZOHO_CATALYST_LISTEN_PORT within 10s (lazy graph build).
"""
from __future__ import annotations
import os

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

app = FastAPI(title="Pratibimba Analytics", version="0.1.0")

_ds = None
_ctx = None
_pipe = None
_audit = None


def _ready():
    global _ds, _ctx, _pipe, _audit
    if _ds is None:
        _ds = dbmod.DataStore(DB_PATH)
        _ctx = qe.DataContext(_ds)
        _audit = AuditLog(AUDIT_PATH)
        qwen = os.environ.get("QWEN_URL")
        client = get_client("openai", url=qwen, model=os.environ.get("QWEN_MODEL", "qwen2.5-14b-instruct"),
                            api_key=os.environ.get("QWEN_KEY", "")) if qwen else get_client("mock")
        _pipe = Pipeline(_ds, client=client, audit=_audit)
    return _ds, _ctx, _pipe, _audit


class Ask(BaseModel):
    question: str
    lang: str = "en"


class Execute(BaseModel):
    template_id: str
    slots: dict = {}


@app.get("/health")
def health():
    return {"status": "ok", "db": os.path.basename(DB_PATH),
            "router": "qwen" if os.environ.get("QWEN_URL") else "mock"}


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
