"""
zcql_store.py — CatalystZCQLStore: a Catalyst Data Store / ZCQL implementation of the same
read interface as db.DataStore (query / one / scalar), for LIVE single-record lookups against
the real Data Store from inside the analytics AppSail service.

Why this is a THIN adapter and not a drop-in for the whole engine
----------------------------------------------------------------
ZCQL caps every SELECT at **300 rows / 20 columns**, has **no GROUP_CONCAT / substr**, and a
**4-JOIN ceiling** (all verified against docs.catalyst.zoho.com). The heavy analytics — entity
resolution over ~123k person_raw rows, the network graph, the hotspot grid — are full-table
scans that the 300-row cap is not built for. Those run on a local SQLite SNAPSHOT materialised
from the Data Store at warm-up (see catalyst_loader.py). THIS class is for the freshness-sensitive
*small* reads: "fetch the source rows behind this answer", "look up one FIR / one person now".

It deliberately mirrors db.DataStore so callers are byte-for-byte identical. The three real
differences between SQLite and ZCQL are absorbed here:
  1. ZCQL has no bind parameters -> '?' placeholders are substituted with single-quoted,
     escaped literals (injection-safe; this is the gateway/NL layer's hard requirement).
  2. ZCQL returns rows nested by table/alias ([{ "fir": {...} }]) -> flattened to a flat dict.
  3. the 300-row cap -> query() refuses to silently truncate; paginate() pages explicitly.

SDK: zcatalyst-sdk (PyPI), import zcatalyst_sdk. Inside a request handler initialise with
  app = zcatalyst_sdk.initialize(req=request)
for warm-up / cron (no request in scope) use
  app = zcatalyst_sdk.initialize(scope='admin')
The ZCQL component is app.zcql(); the query call is .execute_query(<str>)  (Node: .executeZCQLQuery,
result under result.content — handled by the gateway, not here).
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional, Sequence

ZCQL_MAX_ROWS = 300          # hard per-SELECT row cap (Catalyst Data Store)
ZCQL_MAX_COLUMNS = 20        # hard per-SELECT column cap (documented; callers must respect)
_PLACEHOLDER = "?"           # the param style our existing SQL templates use


def _quote(v: Any) -> str:
    """Render a Python value as a ZCQL literal. ZCQL has no bind params, so every value is
    inlined: numbers bare, booleans/NULL bare, everything else single-quoted with '' escaping."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"          # ZCQL booleans are bare TRUE/FALSE/NULL
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"  # standard SQL single-quote escaping


def substitute(sql: str, params: Sequence[Any]) -> str:
    """Replace ?-placeholders with quoted literals, left to right — the ZCQL equivalent of
    sqlite3's parameter binding, but producing one literal query string. Raises on arity mismatch
    so a malformed template can never emit an unbound '?' into ZCQL."""
    parts = sql.split(_PLACEHOLDER)
    if len(parts) - 1 != len(params):
        raise ValueError("placeholder/param count mismatch: %d holes vs %d params"
                         % (len(parts) - 1, len(params)))
    out: List[str] = []
    for idx, part in enumerate(parts):
        out.append(part)
        if idx < len(params):
            out.append(_quote(params[idx]))
    return "".join(out)


def _flatten(row: Dict[str, Any]) -> Dict[str, Any]:
    """ZCQL returns { 'TableOrAlias': { col: val, ... }, ... }. Flatten to one dict. On a column
    name shared across joined tables, last write wins — alias columns in the SELECT to avoid it."""
    flat: Dict[str, Any] = {}
    for key, cols in row.items():
        if isinstance(cols, dict):
            flat.update(cols)
        else:
            flat[key] = cols
    return flat


class ZCQLResultTruncated(Exception):
    """Raised when a live query fills a 300-row page with no LIMIT/paging — i.e. it is too broad
    for ZCQL and would silently lose rows. Such a read belongs on the SQLite snapshot, not here."""
    def __init__(self, query: str, n: int):
        super().__init__("ZCQL result hit the %d-row cap (got %d) with no LIMIT/paging: %s"
                         % (ZCQL_MAX_ROWS, n, query[:200]))
        self.query, self.n = query, n


class CatalystZCQLStore:
    """Read access over Catalyst Data Store via ZCQL, API-compatible with db.DataStore."""

    def __init__(self, app):
        # app = zcatalyst_sdk.initialize(...); .zcql() is the query component instance
        self._zcql = app.zcql()

    def _execute(self, sql: str) -> List[Dict[str, Any]]:
        return [_flatten(r) for r in self._zcql.execute_query(sql)]

    # -- mirror of db.DataStore --------------------------------------------------
    def query(self, sql: str, params: Sequence[Any] = ()) -> List[Dict]:
        q = substitute(sql, tuple(params)) if params else sql
        rows = self._execute(q)
        if len(rows) >= ZCQL_MAX_ROWS and " LIMIT " not in q.upper():
            raise ZCQLResultTruncated(q, len(rows))     # never truncate silently
        return rows

    def one(self, sql: str, params: Sequence[Any] = ()) -> Optional[Dict]:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def scalar(self, sql: str, params: Sequence[Any] = ()):
        """First column of the first row. NOTE: ZCQL aggregate columns must be aliased
        (e.g. SELECT COUNT(ROWID) total ...) so the value has a stable key."""
        row = self.one(sql, params)
        return next(iter(row.values()), None) if row else None

    def paginate(self, sql: str, params: Sequence[Any] = (), page: int = ZCQL_MAX_ROWS):
        """Yield every row of a broad SELECT, page by page, honouring the 300-row cap. `sql` must
        carry its own ORDER BY (stable order) and MUST NOT contain a LIMIT."""
        base = substitute(sql, tuple(params)) if params else sql
        off = 0
        while True:
            chunk = self._execute(base + " LIMIT %d,%d" % (off, page))
            if not chunk:
                return
            for r in chunk:
                yield r
            if len(chunk) < page:
                return
            off += page

    def close(self) -> None:   # parity with DataStore; the SDK owns the connection
        pass
