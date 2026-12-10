
import json
import logging
import time

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from math import isfinite
from numbers import Real
from pathlib import Path
from typing import Callable, Protocol, Sequence

from fraudgraph.graph.mapping import (
    GraphMapping,
    GraphNode,
    GraphRelationship,
)
from fraudgraph.graph.validation import validate_graph_mapping


logger = logging.getLogger(__name__)


class GraphAdapter(Protocol):
    """Interface for database-specific graph adapters."""

    def write_nodes(
        self,
        label: str,
        nodes: Sequence[GraphNode],
    ) -> None:
        """Atomically and idempotently write a node batch."""
        ...

    def write_relationships(
        self,
        relationships: Sequence[GraphRelationship],
    ) -> None:
        """Atomically and idempotently write a relationship batch."""
        ...


@dataclass(frozen=True)
class BatchFailure:
    phase: str
    target: str
    batch_number: int
    record_count: int
    attempts: int
    error_type: str
    message: str


@dataclass(frozen=True)
class LoadSummary:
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
    failures: tuple[BatchFailure, ...]
    stopped_early: bool

    started_at: str
    finished_at: str
    duration_seconds: float

    @property
    def successful(self) -> bool:
        return (
            self.failed_nodes == 0
            and self.failed_relationships == 0
            and self.skipped_nodes == 0
            and self.skipped_relationships == 0
        )

    @property
    def status(self) -> str:
        return "PASS" if self.successful else "FAIL"

    @property
    def total_loaded(self) -> int:
        return self.loaded_nodes + self.loaded_relationships

    @property
    def total_failed(self) -> int:
        return self.failed_nodes + self.failed_relationships

    @property
    def total_skipped(self) -> int:
        return self.skipped_nodes + self.skipped_relationships

    def to_dict(self) -> dict:
        """Convert the execution summary into JSON-compatible data."""

        return {
            "status": self.status,
            "timing": {
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "duration_seconds": round(
                    self.duration_seconds, 6
                ),
            },
            "summary": {
                "successful": self.successful,
                "total_loaded": self.total_loaded,
                "total_failed": self.total_failed,
                "total_skipped": self.total_skipped,
            },
            "nodes": {
                "total": self.total_nodes,
                "loaded": self.loaded_nodes,
                "failed": self.failed_nodes,
                "skipped": self.skipped_nodes,
            },
            "relationships": {
                "total": self.total_relationships,
                "loaded": self.loaded_relationships,
                "failed": self.failed_relationships,
                "skipped": self.skipped_relationships,
            },
            "batches": {
                "attempted": self.batches_attempted,
                "succeeded": self.batches_succeeded,
                "failed": self.batches_failed,
                "retries_attempted": self.retries_attempted,
            },
            "stopped_early": self.stopped_early,
            "failures": [
                asdict(failure)
                for failure in self.failures
            ],
        }

    def write_json(self, output_path: str | Path) -> Path:
        """Write the execution summary to a JSON file."""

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


def _write_with_retries(
    operation: Callable[[], None],
    phase: str,
    target: str,
    batch_number: int,
    record_count: int,
    max_retries: int,
    retry_delay: float,
) -> tuple[int, Exception | None]:
    """Execute one atomic batch operation with exponential backoff."""

    total_attempts = max_retries + 1

    for attempt in range(1, total_attempts + 1):

        logger.info(
            "graph_batch_started",
            extra={
                "event": "graph_batch_started",
                "phase": phase,
                "target": target,
                "batch_number": batch_number,
                "record_count": record_count,
                "attempt": attempt,
            },
        )

        try:
            operation()

        except Exception as exc:

            if attempt < total_attempts:

                delay = retry_delay * (2 ** (attempt - 1))

                logger.warning(
                    "graph_batch_retry_scheduled",
                    extra={
                        "event": "graph_batch_retry_scheduled",
                        "phase": phase,
                        "target": target,
                        "batch_number": batch_number,
                        "attempt": attempt,
                        "max_attempts": total_attempts,
                        "retry_delay": delay,
                        "error_type": type(exc).__name__,
                        "error_message": str(exc),
                    },
                )

                if delay > 0:
                    time.sleep(delay)

                continue

            logger.error(
                "graph_batch_failed",
                extra={
                    "event": "graph_batch_failed",
                    "phase": phase,
                    "target": target,
                    "batch_number": batch_number,
                    "attempts": attempt,
                    "record_count": record_count,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                },
            )

            return attempt, exc

        else:
            logger.info(
                "graph_batch_succeeded",
                extra={
                    "event": "graph_batch_succeeded",
                    "phase": phase,
                    "target": target,
                    "batch_number": batch_number,
                    "attempt": attempt,
                    "record_count": record_count,
                },
            )

            return attempt, None

    raise RuntimeError("Unexpected retry-loop termination")


def load_graph_mapping(
    mapping: GraphMapping,
    adapter: GraphAdapter,
    batch_size: int = 500,
    continue_on_error: bool = True,
    max_retries: int = 2,
    retry_delay: float = 0.5,
) -> LoadSummary:
    """
    Load graph nodes and relationships through a database adapter.

    Nodes are loaded before relationships.

    Relationships are skipped if any node batch permanently fails.

    max_retries specifies additional attempts after the first attempt.
    Retry delay uses exponential backoff.

    The adapter must implement atomic, idempotent writes.
    """

    if (
        isinstance(batch_size, bool)
        or not isinstance(batch_size, int)
        or batch_size <= 0
    ):
        raise ValueError("batch_size must be a positive integer")

    if not isinstance(continue_on_error, bool):
        raise ValueError("continue_on_error must be a boolean")

    if (
        isinstance(max_retries, bool)
        or not isinstance(max_retries, int)
        or max_retries < 0
    ):
        raise ValueError("max_retries must be a non-negative integer")

    if (
        isinstance(retry_delay, bool)
        or not isinstance(retry_delay, Real)
        or not isfinite(float(retry_delay))
        or retry_delay < 0
    ):
        raise ValueError(
            "retry_delay must be a finite non-negative number"
        )

    validation = validate_graph_mapping(mapping)

    if not validation.passed:
        details = "; ".join(validation.errors)
        raise ValueError(
            f"Graph mapping failed validation: {details}"
        )

    started_at = datetime.now(timezone.utc).isoformat()
    start_clock = time.perf_counter()

    retry_delay = float(retry_delay)

    total_nodes = sum(
        len(records)
        for records in mapping.nodes.values()
    )

    total_relationships = len(mapping.relationships)

    loaded_nodes = 0
    failed_nodes = 0

    loaded_relationships = 0
    failed_relationships = 0

    batches_attempted = 0
    batches_succeeded = 0
    batches_failed = 0
    retries_attempted = 0

    failures = []
    stopped_early = False
    batch_number = 0

    logger.info(
        "graph_load_started",
        extra={
            "event": "graph_load_started",
            "total_nodes": total_nodes,
            "total_relationships": total_relationships,
            "batch_size": batch_size,
            "max_retries": max_retries,
        },
    )

    # Phase 1: Load nodes.
    for label, records in mapping.nodes.items():

        if stopped_early:
            break

        for start in range(0, len(records), batch_size):

            batch = records[start:start + batch_size]

            batch_number += 1
            batches_attempted += 1

            attempts, error = _write_with_retries(
                operation=lambda label=label, batch=batch:
                    adapter.write_nodes(label, batch),
                phase="nodes",
                target=label,
                batch_number=batch_number,
                record_count=len(batch),
                max_retries=max_retries,
                retry_delay=retry_delay,
            )

            retries_attempted += attempts - 1

            if error is not None:

                failed_nodes += len(batch)
                batches_failed += 1

                failures.append(
                    BatchFailure(
                        phase="nodes",
                        target=label,
                        batch_number=batch_number,
                        record_count=len(batch),
                        attempts=attempts,
                        error_type=type(error).__name__,
                        message=str(error),
                    )
                )

                if not continue_on_error:
                    stopped_early = True
                    break

            else:
                loaded_nodes += len(batch)
                batches_succeeded += 1

    # Phase 2: Load relationships only if every node batch succeeded.
    if not stopped_early and failed_nodes == 0:

        for start in range(
            0,
            total_relationships,
            batch_size,
        ):

            batch = mapping.relationships[
                start:start + batch_size
            ]

            batch_number += 1
            batches_attempted += 1

            attempts, error = _write_with_retries(
                operation=lambda batch=batch:
                    adapter.write_relationships(batch),
                phase="relationships",
                target="relationships",
                batch_number=batch_number,
                record_count=len(batch),
                max_retries=max_retries,
                retry_delay=retry_delay,
            )

            retries_attempted += attempts - 1

            if error is not None:

                failed_relationships += len(batch)
                batches_failed += 1

                failures.append(
                    BatchFailure(
                        phase="relationships",
                        target="relationships",
                        batch_number=batch_number,
                        record_count=len(batch),
                        attempts=attempts,
                        error_type=type(error).__name__,
                        message=str(error),
                    )
                )

                if not continue_on_error:
                    stopped_early = True
                    break

            else:
                loaded_relationships += len(batch)
                batches_succeeded += 1

    skipped_nodes = (
        total_nodes - loaded_nodes - failed_nodes
    )

    skipped_relationships = (
        total_relationships
        - loaded_relationships
        - failed_relationships
    )

    finished_at = datetime.now(timezone.utc).isoformat()
    duration_seconds = time.perf_counter() - start_clock

    summary = LoadSummary(
        total_nodes=total_nodes,
        loaded_nodes=loaded_nodes,
        failed_nodes=failed_nodes,
        skipped_nodes=skipped_nodes,
        total_relationships=total_relationships,
        loaded_relationships=loaded_relationships,
        failed_relationships=failed_relationships,
        skipped_relationships=skipped_relationships,
        batches_attempted=batches_attempted,
        batches_succeeded=batches_succeeded,
        batches_failed=batches_failed,
        retries_attempted=retries_attempted,
        failures=tuple(failures),
        stopped_early=stopped_early,
        started_at=started_at,
        finished_at=finished_at,
        duration_seconds=duration_seconds,
    )

    logger.info(
        "graph_load_finished",
        extra={
            "event": "graph_load_finished",
            "status": summary.status,
            "total_loaded": summary.total_loaded,
            "total_failed": summary.total_failed,
            "total_skipped": summary.total_skipped,
            "retries_attempted": summary.retries_attempted,
            "batches_attempted": summary.batches_attempted,
            "duration_seconds": round(duration_seconds, 6),
        },
    )

    return summary
