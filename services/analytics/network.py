"""
network.py — criminal link / network analysis (PS2 "Criminological Network & Link Analysis").

Builds a graph from link_edge (co_accused / shared_phone / co_location / kinship), ranks key
players by centrality, detects communities (gangs), and extracts an ego-network around a person
for the Cytoscape.js visualization. Validates against the planted gang kingpin.

networkx for graph algorithms; eigenvector via numpy; betweenness sampled (k) for scale.
"""
from __future__ import annotations
import argparse
import json
import os
from collections import defaultdict
from typing import Dict, List, Optional

import networkx as nx

import db as dbmod

_HERE = os.path.dirname(__file__)

# edge-type weights: which relationship implies a stronger tie (shared_phone is corroborating)
_TYPE_W = {"co_accused": 1.0, "kinship": 1.0, "co_location": 0.4, "shared_phone": 0.6}


def build_graph(ds: "dbmod.DataStore") -> nx.Graph:
    g = nx.Graph()
    for e in ds.query("SELECT src_canonical_id, dst_canonical_id, edge_type, weight, "
                      "evidence_fir_ids FROM link_edge"):
        a, b = e["src_canonical_id"], e["dst_canonical_id"]
        w = float(e["weight"] or 1) * _TYPE_W.get(e["edge_type"], 0.5)
        if g.has_edge(a, b):
            g[a][b]["weight"] += w
            g[a][b]["types"].add(e["edge_type"])
        else:
            g.add_edge(a, b, weight=w, types={e["edge_type"]})
    return g


def key_players(g: nx.Graph, top_n: int = 10, betweenness_k: int = 400) -> List[Dict]:
    wdeg = {n: sum(d["weight"] for _, _, d in g.edges(n, data=True)) for n in g}
    deg = dict(g.degree())
    try:
        eig = nx.eigenvector_centrality_numpy(g, weight="weight")
    except Exception:
        eig = {n: 0.0 for n in g}
    k = min(betweenness_k, g.number_of_nodes())
    btw = nx.betweenness_centrality(g, k=k, weight="weight", seed=42) if k > 2 else {n: 0 for n in g}
    ranked = sorted(g.nodes(), key=lambda n: (wdeg[n], eig.get(n, 0)), reverse=True)[:top_n]
    return [{"id": n, "degree": deg[n], "weighted_degree": round(wdeg[n], 2),
             "eigenvector": round(eig.get(n, 0), 4), "betweenness": round(btw.get(n, 0), 4)}
            for n in ranked]


def communities(g: nx.Graph, min_size: int = 4) -> List[List[str]]:
    """Gang/community detection via label propagation (fast, no extra deps)."""
    from networkx.algorithms.community import asyn_lpa_communities
    comms = asyn_lpa_communities(g, weight="weight", seed=42)
    out = [sorted(c) for c in comms if len(c) >= min_size]
    out.sort(key=len, reverse=True)
    return out


def ego_network(g: nx.Graph, center: str, radius: int = 1, max_nodes: int = 60) -> Dict:
    if center not in g:
        return {"center": center, "nodes": [], "edges": [], "found": False}
    ego = nx.ego_graph(g, center, radius=radius)
    if ego.number_of_nodes() > max_nodes:   # keep the densest neighborhood for a legible graph
        keep = sorted(ego.nodes(), key=lambda n: ego.degree(n, weight="weight"), reverse=True)[:max_nodes]
        keep = set(keep) | {center}
        ego = ego.subgraph(keep)
    nodes = [{"id": n, "is_center": n == center,
              "degree": ego.degree(n)} for n in ego.nodes()]
    edges = [{"source": u, "target": v, "weight": round(d["weight"], 2),
              "types": sorted(d["types"])} for u, v, d in ego.edges(data=True)]
    return {"center": center, "radius": radius, "found": True,
            "nodes": nodes, "edges": edges,
            "n_nodes": len(nodes), "n_edges": len(edges)}


def summarize(ds: "dbmod.DataStore") -> Dict:
    g = build_graph(ds)
    comps = list(nx.connected_components(g))
    return {"nodes": g.number_of_nodes(), "edges": g.number_of_edges(),
            "components": len(comps), "largest_component": max((len(c) for c in comps), default=0),
            "key_players": key_players(g, 10), "graph": g}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(_HERE, "data", "crime.db"))
    ap.add_argument("--kingpin", default="TID002251", help="planted gang kingpin to validate (seed-42 60k run)")
    args = ap.parse_args()
    ds = dbmod.DataStore(args.db)
    import time
    t0 = time.time()
    g = build_graph(ds)
    kp = key_players(g, 15)
    dt = time.time() - t0
    print(f"Graph: {g.number_of_nodes():,} nodes, {g.number_of_edges():,} edges  ({dt:.1f}s)")
    print("Top key players (weighted degree):")
    rank_of = None
    for i, p in enumerate(kp, 1):
        flag = "  <== planted kingpin" if p["id"] == args.kingpin else ""
        if p["id"] == args.kingpin:
            rank_of = i
        print(f"  {i:2d}. {p['id']}  wdeg={p['weighted_degree']:<6} "
              f"deg={p['degree']:<3} eig={p['eigenvector']:<6} btw={p['betweenness']}{flag}")
    print(f"\nPlanted kingpin {args.kingpin} rank in top-15: "
          f"{rank_of if rank_of else 'NOT in top 15'}")
    comms = communities(g)
    print(f"Communities (>=4 members): {len(comms)}; largest = {len(comms[0]) if comms else 0}")
    ego = ego_network(g, args.kingpin, radius=1)
    print(f"Kingpin ego-network: {ego['n_nodes']} nodes, {ego['n_edges']} edges")
    ds.close()


if __name__ == "__main__":
    main()
