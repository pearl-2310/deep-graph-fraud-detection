
from dataclasses import dataclass
from typing import Protocol, Sequence

from fraudgraph.graph.mapping import (
    GraphMapping,
    GraphNode,
    GraphRelationship,
)
from fraudgraph.graph.validation import validate_graph_mapping


class GraphAdapter(Protocol):
    """Interface that database-specific adapters must implement."""

    def write_nodes(
        self,
        label: str,
        nodes: Sequence[GraphNode],
    ) -> None:
        """Write one node batch atomically."""
        ...

    def write_relationships(
        self,
        relationships: Sequence[GraphRelationship],
    ) -> None:
        """Write one relationship batch atomically."""
        ...


@dataclass(frozen=True)
class BatchFailure:
    phase: str
    target: str
    batch_number: int
    record_count: int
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


def load_graph_mapping(
    mapping: GraphMapping,
    adapter: GraphAdapter,
    batch_size: int = 500,
    continue_on_error: bool = True,
) -> LoadSummary:
    """
    Load graph nodes and relationships through a database adapter.

    Nodes are loaded before relationships.

    Relationships are not attempted if any node batch fails.

    The adapter must treat each batch atomically: if a write raises
    an exception, no records from that batch should be committed.
    """

    if (
        isinstance(batch_size, bool)
        or not isinstance(batch_size, int)
        or batch_size <= 0
    ):
        raise ValueError("batch_size must be a positive integer")

    if not isinstance(continue_on_error, bool):
        raise ValueError("continue_on_error must be a boolean")

    # Validate the complete graph before sending records to the adapter.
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

    failures = []
    stopped_early = False

    batch_number = 0

    # Phase 1: Load nodes.
    for label, records in mapping.nodes.items():

        if stopped_early:
            break

        for start in range(0, len(records), batch_size):

            batch = records[start:start + batch_size]

            batch_number += 1
            batches_attempted += 1

            try:
                adapter.write_nodes(label, batch)

            except Exception as exc:
                failed_nodes += len(batch)
                batches_failed += 1

                failures.append(
                    BatchFailure(
                        phase="nodes",
                        target=label,
                        batch_number=batch_number,
                        record_count=len(batch),
                        error_type=type(exc).__name__,
                        message=str(exc),
                    )
                )

                if not continue_on_error:
                    stopped_early = True
                    break

            else:
                loaded_nodes += len(batch)
                batches_succeeded += 1

    # Phase 2: Load relationships only when all node batches succeed.
    # This prevents relationships from referencing nodes that failed
    # to load.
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

            try:
                adapter.write_relationships(batch)

            except Exception as exc:
                failed_relationships += len(batch)
                batches_failed += 1

                failures.append(
                    BatchFailure(
                        phase="relationships",
                        target="relationships",
                        batch_number=batch_number,
                        record_count=len(batch),
                        error_type=type(exc).__name__,
                        message=str(exc),
                    )
                )

                if not continue_on_error:
                    stopped_early = True
                    break

            else:
                loaded_relationships += len(batch)
                batches_succeeded += 1

    # Calculate records that were never attempted.
    skipped_nodes = (
        total_nodes - loaded_nodes - failed_nodes
    )

    skipped_relationships = (
        total_relationships
        - loaded_relationships
        - failed_relationships
    )

    return LoadSummary(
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
        failures=tuple(failures),
        stopped_early=stopped_early,
    )
