# deploy/ — Catalyst deployment package

Everything needed to take Pratibimba Nyaya from "runs on my laptop" to "runs on Zoho Catalyst".
All commands/keys verified against docs.catalyst.zoho.com (2026-06-09) and adversarially re-checked.

| File | What |
|---|---|
| **[`RUNBOOK.md`](RUNBOOK.md)** | The ordered, copy-pasteable deploy sequence. **Start here.** |
| [`datastore_schema.md`](datastore_schema.md) | The 11 Data Store tables, column→type, and how to load 60k rows. |
| `export_er_csv.py` | Export entity-resolution outputs (canonical_entity + entity_alias) from SQLite → CSV. |
| `import_datastore.sh` | `catalyst ds:import` every table to production in dependency order. |
| `datastore_csv/` | (generated) the exported ER CSVs, ready for import. Gitignored. |

Code that makes the app Catalyst-native (in `services/analytics/`):
- `catalyst_loader.py` — snapshot the Data Store into the SQLite the engine runs on (warm-up).
- `zcql_store.py` — live ZCQL adapter (db.DataStore-compatible) for freshness-sensitive lookups.
- `Dockerfile.catalyst` — production amd64 image (DATA_SOURCE=datastore, no baked DB).

Architecture note — **why a snapshot, not live ZCQL for analytics:** ZCQL caps every query at 300
rows / 20 cols / 4 JOINs. Entity resolution (123k persons), the network graph and the hotspot grid
need full-table scans. So the Data Store is the system of record, and at warm-up we materialise it
into SQLite once and run the verified engine unchanged — exactly the data model's "nightly snapshot"
design. The live ZCQL adapter handles the small, freshness-sensitive reads.
