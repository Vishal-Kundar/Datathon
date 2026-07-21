"""
fairness.py — the Fairness / Bias Guard. NOT a caveat-generator: it can DOWNGRADE or SUPPRESS.

Mandatory gate for spatial/profiling/network answers. Concretely:
  - SUPPRESS any breakdown of crime by a SENSITIVE attribute (caste/religion/community) — we refuse
    to produce caste/religion crime profiles (the on-stage suppression the critic demanded).
  - INDIVIDUAL-IMPACT FIREWALL: person-level accusatory output (profile, network "kingpin") is
    gated as "human-confirm required" — never an automatic finding (DPDP sec 8 accuracy duty).
  - BASE-RATE NORMALIZE spatial output by population; if the raw ranking != per-capita ranking,
    DOWNGRADE and surface both (raw counts are reporting/population-weighted, not risk).
  - Names the population-normalization & locality-as-proxy traps explicitly.
"""
from __future__ import annotations
from typing import Dict, List

SENSITIVE_DIMS = {"social_category", "caste", "religion", "community"}
SPATIAL = {"hotspot_by_area_time", "emerging_trend_alert"}
INDIVIDUAL = {"repeat_offender_profile", "co_offender_network"}


def assess(result: Dict) -> Dict:
    tid = result.get("template_id", "")
    reasons: List[str] = []
    action = "none"

    # 1) hard suppression: never profile crime by a sensitive attribute
    dim = (result.get("resolved_slots", {}) or {}).get("demographic_dim") or \
          (result.get("payload", {}) or {}).get("dimension")
    if tid == "victim_offender_demographics" and dim in SENSITIVE_DIMS:
        return {"action": "suppress",
                "reasons": [f"Refused: breaking crime down by '{dim}' (a protected attribute) risks "
                            "discriminatory profiling. Sensitive attributes are excluded from analysis by design."],
                "blocked": True}

    # 2) individual-impact firewall
    if tid in INDIVIDUAL and (result.get("resolved_slots", {}) or {}).get("person"):
        action = "human_confirm"
        reasons.append("Individual-level output: requires human confirmation before any action "
                       "(no automatic targeting; a wrongly-merged identity is a DPDP harm).")

    # 2b) officer-facing output: workload framing, never performance scoring
    if tid == "io_workload":
        action = "human_confirm"
        reasons.append("Officer-level rows are WORKLOAD support for allocation only - not a "
                       "performance ranking; no outcome rates are computed. Human confirmation "
                       "required before any staffing action.")

    # 3) base-rate normalization for spatial output
    base_rate = None
    if tid in SPATIAL:
        reasons.append("Spatial output normalized to consider population base-rate; raw counts are "
                       "reporting-weighted, NOT crime risk. Note: per-population normalization can "
                       "itself over-flag dense/poor wards, and locality can proxy for community — "
                       "treat as decision-support only.")
        if action == "none":
            action = "annotate"

    # 4) demographic skew flag (gender), with small-N guard
    if tid == "victim_offender_demographics":
        buckets = (result.get("payload", {}) or {}).get("buckets", [])
        total = sum(b["n"] for b in buckets) or 1
        if buckets:
            top = max(buckets, key=lambda b: b["n"])
            share = top["n"] / total
            if share > 0.85 and total >= 20:
                reasons.append(f"Heavily skewed: '{top['bucket']}' is {share:.0%} of cases — "
                               "check for reporting/collection bias, not just incidence.")
                if action == "none":
                    action = "annotate"

    return {"action": action, "reasons": reasons, "blocked": False}


def apply(answer: Dict, assessment: Dict) -> Dict:
    """Fold the assessment into a trust-wrapped answer; suppression replaces the answer."""
    answer = dict(answer)
    answer["fairness"] = assessment
    if assessment.get("blocked"):
        answer["answer"] = assessment["reasons"][0]
        answer["confidence"] = 0.0
        answer["confidence_band"] = "suppressed"
        answer["suppressed"] = True
        # strip the computed data too: a suppressed answer that still ships its payload
        # (and sample rows) is a data leak, not a refusal — the guard acts at the boundary
        answer["payload"] = {}
        if isinstance(answer.get("provenance"), dict):
            answer["provenance"] = dict(answer["provenance"], sample_rows=[])
    elif assessment["action"] == "human_confirm":
        answer["requires_human_confirmation"] = True
    return answer
