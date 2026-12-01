
"""Tests for flagged-entity clustering and cluster artifact validation."""

import json
import pickle
from dataclasses import replace

import networkx as nx
import pandas as pd
import pytest

from fraudgraph.reporting import taxonomy
from fraudgraph.reporting.taxonomy import build_clusters


def create_cluster_artifacts(directory):
    """Create isolated synthetic artifacts for cluster tests."""
    directory.mkdir(parents=True, exist_ok=True)

    graph = nx.Graph()

    graph.add_nodes_from(
        [
            ("account_1", {"kind": "account", "ring_id": "ring_A"}),
            ("account_2", {"kind": "account", "ring_id": "ring_A"}),
            ("account_3", {"kind": "account", "ring_id": "ring_A"}),
        ]
    )
    graph.add_edges_from(
        [
            ("account_1", "account_2"),
            ("account_2", "account_3"),
        ]
    )

    graph.add_node("account_4", kind="account", ring_id="ring_B")
    graph.add_node("account_5", kind="account", ring_id="ring_B")
    graph.add_edge("account_4", "account_5")

    graph.add_node("account_6", kind="account")

    transfers = nx.DiGraph()
    transfers.add_edges_from(
        [
            ("account_1", "account_2"),
            ("account_2", "account_3"),
        ]
    )

    with (directory / "graph.pkl").open("wb") as file:
        pickle.dump(
            {
                "undirected": graph,
                "transfers": transfers,
            },
            file,
        )

    scores = pd.DataFrame(
        {"risk": [0.95, 0.90, 0.85, 0.80, 0.75, 0.20]},
        index=[
            "account_1",
            "account_2",
            "account_3",
            "account_4",
            "account_5",
            "account_6",
        ],
    )
    scores.index.name = "id"
    scores.to_csv(directory / "scores.csv")

    cycles = [
        {"nodes": ["account_1", "account_2", "account_3"]},
    ]
    (directory / "cycles.json").write_text(
        json.dumps(cycles),
        encoding="utf-8",
    )


def test_build_clusters_returns_connected_flagged_components(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    clusters = build_clusters(
        artifacts_dir,
        threshold=0.5,
        min_size=2,
    )

    assert len(clusters) == 2
    assert clusters[0]["members"] == [
        "account_1",
        "account_2",
        "account_3",
    ]
    assert clusters[1]["members"] == [
        "account_4",
        "account_5",
    ]
    assert clusters[0]["cluster_id"] == "C000"
    assert clusters[1]["cluster_id"] == "C001"


def test_build_clusters_excludes_entities_below_threshold(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    clusters = build_clusters(
        artifacts_dir,
        threshold=0.5,
        min_size=1,
    )

    members = {
        node
        for cluster in clusters
        for node in cluster["members"]
    }

    assert "account_6" not in members


def test_build_clusters_respects_minimum_cluster_size(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    clusters = build_clusters(
        artifacts_dir,
        threshold=0.5,
        min_size=3,
    )

    assert len(clusters) == 1
    assert len(clusters[0]["members"]) == 3


def test_build_clusters_calculates_mean_risk(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    clusters = build_clusters(
        artifacts_dir,
        threshold=0.5,
        min_size=2,
    )

    assert clusters[0]["mean_risk"] == pytest.approx(0.9)
    assert clusters[1]["mean_risk"] == pytest.approx(0.775)


def test_build_clusters_uses_default_configured_threshold(
    tmp_path,
    monkeypatch,
):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    monkeypatch.setattr(
        taxonomy,
        "settings",
        replace(taxonomy.settings, fraud_threshold=0.9),
    )

    clusters = build_clusters(
        artifacts_dir,
        min_size=1,
    )

    members = {
        node
        for cluster in clusters
        for node in cluster["members"]
    }

    assert members == {"account_1", "account_2"}


def test_build_clusters_uses_explicit_threshold(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    clusters = build_clusters(
        artifacts_dir,
        threshold=0.8,
        min_size=1,
    )

    members = {
        node
        for cluster in clusters
        for node in cluster["members"]
    }

    assert members == {
        "account_1",
        "account_2",
        "account_3",
        "account_4",
    }


def test_build_clusters_returns_empty_list_when_nothing_is_flagged(
    tmp_path,
):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    clusters = build_clusters(
        artifacts_dir,
        threshold=1.0,
        min_size=1,
    )

    assert clusters == []


@pytest.mark.parametrize(
    "threshold",
    [
        -0.1,
        1.1,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "0.5",
    ],
)
def test_build_clusters_rejects_invalid_threshold(
    tmp_path,
    threshold,
):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    with pytest.raises(ValueError, match="threshold"):
        build_clusters(artifacts_dir, threshold=threshold)


@pytest.mark.parametrize(
    "min_size",
    [0, -1, 1.5, True, "3"],
)
def test_build_clusters_rejects_invalid_minimum_size(
    tmp_path,
    min_size,
):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    with pytest.raises(ValueError, match="min_size"):
        build_clusters(artifacts_dir, min_size=min_size)


def test_build_clusters_rejects_missing_score_artifact(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)
    (artifacts_dir / "scores.csv").unlink()

    with pytest.raises(FileNotFoundError, match="Score artifact"):
        build_clusters(artifacts_dir)


def test_build_clusters_rejects_missing_cycle_artifact(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)
    (artifacts_dir / "cycles.json").unlink()

    with pytest.raises(FileNotFoundError, match="Cycle artifact"):
        build_clusters(artifacts_dir)


def test_build_clusters_rejects_missing_risk_column(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    scores = pd.DataFrame(
        {"probability": [0.8]},
        index=["account_1"],
    )
    scores.index.name = "id"
    scores.to_csv(artifacts_dir / "scores.csv")

    with pytest.raises(ValueError, match="risk"):
        build_clusters(artifacts_dir)


@pytest.mark.parametrize(
    "risk",
    [
        "invalid",
        float("nan"),
        float("inf"),
        -0.1,
        1.1,
    ],
)
def test_build_clusters_rejects_invalid_risk_scores(
    tmp_path,
    risk,
):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    scores = pd.DataFrame(
        {"risk": [risk]},
        index=["account_1"],
    )
    scores.index.name = "id"
    scores.to_csv(artifacts_dir / "scores.csv")

    with pytest.raises(ValueError, match="Risk scores"):
        build_clusters(artifacts_dir)


def test_build_clusters_rejects_unknown_score_entity(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    scores = pd.DataFrame(
        {"risk": [0.9]},
        index=["unknown_account"],
    )
    scores.index.name = "id"
    scores.to_csv(artifacts_dir / "scores.csv")

    with pytest.raises(ValueError, match="missing from the graph"):
        build_clusters(artifacts_dir)


def test_build_clusters_rejects_malformed_cycle_json(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    (artifacts_dir / "cycles.json").write_text(
        "{invalid json",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Unable to read cycle artifact"):
        build_clusters(artifacts_dir)


@pytest.mark.parametrize(
    "cycles",
    [
        {},
        ["invalid cycle"],
        [{"accounts": ["account_1"]}],
        [{"nodes": ["account_1", 123]}],
    ],
)
def test_build_clusters_rejects_invalid_cycle_structure(
    tmp_path,
    cycles,
):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    (artifacts_dir / "cycles.json").write_text(
        json.dumps(cycles),
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="Cycle artifact|Cycle at index",
    ):
        build_clusters(artifacts_dir)


def test_build_clusters_includes_synthetic_ground_truth_as_metadata(
    tmp_path,
):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    clusters = build_clusters(
        artifacts_dir,
        threshold=0.5,
        min_size=3,
    )

    assert clusters[0]["planted_ring"] == "ring_A"


def test_build_clusters_assigns_deterministic_cluster_ids(tmp_path):
    artifacts_dir = tmp_path / "artifacts"
    create_cluster_artifacts(artifacts_dir)

    first_result = build_clusters(
        artifacts_dir,
        threshold=0.5,
        min_size=2,
    )
    second_result = build_clusters(
        artifacts_dir,
        threshold=0.5,
        min_size=2,
    )

    assert first_result == second_result
