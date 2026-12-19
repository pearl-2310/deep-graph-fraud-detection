
"""End-to-end pipeline.

Run:
    python -m fraudgraph.pipeline --stage all
    python -m fraudgraph.pipeline --stage analyze
    python -m fraudgraph.pipeline --stage all --neo4j

Artifacts are written to ./artifacts.
Fraud taxonomy reports are written to ./reports.
"""

from __future__ import annotations

import argparse
import json
import pickle

import pandas as pd

from fraudgraph.analytics import (
    communities,
    cycles,
    embeddings,
    metrics,
    ranking,
)
from fraudgraph.config import settings
from fraudgraph.data import generate as gen
from fraudgraph.graph.build import (
    build_property_graph,
    labels,
    transfer_digraph,
    undirected_simple,
)
from fraudgraph.models import features as feats
from fraudgraph.models import train as trainer
from fraudgraph.reporting.report import generate_taxonomy_report


def stage_generate():
    """Generate synthetic transaction data."""
    out = gen.save(gen.generate())
    print(f"[generate] wrote CSVs to {out}")


def stage_analyze(method: str = "louvain", to_neo4j: bool = False):
    """Build the graph and generate graph-analysis artifacts."""
    A = settings.artifacts_dir
    A.mkdir(parents=True, exist_ok=True)

    tables = gen.load()

    if to_neo4j:
        from fraudgraph.graph.neo4j_loader import load_into_neo4j

        print("[neo4j]", load_into_neo4j(tables, wipe=True))

    g = build_property_graph(tables)
    u = undirected_simple(g)
    d = transfer_digraph(g)

    print(
        f"[graph] {g.number_of_nodes()} nodes, "
        f"{g.number_of_edges()} edges"
    )

    m = metrics.node_metrics(u)
    sp = metrics.shortest_path_summary(u)

    part = communities.detect(u, method)
    ct = communities.community_table(u, part)

    print(
        f"[communities] {len(ct)} communities via {method}; "
        f"shortest-path summary: {sp}"
    )

    emb = embeddings.node2vec(u)
    sanity = embeddings.embedding_sanity(emb, u)

    print(f"[embeddings] {emb.shape} sanity={sanity}")

    cyc = cycles.all_cycles(d, part)
    n_cyc = cycles.cycle_participation(cyc, d.nodes)
    rt = cycles.round_trip_table(d)

    print(
        f"[cycles] {len(cyc)} time-feasible value-retaining cycles; "
        f"{len(rt)} accounts with round-trip flow"
    )

    lab = labels(g)

    seeds_fraud = [
        n for n, value in lab.items() if value == 1
    ][:40]

    seeds_good = [
        n for n, value in lab.items() if value == 0
    ][:300]

    rank = ranking.risk_scores(
        u,
        seeds_fraud,
        seeds_good,
    )

    F = feats.build_features(
        u,
        m,
        emb,
        part,
        ct,
        n_cyc,
        rt,
    )

    pd.Series(
        part,
        name="community",
    ).to_frame().to_csv(
        A / "communities.csv",
        index_label="id",
    )

    ct.to_csv(A / "community_table.csv", index=False)
    emb.to_csv(A / "embeddings.csv", index_label="id")
    F.to_csv(A / "features.csv", index_label="id")
    rank.to_csv(A / "ranking.csv", index_label="id")
    rt.to_csv(A / "round_trip.csv", index_label="account")

    (A / "cycles.json").write_text(
        json.dumps(cyc),
        encoding="utf-8",
    )

    graph_summary = {
        "shortest_paths": sp,
        "embedding_sanity": sanity,
        "n_cycles": len(cyc),
        "n_communities": len(ct),
    }

    (A / "graph_summary.json").write_text(
        json.dumps(graph_summary, indent=2),
        encoding="utf-8",
    )

    with open(A / "graph.pkl", "wb") as file:
        pickle.dump(
            {
                "undirected": u,
                "transfers": d,
            },
            file,
        )

    print(f"[analyze] artifacts saved in {A}")


def stage_train():
    """Train the fraud model and generate entity risk scores."""
    A = settings.artifacts_dir

    g = build_property_graph(gen.load())

    F = pd.read_csv(
        A / "features.csv",
        index_col="id",
    )

    y = pd.Series({
        n: int(g.nodes[n]["is_fraud"])
        for n in F.index
    })

    ring = pd.Series({
        n: g.nodes[n]["ring_id"]
        for n in F.index
    })

    res = trainer.train(F, y, ring)

    res["scores"].to_csv(
        A / "scores.csv",
        index_label="id",
    )

    for name, result in res["results"]["ablation"].items():
        print(
            f"[train] {name:24s} "
            f"ROC-AUC={result['roc_auc']:.3f}"
            f"+-{result['roc_auc_std']:.3f} "
            f"PR-AUC={result['pr_auc']:.3f}"
            f"+-{result['pr_auc_std']:.3f} "
            f"P={result['precision']:.2f} "
            f"R={result['recall']:.2f}"
            f"+-{result['recall_std']:.2f}"
        )

    print(
        f"[train] algorithm={res['results']['algorithm']}, "
        f"{res['results']['n_splits']} ring-held-out splits"
    )


def stage_report():
    """Generate the investigator-friendly fraud taxonomy report."""
    A = settings.artifacts_dir
    R = settings.reports_dir

    R.mkdir(parents=True, exist_ok=True)

    output_path = R / "fraud_taxonomy_report.json"

    report = generate_taxonomy_report(
        artifacts_dir=A,
        output_path=output_path,
    )

    summary = report["summary"]

    print("[report] Fraud taxonomy report generated")
    print(f"[report] Total clusters: {summary['total_clusters']}")
    print(
        "[report] Classified clusters: "
        f"{summary['total_classified_clusters']}"
    )
    print(
        "[report] Unclassified clusters: "
        f"{summary['unclassified_clusters']}"
    )
    print(f"[report] Saved to {output_path}")


def main():
    """Run the requested pipeline stage."""
    parser = argparse.ArgumentParser(
        description="Deep Graph Fraud Detection Pipeline"
    )

    parser.add_argument(
        "--stage",
        choices=["all", "generate", "analyze", "train", "report"],
        default="all",
        help="Pipeline stage to execute",
    )

    parser.add_argument(
        "--neo4j",
        action="store_true",
        help="Load graph data into Neo4j during analysis",
    )

    args = parser.parse_args()

    if args.stage == "generate":
        stage_generate()

    elif args.stage == "analyze":
        stage_analyze(to_neo4j=args.neo4j)

    elif args.stage == "train":
        stage_train()

    elif args.stage == "report":
        stage_report()

    elif args.stage == "all":
        stage_generate()
        stage_analyze(to_neo4j=args.neo4j)
        stage_train()
        stage_report()

    print("[pipeline] Execution completed.")


if __name__ == "__main__":
    main()
