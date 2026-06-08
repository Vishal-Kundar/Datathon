"""
llm_client.py — pluggable LLM backends for the router.

- "mock"   : rule-based router (no network) so the harness runs offline and we can
             validate scoring logic + the prompt contract.
- "openai" : any OpenAI-compatible /chat/completions endpoint (set --url, --model, --key).
             Catalyst QuickML LLM serving exposes an inference endpoint; point --url at it
             (confirm exact path/format from the QuickML console; many are OpenAI-compatible).

Pure stdlib (urllib) — no installs.
"""
from __future__ import annotations
import json
import re
import urllib.request


# ---------------------------------------------------------------- OpenAI-compatible
class OpenAICompatibleClient:
    def __init__(self, url: str, model: str, api_key: str = "", temperature: float = 0.0):
        self.url = url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.temperature = temperature

    def complete(self, messages) -> str:
        payload = {"model": self.model, "messages": messages, "temperature": self.temperature}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.url + "/chat/completions",
                                     data=json.dumps(payload).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=90) as r:
            body = json.loads(r.read())
        return body["choices"][0]["message"]["content"]


# ---------------------------------------------------------------- rule-based mock
_DISTRICT_ALIASES = {
    "bangalore": "Bengaluru Urban", "bengaluru": "Bengaluru Urban", "ಬೆಂಗಳೂರ": "Bengaluru Urban",
    "mysore": "Mysuru", "mysuru": "Mysuru", "ಮೈಸೂರ": "Mysuru",
    "hubli": "Dharwad", "hubballi": "Dharwad", "dharwad": "Dharwad",
    "mangalore": "Dakshina Kannada", "mangaluru": "Dakshina Kannada",
    "belagavi": "Belagavi", "belgaum": "Belagavi", "kalaburagi": "Kalaburagi", "gulbarga": "Kalaburagi",
}
_CATEGORY_KW = {
    "chain snatching": "Chain snatching", "ಚೈನ್": "Chain snatching",
    "burglary": "House burglary", "ಕಳ್ಳತನ": "Theft", "theft": "Theft",
    "vehicle theft": "Vehicle theft", "cybercrime": "Cybercrime", "ಸೈಬರ್": "Cybercrime",
    "ndps": "NDPS / drugs", "drug": "NDPS / drugs", "fraud": "Cheating / online fraud",
    "robbery": "Robbery", "murder": "Murder",
}
# (intent_keywords, template_id) — order matters (earlier = higher priority)
_INTENT_RULES = [
    (["weather", "best police", "will ", "next week", "ಮುಂದಿನ ವಾರ", "ಯಾರು ಅಪರಾಧ"], "OUT_OF_SCOPE"),
    (["hotspot", "ಹಾಟ್‌ಸ್ಪಾಟ್", "hot spot"], "hotspot_by_area_time"),
    (["spik", "surge", "unusual", "red-zone", "ಹೆಚ್ಚಾಗುತ್ತಿದೆ"], "emerging_trend_alert"),
    (["trend", "over the last", "changed", "going up", "ಪ್ರವೃತ್ತಿ"], "crime_trend_over_time"),
    (["network", "gang", "connector", "ಜಾಲ", "ಗ್ಯಾಂಗ್"], "co_offender_network"),
    (["modus", "similar", "same mo"], "mo_across_jurisdictions"),
    (["history of", "repeat offender", "profile", "ಇತಿಹಾಸ"], "repeat_offender_profile"),
    (["top ", "most common", "sections at", "ಹೆಚ್ಚು ಬಳಸ"], "top_sections_by_station"),
    (["equivalent", "which section applies", "what does bns", "what does ipc",
      "ಸಮನಾದ", "ಸೆಕ್ಷನ್ ಯಾವುದು"], "bns_section_lookup"),
    (["demograph", "age and gender", "age/gender", "breakdown", "ವಯಸ್ಸು"], "victim_offender_demographics"),
    (["correlat", "unemployment", "urbanization", "socio", "ಸಂಬಂಧ", "ನಿರುದ್ಯೋಗ"], "socio_economic_correlation"),
    (["overload", "resource", "case load", "per officer", "ಭಾರ", "ಠಾಣೆಗಳು"], "station_resource_load"),
    (["how many", "number of", "total", "count", "ಎಷ್ಟು", "ಸಂಖ್ಯೆ"], "crime_count"),
    (["crime", "cases", "ಅಪರಾಧ", "ಪ್ರಕರಣ"], "crime_count"),
]


class MockRouterClient:
    """A decent rule-based router so the harness is runnable offline. NOT the real router."""

    def complete(self, messages) -> str:
        q = messages[-1]["content"]
        ql = q.lower()
        template = "OUT_OF_SCOPE"
        for kws, tid in _INTENT_RULES:
            if any(k in ql for k in kws):
                template = tid
                break
        slots = {}
        for alias, canon in _DISTRICT_ALIASES.items():
            if alias in ql:
                slots["district"] = canon
                break
        for kw, canon in _CATEGORY_KW.items():
            if kw in ql:
                slots["category"] = canon
                break
        if "last month" in ql or "ಕಳೆದ ತಿಂಗಳು" in q:
            slots["period"] = "last_month"
        elif "last quarter" in ql:
            slots["period"] = "last_quarter"
        elif "last year" in ql or "ಕಳೆದ ವರ್ಷ" in q:
            slots["period"] = "last_year"
        else:
            m = re.search(r"\b(20\d{2})\b", q)
            if m:
                slots["period"] = m.group(1)
        if "night" in ql or "ರಾತ್ರಿ" in q:
            slots["time_of_day"] = "night"
        m = re.search(r"history of ([A-Z][a-z]+ [A-Z][a-z]+)", q)
        if m:
            slots["person"] = m.group(1)
        if "ಮಂಜುನಾಥ" in q:
            slots["person"] = "Manjunath Gowda"
        if template == "socio_economic_correlation":
            if "unemploy" in ql or "ನಿರುದ್ಯೋಗ" in q:
                slots["socio_indicator"] = "youth_unemployment_pct"
            elif "urban" in ql:
                slots["socio_indicator"] = "urbanization_pct"
        if template == "bns_section_lookup":
            m = re.search(r"\b(IPC|BNS)\s*\d+[A-Z]?\b", q, re.I)
            if m:
                slots["section"] = m.group(0)
        ambiguous = ("bangalore" in ql and "urban" not in ql and "rural" not in ql and "city" not in ql)
        underspecified = template in ("crime_count", "crime_trend_over_time") and not slots
        conf = 0.55 if (ambiguous or underspecified) else 0.9
        return json.dumps({
            "template_id": template, "slots": slots, "confidence": conf,
            "why": "rule-based mock", "needs_disambiguation": bool(ambiguous or underspecified),
            "disambiguation_question": ("Which Bengaluru — City, Urban, or Rural?" if ambiguous
                                        else ("Which crime and area?" if underspecified else "")),
        }, ensure_ascii=False)


def get_client(kind: str, **kw):
    if kind == "mock":
        return MockRouterClient()
    if kind in ("openai", "quickml"):
        return OpenAICompatibleClient(url=kw["url"], model=kw.get("model", "qwen2.5-14b-instruct"),
                                      api_key=kw.get("api_key", ""))
    raise ValueError(f"unknown client kind: {kind}")
