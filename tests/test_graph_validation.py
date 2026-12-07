
from dataclasses import replace

from fraudgraph.graph.mapping import (
    GraphMapping,
    build_graph_mapping,
)
from fraudgraph.graph.validation import validate_graph_mapping


SAMPLE_DIR = "data/samples/sample_v1"


def get_mapping():
    return build_graph_mapping(SAMPLE_DIR)


def test_valid_sample_graph_passes():
    mapping = get_mapping()

    report = validate_graph_mapping(mapping)

    assert report.passed, report.errors
    assert all(report.checks.values())


def test_missing_node_label_is_detected():
    mapping = get_mapping()
    nodes = dict(mapping.nodes)

    del nodes["Provider"]

    modified = GraphMapping(nodes, mapping.relationships)
    report = validate_graph_mapping(modified)

    assert not report.checks["required_node_labels_present"]


def test_duplicate_node_id_is_detected():
    mapping = get_mapping()
    nodes = dict(mapping.nodes)

    nodes["Customer"] = (
        nodes["Customer"] + (nodes["Customer"][0],)
    )

    modified = GraphMapping(nodes, mapping.relationships)
    report = validate_graph_mapping(modified)

    assert not report.checks["unique_nonempty_node_ids"]


def test_invalid_relationship_direction_is_detected():
    mapping = get_mapping()
    relationships = list(mapping.relationships)

    relationships[0] = replace(
        relationships[0],
        source_label="Account",
    )

    modified = GraphMapping(
        mapping.nodes,
        tuple(relationships),
    )

    report = validate_graph_mapping(modified)

    assert not report.checks[
        "valid_relationship_types_and_directions"
    ]


def test_unknown_relationship_endpoint_is_detected():
    mapping = get_mapping()
    relationships = list(mapping.relationships)

    relationships[0] = replace(
        relationships[0],
        source_key="UNKNOWN_ACCOUNT",
    )

    modified = GraphMapping(
        mapping.nodes,
        tuple(relationships),
    )

    report = validate_graph_mapping(modified)

    assert not report.checks["relationship_endpoints_exist"]


def test_empty_node_id_is_detected():
    mapping = get_mapping()
    nodes = dict(mapping.nodes)

    nodes["Customer"] = (
        (replace(nodes["Customer"][0], key=""),)
        + nodes["Customer"][1:]
    )

    modified = GraphMapping(nodes, mapping.relationships)
    report = validate_graph_mapping(modified)

    assert not report.checks["unique_nonempty_node_ids"]
