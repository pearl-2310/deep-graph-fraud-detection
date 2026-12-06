import csv
import shutil
from collections import Counter
from pathlib import Path

import pytest

from fraudgraph.graph.mapping import build_graph_mapping


SAMPLE_DIR = Path("data/samples/sample_v1")


def copy_dataset(tmp_path, name):
    destination = tmp_path / name
    shutil.copytree(SAMPLE_DIR, destination)
    return destination


def edit_csv(path, update):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames
        rows = list(reader)

    update(rows)

    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_sample_graph_mapping_counts():
    mapping = build_graph_mapping(SAMPLE_DIR)

    assert {
        label: len(records)
        for label, records in mapping.nodes.items()
    } == {
        "Customer": 500,
        "Identity": 550,
        "Account": 700,
        "Provider": 10,
        "Transaction": 2000,
    }

    assert len(mapping.relationships) == 7958


def test_all_six_relationship_types():
    mapping = build_graph_mapping(SAMPLE_DIR)

    counts = Counter(
        r.relationship_type for r in mapping.relationships
    )

    assert counts == {
        "OWNS": 700,
        "USES_IDENTITY": 558,
        "MAINTAINS": 700,
        "INITIATED": 2000,
        "RECEIVED": 2000,
        "PROCESSED_BY": 2000,
    }


def test_ground_truth_is_separate():
    mapping = build_graph_mapping(SAMPLE_DIR)

    customer = mapping.nodes["Customer"][0]
    transaction = mapping.nodes["Transaction"][0]

    assert "fraud_ring_id" not in customer.properties
    assert "fraud_ring_id" in customer.ground_truth
    assert "is_fraud_transaction" in transaction.ground_truth


def test_invalid_transaction_reference(tmp_path):
    dataset = copy_dataset(tmp_path, "invalid_reference")

    def update(rows):
        rows[0]["source_account_id"] = "INVALID_ACCOUNT"

    edit_csv(dataset / "transactions.csv", update)

    with pytest.raises(ValueError, match="unknown Account ID"):
        build_graph_mapping(dataset)


def test_duplicate_customer_id(tmp_path):
    dataset = copy_dataset(tmp_path, "duplicate_customer")

    def update(rows):
        rows[1]["customer_id"] = rows[0]["customer_id"]

    edit_csv(dataset / "customers.csv", update)

    with pytest.raises(ValueError, match="Duplicate Customer ID"):
        build_graph_mapping(dataset)
