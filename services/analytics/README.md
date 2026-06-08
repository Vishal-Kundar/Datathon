# Analytics Brain (AppSail, Python)

The core of Pratibimba Nyaya: turns a routed NL question into a **verified, trust-wrapped answer**,
and powers every PS2 analytic. Runs locally on SQLite (the Catalyst Data Store stand-in); deploys
to AppSail as a FastAPI service.

## Pipeline

```
question → [router: pick template + slots]    (nl-routing/)
        → [query_engine: run ONE verified handler]
        → [fairness: assess / downgrade / SUPPRESS]
        → [trust: confidence + caveats + provenance]   (numbers are deterministic, not LLM-generated)
        → [audit: hash-chained tamper-evident log]
```

## Modules

| file | what | verified result |
|---|---|---|
| `textmatch.py` | Indic-aware Jaro-Winkler + translit normalization (pure stdlib) | variants 0.93–1.0, distinct names <0.55 |
| `db.py` / `load_db.py` | SQLite DataStore (ZCQL stand-in) + loader | 60k FIRs, joins/aggregations |
| `entity_resolution.py` | canopy blocking + name+DOB merge, reversible, scored vs ground truth | **precision 0.957 · recall 0.9995 · F1 0.978**; 694-pair review queue |
| `network.py` | networkx centrality + communities + ego-network | planted kingpin = **rank #1**; eigenvector isolates the gang |
| `hotspots.py` | grid + DBSCAN (haversine) + district→station + per-capita | DBSCAN finds the gang-spree cluster |
| `trends.py` | monthly series + emerging-spike (z-score red-zone) | flags Hassan cyber z=3.7, etc. |
| `socioeconomic.py` | crime↔socio correlation (Pearson) + resource load | r, cases/officer |
| `query_engine.py` | the ~13 verified template handlers (the allow-list) | name→id slot resolution + disambiguation |
| `trust.py` | confidence + caveats + provenance, **deterministic narratives** | reported-not-occurred, small-N, correlation-not-causation |
| `fairness.py` | bias guard: base-rate, individual-impact firewall, **suppression** | refuses caste/religion breakdowns |
| `audit.py` | append-only SHA-256 hash chain + BSA §63(4) cert scaffold | `verify()` detects tampering |
| `pipeline.py` | end-to-end NL → trusted answer | runnable with mock or Qwen |
| `api.py` | FastAPI service (`/ask`, `/execute`, dashboard endpoints, `/audit`) | — |

## Run locally

```bash
cd services/analytics
python3 load_db.py                 # build data/crime.db from the generator CSVs
python3 entity_resolution.py       # ER accuracy vs ground truth
python3 network.py                 # validate the kingpin
python3 pipeline.py                # full NL→answer demo (mock router)
# the service:
pip install -r requirements.txt && python3 api.py    # http://localhost:9001
```

## SQLite → Catalyst Data Store

`db.DataStore` is the only place that touches the store. For Catalyst, implement the same
interface over **ZCQL** (the templates issue parameterized queries through it, so they don't change).
App-layer geo (`hotspots`) and graph (`network`) compute outside the store either way (no GIS/graph
in Data Store). Heavy precompute (ER, graph centrality) runs as a Catalyst **Cron** job into snapshot
tables; the API reads snapshots.

## Deploy
`Dockerfile` (linux/amd64), bakes the prebuilt `data/crime.db`. One of the ≤5 AppSail services.
