import json

from fraudgraph.graph.mapping import GraphMapping, build_graph_mapping
from fraudgraph.graph.audit import build_graph_audit_report


SAMPLE_DIR = "data/samples/sample_v1"


def get_mapping():
    return build_graph_mapping(SAMPLE_DIR)


def test_audit_node_counts():
    report = build_graph_audit_report(get_mapping())

    assert report.node_counts == {
        "Customer": 500,
        "Identity": 550,
        "Account": 700,
        "Provider": 10,
        "Transaction": 2000,
    }
    assert report.total_nodes == 3760


def test_audit_relationship_counts():
    report = build_graph_audit_report(get_mapping())

    assert report.relationship_counts == {
        "OWNS": 700,
        "USES_IDENTITY": 558,
        "MAINTAINS": 700,
        "INITIATED": 2000,
        "RECEIVED": 2000,
        "PROCESSED_BY": 2000,
    }
    assert report.total_relationships == 7958


def test_valid_graph_audit_passes():
    report = build_graph_audit_report(get_mapping())

    assert report.status == "PASS"
    assert report.validation_passed
    assert all(report.validation_checks.values())
    assert not report.validation_errors


def test_invalid_graph_audit_fails():
    mapping = get_mapping()
    nodes = dict(mapping.nodes)
    del nodes["Provider"]

    invalid_mapping = GraphMapping(
        nodes=nodes,
        relationships=mapping.relationships,
    )

    report = build_graph_audit_report(invalid_mapping)

    assert report.status == "FAIL"
    assert not report.validation_passed
    assert report.validation_errors


def test_audit_json_export(tmp_path):
    report = build_graph_audit_report(get_mapping())
    output_path = tmp_path / "graph_audit.json"

    saved_path = report.write_json(output_path)

    assert saved_path.is_file()

    data = json.loads(saved_path.read_text(encoding="utf-8"))

    assert data["status"] == "PASS"
    assert data["summary"]["total_nodes"] == 3760
    assert data["summary"]["total_relationships"] == 7958
    assert data["validation"]["passed"] is True
