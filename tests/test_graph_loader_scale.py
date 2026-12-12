
from dataclasses import replace
from math import ceil

from fraudgraph.graph.mapping import (
    GraphMapping,
    NODE_SPECS,
    build_graph_mapping,
)
from fraudgraph.graph.loader import load_graph_mapping
from fraudgraph.graph.validation import validate_graph_mapping
from fraudgraph.graph.compatibility import (
    GraphAdapterCapabilities,
    check_adapter_compatibility,
)


SAMPLE_DIR = "data/samples/sample_v1"
SCALE_FACTOR = 5
BATCH_SIZE = 1000


def get_mapping():
    return build_graph_mapping(SAMPLE_DIR)


def scale_graph_mapping(mapping, copies=5):
    """Create independent in-memory graph copies with unique IDs."""

    if (
        isinstance(copies, bool)
        or not isinstance(copies, int)
        or copies <= 0
    ):
        raise ValueError("copies must be a positive integer")

    expanded_nodes = {
        label: []
        for label in mapping.nodes
    }

    expanded_relationships = []

    for copy_number in range(copies):

        key_map = {}

        for label, records in mapping.nodes.items():
            for node in records:
                key_map[(label, node.key)] = (
                    f"copy{copy_number}::{node.key}"
                )

        for label, records in mapping.nodes.items():
            for node in records:
                expanded_nodes[label].append(
                    replace(
                        node,
                        key=key_map[(label, node.key)],
                    )
                )

        for relationship in mapping.relationships:
            expanded_relationships.append(
                replace(
                    relationship,
                    source_key=key_map[
                        (
                            relationship.source_label,
                            relationship.source_key,
                        )
                    ],
                    target_key=key_map[
                        (
                            relationship.target_label,
                            relationship.target_key,
                        )
                    ],
                )
            )

    return GraphMapping(
        nodes={
            label: tuple(records)
            for label, records in expanded_nodes.items()
        },
        relationships=tuple(expanded_relationships),
    )


class LargeGraphMockAdapter:
    """Counting adapter with a hard batch-size safety limit."""

    def __init__(self, max_batch_size=1000):
        self.max_batch_size = max_batch_size

        self.node_records = 0
        self.relationship_records = 0

        self.node_batches = 0
        self.relationship_batches = 0

        self.largest_batch_observed = 0

    @property
    def capabilities(self):
        """Declare capabilities using the required adapter contract."""

        return GraphAdapterCapabilities(
            supported_node_labels=frozenset(
                spec.label for spec in NODE_SPECS
            ),
            supported_relationship_types=frozenset({
                "OWNS",
                "USES_IDENTITY",
                "MAINTAINS",
                "INITIATED",
                "RECEIVED",
                "PROCESSED_BY",
            }),
            atomic_node_batches=True,
            atomic_relationship_batches=True,
            idempotent_node_writes=True,
            idempotent_relationship_writes=True,
            enforces_node_key_uniqueness=True,
            validates_relationship_endpoints=True,
            preserves_relationship_direction=True,
            preserves_ground_truth_separately=True,
            max_batch_size=self.max_batch_size,
        )

    def write_nodes(self, label, nodes):
        if len(nodes) > self.max_batch_size:
            raise ValueError("Node batch exceeds adapter limit")

        self.node_records += len(nodes)
        self.node_batches += 1

        self.largest_batch_observed = max(
            self.largest_batch_observed,
            len(nodes),
        )

    def write_relationships(self, relationships):
        if len(relationships) > self.max_batch_size:
            raise ValueError(
                "Relationship batch exceeds adapter limit"
            )

        self.relationship_records += len(relationships)
        self.relationship_batches += 1

        self.largest_batch_observed = max(
            self.largest_batch_observed,
            len(relationships),
        )


def test_scaled_mapping_has_expected_counts():
    original = get_mapping()
    expanded = scale_graph_mapping(original, SCALE_FACTOR)

    original_nodes = sum(
        len(records)
        for records in original.nodes.values()
    )

    expanded_nodes = sum(
        len(records)
        for records in expanded.nodes.values()
    )

    assert expanded_nodes == original_nodes * SCALE_FACTOR

    assert len(expanded.relationships) == (
        len(original.relationships) * SCALE_FACTOR
    )

    assert expanded_nodes == 18800
    assert len(expanded.relationships) == 39790


def test_scaled_mapping_passes_integrity_validation():
    expanded = scale_graph_mapping(
        get_mapping(),
        SCALE_FACTOR,
    )

    report = validate_graph_mapping(expanded)

    assert report.passed, report.errors
    assert all(report.checks.values())


def test_scaled_mapping_has_unique_node_ids():
    expanded = scale_graph_mapping(
        get_mapping(),
        SCALE_FACTOR,
    )

    for label, records in expanded.nodes.items():
        identifiers = [node.key for node in records]

        assert len(identifiers) == len(set(identifiers)), label


def test_large_graph_loads_successfully_in_batches():
    expanded = scale_graph_mapping(
        get_mapping(),
        SCALE_FACTOR,
    )

    adapter = LargeGraphMockAdapter(
        max_batch_size=BATCH_SIZE
    )

    summary = load_graph_mapping(
        expanded,
        adapter,
        batch_size=BATCH_SIZE,
        max_retries=0,
        retry_delay=0,
    )

    assert summary.successful

    assert summary.total_nodes == 18800
    assert summary.loaded_nodes == 18800

    assert summary.total_relationships == 39790
    assert summary.loaded_relationships == 39790

    assert summary.total_failed == 0
    assert summary.total_skipped == 0

    assert adapter.node_records == 18800
    assert adapter.relationship_records == 39790


def test_large_graph_never_exceeds_batch_limit():
    expanded = scale_graph_mapping(
        get_mapping(),
        SCALE_FACTOR,
    )

    adapter = LargeGraphMockAdapter(
        max_batch_size=BATCH_SIZE
    )

    summary = load_graph_mapping(
        expanded,
        adapter,
        batch_size=BATCH_SIZE,
        max_retries=0,
        retry_delay=0,
    )

    assert summary.successful
    assert adapter.largest_batch_observed <= BATCH_SIZE

    assert adapter.node_batches > 0
    assert adapter.relationship_batches > 0


def test_large_graph_batch_counts_are_consistent():
    expanded = scale_graph_mapping(
        get_mapping(),
        SCALE_FACTOR,
    )

    adapter = LargeGraphMockAdapter(BATCH_SIZE)

    summary = load_graph_mapping(
        expanded,
        adapter,
        batch_size=BATCH_SIZE,
        max_retries=0,
        retry_delay=0,
    )

    expected_node_batches = sum(
        ceil(len(records) / BATCH_SIZE)
        for records in expanded.nodes.values()
    )

    expected_relationship_batches = ceil(
        len(expanded.relationships) / BATCH_SIZE
    )

    assert adapter.node_batches == expected_node_batches

    assert (
        adapter.relationship_batches
        == expected_relationship_batches
    )

    assert summary.batches_attempted == (
        expected_node_batches
        + expected_relationship_batches
    )


def test_adapter_preflight_rejects_oversized_batch():
    expanded = scale_graph_mapping(
        get_mapping(),
        SCALE_FACTOR,
    )

    adapter = LargeGraphMockAdapter(max_batch_size=500)

    report = check_adapter_compatibility(
        adapter=adapter,
        mapping=expanded,
        batch_size=1000,
    )

    assert not report.passed
    assert not report.checks["batch_size_supported"]
    assert report.errors


def test_adapter_preflight_accepts_supported_batch():
    expanded = scale_graph_mapping(
        get_mapping(),
        SCALE_FACTOR,
    )

    adapter = LargeGraphMockAdapter(max_batch_size=1000)

    report = check_adapter_compatibility(
        adapter=adapter,
        mapping=expanded,
        batch_size=1000,
    )

    assert report.passed
    assert all(report.checks.values())


def test_invalid_scale_factor_is_rejected():
    for invalid_value in (0, -1, 1.5, True):
        try:
            scale_graph_mapping(
                get_mapping(),
                invalid_value,
            )
        except ValueError:
            continue

        raise AssertionError(
            f"Invalid scale factor accepted: {invalid_value}"
        )
