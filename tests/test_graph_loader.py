
import json
import logging

import pytest

from fraudgraph.graph.mapping import (
    GraphMapping,
    build_graph_mapping,
)
from fraudgraph.graph.loader import load_graph_mapping


SAMPLE_DIR = "data/samples/sample_v1"


class MockGraphAdapter:
    def __init__(
        self,
        fail_node_labels=None,
        fail_relationship_calls=None,
    ):
        self.fail_node_labels = set(fail_node_labels or ())
        self.fail_relationship_calls = set(
            fail_relationship_calls or ()
        )

        self.node_batches = []
        self.relationship_batches = []
        self.events = []
        self.relationship_attempts = 0

    def write_nodes(self, label, nodes):
        self.events.append(("nodes", label, len(nodes)))

        if label in self.fail_node_labels:
            raise RuntimeError(
                f"Simulated failure for {label}"
            )

        self.node_batches.append((label, tuple(nodes)))

    def write_relationships(self, relationships):
        self.relationship_attempts += 1
        batch = tuple(relationships)

        self.events.append(
            ("relationships", "relationships", len(batch))
        )

        if (
            self.relationship_attempts
            in self.fail_relationship_calls
        ):
            raise RuntimeError(
                "Simulated relationship failure"
            )

        self.relationship_batches.append(batch)


def get_mapping():
    return build_graph_mapping(SAMPLE_DIR)


# ---------------------------------------------------------
# Existing loader tests
# ---------------------------------------------------------

def test_successful_batch_loading():
    mapping = get_mapping()
    adapter = MockGraphAdapter()

    summary = load_graph_mapping(
        mapping,
        adapter,
        batch_size=1000,
        retry_delay=0,
    )

    assert summary.successful
    assert summary.total_nodes == 3760
    assert summary.loaded_nodes == 3760
    assert summary.total_relationships == 7958
    assert summary.loaded_relationships == 7958
    assert summary.total_failed == 0
    assert summary.total_skipped == 0
    assert summary.retries_attempted == 0

    phases = [event[0] for event in adapter.events]

    last_node = max(
        i for i, phase in enumerate(phases)
        if phase == "nodes"
    )
    first_relationship = min(
        i for i, phase in enumerate(phases)
        if phase == "relationships"
    )

    assert last_node < first_relationship


def test_node_failure_prevents_relationship_loading():
    mapping = get_mapping()
    adapter = MockGraphAdapter(
        fail_node_labels={"Account"}
    )

    summary = load_graph_mapping(
        mapping,
        adapter,
        batch_size=500,
        continue_on_error=True,
        retry_delay=0,
    )

    assert summary.failed_nodes == 700
    assert summary.loaded_nodes == 3060
    assert summary.loaded_relationships == 0
    assert summary.skipped_relationships == 7958
    assert summary.failed_relationships == 0
    assert adapter.relationship_attempts == 0
    assert summary.retries_attempted == 4
    assert not summary.successful


def test_stop_on_first_node_failure():
    mapping = get_mapping()
    adapter = MockGraphAdapter(
        fail_node_labels={"Identity"}
    )

    summary = load_graph_mapping(
        mapping,
        adapter,
        batch_size=500,
        continue_on_error=False,
        retry_delay=0,
    )

    assert summary.loaded_nodes == 500
    assert summary.failed_nodes == 500
    assert summary.skipped_nodes == 2760
    assert summary.skipped_relationships == 7958
    assert summary.stopped_early
    assert summary.retries_attempted == 2
    assert adapter.relationship_attempts == 0


def test_transient_relationship_failure_recovers(caplog):
    mapping = get_mapping()

    adapter = MockGraphAdapter(
        fail_relationship_calls={2}
    )

    summary = load_graph_mapping(
        mapping,
        adapter,
        batch_size=2000,
        retry_delay=0,
        max_retries=2,
    )

    assert summary.successful
    assert summary.loaded_relationships == 7958
    assert summary.failed_relationships == 0
    assert summary.retries_attempted == 1
    assert summary.batches_failed == 0

    assert any(
        getattr(record, "event", None)
        == "graph_batch_retry_scheduled"
        for record in caplog.records
    )


def test_permanent_relationship_failure_is_recorded():
    mapping = get_mapping()

    adapter = MockGraphAdapter(
        fail_relationship_calls={2, 3, 4}
    )

    summary = load_graph_mapping(
        mapping,
        adapter,
        batch_size=2000,
        continue_on_error=True,
        max_retries=2,
        retry_delay=0,
    )

    assert summary.loaded_nodes == 3760
    assert summary.failed_nodes == 0
    assert summary.failed_relationships == 2000
    assert summary.loaded_relationships == 5958
    assert summary.batches_failed == 1
    assert summary.retries_attempted == 2
    assert len(summary.failures) == 1

    failure = summary.failures[0]

    assert failure.phase == "relationships"
    assert failure.attempts == 3
    assert failure.error_type == "RuntimeError"


@pytest.mark.parametrize(
    "batch_size",
    [0, -1, 1.5, True],
)
def test_invalid_batch_size_is_rejected(batch_size):
    adapter = MockGraphAdapter()

    with pytest.raises(ValueError, match="batch_size"):
        load_graph_mapping(
            get_mapping(),
            adapter,
            batch_size=batch_size,
        )

    assert adapter.events == []


def test_invalid_graph_is_rejected_before_loading():
    mapping = get_mapping()
    adapter = MockGraphAdapter()

    nodes = dict(mapping.nodes)
    del nodes["Provider"]

    invalid_mapping = GraphMapping(
        nodes=nodes,
        relationships=mapping.relationships,
    )

    with pytest.raises(ValueError, match="failed validation"):
        load_graph_mapping(
            invalid_mapping,
            adapter,
        )

    assert adapter.events == []


def test_invalid_continue_on_error_is_rejected():
    adapter = MockGraphAdapter()

    with pytest.raises(ValueError, match="continue_on_error"):
        load_graph_mapping(
            get_mapping(),
            adapter,
            continue_on_error="yes",
        )

    assert adapter.events == []


@pytest.mark.parametrize(
    "max_retries",
    [-1, 1.5, True],
)
def test_invalid_max_retries_is_rejected(max_retries):
    adapter = MockGraphAdapter()

    with pytest.raises(ValueError, match="max_retries"):
        load_graph_mapping(
            get_mapping(),
            adapter,
            max_retries=max_retries,
        )

    assert adapter.events == []


@pytest.mark.parametrize(
    "retry_delay",
    [-0.1, float("inf"), float("nan")],
)
def test_invalid_retry_delay_is_rejected(retry_delay):
    adapter = MockGraphAdapter()

    with pytest.raises(ValueError, match="retry_delay"):
        load_graph_mapping(
            get_mapping(),
            adapter,
            retry_delay=retry_delay,
        )

    assert adapter.events == []


# ---------------------------------------------------------
# Execution report and structured logging tests
# ---------------------------------------------------------

def test_execution_summary_contains_timing_and_counts():
    adapter = MockGraphAdapter()

    summary = load_graph_mapping(
        get_mapping(),
        adapter,
        batch_size=2000,
        retry_delay=0,
    )

    data = summary.to_dict()

    assert summary.successful
    assert data["status"] == "PASS"

    assert data["summary"]["total_loaded"] == 11718
    assert data["summary"]["total_failed"] == 0
    assert data["summary"]["total_skipped"] == 0

    assert data["nodes"]["loaded"] == 3760
    assert data["relationships"]["loaded"] == 7958

    assert data["timing"]["started_at"]
    assert data["timing"]["finished_at"]
    assert data["timing"]["duration_seconds"] >= 0


def test_execution_summary_json_export(tmp_path):
    summary = load_graph_mapping(
        get_mapping(),
        MockGraphAdapter(),
        batch_size=5000,
        retry_delay=0,
    )

    output_path = (
        tmp_path / "reports" / "loader_report.json"
    )

    saved_path = summary.write_json(output_path)

    assert saved_path.is_file()

    report = json.loads(
        saved_path.read_text(encoding="utf-8")
    )

    assert report["status"] == "PASS"
    assert report["summary"]["total_loaded"] == 11718
    assert report["nodes"]["total"] == 3760
    assert report["relationships"]["total"] == 7958
    assert report["failures"] == []


def test_structured_batch_logging(caplog):
    caplog.set_level(
        logging.INFO,
        logger="fraudgraph.graph.loader",
    )

    summary = load_graph_mapping(
        get_mapping(),
        MockGraphAdapter(),
        batch_size=5000,
        retry_delay=0,
    )

    events = {
        getattr(record, "event", None)
        for record in caplog.records
    }

    assert summary.successful
    assert "graph_load_started" in events
    assert "graph_batch_started" in events
    assert "graph_batch_succeeded" in events
    assert "graph_load_finished" in events


def test_retry_event_is_logged(caplog):
    adapter = MockGraphAdapter(
        fail_relationship_calls={1}
    )

    caplog.set_level(
        logging.WARNING,
        logger="fraudgraph.graph.loader",
    )

    summary = load_graph_mapping(
        get_mapping(),
        adapter,
        batch_size=5000,
        max_retries=2,
        retry_delay=0,
    )

    events = {
        getattr(record, "event", None)
        for record in caplog.records
    }

    assert summary.successful
    assert summary.retries_attempted == 1
    assert "graph_batch_retry_scheduled" in events
