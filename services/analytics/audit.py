"""
audit.py — append-only, hash-chained audit log (tamper-EVIDENT provenance).

Every answered query is logged with a SHA-256 chain (row_hash = H(prev_hash + canonical(entry))).
This ASSISTS a Bharatiya Sakshya Adhiniyam sec 63(4) certificate (Part A device + Part B expert
signatures are added by humans) — it is NOT, by itself, court evidence. See bsa63 helper.
"""
from __future__ import annotations
import hashlib
import json
import os
import sqlite3
import threading
from datetime import datetime

_HERE = os.path.dirname(__file__)
DEFAULT_AUDIT_DB = os.path.join(_HERE, "data", "audit.db")

_GENESIS = "0" * 64


class AuditLog:
    def __init__(self, db_path: str = DEFAULT_AUDIT_DB):
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        # cross-thread use (warm-up thread creates; request threads write) + a lock:
        # log() reads the last hash then inserts, and an interleaved pair would FORK the
        # hash chain — serialization here is an integrity requirement, not a nicety.
        self._lock = threading.Lock()
        self.con = sqlite3.connect(db_path, check_same_thread=False)
        self.con.execute(
            "CREATE TABLE IF NOT EXISTS audit_log ("
            "seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, user_id TEXT, role TEXT, "
            "question TEXT, lang TEXT, template_id TEXT, params TEXT, query TEXT, "
            "result_hash TEXT, confidence REAL, fairness_action TEXT, "
            "pii_masked INTEGER, prev_hash TEXT, row_hash TEXT)")
        self.con.commit()

    def _last_hash(self) -> str:
        row = self.con.execute("SELECT row_hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
        return row[0] if row else _GENESIS

    def log(self, *, user_id: str, role: str, question: str, lang: str, template_id: str,
            params, query: str, result_hash: str, confidence: float,
            fairness_action: str = "none", pii_masked: bool = True) -> dict:
        ts = datetime.utcnow().isoformat() + "Z"
        with self._lock:
            return self._log_locked(ts, user_id, role, question, lang, template_id, params,
                                    query, result_hash, confidence, fairness_action, pii_masked)

    def _log_locked(self, ts, user_id, role, question, lang, template_id, params,
                    query, result_hash, confidence, fairness_action, pii_masked) -> dict:
        prev = self._last_hash()
        payload = json.dumps({"ts": ts, "user_id": user_id, "role": role, "question": question,
                              "lang": lang, "template_id": template_id, "params": params,
                              "query": query, "result_hash": result_hash,
                              "confidence": confidence, "fairness_action": fairness_action,
                              "pii_masked": pii_masked}, sort_keys=True, ensure_ascii=False)
        row_hash = hashlib.sha256((prev + payload).encode()).hexdigest()
        cur = self.con.execute(
            "INSERT INTO audit_log (ts,user_id,role,question,lang,template_id,params,query,"
            "result_hash,confidence,fairness_action,pii_masked,prev_hash,row_hash) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ts, user_id, role, question, lang, template_id, json.dumps(params, ensure_ascii=False),
             query, result_hash, confidence, fairness_action, int(pii_masked), prev, row_hash))
        self.con.commit()
        return {"seq": cur.lastrowid, "row_hash": row_hash, "prev_hash": prev}

    def verify(self) -> dict:
        """Recompute the chain; detect tampering."""
        prev = _GENESIS
        broken = []
        for r in self.con.execute("SELECT * FROM audit_log ORDER BY seq").fetchall():
            (seq, ts, user_id, role, question, lang, template_id, params, query,
             result_hash, confidence, fairness_action, pii_masked, rec_prev, rec_hash) = r
            payload = json.dumps({"ts": ts, "user_id": user_id, "role": role, "question": question,
                                  "lang": lang, "template_id": template_id, "params": json.loads(params),
                                  "query": query, "result_hash": result_hash,
                                  "confidence": confidence, "fairness_action": fairness_action,
                                  "pii_masked": bool(pii_masked)}, sort_keys=True, ensure_ascii=False)
            expect = hashlib.sha256((prev + payload).encode()).hexdigest()
            if rec_prev != prev or rec_hash != expect:
                broken.append(seq)
            prev = rec_hash
        n = self.con.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
        return {"entries": n, "intact": not broken, "broken_seqs": broken}

    def recent(self, k: int = 10):
        cols = ["seq", "ts", "user_id", "role", "question", "template_id", "confidence",
                "fairness_action", "row_hash"]
        rows = self.con.execute(
            f"SELECT {','.join(cols)} FROM audit_log ORDER BY seq DESC LIMIT ?", (k,)).fetchall()
        return [dict(zip(cols, r)) for r in rows]

    def close(self):
        self.con.close()


def bsa63_certificate(entry: dict) -> dict:
    """Scaffold of a Bharatiya Sakshya Adhiniyam sec 63(4) certificate. Part A (device-in-charge)
    and Part B (expert) require HUMAN signatures — we provide the structure + the hash, NOT a claim
    of standalone admissibility."""
    return {
        "part_A_device_incharge": {"device": "Pratibimba Nyaya analytics platform",
                                   "record_seq": entry.get("seq"), "hash_value": entry.get("row_hash"),
                                   "signatory": "<to be signed by person in charge>"},
        "part_B_expert": {"hash_value": entry.get("row_hash"),
                          "signatory": "<to be signed by an FSL/IT expert>"},
        "note": "Provenance/chain-of-custody support only. Admissibility requires both signatures "
                "per BSA 2023 sec 63(4); this is decision-support, not standalone evidence.",
    }
