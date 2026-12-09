
import logging
import time
from dataclasses import dataclass
from math import isfinite
from numbers import Real
from typing import Callable, Protocol, Sequence

from fraudgraph.graph.mapping import (
    GraphMapping,
    GraphNode,
    GraphRelationship,
)
from fraudgraph.graph.validation import validate_graph_mapping


logger = logging.getLogger(__name__)


class GraphAdapter(Protocol):
    """
    Interface for database-specific graph adapters.

    Implementations must provide atomic and idempotent batch writes.
    """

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

    @property
    def successful(self) -> bool:
        return (
            self.failed_nodes == 0
            and self.failed_relationships == 0
            and self.skipped_nodes == 0
            and self.skipped_relationships == 0
        )

    @property
    def total_loaded(self) -> int:
        return self.loaded_nodes + self.loaded_relationships

    @property
    def total_failed(self) -> int:
        return self.failed_nodes + self.failed_relationships

    @property
    def total_skipped(self) -> int:
        return self.skipped_nodes + self.skipped_relationships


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
        try:
            operation()

        except Exception as exc:
            if attempt < total_attempts:
                delay = retry_delay * (2 ** (attempt - 1))

                logger.warning(
                    "%s batch %d for %s failed on attempt %d/%d. "
                    "Retrying in %.2f seconds. Error: %s",
                    phase,
                    batch_number,
                    target,
                    attempt,
                    total_attempts,
                    delay,
                    exc,
                )

                if delay > 0:
                    time.sleep(delay)

                continue

            logger.error(
                "%s batch %d for %s failed after %d attempts: %s",
                phase,
                batch_number,
                target,
                attempt,
                exc,
            )

            return attempt, exc

        else:
            logger.debug(
                "%s batch %d for %s succeeded on attempt %d/%d "
                "with %d records",
                phase,
                batch_number,
                target,
                attempt,
                total_attempts,
                record_count,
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
        raise ValueError("retry_delay must be a finite non-negative number")

    validation = validate_graph_mapping(mapping)

    if not validation.passed:
        details = "; ".join(validation.errors)
        raise ValueError(
            f"Graph mapping failed validation: {details}"
        )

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
        "Graph loading started: %d nodes, %d relationships, "
        "batch size %d",
        total_nodes,
        total_relationships,
        batch_size,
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
                phase="Node",
                target=label,
                batch_number=batch_number,
                record_count=len(batch),
                max_retries=max_retries,
                retry_delay=float(retry_delay),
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

    # Phase 2: Relationships are loaded only after all nodes succeed.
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
                phase="Relationship",
                target="relationships",
                batch_number=batch_number,
                record_count=len(batch),
                max_retries=max_retries,
                retry_delay=float(retry_delay),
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
    )

    logger.info(
        "Graph loading finished: status=%s, loaded=%d, failed=%d, "
        "skipped=%d, retries=%d",
        "PASS" if summary.successful else "FAIL",
        summary.total_loaded,
        summary.total_failed,
        summary.total_skipped,
        summary.retries_attempted,
    )

    return summary
