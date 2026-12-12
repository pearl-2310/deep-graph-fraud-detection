from dataclasses import replace

import pytest

from fraudgraph.graph.mapping import (
    GraphMapping,
    NODE_SPECS,
    RELATIONSHIP_SPECS,
    build_graph_mapping,
)
from fraudgraph.graph.compatibility import (
    GraphAdapterCapabilities,
    check_adapter_compatibility,
)


SAMPLE_DIR = "data/samples/sample_v1"


def get_mapping():
    return build_graph_mapping(SAMPLE_DIR)


def get_capabilities(**overrides):
    values = {
        "supported_node_labels": frozenset(
            spec.label for spec in NODE_SPECS
        ),
        "supported_relationship_types": frozenset(
            spec.relationship_type
            for spec in RELATIONSHIP_SPECS
        ),
        "atomic_node_batches": True,
        "atomic_relationship_batches": True,
        "idempotent_node_writes": True,
        "idempotent_relationship_writes": True,
        "enforces_node_key_uniqueness": True,
        "validates_relationship_endpoints": True,
        "preserves_relationship_direction": True,
        "preserves_ground_truth_separately": True,
        "max_batch_size": 1000,
    }

    values.update(overrides)

    return GraphAdapterCapabilities(**values)


class CompatibleMockAdapter:
    def __init__(self, capabilities=None):
        self.capabilities = (
            capabilities or get_capabilities()
        )

    def write_nodes(self, label, nodes):
        pass

    def write_relationships(self, relationships):
        pass


def test_fully_compatible_adapter_passes():
    report = check_adapter_compatibility(
        CompatibleMockAdapter(),
        get_mapping(),
        batch_size=500,
    )

    assert report.passed
    assert report.status == "PASS"
    assert all(report.checks.values())
    assert not report.errors


def test_adapter_methods_are_required():
    adapter = CompatibleMockAdapter()
    adapter.write_nodes = None

    report = check_adapter_compatibility(
        adapter,
        get_mapping(),
    )

    assert not report.passed
    assert not report.checks["write_nodes_available"]
    assert "Adapter is missing write_nodes()" in report.errors


def test_adapter_capabilities_are_required():
    class AdapterWithoutCapabilities:
        def write_nodes(self, label, nodes):
            pass

        def write_relationships(self, relationships):
            pass

    report = check_adapter_compatibility(
        AdapterWithoutCapabilities(),
        get_mapping(),
    )

    assert not report.passed
    assert not report.checks["capabilities_declared"]
    assert report.errors


def test_unsupported_node_label_is_rejected():
    capabilities = get_capabilities(
        supported_node_labels=frozenset(
            {"Customer", "Identity", "Account", "Transaction"}
        )
    )

    report = check_adapter_compatibility(
        CompatibleMockAdapter(capabilities),
        get_mapping(),
    )

    assert not report.checks["all_node_labels_supported"]
    assert not report.passed


def test_unsupported_relationship_type_is_rejected():
    capabilities = get_capabilities(
        supported_relationship_types=frozenset(
            {"OWNS", "USES_IDENTITY", "MAINTAINS"}
        )
    )

    report = check_adapter_compatibility(
        CompatibleMockAdapter(capabilities),
        get_mapping(),
    )

    assert not report.checks[
        "all_relationship_types_supported"
    ]
    assert not report.passed


@pytest.mark.parametrize(
    "capability",
    [
        "atomic_node_batches",
        "atomic_relationship_batches",
        "idempotent_node_writes",
        "idempotent_relationship_writes",
        "enforces_node_key_uniqueness",
        "validates_relationship_endpoints",
        "preserves_relationship_direction",
        "preserves_ground_truth_separately",
    ],
)
def test_required_safety_capability_is_enforced(capability):
    capabilities = replace(
        get_capabilities(),
        **{capability: False},
    )

    report = check_adapter_compatibility(
        CompatibleMockAdapter(capabilities),
        get_mapping(),
    )

    assert not report.checks[capability]
    assert not report.passed
    assert report.errors


def test_batch_size_above_adapter_limit_is_rejected():
    report = check_adapter_compatibility(
        CompatibleMockAdapter(),
        get_mapping(),
        batch_size=1500,
    )

    assert not report.checks["batch_size_supported"]
    assert not report.passed


def test_batch_size_at_adapter_limit_is_supported():
    report = check_adapter_compatibility(
        CompatibleMockAdapter(),
        get_mapping(),
        batch_size=1000,
    )

    assert report.checks["batch_size_supported"]
    assert report.passed


def test_unlimited_batch_size_generates_warning():
    capabilities = get_capabilities(
        max_batch_size=None
    )

    report = check_adapter_compatibility(
        CompatibleMockAdapter(capabilities),
        get_mapping(),
    )

    assert report.passed
    assert report.checks["batch_size_supported"]
    assert report.warnings


def test_invalid_adapter_maximum_is_rejected():
    capabilities = get_capabilities(
        max_batch_size=0
    )

    report = check_adapter_compatibility(
        CompatibleMockAdapter(capabilities),
        get_mapping(),
    )

    assert not report.checks["batch_size_supported"]
    assert not report.passed


@pytest.mark.parametrize(
    "batch_size",
    [0, -1, 1.5, True],
)
def test_invalid_requested_batch_size_is_rejected(batch_size):
    with pytest.raises(ValueError, match="batch_size"):
        check_adapter_compatibility(
            CompatibleMockAdapter(),
            get_mapping(),
            batch_size=batch_size,
        )


def test_invalid_graph_mapping_is_rejected():
    mapping = get_mapping()
    nodes = dict(mapping.nodes)

    del nodes["Provider"]

    invalid_mapping = GraphMapping(
        nodes=nodes,
        relationships=mapping.relationships,
    )

    report = check_adapter_compatibility(
        CompatibleMockAdapter(),
        invalid_mapping,
    )

    assert not report.checks["mapping_valid"]
    assert not report.passed
    assert report.errors


def test_compatibility_report_json_structure():
    report = check_adapter_compatibility(
        CompatibleMockAdapter(),
        get_mapping(),
        batch_size=500,
    )

    data = report.to_dict()

    assert data["status"] == "PASS"
    assert data["passed"] is True
    assert data["requested_batch_size"] == 500
    assert data["adapter_name"]
    assert data["checks"]
    assert data["errors"] == []
