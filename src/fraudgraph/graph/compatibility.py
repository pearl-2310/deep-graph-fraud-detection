
from dataclasses import dataclass
from typing import Any

from fraudgraph.graph.mapping import (
    GraphMapping,
    NODE_SPECS,
    RELATIONSHIP_SPECS,
)
from fraudgraph.graph.validation import validate_graph_mapping


@dataclass(frozen=True)
class GraphAdapterCapabilities:
    """Features explicitly supported by a graph database adapter."""

    supported_node_labels: frozenset[str]

    supported_relationship_types: frozenset[str]

    atomic_node_batches: bool
    atomic_relationship_batches: bool

    idempotent_node_writes: bool
    idempotent_relationship_writes: bool

    enforces_node_key_uniqueness: bool
    validates_relationship_endpoints: bool
    preserves_relationship_direction: bool
    preserves_ground_truth_separately: bool

    max_batch_size: int | None = None


@dataclass(frozen=True)
class AdapterCompatibilityReport:
    adapter_name: str
    requested_batch_size: int

    checks: dict[str, bool]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return all(self.checks.values())

    @property
    def status(self) -> str:
        return "PASS" if self.passed else "FAIL"

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter_name": self.adapter_name,
            "requested_batch_size": self.requested_batch_size,
            "status": self.status,
            "passed": self.passed,
            "checks": self.checks,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


def check_adapter_compatibility(
    adapter: Any,
    mapping: GraphMapping,
    batch_size: int = 500,
) -> AdapterCompatibilityReport:
    """
    Check whether an adapter satisfies graph loading requirements.

    This performs an in-memory capability check only.
    It does not connect to a database or execute database queries.
    """

    if (
        isinstance(batch_size, bool)
        or not isinstance(batch_size, int)
        or batch_size <= 0
    ):
        raise ValueError(
            "batch_size must be a positive integer"
        )

    adapter_name = (
        f"{type(adapter).__module__}."
        f"{type(adapter).__qualname__}"
    )

    errors = []
    warnings = []

    checks = {}

    # Check required adapter methods.
    checks["write_nodes_available"] = callable(
        getattr(adapter, "write_nodes", None)
    )

    checks["write_relationships_available"] = callable(
        getattr(adapter, "write_relationships", None)
    )

    if not checks["write_nodes_available"]:
        errors.append("Adapter is missing write_nodes()")

    if not checks["write_relationships_available"]:
        errors.append(
            "Adapter is missing write_relationships()"
        )

    # Validate the graph before evaluating compatibility.
    validation = validate_graph_mapping(mapping)

    checks["mapping_valid"] = validation.passed

    if not validation.passed:
        errors.extend(validation.errors)

    # Read explicitly declared adapter capabilities.
    capabilities = getattr(adapter, "capabilities", None)

    checks["capabilities_declared"] = isinstance(
        capabilities,
        GraphAdapterCapabilities,
    )

    if not checks["capabilities_declared"]:

        errors.append(
            "Adapter must expose a valid GraphAdapterCapabilities "
            "instance through its capabilities attribute"
        )

        required_checks = (
            "all_node_labels_supported",
            "all_relationship_types_supported",
            "atomic_node_batches",
            "atomic_relationship_batches",
            "idempotent_node_writes",
            "idempotent_relationship_writes",
            "node_key_uniqueness_enforced",
            "relationship_endpoints_validated",
            "relationship_direction_preserved",
            "ground_truth_kept_separate",
            "batch_size_supported",
        )

        for name in required_checks:
            checks[name] = False

        return AdapterCompatibilityReport(
            adapter_name=adapter_name,
            requested_batch_size=batch_size,
            checks=checks,
            errors=tuple(errors),
            warnings=tuple(warnings),
        )

    # Check supported schema labels and relationship types.
    supported_labels = capabilities.supported_node_labels
    supported_relationships = (
        capabilities.supported_relationship_types
    )

    labels_valid = (
        isinstance(supported_labels, (set, frozenset))
    )

    relationships_valid = (
        isinstance(supported_relationships, (set, frozenset))
    )

    if not labels_valid:
        errors.append(
            "supported_node_labels must be a set or frozenset"
        )

    if not relationships_valid:
        errors.append(
            "supported_relationship_types must be a set or frozenset"
        )

    required_labels = {
        spec.label for spec in NODE_SPECS
    }

    required_relationships = {
        spec.relationship_type
        for spec in RELATIONSHIP_SPECS
    }

    checks["all_node_labels_supported"] = (
        labels_valid
        and required_labels.issubset(supported_labels)
    )

    checks["all_relationship_types_supported"] = (
        relationships_valid
        and required_relationships.issubset(
            supported_relationships
        )
    )

    if not checks["all_node_labels_supported"]:
        errors.append(
            "Adapter does not support all five required node labels"
        )

    if not checks["all_relationship_types_supported"]:
        errors.append(
            "Adapter does not support all six required relationship types"
        )

    # Verify batch transaction guarantees.
    boolean_capabilities = {
        "atomic_node_batches": "Node batch writes must be atomic",
        "atomic_relationship_batches": (
            "Relationship batch writes must be atomic"
        ),
        "idempotent_node_writes": (
            "Node writes must be idempotent for safe retries"
        ),
        "idempotent_relationship_writes": (
            "Relationship writes must be idempotent for safe retries"
        ),
        "enforces_node_key_uniqueness": (
            "Adapter must enforce unique node identifiers per label"
        ),
        "validates_relationship_endpoints": (
            "Adapter must validate relationship endpoints"
        ),
        "preserves_relationship_direction": (
            "Adapter must preserve relationship direction"
        ),
        "preserves_ground_truth_separately": (
            "Adapter must preserve ground-truth fields separately"
        ),
    }

    for name, error_message in boolean_capabilities.items():

        supported = (
            getattr(capabilities, name, None) is True
        )

        checks[name] = supported

        if not supported:
            errors.append(error_message)

    # Check maximum batch-size compatibility.
    maximum = capabilities.max_batch_size

    if maximum is not None and (
        isinstance(maximum, bool)
        or not isinstance(maximum, int)
        or maximum <= 0
    ):
        checks["batch_size_supported"] = False
        errors.append(
            "Adapter max_batch_size must be a positive integer or None"
        )

    elif maximum is None:
        checks["batch_size_supported"] = True

        warnings.append(
            "Adapter has not declared a maximum supported batch size"
        )

    else:
        checks["batch_size_supported"] = (
            batch_size <= maximum
        )

        if not checks["batch_size_supported"]:
            errors.append(
                f"Requested batch size {batch_size} exceeds "
                f"adapter maximum of {maximum}"
            )

    return AdapterCompatibilityReport(
        adapter_name=adapter_name,
        requested_batch_size=batch_size,
        checks=checks,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )
