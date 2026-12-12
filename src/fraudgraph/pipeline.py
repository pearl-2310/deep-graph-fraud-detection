"""End-to-end pipeline:  python -m fraudgraph.pipeline [--stage all|generate|analyze|train|report] [--neo4j]

Artifacts are written to ./artifacts so the API and dashboard can load them without recomputing.
"""
from __future__ import annotations

import json
import pickle
import pandas as pd
from fraudgraph.analytics import communities, cycles, embeddings, metrics, ranking
from fraudgraph.config import settings
from fraudgraph.data import generate as gen
from fraudgraph.graph.build import build_property_graph, labels, transfer_digraph, undirected_simple
from fraudgraph.models import features as feats


def stage_generate():
    out = gen.save(gen.generate())
    print(f"[generate] wrote CSVs to {out}")


def stage_analyze(method: str = "louvain", to_neo4j: bool = False):
    A = settings.artifacts_dir
    A.mkdir(parents=True, exist_ok=True)
    tables = gen.load()
    if to_neo4j:
        from fraudgraph.graph.neo4j_loader import load_into_neo4j

        print("[neo4j]", load_into_neo4j(tables, wipe=True))

    g = build_property_graph(tables)
    u, d = undirected_simple(g), transfer_digraph(g)
    print(f"[graph] {g.number_of_nodes()} nodes, {g.number_of_edges()} edges")

    m = metrics.node_metrics(u)
    sp = metrics.shortest_path_summary(u)
    part = communities.detect(u, method)
    ct = communities.community_table(u, part)
    print(f"[communities] {len(ct)} communities via {method}; shortest-path summary: {sp}")

    emb = embeddings.node2vec(u)
    sanity = embeddings.embedding_sanity(emb, u)
    print(f"[embeddings] {emb.shape}  sanity={sanity}")

    cyc = cycles.all_cycles(d, part)
    n_cyc = cycles.cycle_participation(cyc, d.nodes)
    rt = cycles.round_trip_table(d)
    print(f"[cycles] {len(cyc)} time-feasible value-retaining cycles; {len(rt)} accounts with round-trip flow")

    lab = labels(g)
    seeds_fraud = [n for n, v in lab.items() if v == 1][:40]   # stand-in for 'confirmed investigator cases'
    seeds_good = [n for n, v in lab.items() if v == 0][:300]
    rank = ranking.risk_scores(u, seeds_fraud, seeds_good)

    F = feats.build_features(u, m, emb, part, ct, n_cyc, rt)
    pd.Series(part, name="community").to_frame().to_csv(A / "communities.csv", index_label="id")
    ct.to_csv(A / "community_table.csv", index=False)
    emb.to_csv(A / "embeddings.csv", index_label="id")
    F.to_csv(A / "features.csv", index_label="id")
    rank.to_csv(A / "ranking.csv", index_label="id")
    rt.to_csv(A / "round_trip.csv", index_label="account")
    (A / "cycles.json").write_text(json.dumps(cyc))
    (A / "graph_summary.json").write_text(json.dumps({"shortest_paths": sp, "embedding_sanity": sanity,
                                                       "n_cycles": len(cyc), "n_communities": len(ct)}, indent=2))
    with open(A / "graph.pkl", "wb") as f:
        pickle.dump({"undirected": u, "transfers": d}, f)
    print(f"[analyze] artifacts saved in {A}")
