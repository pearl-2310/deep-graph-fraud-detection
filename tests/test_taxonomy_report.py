
"""Tests for fraud taxonomy report generation."""

import json
import pickle

import networkx as nx
import pandas as pd

from fraudgraph.reporting.report import (
    DETECTION_RULES,
    build_taxonomy_report,
    generate_taxonomy_report,
    save_taxonomy_report,
)


def create_artifacts(directory):
    """Create a small synthetic graph artifact dataset."""
    directory.mkdir(parents=True, exist_ok=True)

    graph = nx.Graph()
    transfers = nx.DiGraph()

    # Circular ring cluster
    for node in ["a1", "a2", "a3"]:
        graph.add_node(node, kind="account")

    transfers.add_edges_from([
        ("a1", "a2"),
        ("a2", "a3"),
        ("a3", "a1"),
    ])

    # Mule hub cluster
    graph.add_node("hub", kind="account")

    for index in range(8):
        node = f"in_{index}"
        graph.add_node(node, kind="account")
        transfers.add_edge(node, "hub")

    for index in range(4):
        node = f"out_{index}"
        graph.add_node(node, kind="account")
        transfers.add_edge("hub", node)

    # Synthetic identity cluster
    graph.add_node("device_1", kind="device")

    for index in range(6):
        node = f"user_{index}"
        graph.add_node(node, kind="user")
        graph.add_edge(node, "device_1")

    # Suspicious but unclassified cluster
    for node in ["x1", "x2", "x3"]:
        graph.add_node(node, kind="account")

    transfers.add_edge("x1", "x2")

    # Include all transaction relationships in the undirected graph.
    graph.add_edges_from(transfers.edges())

    planted_ring = {
        "a1": "ring_1",
        "a2": "ring_1",
        "a3": "ring_1",
    }
    nx.set_node_attributes(graph, planted_ring, "ring_id")

    with (directory / "graph.pkl").open("wb") as file:
        pickle.dump(
            {
                "undirected": graph,
                "transfers": transfers,
            },
            file,
        )

    risk_rows = [
        {
            "id": node,
            "risk": 0.9 if node != "device_1" else 0.1,
        }
        for node in graph.nodes
    ]

    pd.DataFrame(risk_rows).to_csv(
        directory / "scores.csv",
        index=False,
    )

    # The cluster builder requires a valid cycles.json artifact.
    cycles = [
        {"nodes": ["a1", "a2", "a3"]},
    ]

    (directory / "cycles.json").write_text(
        json.dumps(cycles),
        encoding="utf-8",
    )


def test_report_contains_all_four_typologies(tmp_path):
    create_artifacts(tmp_path)

    report = build_taxonomy_report(
        tmp_path,
        threshold=0.5,
        min_size=3,
    )

    assert set(report["typologies"]) == {
        "CIRCULAR_RING",
        "MULE_HUB",
        "SYNTHETIC_CLUSTER",
        "UNCLASSIFIED",
    }

    assert set(report["summary"]["typology_counts"]) == set(
        report["typologies"]
    )


def test_report_contains_cluster_evidence(tmp_path):
    create_artifacts(tmp_path)

    report = build_taxonomy_report(
        tmp_path,
        threshold=0.5,
        min_size=3,
    )

    assert report["summary"]["total_clusters"] >= 1

    for cluster in report["clusters"]:
        assert cluster["cluster_id"]
        assert cluster["classification"] in report["typologies"]
        assert cluster["member_entities"]
        assert "mean_risk" in cluster
        assert "evidence" in cluster
        assert "detection_criteria" in cluster


def test_report_summary_counts_are_consistent(tmp_path):
    create_artifacts(tmp_path)

    report = build_taxonomy_report(
        tmp_path,
        threshold=0.5,
        min_size=3,
    )

    assert report["summary"]["total_clusters"] == len(
        report["clusters"]
    )

    assert sum(
        report["summary"]["typology_counts"].values()
    ) == report["summary"]["total_clusters"]


def test_report_has_methodology_and_limitations(tmp_path):
    create_artifacts(tmp_path)

    report = build_taxonomy_report(
        tmp_path,
        threshold=0.5,
    )

    assert report["methodology"]["classification_method"]
    assert "synthetic project data" in (
        report["methodology"]["limitations"]
    )


def test_report_can_be_saved_as_json(tmp_path):
    create_artifacts(tmp_path)

    output_path = tmp_path / "reports" / "taxonomy.json"

    report = generate_taxonomy_report(
        artifacts_dir=tmp_path,
        output_path=output_path,
        threshold=0.5,
    )

    assert output_path.is_file()

    loaded = json.loads(output_path.read_text(encoding="utf-8"))

    assert loaded["summary"] == report["summary"]


def test_save_report_creates_parent_directory(tmp_path):
    output_path = tmp_path / "nested" / "report.json"

    saved_path = save_taxonomy_report(
        {"summary": {"total_clusters": 0}},
        output_path,
    )

    assert saved_path.is_file()


def test_detection_rules_cover_all_typologies():
    assert set(DETECTION_RULES) == {
        "CIRCULAR_RING",
        "MULE_HUB",
        "SYNTHETIC_CLUSTER",
        "UNCLASSIFIED",
    }
