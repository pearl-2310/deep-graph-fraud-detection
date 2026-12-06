
import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class NodeSpec:
    label: str
    filename: str
    key_field: str
    property_fields: tuple[str, ...]
    ground_truth_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class RelationshipSpec:
    relationship_type: str
    source_label: str
    target_label: str
    filename: str
    source_field: str
    target_field: str


@dataclass(frozen=True)
class GraphNode:
    label: str
    key: str
    properties: dict[str, str | None]
    ground_truth: dict[str, str | None]


@dataclass(frozen=True)
class GraphRelationship:
    relationship_type: str
    source_label: str
    source_key: str
    target_label: str
    target_key: str


@dataclass(frozen=True)
class GraphMapping:
    nodes: dict[str, tuple[GraphNode, ...]]
    relationships: tuple[GraphRelationship, ...]


NODE_SPECS = (
    NodeSpec(
        "Customer", "customers.csv", "customer_id",
        (
            "customer_type",
            "registration_date",
            "customer_status",
            "risk_category",
        ),
        ("fraud_ring_id", "is_fraud_associated"),
    ),
    NodeSpec(
        "Identity", "identities.csv", "identity_id",
        (
            "identity_type",
            "identity_reference",
            "verification_status",
        ),
        ("is_synthetic_identity",),
    ),
    NodeSpec(
        "Account", "accounts.csv", "account_id",
        (
            "account_type",
            "account_created_at",
            "account_status",
        ),
        ("fraud_ring_id", "is_fraud_associated"),
    ),
    NodeSpec(
        "Provider", "providers.csv", "provider_id",
        (
            "provider_type",
            "provider_name",
            "provider_status",
        ),
    ),
    NodeSpec(
        "Transaction", "transactions.csv", "transaction_id",
        (
            "transaction_amount",
            "transaction_timestamp",
            "transaction_type",
            "transaction_status",
        ),
        ("fraud_ring_id", "is_fraud_transaction"),
    ),
)


RELATIONSHIP_SPECS = (
    RelationshipSpec(
        "OWNS", "Customer", "Account",
        "accounts.csv", "customer_id", "account_id",
    ),
    RelationshipSpec(
        "USES_IDENTITY", "Customer", "Identity",
        "customer_identity_links.csv", "customer_id", "identity_id",
    ),
    RelationshipSpec(
        "MAINTAINS", "Provider", "Account",
        "accounts.csv", "provider_id", "account_id",
    ),
    RelationshipSpec(
        "INITIATED", "Account", "Transaction",
        "transactions.csv", "source_account_id", "transaction_id",
    ),
    RelationshipSpec(
        "RECEIVED", "Transaction", "Account",
        "transactions.csv", "transaction_id", "destination_account_id",
    ),
    RelationshipSpec(
        "PROCESSED_BY", "Transaction", "Provider",
        "transactions.csv", "transaction_id", "provider_id",
    ),
)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None

    value = value.strip()
    return value if value else None


def _read_csv(
    directory: Path,
    filename: str,
    cache: dict[str, tuple[list[str], list[dict[str, str]]]],
) -> tuple[list[str], list[dict[str, str]]]:

    if filename not in cache:
        path = directory / filename

        if not path.is_file():
            raise FileNotFoundError(
                f"Required dataset file not found: {path}"
            )

        with path.open(
            "r", encoding="utf-8-sig", newline=""
        ) as file:
            reader = csv.DictReader(file)

            if reader.fieldnames is None:
                raise ValueError(
                    f"CSV has no header: {filename}"
                )

            cache[filename] = (
                reader.fieldnames,
                list(reader),
            )

    return cache[filename]


def _check_columns(
    filename: str,
    headers: list[str],
    required: tuple[str, ...],
) -> None:

    missing = set(required) - set(headers)

    if missing:
        raise ValueError(
            f"{filename} is missing required columns: "
            f"{sorted(missing)}"
        )


def build_graph_mapping(
    dataset_dir: str | Path,
) -> GraphMapping:
    """Build database-independent graph nodes and relationships."""

    directory = Path(dataset_dir)

    csv_cache: dict[
        str, tuple[list[str], list[dict[str, str]]]
    ] = {}

    nodes: dict[str, tuple[GraphNode, ...]] = {}
    known_keys: dict[str, set[str]] = {}

    # Build the five graph node types.
    for spec in NODE_SPECS:

        headers, rows = _read_csv(
            directory,
            spec.filename,
            csv_cache,
        )

        # Correctly combine the identifier and field tuples.
        required = (
            (spec.key_field,)
            + spec.property_fields
            + spec.ground_truth_fields
        )

        _check_columns(
            spec.filename,
            headers,
            required,
        )

        node_records = []
        entity_keys = set()

        for row_number, row in enumerate(rows, start=2):

            key = _clean(row.get(spec.key_field))

            if key is None:
                raise ValueError(
                    f"{spec.filename} has an empty "
                    f"{spec.key_field} at row {row_number}"
                )

            if key in entity_keys:
                raise ValueError(
                    f"Duplicate {spec.label} ID "
                    f"'{key}' in {spec.filename}"
                )

            entity_keys.add(key)

            properties = {
                field: _clean(row.get(field))
                for field in spec.property_fields
            }

            ground_truth = {
                field: _clean(row.get(field))
                for field in spec.ground_truth_fields
            }

            node_records.append(
                GraphNode(
                    spec.label,
                    key,
                    properties,
                    ground_truth,
                )
            )

        nodes[spec.label] = tuple(node_records)
        known_keys[spec.label] = entity_keys

    # Build and validate the six graph relationship types.
    relationships = []

    for spec in RELATIONSHIP_SPECS:

        headers, rows = _read_csv(
            directory,
            spec.filename,
            csv_cache,
        )

        _check_columns(
            spec.filename,
            headers,
            (
                spec.source_field,
                spec.target_field,
            ),
        )

        for row_number, row in enumerate(rows, start=2):

            source_key = _clean(
                row.get(spec.source_field)
            )

            target_key = _clean(
                row.get(spec.target_field)
            )

            if source_key is None or target_key is None:
                raise ValueError(
                    f"{spec.relationship_type} has an empty "
                    f"endpoint in {spec.filename}, "
                    f"row {row_number}"
                )

            if source_key not in known_keys[spec.source_label]:
                raise ValueError(
                    f"{spec.relationship_type} references "
                    f"unknown {spec.source_label} ID "
                    f"'{source_key}'"
                )

            if target_key not in known_keys[spec.target_label]:
                raise ValueError(
                    f"{spec.relationship_type} references "
                    f"unknown {spec.target_label} ID "
                    f"'{target_key}'"
                )

            relationships.append(
                GraphRelationship(
                    spec.relationship_type,
                    spec.source_label,
                    source_key,
                    spec.target_label,
                    target_key,
                )
            )

    return GraphMapping(
        nodes=nodes,
        relationships=tuple(relationships),
    )
