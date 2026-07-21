"""
llm_client.py — pluggable LLM backends for the router.

- "mock"    : rule-based router (no network) so the harness runs offline and we can
              validate scoring logic + the prompt contract.
- "openai"  : any OpenAI-compatible /chat/completions endpoint (set url, model, api_key).
- "quickml" : Catalyst QuickML LLM Serving for Qwen 2.5 14B Instruct. Verified against the
              real console (project Aurora, IN DC, 2026-06-15): it is NOT OpenAI-compatible.
                POST https://api.catalyst.zoho.in/quickml/v2/project/<pid>/llm/chat
                headers: CATALYST-ORG: <org>,  Authorization: Zoho-oauthtoken <token>
                body:    {prompt, system_prompt, model, temperature, top_p, top_k, max_tokens}
                reply:   {"response": "<text>", "usage": {...}, ...}
              The OAuth token is minted server-to-server (client-credentials self client) and
              cached for its 1h life; pass a static token instead for a quick test.

Pure stdlib (urllib) — no installs.
"""
from __future__ import annotations
import json
import re
import time
import urllib.error
import urllib.parse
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


# ---------------------------------------------------------------- Catalyst QuickML (Qwen)
class QuickMLClient:
    """Catalyst QuickML LLM Serving (Qwen 2.5 14B Instruct). Zoho-proprietary REST shape.

    Auth is OAuth: header `Authorization: Zoho-oauthtoken <token>` + `CATALYST-ORG: <org>`.
    Provide EITHER a static `token` (short-lived, ~1h — good for a quick test) OR
    `client_id`+`client_secret` to mint+cache tokens via the accounts client-credentials flow.
    """

    def __init__(self, url, org, model="crm-di-qwen_text_14b-fp8-it", token="",
                 client_id="", client_secret="", accounts_url="https://accounts.zoho.in",
                 scope="QuickML.deployment.READ", environment="",
                 temperature=0.0, top_p=0.9, top_k=50, max_tokens=2048):
        self.url = url
        self.org = org
        self.model = model
        self._static_token = token or ""
        self.client_id = client_id
        self.client_secret = client_secret
        self.accounts_url = accounts_url.rstrip("/")
        self.scope = scope
        self.environment = environment           # optional "Development"/"Production" header
        self.temperature = temperature
        self.top_p = top_p
        self.top_k = top_k
        self.max_tokens = max_tokens
        self._cached = None
        self._cached_exp = 0.0

    # -- OAuth token (client-credentials self client), cached for its lifetime ----
    def _token(self, force=False):
        if self._static_token:
            return self._static_token
        now = time.time()
        if not force and self._cached and now < self._cached_exp:
            return self._cached
        if not (self.client_id and self.client_secret):
            raise RuntimeError("QuickML: no token and no client_id/client_secret to mint one "
                               "(set QUICKML_TOKEN, or QUICKML_CLIENT_ID + QUICKML_CLIENT_SECRET)")
        data = urllib.parse.urlencode({
            "client_id": self.client_id, "client_secret": self.client_secret,
            "grant_type": "client_credentials", "scope": self.scope}).encode()
        req = urllib.request.Request(self.accounts_url + "/oauth/v2/token", data=data,
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=30) as r:
            body = json.loads(r.read())
        if "access_token" not in body:
            raise RuntimeError("QuickML token mint failed: %s" % body)
        self._cached = body["access_token"]
        self._cached_exp = now + int(body.get("expires_in", 3600)) - 60
        return self._cached

    def _headers(self):
        h = {"Content-Type": "application/json", "CATALYST-ORG": self.org,
             "Authorization": "Zoho-oauthtoken " + self._token()}
        if self.environment:
            h["Environment"] = self.environment
        return h

    def build_body(self, messages):
        """Map OpenAI-style messages -> the QuickML body (exposed for offline testing)."""
        system = "\n".join(m["content"] for m in messages if m.get("role") == "system")
        non_system = [m for m in messages if m.get("role") != "system"]
        prompt = (non_system[-1] if non_system else messages[-1])["content"]
        body = {"prompt": prompt, "model": self.model, "temperature": self.temperature,
                "top_p": self.top_p, "top_k": self.top_k, "max_tokens": self.max_tokens}
        if system:
            body["system_prompt"] = system
        return body

    def complete(self, messages) -> str:
        payload = json.dumps(self.build_body(messages), ensure_ascii=False).encode()
        for attempt in (1, 2):           # retry once on a 401 (expired/stale token)
            req = urllib.request.Request(self.url, data=payload, headers=self._headers())
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    body = json.loads(r.read())
                return body.get("response", "")
            except urllib.error.HTTPError as e:
                if e.code == 401 and attempt == 1 and not self._static_token:
                    self._cached, self._cached_exp = None, 0.0      # force a re-mint, retry
                    continue
                raise RuntimeError("QuickML %s: %s" % (e.code, e.read().decode("utf-8", "ignore")))
        return ""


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
    (["fir 1", "fir 3", "fir 4", "fir 8", "case number", "crime no", "crime number",
      "open case", "fir ತೋರಿಸಿ"], "fir_lookup"),
    (["chargesheet rate", "disposal", "false case", "undetected rate",
      "ಚಾರ್ಜ್‌ಶೀಟ್"], "disposal_funnel"),
    (["io workload", "investigating officer", "per io", "ಕೆಲಸದ ಹೊರೆ",
      "ತನಿಖಾಧಿಕಾರಿ"], "io_workload"),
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
        m = re.search(r"\b(TID\d{6})\b", q)          # entity references (canonical truth ids)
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
        if template == "fir_lookup":
            m = re.search(r"\b(\d{18})\b", q)
            if m:
                slots["crime_no"] = m.group(1)
        if template == "victim_offender_demographics":
            for dim_kw, dim in (("caste", "caste"), ("religion", "religion"),
                                ("ಜಾತಿ", "caste"), ("ಧರ್ಮ", "religion")):
                if dim_kw in ql or dim_kw in q:
                    slots["demographic_dim"] = dim
                    break
            if "accused" in ql or "offender" in ql:
                slots["role"] = "offender"
            elif "complainant" in ql:
                slots["role"] = "complainant"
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
    if kind == "openai":
        return OpenAICompatibleClient(url=kw["url"], model=kw.get("model", "qwen2.5-14b-instruct"),
                                      api_key=kw.get("api_key", ""))
    if kind == "quickml":
        return QuickMLClient(
            url=kw["url"], org=kw["org"],
            model=kw.get("model") or "crm-di-qwen_text_14b-fp8-it",
            token=kw.get("token", "") or kw.get("api_key", ""),
            client_id=kw.get("client_id", ""), client_secret=kw.get("client_secret", ""),
            accounts_url=kw.get("accounts_url") or "https://accounts.zoho.in",
            scope=kw.get("scope") or "QuickML.deployment.READ",
            environment=kw.get("environment", ""),
            # NB: this serving treats max_tokens as the TOTAL context budget (input must fit under
            # it), so it must exceed the ~700-token router prompt — not just the small JSON reply.
            max_tokens=int(kw.get("max_tokens", 2048)))
    raise ValueError(f"unknown client kind: {kind}")
