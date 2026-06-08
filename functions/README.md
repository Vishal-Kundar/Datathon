# Catalyst Functions — API Gateway (Node)

Thin Node orchestration layer (the stack decision: Node for API/orchestration, Python for ML).
Sits behind **Catalyst API Gateway + Authentication (RBAC)** and forwards verified requests to
the Python **analytics** service (AppSail :9001) and the **kannada** service (AppSail :9000).

```
Web console ─▶ API Gateway ─▶ [Node gateway]  ─▶ analytics (Python/AppSail)  ─▶ Data Store / QuickML
                              (RBAC, routing,   └▶ kannada  (Python/AppSail)
                               rate-limit)
```

- `gateway/index.js` — Express app: per-role route scope (Constable/Investigator/SHO/SP/Auditor),
  forwards `/*` to analytics and `/kannada/*` to the Kannada service. Binds `0.0.0.0` on
  `X_ZOHO_CATALYST_LISTEN_PORT`.
- Env: `ANALYTICS_URL`, `KANNADA_URL`.

## Deploy
Deploy as a Catalyst AppSail (Node) service or Advanced I/O Function; put it behind API Gateway
and Authentication. The web console points at this gateway in production (`VITE_API_BASE`).

> NL routing (Qwen via QuickML) currently runs inside the Python pipeline for end-to-end testability;
> it can be moved here (Catalyst Connections → QuickML) if you prefer routing in the Node tier.
