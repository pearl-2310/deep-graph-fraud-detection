
from unittest.mock import MagicMock

import pytest

from fraudgraph.graph.neo4j_adapter import (
    NODE_LABELS,
    RELATIONSHIP_ENDPOINTS,
    Neo4jGraphAdapter,
)
from fraudgraph.graph.mapping import GraphNode, GraphRelationship


class FakeResult:
    def __init__(self, missing=0):
        self.missing = missing

    def single(self):
        return {"missing": self.missing}

    def consume(self):
        return None


class FakeTransaction:
    def __init__(self, missing=0):
        self.missing = missing
        self.queries = []

    def run(self, query, **parameters):
        self.queries.append((query, parameters))
        if "RETURN count(row) AS missing" in query:
            return FakeResult(self.missing)
        return FakeResult()


class FakeSession:
    def __init__(self, missing=0):
        self.tx = FakeTransaction(missing)
        self.database = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute_write(self, callback):
        return callback(self.tx)

    def run(self, query, **parameters):
        self.tx.queries.append((query, parameters))
        return FakeResult()


class FakeDriver:
    def __init__(self, missing=0):
        self.session_instance = FakeSession(missing)
        self.closed = False

    def session(self, database=None):
        self.session_instance.database = database
        return self.session_instance

    def verify_connectivity(self):
        return None

    def close(self):
        self.closed = True


@pytest.fixture
def fake_driver():
    return FakeDriver()


@pytest.fixture
def adapter(fake_driver):
    return Neo4jGraphAdapter(
        driver=fake_driver,
        database="neo4j",
    )


def make_node(
    label="Customer",
    key="C001",
    properties=None,
    ground_truth=None,
):
    return GraphNode(
        label=label,
        key=key,
        properties=properties or {"customer_type": "individual"},
        ground_truth=ground_truth or {"is_fraud_associated": "false"},
    )


def make_relationship(
    relationship_type="OWNS",
    source_label="Customer",
    source_key="C001",
    target_label="Account",
    target_key="A001",
):
    return GraphRelationship(
        relationship_type=relationship_type,
        source_label=source_label,
        source_key=source_key,
        target_label=target_label,
        target_key=target_key,
    )


def test_supported_labels_and_relationships(adapter):
    assert adapter.capabilities.supported_node_labels == NODE_LABELS
    assert (
        adapter.capabilities.supported_relationship_types
        == frozenset(RELATIONSHIP_ENDPOINTS)
    )


def test_uniqueness_not_claimed_before_constraints(adapter):
    assert adapter.capabilities.enforces_node_key_uniqueness is False


def test_write_nodes_uses_merge_and_ground_truth_prefix(
    adapter,
    fake_driver,
):
    node = make_node(
        properties={"customer_type": "individual"},
        ground_truth={"fraud_ring_id": "FR001"},
    )

    adapter.write_nodes("Customer", [node])

    query, parameters = fake_driver.session_instance.tx.queries[0]

    assert "MERGE (n:Customer {id: row.id})" in query
    assert parameters["rows"][0]["id"] == "C001"
    assert (
        parameters["rows"][0]["properties"]["ground_truth__fraud_ring_id"]
        == "FR001"
    )


def test_write_nodes_rejects_unsupported_label(adapter):
    with pytest.raises(ValueError, match="Unsupported node label"):
        adapter.write_nodes("Unknown", [make_node()])


def test_write_nodes_rejects_label_mismatch(adapter):
    with pytest.raises(ValueError, match="Node label mismatch"):
        adapter.write_nodes("Account", [make_node(label="Customer")])


def test_write_nodes_empty_batch_does_nothing(adapter, fake_driver):
    adapter.write_nodes("Customer", [])

    assert fake_driver.session_instance.tx.queries == []


def test_write_relationship_preserves_direction(adapter, fake_driver):
    relationship = make_relationship()

    adapter.write_relationships([relationship])

    queries = [
        query
        for query, _ in fake_driver.session_instance.tx.queries
    ]

    relationship_query = next(
        query for query in queries if "MERGE (source)-[:OWNS]->(target)" in query
    )

    assert "MATCH (source:Customer" in relationship_query
    assert "MATCH (target:Account" in relationship_query


def test_relationship_endpoint_validation(adapter, fake_driver):
    fake_driver.session_instance.tx.missing = 1

    with pytest.raises(ValueError, match="missing source or target nodes"):
        adapter.write_relationships([make_relationship()])

    queries = [
        query
        for query, _ in fake_driver.session_instance.tx.queries
    ]

    assert not any("MERGE (source)-[:OWNS]->(target)" in q for q in queries)


def test_relationship_rejects_unsupported_type(adapter):
    relationship = make_relationship(relationship_type="UNKNOWN")

    with pytest.raises(ValueError, match="Unsupported relationship type"):
        adapter.write_relationships([relationship])


def test_relationship_rejects_wrong_endpoint_labels(adapter):
    relationship = make_relationship(
        relationship_type="OWNS",
        source_label="Account",
        target_label="Customer",
    )

    with pytest.raises(ValueError, match="Invalid endpoints"):
        adapter.write_relationships([relationship])


def test_constraints_enable_uniqueness_capability(
    adapter,
    fake_driver,
):
    adapter.ensure_constraints()

    assert adapter.capabilities.enforces_node_key_uniqueness is True

    queries = [
        query
        for query, _ in fake_driver.session_instance.tx.queries
    ]

    assert len(queries) == len(NODE_LABELS)
    assert all("IS UNIQUE" in query for query in queries)


def test_driver_close_only_when_adapter_owns_driver(fake_driver):
    adapter = Neo4jGraphAdapter(driver=fake_driver)
    adapter.close()

    # Injected drivers are owned by the caller.
    assert fake_driver.closed is False


def test_empty_relationship_batch_does_nothing(adapter, fake_driver):
    adapter.write_relationships([])

    assert fake_driver.session_instance.tx.queries == []
