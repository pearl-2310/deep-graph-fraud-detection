
"""Neo4j implementation of the fraud graph adapter."""

from __future__ import annotations

import os
from typing import Sequence

from neo4j import GraphDatabase

from .compatibility import GraphAdapterCapabilities
from .mapping import GraphNode, GraphRelationship


# Fixed allowlists: labels and relationship types are never accepted
# directly from untrusted input for Cypher interpolation.
NODE_LABELS = frozenset({
    "Customer",
    "Identity",
    "Account",
    "Provider",
    "Transaction",
})

RELATIONSHIP_TYPES = frozenset({
    "OWNS",
    "USES_IDENTITY",
    "MAINTAINS",
    "INITIATED",
    "RECEIVED",
    "PROCESSED_BY",
})

RELATIONSHIP_ENDPOINTS = {
    "OWNS": ("Customer", "Account"),
    "USES_IDENTITY": ("Customer", "Identity"),
    "MAINTAINS": ("Provider", "Account"),
    "INITIATED": ("Account", "Transaction"),
    "RECEIVED": ("Transaction", "Account"),
    "PROCESSED_BY": ("Transaction", "Provider"),
}


class Neo4jGraphAdapter:
    """Idempotent, batch-oriented Neo4j graph adapter.

    Environment variables:
        NEO4J_URI
        NEO4J_USERNAME
        NEO4J_PASSWORD
        NEO4J_DATABASE (optional; defaults to neo4j)

    Ground-truth fields are stored separately using the
    ``ground_truth__`` property prefix.
    """

    def __init__(
        self,
        uri: str | None = None,
        username: str | None = None,
        password: str | None = None,
        database: str | None = None,
        driver=None,
    ) -> None:
        self.database = database or os.getenv("NEO4J_DATABASE", "neo4j")
        self._constraints_ready = False
        self._owns_driver = driver is None

        if driver is not None:
            self.driver = driver
        else:
            resolved_uri = uri or os.getenv("NEO4J_URI")
            resolved_username = username or os.getenv("NEO4J_USERNAME")
            resolved_password = password or os.getenv("NEO4J_PASSWORD")

            if not all((resolved_uri, resolved_username, resolved_password)):
                raise ValueError(
                    "Neo4j configuration is incomplete. Set "
                    "NEO4J_URI, NEO4J_USERNAME and NEO4J_PASSWORD."
                )

            self.driver = GraphDatabase.driver(
                resolved_uri,
                auth=(resolved_username, resolved_password),
            )

    @property
    def capabilities(self) -> GraphAdapterCapabilities:
        """Capabilities declared for compatibility checks."""
        return GraphAdapterCapabilities(
            supported_node_labels=NODE_LABELS,
            supported_relationship_types=RELATIONSHIP_TYPES,
            atomic_node_batches=True,
            atomic_relationship_batches=True,
            idempotent_node_writes=True,
            idempotent_relationship_writes=True,
            enforces_node_key_uniqueness=self._constraints_ready,
            validates_relationship_endpoints=True,
            preserves_relationship_direction=True,
            preserves_ground_truth_separately=True,
            max_batch_size=5000,
        )

    def verify_connectivity(self) -> None:
        """Verify that the configured Neo4j server is reachable."""
        self.driver.verify_connectivity()

    def ensure_constraints(self) -> None:
        """Create uniqueness constraints for every supported node label.

        The readiness flag is set only after all constraints succeed.
        """
        try:
            with self.driver.session(database=self.database) as session:
                for label in sorted(NODE_LABELS):
                    session.run(
                        f"CREATE CONSTRAINT IF NOT EXISTS "
                        f"FOR (n:{label}) REQUIRE n.id IS UNIQUE"
                    ).consume()
            self._constraints_ready = True
        except Exception:
            self._constraints_ready = False
            raise

    @staticmethod
    def _node_properties(node: GraphNode) -> dict:
        properties = {"id": str(node.key)}

        for key, value in node.properties.items():
            if key == "id":
                continue
            properties[str(key)] = value

        for key, value in node.ground_truth.items():
            properties[f"ground_truth__{key}"] = value

        return properties

    def write_nodes(
        self,
        label: str,
        nodes: Sequence[GraphNode],
    ) -> None:
        """Merge a batch of nodes in one Neo4j transaction."""
        if label not in NODE_LABELS:
            raise ValueError(f"Unsupported node label: {label}")

        if not nodes:
            return

        rows = []
        for node in nodes:
            if node.label != label:
                raise ValueError(
                    f"Node label mismatch: expected {label}, "
                    f"received {node.label}"
                )
            if node.key is None or not str(node.key).strip():
                raise ValueError("Node key cannot be empty")

            rows.append({
                "id": str(node.key),
                "properties": self._node_properties(node),
            })

        query = (
            f"UNWIND $rows AS row "
            f"MERGE (n:{label} {{id: row.id}}) "
            f"SET n = row.properties"
        )

        def write_batch(tx):
            tx.run(query, rows=rows).consume()

        with self.driver.session(database=self.database) as session:
            session.execute_write(write_batch)

    def write_relationships(
        self,
        relationships: Sequence[GraphRelationship],
    ) -> None:
        """Validate endpoints and merge directed relationships atomically."""
        if not relationships:
            return

        grouped: dict[tuple[str, str, str], list[dict]] = {}

        for relationship in relationships:
            rel_type = relationship.relationship_type

            if rel_type not in RELATIONSHIP_TYPES:
                raise ValueError(
                    f"Unsupported relationship type: {rel_type}"
                )

            expected = RELATIONSHIP_ENDPOINTS[rel_type]
            actual = (
                relationship.source_label,
                relationship.target_label,
            )
            if actual != expected:
                raise ValueError(
                    f"Invalid endpoints for {rel_type}: "
                    f"expected {expected}, received {actual}"
                )

            if not str(relationship.source_key).strip():
                raise ValueError("Relationship source key cannot be empty")
            if not str(relationship.target_key).strip():
                raise ValueError("Relationship target key cannot be empty")

            grouped.setdefault(
                (rel_type, expected[0], expected[1]), []
            ).append({
                "source_id": str(relationship.source_key),
                "target_id": str(relationship.target_key),
            })

        def write_batch(tx):
            for (rel_type, source_label, target_label), rows in grouped.items():
                endpoint_check = (
                    f"UNWIND $rows AS row "
                    f"OPTIONAL MATCH (source:{source_label} "
                    f"{{id: row.source_id}}) "
                    f"OPTIONAL MATCH (target:{target_label} "
                    f"{{id: row.target_id}}) "
                    f"WITH row, source, target "
                    f"WHERE source IS NULL OR target IS NULL "
                    f"RETURN count(row) AS missing"
                )

                result = tx.run(endpoint_check, rows=rows)
                record = result.single()
                missing = record["missing"] if record else 0

                if missing:
                    raise ValueError(
                        f"{missing} {rel_type} relationship(s) "
                        "have missing source or target nodes"
                    )

                relationship_query = (
                    f"UNWIND $rows AS row "
                    f"MATCH (source:{source_label} "
                    f"{{id: row.source_id}}) "
                    f"MATCH (target:{target_label} "
                    f"{{id: row.target_id}}) "
                    f"MERGE (source)-[:{rel_type}]->(target)"
                )
                tx.run(relationship_query, rows=rows).consume()

        with self.driver.session(database=self.database) as session:
            session.execute_write(write_batch)

    def close(self) -> None:
        """Close the driver if this adapter created it."""
        if self._owns_driver:
            self.driver.close()

    def __enter__(self) -> "Neo4jGraphAdapter":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
