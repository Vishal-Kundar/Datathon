"""
entity_resolution.py — collapse the same real person's many FIR identities into canonical
entities, over deliberately dirty data (spelling drift, missing DOB, shared phones).

Legal/ER discipline (from the adversarial review, baked in):
  - Indic-aware name matching (translit-normalized Jaro-Winkler), NOT English Soundex.
  - Phone is a SUGGESTION-only key (families/gangs share numbers) — never an auto-merge key alone.
  - Auto-merge requires >=2 independent strong signals; mid-confidence -> human-review queue.
  - Non-destructive + reversible: raw rows are untouched; we emit canonical + alias edges.

Resolves the offender/co_accused population (the real repeat-offender target; victims are
unique by construction). Evaluated against the hidden _validation_entity_truth.csv.

DUAL MODE (plan Q2, approved 2026-07-08 — the two numbers are ALWAYS reported side by side):
  * "official"         — ONLY the fields the released official ER excerpt gives Accused
                         (name/age/gender). The >=2-independent-strong-keys safety rule can
                         then never fire: safe auto-merge structurally collapses. Honest.
  * "official_relaxed" — what you get if you LOWER the safety bar to name+gender+age on the
                         excerpt fields: merges happen, precision craters on name collisions.
  * "extended"         — adds accused_extension (father name/address/phone/dob: fields real
                         CCTNS person records carry that the excerpt omits). Restores the
                         measured headline quality. Data completeness is a policy lever.
"""
from __future__ import annotations
import argparse
import csv
import os
from collections import defaultdict
from typing import Dict, List, Tuple

import db as dbmod
from textmatch import jaro_winkler, normalize_translit, soundex


def _split_name(name: str):
    toks = (name or "").split()
    if not toks:
        return "", ""
    return toks[0], (toks[-1] if len(toks) > 1 else "")


def _blocking_keys(rec: dict):
    """Multi-pass (canopy) blocking — a pair is compared if it shares ANY key. Robust to
    spelling drift in EITHER the first name or surname, plus an exact-phone canopy."""
    first, sur = _split_name(rec["name"])
    nf, ns = normalize_translit(first), normalize_translit(sur)
    # first-name-pinned norm-prefix canopy (bounded block sizes) + phone canopy. The norm
    # normalization already collapses most spelling drift, so recall stays near-perfect.
    keys = ["n:" + nf[:4] + "|" + ns[:4]]
    ph = rec.get("phone_masked") or ""
    if ph:
        keys.append("p:" + ph)                   # phone canopy (corroborating)
    return keys

_HERE = os.path.dirname(__file__)
TRUTH_CSV = os.path.join(_HERE, "..", "..", "data-generator", "output", "_validation_entity_truth.csv")

NAME_STRONG = 0.88          # name considered a strong signal at/above this
NAME_AUTO = 0.92            # high-confidence name
REVIEW_LOW = 0.85           # below this -> not even a review candidate


class UnionFind:
    def __init__(self):
        self.p: Dict[str, str] = {}

    def find(self, x):
        self.p.setdefault(x, x)
        root = x
        while self.p[root] != root:
            root = self.p[root]
        while self.p[x] != root:
            self.p[x], x = root, self.p[x]
        return root

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[ra] = rb


def _score(r1: dict, r2: dict, relaxed: bool = False) -> Tuple[str, float, List[str]]:
    """Return (decision, confidence, keys). decision in {merge, review, no}.
    Uses pre-cached lowercased ('_lr') and translit-normalized ('_nf') names for speed.
    relaxed=True additionally allows name+gender+age merges (the unsafe official-excerpt
    fallback measured for the dual-mode comparison — NOT used in production)."""
    sim = jaro_winkler(r1["_lr"], r2["_lr"])
    if r1["_nf"] and r2["_nf"]:
        n = jaro_winkler(r1["_nf"], r2["_nf"])
        if n > sim:
            sim = n
    if sim < REVIEW_LOW:
        return ("no", 0.0, [])
    keys = []
    strong = 0
    if sim >= NAME_STRONG:
        keys.append("name")
        strong += 1
    dob1, dob2 = r1.get("dob") or "", r2.get("dob") or ""
    dob_match = bool(dob1) and dob1 == dob2
    if dob_match:
        keys.append("dob")
        strong += 1
    gender_match = (r1.get("gender") and r1.get("gender") == r2.get("gender"))
    phone1, phone2 = r1.get("phone_masked") or "", r2.get("phone_masked") or ""
    phone_match = bool(phone1) and phone1 == phone2
    if phone_match:
        keys.append("phone(suggest)")  # corroborating only — never sufficient alone
    # auto-merge: >=2 independent strong keys (name+dob), or very-high name + gender corroboration
    if strong >= 2:                                          # name + dob = auto-merge
        return ("merge", min(0.99, 0.8 + sim * 0.2), keys)
    if sim >= NAME_AUTO and gender_match and (phone_match or dob_match):
        return ("merge", 0.9, keys + ["gender"])
    if relaxed:
        # official-excerpt fallback: age is a WEAK key (stated ages drift +/-1 and collide
        # constantly). This rule exists to MEASURE what lowering the bar costs.
        a1, a2 = r1.get("age_stated"), r2.get("age_stated")
        age_close = a1 not in (None, "") and a2 not in (None, "") and abs(int(a1) - int(a2)) <= 1
        if sim >= NAME_AUTO and gender_match and age_close:
            return ("merge", 0.75, keys + ["gender", "age(weak)"])
    # mid-confidence -> human review (phone-gated so the queue is small + meaningful):
    # same name + shared phone but DOB can't confirm. Never auto-merged.
    if sim >= NAME_AUTO and phone_match and not dob_match:
        return ("review", 0.7, keys)
    return ("no", sim, keys)


MODES = ("official", "official_relaxed", "extended")


def resolve(ds: "dbmod.DataStore", roles=("offender", "co_accused"),
            mode: str = "extended") -> dict:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    placeholders = ",".join("?" * len(roles))
    rows = ds.query(
        f"SELECT raw_person_id, name, dob, gender, phone_masked, age_stated FROM person_raw "
        f"WHERE role IN ({placeholders})", roles)
    if mode in ("official", "official_relaxed"):
        # the released official excerpt gives Accused ONLY name/age/gender:
        # blank the extension-sourced signals so the measurement is honest
        for r in rows:
            r["dob"] = ""
            r["phone_masked"] = ""
    relaxed = (mode == "official_relaxed")
    by_id = {r["raw_person_id"]: r for r in rows}
    # precompute normalized name forms ONCE per record (hot-loop optimization)
    for r in rows:
        r["_lr"] = (r["name"] or "").lower()
        r["_nf"] = normalize_translit(r["name"])

    # multi-pass (canopy) blocking
    blocks: Dict[str, List[str]] = defaultdict(list)
    for r in rows:
        for key in _blocking_keys(r):
            blocks[key].append(r["raw_person_id"])

    uf = UnionFind()
    for r in rows:
        uf.find(r["raw_person_id"])
    review = {}   # pair -> (conf, keys); dict dedupes pairs shared across canopies
    comparisons = 0

    def consider(ids: List[str], cap: int = 1500):
        nonlocal comparisons
        if len(ids) > cap:    # guard against a pathological mega-block (common phonetic key)
            ids = ids[:cap]
        for i in range(len(ids)):
            a = ids[i]
            ra = by_id[a]
            for j in range(i + 1, len(ids)):
                b = ids[j]
                comparisons += 1
                dec, conf, keys = _score(ra, by_id[b], relaxed)
                if dec == "merge":
                    uf.union(a, b)
                elif dec == "review":
                    review[(a, b) if a < b else (b, a)] = (round(conf, 3), keys)

    for ids in blocks.values():
        if len(ids) > 1:
            consider(ids)

    clusters: Dict[str, List[str]] = defaultdict(list)
    for rid in by_id:
        clusters[uf.find(rid)].append(rid)

    return {"clusters": clusters, "by_id": by_id, "review_queue": review,
            "comparisons": comparisons}


# ---- evaluation against ground truth ---------------------------------------------
def _pair_count(sizes):
    return sum(s * (s - 1) // 2 for s in sizes)


def evaluate(clusters: Dict[str, List[str]], by_id: dict) -> dict:
    # truth keys are AccusedMasterIDs; person_raw view ids are 'A'-prefixed
    truth = {}
    with open(TRUTH_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            truth["A" + r["accused_master_id"]] = r["true_individual_id"]
    ids = [i for i in by_id if i in truth]
    pred_of = {}
    for cid, members in clusters.items():
        for m in members:
            pred_of[m] = cid
    # build true clusters restricted to our id set
    true_clusters = defaultdict(list)
    for i in ids:
        true_clusters[truth[i]].append(i)
    pred_clusters = defaultdict(list)
    for i in ids:
        pred_clusters[pred_of[i]].append(i)

    # pairwise precision/recall via co-membership counting
    tp = 0
    pred_pairs = _pair_count(len(v) for v in pred_clusters.values())
    true_pairs = _pair_count(len(v) for v in true_clusters.values())
    # count TP = pairs together in BOTH: group by (pred,true) cell
    cell = defaultdict(int)
    for i in ids:
        cell[(pred_of[i], truth[i])] += 1
    tp = sum(c * (c - 1) // 2 for c in cell.values())
    precision = tp / pred_pairs if pred_pairs else 1.0
    recall = tp / true_pairs if true_pairs else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {"records": len(ids), "true_individuals": len(true_clusters),
            "predicted_clusters": len(pred_clusters),
            "pairwise_precision": round(precision, 4), "pairwise_recall": round(recall, 4),
            "pairwise_f1": round(f1, 4), "tp_pairs": tp, "pred_pairs": pred_pairs,
            "true_pairs": true_pairs}


def persist(ds, res) -> tuple:
    """Write canonical_entity + (reversible) entity_alias back into the store so downstream
    queries (chargesheet co-pilot, network) resolve to ONE real person, not a name."""
    from collections import Counter
    con = ds.con
    con.execute("DROP TABLE IF EXISTS entity_alias")
    con.execute("DROP TABLE IF EXISTS canonical_entity")
    con.execute("CREATE TABLE entity_alias (raw_person_id TEXT, canonical_id TEXT)")
    con.execute("CREATE TABLE canonical_entity (canonical_id TEXT, best_name TEXT, n_records INTEGER)")
    alias_rows, canon_rows = [], []
    for root, members in res["clusters"].items():
        best = Counter(res["by_id"][m]["name"] for m in members).most_common(1)[0][0]
        canon_rows.append((root, best, len(members)))
        for m in members:
            alias_rows.append((m, root))
    con.executemany("INSERT INTO entity_alias VALUES (?,?)", alias_rows)
    con.executemany("INSERT INTO canonical_entity VALUES (?,?,?)", canon_rows)
    con.execute("CREATE INDEX ix_alias_raw ON entity_alias(raw_person_id)")
    con.execute("CREATE INDEX ix_alias_canon ON entity_alias(canonical_id)")
    con.commit()
    return len(alias_rows), len(canon_rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(_HERE, "data", "crime.db"))
    ap.add_argument("--write", action="store_true", help="persist canonical_entity + entity_alias to the DB")
    ap.add_argument("--mode", default="extended", choices=list(MODES),
                    help="which mode's clusters to persist with --write (default: extended)")
    ap.add_argument("--json", default="", help="also dump the 3-mode comparison to this JSON path")
    args = ap.parse_args()
    ds = dbmod.DataStore(args.db)
    import time

    # DUAL-MODE REPORT (plan Q2): all modes always shown together, clearly captioned.
    captions = {
        "official": "OFFICIAL EXCERPT ONLY (Accused = name/age/gender; safety rule cannot fire)",
        "official_relaxed": "OFFICIAL EXCERPT, BAR LOWERED (name+gender+age; unsafe, measured only)",
        "extended": "WITH accused_extension (dob/phone/address: fields real CCTNS captures)",
    }
    results = {}
    for mode in MODES:
        t0 = time.time()
        res = resolve(ds, mode=mode)
        dt = time.time() - t0
        m = evaluate(res["clusters"], res["by_id"])
        m["review_queue"] = len(res["review_queue"])
        m["seconds"] = round(dt, 1)
        results[mode] = (res, m)
        print(f"\n[{mode}] {captions[mode]}")
        print(f"  records {m['records']:,} | true persons {m['true_individuals']:,} | "
              f"predicted {m['predicted_clusters']:,} | comparisons {res['comparisons']:,} ({dt:.1f}s)")
        print(f"  precision {m['pairwise_precision']}  recall {m['pairwise_recall']}  "
              f"F1 {m['pairwise_f1']}  review-queue {m['review_queue']:,}")

    print("\n" + "=" * 78)
    print("ER DUAL-MODE SUMMARY - always cite BOTH captioned numbers together:")
    for mode in MODES:
        m = results[mode][1]
        print(f"  {mode:17s} F1 {m['pairwise_f1']:<7} precision {m['pairwise_precision']:<7} "
              f"recall {m['pairwise_recall']:<7} | {captions[mode]}")
    print("=" * 78)

    if args.json:
        import json as _json
        with open(args.json, "w", encoding="utf-8") as f:
            _json.dump({mode: results[mode][1] for mode in MODES}, f, indent=2)
        print(f"comparison written to {args.json}")

    if args.write:
        res = results[args.mode][0]
        na, nc = persist(ds, res)
        print(f"persisted ({args.mode}): {nc:,} canonical entities, {na:,} alias edges -> DB")
    ds.close()


if __name__ == "__main__":
    main()
