"""
pipeline.py — the end-to-end NL -> trusted answer brain.

  question -> [router: pick template + slots] -> [query_engine: run verified handler]
           -> [fairness: assess/suppress] -> [trust: confidence + caveats + provenance]
           -> [audit: hash-chained log]

Router is pluggable (offline mock or Qwen via QuickML). Fully runnable locally on SQLite.
"""
from __future__ import annotations
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(__file__)
# nl-routing lives at ../../nl-routing in the repo but ./nl-routing inside the
# Docker image (both Dockerfiles COPY it under /app) — resolve whichever exists
for _cand in (os.path.join(_HERE, "..", "..", "nl-routing"),
              os.path.join(_HERE, "nl-routing")):
    if os.path.isdir(_cand):
        sys.path.insert(0, _cand)
        break

from router_prompt import build_messages, load_registry   # noqa: E402
from llm_client import get_client                          # noqa: E402
from run_eval import parse_json                            # noqa: E402

import db as dbmod          # noqa: E402
import query_engine as qe   # noqa: E402
import trust                # noqa: E402
import fairness             # noqa: E402
from audit import AuditLog  # noqa: E402


class Pipeline:
    def __init__(self, ds, client=None, audit=None, user="demo", role="SP", ctx=None):
        self.ds = ds
        # Reuse the caller's already-warmed context when given one. Building a fresh
        # DataContext here meant the link graph was constructed TWICE: once by the warm-up
        # thread (which is where heavy work belongs) and again lazily inside whichever
        # request first needed it, which is exactly the "heavy load never happens inside a
        # request" rule api.py states in its own docstring.
        self.ctx = ctx if ctx is not None else qe.DataContext(ds)
        self.client = client or get_client("mock")
        self.audit = audit
        self.user = user
        self.role = role
        self.reg = load_registry()

    def _audit_ref(self, *, question, lang, template_id, params, query, result_hash,
                   confidence, fairness_action):
        """Log one hash-chained audit row and return its `audit_ref`, or None if auditing is off.
        Both the pre-block refusal and the normal path funnel through here so the ref format lives
        in one place."""
        if self.audit is None:
            return None
        e = self.audit.log(user_id=self.user, role=self.role, question=question, lang=lang,
                           template_id=template_id, params=params, query=query,
                           result_hash=result_hash, confidence=confidence,
                           fairness_action=fairness_action)
        return f"seq:{e['seq']}:{e['row_hash'][:12]}"

    def answer(self, question: str, lang: str = "en") -> dict:
        # Fairness Guard as a HARD pre-filter. A question naming a protected attribute
        # (caste/religion) is refused deterministically before the router is even consulted, so
        # the suppression can never be talked out of existence by the LLM disambiguating the query
        # into a clarification. We refuse at the door and never run the sensitive breakdown.
        protected = fairness.protected_question(question)
        if protected:
            res = {"supported": True, "template_id": "victim_offender_demographics", "n": 0,
                   "payload": {}, "resolved_slots": {"demographic_dim": protected},
                   "method": "fairness-preblock", "query": "", "params": {}}
            assessment = fairness.assess(res)
            wrapped = fairness.apply(trust.wrap(self.ds, res, question, lang), assessment)
            ref = self._audit_ref(question=question, lang=lang, template_id="victim_offender_demographics",
                                  params={}, query="", result_hash="suppressed", confidence=0.0,
                                  fairness_action="suppress")
            if ref:
                wrapped["audit_ref"] = ref
            wrapped["router_confidence"] = None
            return wrapped

        route = parse_json(self.client.complete(build_messages(question, self.reg)))
        tid = route.get("template_id", "OUT_OF_SCOPE")
        slots = route.get("slots", {}) or {}
        if route.get("needs_disambiguation"):
            return {"supported": True, "needs_disambiguation": True, "template_id": tid,
                    "disambiguation_question": route.get("disambiguation_question"),
                    "router_confidence": route.get("confidence")}
        result = qe.execute(self.ctx, tid, slots)
        assessment = fairness.assess(result if result.get("supported") else {"template_id": tid})
        wrapped = trust.wrap(self.ds, result, question, lang)
        if wrapped.get("supported") and not wrapped.get("needs_disambiguation"):
            wrapped = fairness.apply(wrapped, assessment)
            rh = hashlib.sha256(
                json.dumps(result.get("payload"), sort_keys=True, default=str).encode()).hexdigest()[:16]
            ref = self._audit_ref(question=question, lang=lang, template_id=tid,
                                  params=result.get("params"), query=result.get("query", ""),
                                  result_hash=rh, confidence=wrapped.get("confidence", 0.0),
                                  fairness_action=assessment.get("action", "none"))
            if ref:
                wrapped["audit_ref"] = ref
        wrapped["router_confidence"] = route.get("confidence")
        return wrapped


def _demo():
    ds = dbmod.DataStore(os.path.join(_HERE, "data", "crime.db"))
    audit = AuditLog(os.path.join(_HERE, "data", "audit.db"))
    pipe = Pipeline(ds, audit=audit)
    questions = [
        "how many thefts in Bengaluru last month",
        "show chain snatching hotspots in Mysuru last quarter",
        "trend of cybercrime in Bengaluru over the last year",
        "what is the BNS equivalent of IPC 420",
        "which stations are overloaded in Bengaluru",
        "correlate property crime with youth unemployment across districts",
        "show crime in Bangalore",                     # ambiguous -> disambiguation
        "will Ramesh commit a crime next week",        # out of scope -> refuse
    ]
    for q in questions:
        a = pipe.answer(q)
        if a.get("needs_disambiguation"):
            print(f"\nQ: {q}\n   ASK: {a.get('disambiguation_question')}")
            continue
        if not a.get("supported"):
            print(f"\nQ: {q}\n   REFUSED: {a.get('message')}")
            continue
        print(f"\nQ: {q}")
        print(f"   A: {a['answer']}")
        print(f"   confidence: {a['confidence']} ({a['confidence_band']})  audit: {a.get('audit_ref','-')}")
        if a.get("caveats"):
            print(f"   caveats: {a['caveats'][0]}")

    # explicit suppression demo (sensitive-attribute breakdown)
    print("\n--- Fairness Guard suppression demo ---")
    res = qe.execute(pipe.ctx, "victim_offender_demographics",
                     {"category": "NDPS / drugs", "district": "Kalaburagi",
                      "role": "offender", "demographic_dim": "caste"})
    wrapped = fairness.apply(trust.wrap(ds, res), fairness.assess(res))
    print(f"Q: demographics of NDPS accused by caste in Kalaburagi")
    print(f"   {'SUPPRESSED' if wrapped.get('suppressed') else 'allowed'}: {wrapped['answer']}")

    print("\n--- Audit trail integrity ---")
    print("  ", audit.verify())
    ds.close(); audit.close()


if __name__ == "__main__":
    _demo()
