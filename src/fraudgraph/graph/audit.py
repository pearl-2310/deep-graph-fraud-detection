import json
from dataclasses import dataclass
from pathlib import Path

from fraudgraph.graph.mapping import (
    GraphMapping,
    NODE_SPECS,
    RELATIONSHIP_SPECS,
)
from fraudgraph.graph.validation import validate_graph_mapping


@dataclass(frozen=True)
class GraphAuditReport:
    node_counts: dict[str, int]
    relationship_counts: dict[str, int]
    total_nodes: int
    total_relationships: int
    validation_checks: dict[str, bool]
    validation_errors: tuple[str, ...]
    validation_passed: bool

    @property
    def status(self) -> str:
        return "PASS" if self.validation_passed else "FAIL"

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "summary": {
                "total_nodes": self.total_nodes,
                "total_relationships": self.total_relationships,
            },
            "node_counts": self.node_counts,
            "relationship_counts": self.relationship_counts,
            "validation": {
                "passed": self.validation_passed,
                "checks": self.validation_checks,
                "errors": list(self.validation_errors),
            },
        }

    def write_json(self, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        path.write_text(
            json.dumps(self.to_dict(), indent=2) + "\n",
            encoding="utf-8",
        )

        return path


def build_graph_audit_report(
    mapping: GraphMapping,
) -> GraphAuditReport:
    """Build node, relationship and integrity audit information."""

    validation = validate_graph_mapping(mapping)

    node_counts = {
        spec.label: len(mapping.nodes.get(spec.label, ()))
        for spec in NODE_SPECS
    }

    for label, records in mapping.nodes.items():
        if label not in node_counts:
            node_counts[label] = len(records)

    relationship_counts = {
        spec.relationship_type: 0
        for spec in RELATIONSHIP_SPECS
    }

    for relationship in mapping.relationships:
        relationship_type = relationship.relationship_type

        relationship_counts[relationship_type] = (
            relationship_counts.get(relationship_type, 0) + 1
        )

    total_nodes = sum(node_counts.values())
    total_relationships = sum(relationship_counts.values())

    return GraphAuditReport(
        node_counts=node_counts,
        relationship_counts=relationship_counts,
        total_nodes=total_nodes,
        total_relationships=total_relationships,
        validation_checks=dict(validation.checks),
        validation_errors=validation.errors,
        validation_passed=validation.passed,
    )
