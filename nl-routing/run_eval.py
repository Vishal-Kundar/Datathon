#!/usr/bin/env python3
"""
run_eval.py — measure NL routing quality before we bet the product on it (Week-1 de-risk).

Runs the router (Qwen via Catalyst QuickML, or the offline mock) over the labeled eval set and
reports: routing accuracy (overall + by language), slot recall, OUT_OF_SCOPE handling,
disambiguation behavior, and confidence calibration (mean confidence on correct vs wrong —
the critic's warning that self-reported confidence is untrusted).

    python run_eval.py                                   # offline mock router
    python run_eval.py --client openai --url <qwen-endpoint> --model qwen2.5-14b-instruct --key <k>

    # real Qwen via Catalyst QuickML (project Aurora, IN DC) — static token (1h) for a quick run:
    python run_eval.py --client quickml \
        --url https://api.catalyst.zoho.in/quickml/v2/project/47830000000013048/llm/chat \
        --org 60073648836 --token <access-token>
    # ...or auto-mint the token from a self-client (no 1h expiry to babysit):
    python run_eval.py --client quickml --url <...> --org 60073648836 \
        --client-id <id> --client-secret <secret>

Pure stdlib.
"""
from __future__ import annotations
import argparse
import json
import os
import re

from router_prompt import build_messages, load_registry
from llm_client import get_client

_HERE = os.path.dirname(__file__)


def parse_json(text: str) -> dict:
    """Robustly extract the first JSON object from a model response."""
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            return {}
    return {}


def slot_recall(expected: dict, got: dict) -> tuple[int, int]:
    """How many expected slots were produced with a loosely-matching value."""
    if not expected:
        return (0, 0)
    hit = 0
    for k, v in expected.items():
        gv = got.get(k)
        if gv is None:
            continue
        if str(v).lower() in str(gv).lower() or str(gv).lower() in str(v).lower():
            hit += 1
    return (hit, len(expected))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", default="mock", choices=["mock", "openai", "quickml"])
    ap.add_argument("--url", default=os.environ.get("QWEN_URL", ""))
    ap.add_argument("--model", default=os.environ.get("QWEN_MODEL", ""))
    ap.add_argument("--key", default=os.environ.get("QWEN_KEY", ""))
    # QuickML auth (project Aurora defaults; override on the CLI / via env)
    ap.add_argument("--org", default=os.environ.get("QUICKML_ORG", "60073648836"))
    ap.add_argument("--token", default=os.environ.get("QUICKML_TOKEN", ""))
    ap.add_argument("--client-id", default=os.environ.get("QUICKML_CLIENT_ID", ""))
    ap.add_argument("--client-secret", default=os.environ.get("QUICKML_CLIENT_SECRET", ""))
    ap.add_argument("--accounts-url", default=os.environ.get("QUICKML_ACCOUNTS_URL", "https://accounts.zoho.in"))
    ap.add_argument("--environment", default=os.environ.get("QUICKML_ENV", ""))
    ap.add_argument("--eval", default=os.path.join(_HERE, "eval_set.jsonl"))
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    reg = load_registry()
    valid_ids = {t["id"] for t in reg["templates"]}
    client = get_client(args.client, url=args.url, model=args.model, api_key=args.key,
                        org=args.org, token=args.token, client_id=args.client_id,
                        client_secret=args.client_secret, accounts_url=args.accounts_url,
                        environment=args.environment)

    items = []
    with open(args.eval, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    if args.limit:
        items = items[:args.limit]

    n = correct = 0
    by_lang = {}
    slot_hit = slot_tot = 0
    conf_correct, conf_wrong = [], []
    oos_total = oos_correct = 0
    disamb_fired = 0
    misroutes = []

    for it in items:
        msgs = build_messages(it["q"], reg)
        try:
            raw = client.complete(msgs)
        except Exception as e:  # noqa: BLE001
            raw = f'{{"error": "{e}"}}'
        res = parse_json(raw)
        pred = res.get("template_id", "")
        exp = it["expected_template"]
        ok = (pred == exp)
        n += 1
        correct += ok
        lang = it.get("lang", "en")
        d = by_lang.setdefault(lang, [0, 0])
        d[0] += ok; d[1] += 1

        if exp == "OUT_OF_SCOPE":
            oos_total += 1
            oos_correct += (pred == "OUT_OF_SCOPE")
        else:
            sh, st = slot_recall(it.get("expected_slots", {}), res.get("slots", {}))
            slot_hit += sh; slot_tot += st

        conf = res.get("confidence")
        if isinstance(conf, (int, float)):
            (conf_correct if ok else conf_wrong).append(conf)
        if res.get("needs_disambiguation"):
            disamb_fired += 1
        if not ok:
            misroutes.append((it["q"][:50], exp, pred or "?"))

    def pct(a, b):
        return f"{100*a/b:.1f}%" if b else "n/a"

    def mean(xs):
        return f"{sum(xs)/len(xs):.2f}" if xs else "n/a"

    print(f"\n=== NL Routing Eval ({args.client}) — {n} questions ===")
    print(f"Routing accuracy        : {pct(correct, n)}  ({correct}/{n})")
    for lang, (c, t) in sorted(by_lang.items()):
        print(f"  - {lang:2s}                   : {pct(c, t)}  ({c}/{t})")
    print(f"Slot recall (non-OOS)   : {pct(slot_hit, slot_tot)}  ({slot_hit}/{slot_tot})")
    print(f"OUT_OF_SCOPE handling   : {pct(oos_correct, oos_total)}  ({oos_correct}/{oos_total})")
    print(f"Disambiguation fired    : {disamb_fired}/{n}")
    print(f"Confidence calibration  : correct {mean(conf_correct)} vs wrong {mean(conf_wrong)} "
          f"(want correct >> wrong)")
    if misroutes:
        print("\nMisroutes:")
        for q, exp, pred in misroutes:
            print(f"  '{q}'  expected={exp}  got={pred}")


if __name__ == "__main__":
    main()
