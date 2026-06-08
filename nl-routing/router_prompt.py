"""
router_prompt.py — builds the strict-JSON routing prompt from templates.json.

The router's ONLY job: classify a question into exactly one template_id and fill typed
slots. It must NEVER write a query or answer the question. Low confidence / ambiguous
slot -> needs_disambiguation. This is the architectural defense against silent wrong answers.
"""
from __future__ import annotations
import json
import os

_HERE = os.path.dirname(__file__)


def load_registry(path: str | None = None) -> dict:
    with open(path or os.path.join(_HERE, "templates.json"), encoding="utf-8") as f:
        return json.load(f)


def _catalog_text(reg: dict) -> str:
    lines = []
    for t in reg["templates"]:
        slots = ", ".join(f"{k}{'*' if v.get('required') else ''}" for k, v in t["slots"].items()) or "(none)"
        ex = "; ".join(t["examples"].get("en", [])[:2])
        lines.append(f"- {t['id']} [{t['family']}]: {t['description']}\n    slots: {slots}\n    e.g.: {ex}")
    return "\n".join(lines)


SYSTEM_TEMPLATE = """You are the QUERY ROUTER for the Karnataka State Police crime-analytics platform "Pratibimba Nyaya".

Your ONLY job is to map the user's question to EXACTLY ONE template_id from the catalog below and extract typed slots. You DO NOT answer the question, you DO NOT write SQL/ZCQL, you DO NOT invent data.

Rules:
- Pick the single best template_id. If nothing fits (opinion, weather, predicting a specific person's future guilt, anything off-domain), use "OUT_OF_SCOPE".
- Extract only the slots the question actually specifies. Use the canonical Karnataka district name (e.g. "Bangalore"->"Bengaluru Urban", "Mysore"->"Mysuru", "Hubli"/"Hubballi"->"Dharwad", "Mangaluru"/"Mangalore"->"Dakshina Kannada").
- period values: last_month | last_quarter | last_year | a year like "2025" | "YYYY-Qn".
- If confidence is low, OR a required slot is ambiguous (e.g. "Bangalore" could be Bengaluru City vs Urban vs Rural), set needs_disambiguation=true and write one short disambiguation_question. NEVER guess a slot you are unsure about.
- Questions about statutes/sections (IPC<->BNS, what a section covers) -> bns_section_lookup (routes to the legal knowledge base, not analytics).

Catalog:
{catalog}

Respond with STRICT JSON ONLY, no prose, in exactly this shape:
{{"template_id": "<id>", "slots": {{...}}, "confidence": <0.0-1.0>, "why": "<short>", "needs_disambiguation": <true|false>, "disambiguation_question": "<string or empty>"}}"""


def build_messages(question: str, reg: dict | None = None):
    reg = reg or load_registry()
    system = SYSTEM_TEMPLATE.format(catalog=_catalog_text(reg))
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]


if __name__ == "__main__":
    import sys
    msgs = build_messages(sys.argv[1] if len(sys.argv) > 1 else "show chain snatching hotspots in Mysuru")
    print(msgs[0]["content"][:1200], "\n---\nUSER:", msgs[1]["content"])
