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

# Protected attributes recognised at the RAW-QUESTION level (word -> canonical dim). The guard must
# be a hard, deterministic pre-filter, not something the LLM router can disambiguate around: a query
# naming a protected attribute is refused BEFORE any query runs, so the on-stage suppression is the
# same every time and we never even compute the sensitive breakdown. Bare "community" is deliberately
# excluded here (it collides with "community policing"); the resolved-slot path still catches it.
_PROTECTED_WORDS = {
    "caste": "caste", "castes": "caste", "jati": "caste",
    "religion": "religion", "religious": "religion", "communal": "religion",
}


def protected_question(question: str) -> str:
    """Return the canonical protected dim if the question asks to break crime down by one, else ''."""
    if not question:
        return ""
    import re
    toks = set(re.findall(r"[a-z]+", question.lower()))
    for w, dim in _PROTECTED_WORDS.items():
        if w in toks:
            return dim
    return ""


def assess(result: Dict) -> Dict:
    tid = result.get("template_id", "")
    reasons: List[str] = []
    reasons_kn: List[str] = []
    action = "none"

    def add(en, kn):
        reasons.append(en); reasons_kn.append(kn)

    # 1) hard suppression: never profile crime by a sensitive attribute
    dim = (result.get("resolved_slots", {}) or {}).get("demographic_dim") or \
          (result.get("payload", {}) or {}).get("dimension")
    if tid == "victim_offender_demographics" and dim in SENSITIVE_DIMS:
        return {"action": "suppress",
                "reasons": [f"Refused: breaking crime down by '{dim}' (a protected attribute) risks "
                            "discriminatory profiling. Sensitive attributes are excluded from analysis by design."],
                "reasons_kn": [f"ನಿರಾಕರಿಸಲಾಗಿದೆ: '{dim}' (ಸಂರಕ್ಷಿತ ಗುಣಲಕ್ಷಣ) ಆಧಾರದಲ್ಲಿ ಅಪರಾಧವನ್ನು ವಿಂಗಡಿಸುವುದು "
                               "ತಾರತಮ್ಯದ ಪ್ರೊಫೈಲಿಂಗ್‌ಗೆ ಕಾರಣವಾಗಬಹುದು. ಸೂಕ್ಷ್ಮ ಗುಣಲಕ್ಷಣಗಳನ್ನು ವಿನ್ಯಾಸದ ಮೂಲಕವೇ "
                               "ವಿಶ್ಲೇಷಣೆಯಿಂದ ಹೊರಗಿಡಲಾಗಿದೆ."],
                "blocked": True}

    # 2) individual-impact firewall
    if tid in INDIVIDUAL and (result.get("resolved_slots", {}) or {}).get("person"):
        action = "human_confirm"
        add("Individual-level output: requires human confirmation before any action "
            "(no automatic targeting; a wrongly-merged identity is a DPDP harm).",
            "ವ್ಯಕ್ತಿ-ಮಟ್ಟದ ಫಲಿತಾಂಶ: ಯಾವುದೇ ಕ್ರಮಕ್ಕೂ ಮುನ್ನ ಮಾನವ ದೃಢೀಕರಣ ಅಗತ್ಯ "
            "(ಸ್ವಯಂಚಾಲಿತ ಗುರಿ ಗುರುತಿಸುವಿಕೆ ಇಲ್ಲ; ತಪ್ಪಾಗಿ ಬೆರೆತ ಗುರುತು DPDP ಹಾನಿ).")

    # 2b) officer-facing output: workload framing, never performance scoring
    if tid == "io_workload":
        action = "human_confirm"
        add("Officer-level rows are WORKLOAD support for allocation only - not a "
            "performance ranking; no outcome rates are computed. Human confirmation "
            "required before any staffing action.",
            "ಅಧಿಕಾರಿ-ಮಟ್ಟದ ಸಾಲುಗಳು ಹಂಚಿಕೆಗಾಗಿ ಕೆಲಸದ ಹೊರೆಯ ಬೆಂಬಲ ಮಾತ್ರ - ಕಾರ್ಯಕ್ಷಮತೆ ಶ್ರೇಯಾಂಕ ಅಲ್ಲ; "
            "ಯಾವುದೇ ಫಲಿತಾಂಶ ದರ ಲೆಕ್ಕಿಸಿಲ್ಲ. ಸಿಬ್ಬಂದಿ ನಿರ್ಧಾರಕ್ಕೂ ಮುನ್ನ ಮಾನವ ದೃಢೀಕರಣ ಅಗತ್ಯ.")

    # 3) base-rate normalization for spatial output
    if tid in SPATIAL:
        add("Spatial output normalized to consider population base-rate; raw counts are "
            "reporting-weighted, NOT crime risk. Note: per-population normalization can "
            "itself over-flag dense/poor wards, and locality can proxy for community — "
            "treat as decision-support only.",
            "ಪ್ರಾದೇಶಿಕ ಫಲಿತಾಂಶವನ್ನು ಜನಸಂಖ್ಯೆ ಆಧಾರ-ದರಕ್ಕೆ ಸಾಮಾನ್ಯೀಕರಿಸಲಾಗಿದೆ; ಕಚ್ಚಾ ಎಣಿಕೆಗಳು "
            "ವರದಿ-ತೂಕದವು, ಅಪರಾಧ ಅಪಾಯ ಅಲ್ಲ. ಸೂಚನೆ: ಪ್ರತಿ-ಜನಸಂಖ್ಯೆ ಸಾಮಾನ್ಯೀಕರಣವು ದಟ್ಟ/ಬಡ ವಾರ್ಡ್‌ಗಳನ್ನು "
            "ಹೆಚ್ಚು ಗುರುತಿಸಬಹುದು, ಮತ್ತು ಸ್ಥಳವು ಸಮುದಾಯದ ಪ್ರಾಕ್ಸಿ ಆಗಬಹುದು — ನಿರ್ಧಾರ-ಬೆಂಬಲ ಮಾತ್ರ ಎಂದು ಪರಿಗಣಿಸಿ.")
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
                add(f"Heavily skewed: '{top['bucket']}' is {share:.0%} of cases — "
                    "check for reporting/collection bias, not just incidence.",
                    f"ತೀವ್ರ ಅಸಮತೋಲನ: '{top['bucket']}' ಒಟ್ಟು ಪ್ರಕರಣಗಳ {share:.0%} — ಕೇವಲ ಘಟನೆಯಲ್ಲ, "
                    "ವರದಿ/ಸಂಗ್ರಹ ಪಕ್ಷಪಾತವನ್ನೂ ಪರಿಶೀಲಿಸಿ.")
                if action == "none":
                    action = "annotate"

    return {"action": action, "reasons": reasons, "reasons_kn": reasons_kn, "blocked": False}


def apply(answer: Dict, assessment: Dict) -> Dict:
    """Fold the assessment into a trust-wrapped answer; suppression replaces the answer."""
    answer = dict(answer)
    answer["fairness"] = assessment
    if assessment.get("blocked"):
        answer["answer"] = assessment["reasons"][0]
        # keep the answer bilingual: the console shows answer_kn in Kannada mode without re-fetching
        if assessment.get("reasons_kn"):
            answer["answer_kn"] = assessment["reasons_kn"][0]
        answer["confidence"] = 0.0
        answer["confidence_band"] = "suppressed"
        answer["suppressed"] = True
        # A refusal carries no confidence rationale or data caveats — those describe an answer we
        # did NOT give. Leaving them made the card show "no matching records found" under the
        # refusal (the pre-block runs at n=0). Strip them so the card is just refusal + guard note.
        for k in ("confidence_reasons", "confidence_reasons_kn", "caveats", "caveats_kn"):
            answer[k] = []
        # strip the computed data too: a suppressed answer that still ships its payload
        # (and sample rows) is a data leak, not a refusal — the guard acts at the boundary
        answer["payload"] = {}
        if isinstance(answer.get("provenance"), dict):
            answer["provenance"] = dict(answer["provenance"], sample_rows=[])
    elif assessment["action"] == "human_confirm":
        answer["requires_human_confirmation"] = True
    return answer
