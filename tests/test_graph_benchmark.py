import json

import pytest

from fraudgraph.graph.mapping import build_graph_mapping
from fraudgraph.graph.benchmark import run_loader_benchmark


SAMPLE_DIR = "data/samples/sample_v1"


class CountingGraphAdapter:
    def __init__(self):
        self.node_records = 0
        self.relationship_records = 0
        self.node_batches = 0
        self.relationship_batches = 0

    def write_nodes(self, label, nodes):
        self.node_records += len(nodes)
        self.node_batches += 1

    def write_relationships(self, relationships):
        self.relationship_records += len(relationships)
        self.relationship_batches += 1


def get_mapping():
    return build_graph_mapping(SAMPLE_DIR)


def test_benchmark_runs_all_batch_sizes():
    report = run_loader_benchmark(
        mapping=get_mapping(),
        adapter_factory=CountingGraphAdapter,
        batch_sizes=(100, 500, 1000),
        repeats=3,
        adapter_name="counting_mock",
    )

    assert len(report.runs) == 9
    assert len(report.batch_summaries) == 3

    assert report.total_nodes == 3760
    assert report.total_relationships == 7958

    assert all(run.successful for run in report.runs)


def test_benchmark_summary_counts():
    report = run_loader_benchmark(
        get_mapping(),
        CountingGraphAdapter,
        batch_sizes=(500,),
        repeats=2,
    )

    summary = report.batch_summaries[0]

    assert summary.batch_size == 500
    assert summary.run_count == 2
    assert summary.successful_runs == 2
    assert summary.failed_runs == 0


def test_benchmark_records_complete_loading():
    report = run_loader_benchmark(
        get_mapping(),
        CountingGraphAdapter,
        batch_sizes=(1000,),
        repeats=1,
    )

    run = report.runs[0]

    assert run.total_nodes == 3760
    assert run.loaded_nodes == 3760
    assert run.failed_nodes == 0

    assert run.total_relationships == 7958
    assert run.loaded_relationships == 7958
    assert run.failed_relationships == 0


def test_benchmark_throughput_is_nonnegative():
    report = run_loader_benchmark(
        get_mapping(),
        CountingGraphAdapter,
        batch_sizes=(500,),
        repeats=2,
    )

    for run in report.runs:
        assert run.elapsed_seconds >= 0
        assert run.records_per_second >= 0

    summary = report.batch_summaries[0]

    assert summary.median_elapsed_seconds >= 0
    assert summary.median_records_per_second >= 0


def test_benchmark_creates_fresh_adapter_for_each_run():
    created_adapters = []

    def adapter_factory():
        adapter = CountingGraphAdapter()
        created_adapters.append(adapter)
        return adapter

    report = run_loader_benchmark(
        get_mapping(),
        adapter_factory,
        batch_sizes=(100, 500),
        repeats=2,
    )

    assert len(created_adapters) == 4
    assert len(report.runs) == 4


def test_benchmark_json_export(tmp_path):
    report = run_loader_benchmark(
        get_mapping(),
        CountingGraphAdapter,
        batch_sizes=(500, 1000),
        repeats=1,
    )

    output_path = tmp_path / "reports" / "benchmark.json"
    saved_path = report.write_json(output_path)

    assert saved_path.is_file()

    data = json.loads(
        saved_path.read_text(encoding="utf-8")
    )

    assert data["benchmark_type"] == (
        "graph_loader_batch_benchmark"
    )
    assert data["adapter_name"] == "mock"
    assert data["repeats"] == 1
    assert len(data["runs"]) == 2
    assert len(data["batch_summaries"]) == 2


@pytest.mark.parametrize(
    "batch_sizes",
    [(), (0,), (-1,), (1.5,), (True,), (100, 100)],
)
def test_invalid_batch_sizes_are_rejected(batch_sizes):
    with pytest.raises(ValueError):
        run_loader_benchmark(
            get_mapping(),
            CountingGraphAdapter,
            batch_sizes=batch_sizes,
        )


@pytest.mark.parametrize(
    "repeats",
    [0, -1, 1.5, True],
)
def test_invalid_repeats_are_rejected(repeats):
    with pytest.raises(ValueError, match="repeats"):
        run_loader_benchmark(
            get_mapping(),
            CountingGraphAdapter,
            repeats=repeats,
        )


def test_invalid_adapter_factory_is_rejected():
    with pytest.raises(ValueError, match="adapter_factory"):
        run_loader_benchmark(
            get_mapping(),
            adapter_factory=None,
        )


def test_invalid_adapter_name_is_rejected():
    with pytest.raises(ValueError, match="adapter_name"):
        run_loader_benchmark(
            get_mapping(),
            CountingGraphAdapter,
            adapter_name=" ",
        )
