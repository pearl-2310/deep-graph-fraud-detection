from dataclasses import dataclass

from fraudgraph.graph.mapping import (
    GraphMapping,
    NODE_SPECS,
    RELATIONSHIP_SPECS,
)


@dataclass(frozen=True)
class GraphValidationReport:
    checks: dict[str, bool]
    errors: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return all(self.checks.values())


def validate_graph_mapping(
    mapping: GraphMapping,
) -> GraphValidationReport:
    """Validate node identity, relationship direction and endpoints."""

    errors = []

    expected_labels = {
        spec.label for spec in NODE_SPECS
    }

    checks = {}

    checks["required_node_labels_present"] = (
        set(mapping.nodes) == expected_labels
    )

    if not checks["required_node_labels_present"]:
        errors.append("Graph node labels do not match the agreed schema")

    known_keys = {
        label: set()
        for label in mapping.nodes
    }

    node_labels_match = True
    unique_ids = True

    for label, records in mapping.nodes.items():
        for node in records:

            if node.label != label:
                node_labels_match = False
                errors.append(
                    f"Node label mismatch in {label}: {node.label}"
                )

            if not isinstance(node.key, str) or not node.key.strip():
                unique_ids = False
                errors.append(
                    f"Empty or invalid node ID in {label}"
                )
                continue

            if node.key in known_keys[label]:
                unique_ids = False
                errors.append(
                    f"Duplicate node ID '{node.key}' in {label}"
                )

            known_keys[label].add(node.key)

    checks["node_labels_match_buckets"] = node_labels_match
    checks["unique_nonempty_node_ids"] = unique_ids

    allowed_relationships = {
        (
            spec.relationship_type,
            spec.source_label,
            spec.target_label,
        )
        for spec in RELATIONSHIP_SPECS
    }

    valid_relationship_types = True
    valid_endpoints = True

    for relationship in mapping.relationships:

        signature = (
            relationship.relationship_type,
            relationship.source_label,
            relationship.target_label,
        )

        if signature not in allowed_relationships:
            valid_relationship_types = False
            errors.append(
                "Invalid relationship type or direction: "
                f"{relationship.source_label} "
                f"-[{relationship.relationship_type}]-> "
                f"{relationship.target_label}"
            )

        if (
            relationship.source_label not in known_keys
            or relationship.source_key
            not in known_keys.get(relationship.source_label, set())
        ):
            valid_endpoints = False
            errors.append(
                "Invalid source endpoint: "
                f"{relationship.source_label} "
                f"'{relationship.source_key}'"
            )

        if (
            relationship.target_label not in known_keys
            or relationship.target_key
            not in known_keys.get(relationship.target_label, set())
        ):
            valid_endpoints = False
            errors.append(
                "Invalid target endpoint: "
                f"{relationship.target_label} "
                f"'{relationship.target_key}'"
            )

    checks["valid_relationship_types_and_directions"] = (
        valid_relationship_types
    )
    checks["relationship_endpoints_exist"] = valid_endpoints

    return GraphValidationReport(
        checks=checks,
        errors=tuple(errors),
    )
