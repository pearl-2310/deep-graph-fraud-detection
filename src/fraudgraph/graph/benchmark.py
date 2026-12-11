import json
import time

from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median
from typing import Callable, Sequence

from fraudgraph.graph.mapping import GraphMapping
from fraudgraph.graph.loader import (
    GraphAdapter,
    load_graph_mapping,
)


@dataclass(frozen=True)
class BenchmarkRun:
    batch_size: int
    run_number: int

    elapsed_seconds: float

    total_nodes: int
    loaded_nodes: int
    failed_nodes: int
    skipped_nodes: int

    total_relationships: int
    loaded_relationships: int
    failed_relationships: int
    skipped_relationships: int

    batches_attempted: int
    batches_succeeded: int
    batches_failed: int
    retries_attempted: int

    records_per_second: float
    successful: bool
    failures: tuple[str, ...]


@dataclass(frozen=True)
class BatchBenchmarkSummary:
    batch_size: int
    run_count: int
    successful_runs: int
    failed_runs: int

    median_elapsed_seconds: float
    minimum_elapsed_seconds: float
    maximum_elapsed_seconds: float

    median_records_per_second: float


@dataclass(frozen=True)
class BenchmarkReport:
    adapter_name: str
    repeats: int

    total_nodes: int
    total_relationships: int

    runs: tuple[BenchmarkRun, ...]
    batch_summaries: tuple[BatchBenchmarkSummary, ...]

    def to_dict(self) -> dict:
        return {
            "benchmark_type": "graph_loader_batch_benchmark",
            "adapter_name": self.adapter_name,
            "repeats": self.repeats,
            "dataset": {
                "total_nodes": self.total_nodes,
                "total_relationships": self.total_relationships,
            },
            "batch_summaries": [
                asdict(summary)
                for summary in self.batch_summaries
            ],
            "runs": [
                asdict(run)
                for run in self.runs
            ],
        }

    def write_json(self, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        path.write_text(
            json.dumps(
                self.to_dict(),
                indent=2,
                ensure_ascii=False,
            ) + "\n",
            encoding="utf-8",
        )

        return path


def run_loader_benchmark(
    mapping: GraphMapping,
    adapter_factory: Callable[[], GraphAdapter],
    batch_sizes: Sequence[int] = (100, 500, 1000),
    repeats: int = 3,
    adapter_name: str = "mock",
    max_retries: int = 0,
) -> BenchmarkReport:
    """
    Compare graph loader performance across batch sizes.

    A fresh adapter is created for every run.

    Benchmark timing includes graph validation and adapter calls.
    Throughput measures successfully loaded records per second.

    This function does not connect to a database by itself.
    """

    if not callable(adapter_factory):
        raise ValueError("adapter_factory must be callable")

    if (
        isinstance(repeats, bool)
        or not isinstance(repeats, int)
        or repeats <= 0
    ):
        raise ValueError("repeats must be a positive integer")

    if (
        isinstance(max_retries, bool)
        or not isinstance(max_retries, int)
        or max_retries < 0
    ):
        raise ValueError(
            "max_retries must be a non-negative integer"
        )

    if not isinstance(adapter_name, str) or not adapter_name.strip():
        raise ValueError("adapter_name must be a non-empty string")

    sizes = tuple(batch_sizes)

    if not sizes:
        raise ValueError("At least one batch size is required")

    for size in sizes:
        if (
            isinstance(size, bool)
            or not isinstance(size, int)
            or size <= 0
        ):
            raise ValueError(
                "Every batch size must be a positive integer"
            )

    if len(set(sizes)) != len(sizes):
        raise ValueError("Batch sizes must be unique")

    total_nodes = sum(
        len(records)
        for records in mapping.nodes.values()
    )
    total_relationships = len(mapping.relationships)

    results = []

    for batch_size in sizes:

        for run_number in range(1, repeats + 1):

            adapter = adapter_factory()

            start_time = time.perf_counter()

            summary = load_graph_mapping(
                mapping=mapping,
                adapter=adapter,
                batch_size=batch_size,
                continue_on_error=True,
                max_retries=max_retries,
                retry_delay=0,
            )

            elapsed = time.perf_counter() - start_time

            loaded_records = (
                summary.loaded_nodes
                + summary.loaded_relationships
            )

            records_per_second = (
                loaded_records / elapsed
                if elapsed > 0
                else 0.0
            )

            failure_messages = tuple(
                (
                    f"{failure.phase}: batch "
                    f"{failure.batch_number}: "
                    f"{failure.error_type}: {failure.message}"
                )
                for failure in summary.failures
            )

            results.append(
                BenchmarkRun(
                    batch_size=batch_size,
                    run_number=run_number,
                    elapsed_seconds=elapsed,
                    total_nodes=summary.total_nodes,
                    loaded_nodes=summary.loaded_nodes,
                    failed_nodes=summary.failed_nodes,
                    skipped_nodes=summary.skipped_nodes,
                    total_relationships=summary.total_relationships,
                    loaded_relationships=summary.loaded_relationships,
                    failed_relationships=summary.failed_relationships,
                    skipped_relationships=summary.skipped_relationships,
                    batches_attempted=summary.batches_attempted,
                    batches_succeeded=summary.batches_succeeded,
                    batches_failed=summary.batches_failed,
                    retries_attempted=summary.retries_attempted,
                    records_per_second=records_per_second,
                    successful=summary.successful,
                    failures=failure_messages,
                )
            )

    # Calculate aggregate metrics for every tested batch size.
    batch_summaries = []

    for batch_size in sizes:

        group = [
            result
            for result in results
            if result.batch_size == batch_size
        ]

        successful_runs = [
            result
            for result in group
            if result.successful
        ]

        durations = [
            result.elapsed_seconds
            for result in group
        ]

        throughputs = [
            result.records_per_second
            for result in successful_runs
        ]

        batch_summaries.append(
            BatchBenchmarkSummary(
                batch_size=batch_size,
                run_count=len(group),
                successful_runs=len(successful_runs),
                failed_runs=len(group) - len(successful_runs),
                median_elapsed_seconds=median(durations),
                minimum_elapsed_seconds=min(durations),
                maximum_elapsed_seconds=max(durations),
                median_records_per_second=(
                    median(throughputs)
                    if throughputs
                    else 0.0
                ),
            )
        )

    return BenchmarkReport(
        adapter_name=adapter_name,
        repeats=repeats,
        total_nodes=total_nodes,
        total_relationships=total_relationships,
        runs=tuple(results),
        batch_summaries=tuple(batch_summaries),
    )
