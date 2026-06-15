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


def _catalog_text(reg: dict, compact: bool = True) -> str:
    """Render the template catalog. Compact mode (default) is one terse line per template — no
    examples/family — so the whole prompt fits the QuickML Qwen serving's 1024-token context.
    Verbose mode is kept for a future larger-context model."""
    lines = []
    for t in reg["templates"]:
        slots = ", ".join(f"{k}{'*' if v.get('required') else ''}" for k, v in t["slots"].items()) or "none"
        if compact:
            desc = t["description"].split(". ")[0][:90]          # first sentence, capped
            lines.append(f"- {t['id']}: {desc} | {slots}")
        else:
            ex = "; ".join(t["examples"].get("en", [])[:2])
            lines.append(f"- {t['id']} [{t['family']}]: {t['description']}\n    slots: {slots}\n    e.g.: {ex}")
    return "\n".join(lines)


# Compact system prompt — fits the QuickML Qwen serving (max context 1024 tokens). The verbose
# original lives in git history; reinstate it only if the serving is redeployed with a bigger window.
SYSTEM_TEMPLATE = """You are the QUERY ROUTER for a Karnataka State Police crime-analytics tool. Map the question to EXACTLY ONE template_id from the catalog and extract typed slots. Do NOT answer, do NOT write SQL, do NOT invent data.

Rules:
- Pick one template_id; if nothing fits (opinion, weather, predicting a person's future guilt, off-domain) use "OUT_OF_SCOPE".
- Extract only slots the question states. Canonical districts: Bangalore->Bengaluru Urban, Mysore->Mysuru, Hubli/Hubballi->Dharwad, Mangaluru/Mangalore->Dakshina Kannada.
- period: last_month | last_quarter | last_year | "YYYY" | "YYYY-Qn".
- If unsure, or a required slot is ambiguous (e.g. "Bangalore" = City/Urban/Rural), set needs_disambiguation=true with one short disambiguation_question. Never guess.
- Statute/section questions (IPC<->BNS, what a section covers) -> bns_section_lookup.

Catalog (id: intent | slots, * = required):
{catalog}

Output STRICT JSON ONLY, no prose:
{{"template_id":"<id>","slots":{{...}},"confidence":<0.0-1.0>,"why":"<short>","needs_disambiguation":<true|false>,"disambiguation_question":"<string or empty>"}}"""


def build_messages(question: str, reg: dict | None = None, compact: bool = True):
    reg = reg or load_registry()
    system = SYSTEM_TEMPLATE.format(catalog=_catalog_text(reg, compact=compact))
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]


if __name__ == "__main__":
    import sys
    msgs = build_messages(sys.argv[1] if len(sys.argv) > 1 else "show chain snatching hotspots in Mysuru")
    print(msgs[0]["content"][:1200], "\n---\nUSER:", msgs[1]["content"])
