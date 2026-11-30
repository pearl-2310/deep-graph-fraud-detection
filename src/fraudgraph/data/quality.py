
from pathlib import Path

import networkx as nx
import pandas as pd


REQUIRED_FILES = [
    "customers.csv",
    "identities.csv",
    "accounts.csv",
    "providers.csv",
    "transactions.csv",
    "customer_identity_links.csv",
    "fraud_rings.csv",
]


def validate_dataset(data_dir):
    """Run structural, ground-truth, and fraud-pattern checks."""

    root = Path(data_dir)
    checks = {}

    # 1. File validation
    missing = [
        name for name in REQUIRED_FILES
        if not (root / name).is_file()
    ]

    checks["All required CSV files exist"] = not missing

    if missing:
        return checks

    # 2. Load datasets
    customers = pd.read_csv(root / "customers.csv")
    identities = pd.read_csv(root / "identities.csv")
    accounts = pd.read_csv(root / "accounts.csv")
    providers = pd.read_csv(root / "providers.csv")
    transactions = pd.read_csv(root / "transactions.csv")
    links = pd.read_csv(root / "customer_identity_links.csv")
    rings = pd.read_csv(root / "fraud_rings.csv")

    # 3. Unique identifiers
    checks["Unique customer IDs"] = customers.customer_id.is_unique
    checks["Unique identity IDs"] = identities.identity_id.is_unique
    checks["Unique account IDs"] = accounts.account_id.is_unique
    checks["Unique provider IDs"] = providers.provider_id.is_unique
    checks["Unique transaction IDs"] = transactions.transaction_id.is_unique
    checks["Unique fraud ring IDs"] = rings.fraud_ring_id.is_unique

    # 4. Foreign-key integrity
    checks["Account customer references"] = (
        accounts.customer_id.isin(customers.customer_id).all()
    )
    checks["Account provider references"] = (
        accounts.provider_id.isin(providers.provider_id).all()
    )
    checks["Transaction source references"] = (
        transactions.source_account_id.isin(accounts.account_id).all()
    )
    checks["Transaction destination references"] = (
        transactions.destination_account_id.isin(accounts.account_id).all()
    )
    checks["Transaction provider references"] = (
        transactions.provider_id.isin(providers.provider_id).all()
    )
    checks["Link customer references"] = (
        links.customer_id.isin(customers.customer_id).all()
    )
    checks["Link identity references"] = (
        links.identity_id.isin(identities.identity_id).all()
    )
    checks["No duplicate customer-identity links"] = (
        not links.duplicated(["customer_id", "identity_id"]).any()
    )

    # 5. Transaction validation
    checks["Positive transaction amounts"] = (
        transactions.transaction_amount.gt(0).all()
    )
    checks["Valid transaction statuses"] = (
        transactions.transaction_status.isin(
            ["completed", "pending", "failed"]
        ).all()
    )
    checks["No self-transfer transactions"] = (
        transactions.source_account_id
        != transactions.destination_account_id
    ).all()
    checks["Fraud labels match ring IDs"] = (
        transactions.is_fraud_transaction
        == transactions.fraud_ring_id.notna()
    ).all()

    valid_ring_ids = set(rings.fraud_ring_id)

    checks["Transaction ring IDs are valid"] = (
        set(transactions.fraud_ring_id.dropna()).issubset(valid_ring_ids)
    )

    # 6. Entity ground-truth validation
    checks["Customer ring labels consistent"] = (
        customers.is_fraud_associated
        == customers.fraud_ring_id.notna()
    ).all()
    checks["Account ring labels consistent"] = (
        accounts.is_fraud_associated
        == accounts.fraud_ring_id.notna()
    ).all()

    checks["Customer ring IDs are valid"] = (
        set(customers.fraud_ring_id.dropna()).issubset(valid_ring_ids)
    )
    checks["Account ring IDs are valid"] = (
        set(accounts.fraud_ring_id.dropna()).issubset(valid_ring_ids)
    )

    # 7. Fraud ring metadata
    planted = transactions[transactions.is_fraud_transaction].copy()

    actual_counts = planted.groupby("fraud_ring_id").size().to_dict()

    checks["Planted counts match ring metadata"] = all(
        actual_counts.get(row.fraud_ring_id, 0)
        == row.planted_transaction_count
        for row in rings.itertuples()
    )

    checks["Ring account counts match metadata"] = all(
        accounts[
            accounts.fraud_ring_id == row.fraud_ring_id
        ].shape[0] == row.ring_size
        for row in rings.itertuples()
    )

    # 8. Pattern-specific validation
    pattern_results = {
        "coordinated_account_group": [],
        "circular_transaction_flow": [],
        "shared_identity_connection": [],
        "synthetic_identity_activity": [],
        "cross_provider_coordination": [],
    }

    account_provider = accounts.set_index("account_id")["provider_id"]

    identity_synthetic = identities.set_index("identity_id")[
        "is_synthetic_identity"
    ].astype(bool)

    synthetic_ids = set(
        identity_synthetic[identity_synthetic].index
    )

    for ring in rings.itertuples():
        ring_id = ring.fraud_ring_id
        pattern = ring.primary_pattern_type

        subset = planted[planted.fraud_ring_id == ring_id]

        ring_accounts = set(
            accounts.loc[
                accounts.fraud_ring_id == ring_id, "account_id"
            ]
        )

        ring_customers = set(
            customers.loc[
                customers.fraud_ring_id == ring_id, "customer_id"
            ]
        )

        # A. Coordinated account group
        if pattern == "coordinated_account_group":
            endpoints = (
                set(subset.source_account_id)
                | set(subset.destination_account_id)
            )

            internal_transactions = (
                subset.source_account_id.isin(ring_accounts)
                & subset.destination_account_id.isin(ring_accounts)
            ).all()

            minimum_participants = (len(ring_accounts) + 1) // 2

            pattern_results[pattern].append(
                bool(
                    internal_transactions
                    and len(endpoints) >= minimum_participants
                )
            )

        # B. Circular transaction flow
        elif pattern == "circular_transaction_flow":
            timestamps = pd.to_datetime(
                subset.transaction_timestamp,
                errors="coerce"
            )

            graph = nx.DiGraph()

            graph.add_edges_from(
                zip(
                    subset.source_account_id,
                    subset.destination_account_id
                )
            )

            valid_endpoints = (
                subset.source_account_id.isin(ring_accounts).all()
                and subset.destination_account_id.isin(ring_accounts).all()
            )

            chronological = (
                timestamps.notna().all()
                and timestamps.is_monotonic_increasing
            )

            complete_cycle = (
                bool(ring_accounts)
                and ring_accounts.issubset(set(graph.nodes))
                and nx.is_strongly_connected(graph)
            )

            pattern_results[pattern].append(
                bool(
                    valid_endpoints
                    and chronological
                    and complete_cycle
                )
            )

        # C. Shared identity connection
        elif pattern == "shared_identity_connection":
            ring_links = links[
                links.customer_id.isin(ring_customers)
            ]

            shared_counts = (
                ring_links.groupby("identity_id")["customer_id"]
                .nunique()
            )

            pattern_results[pattern].append(
                bool(
                    len(ring_customers) > 1
                    and shared_counts.ge(len(ring_customers)).any()
                )
            )

        # D. Synthetic identity activity
        elif pattern == "synthetic_identity_activity":
            ring_links = links[
                links.customer_id.isin(ring_customers)
            ]

            linked_synthetic_customers = set(
                ring_links.loc[
                    ring_links.identity_id.isin(synthetic_ids),
                    "customer_id"
                ]
            )

            pattern_results[pattern].append(
                bool(
                    ring_customers
                    and ring_customers.issubset(
                        linked_synthetic_customers
                    )
                )
            )

        # E. Cross-provider coordination
        elif pattern == "cross_provider_coordination":
            source_providers = subset.source_account_id.map(
                account_provider
            )

            multiple_processors = (
                subset.provider_id.nunique() > 1
            )

            different_processor = (
                subset.provider_id != source_providers
            ).any()

            pattern_results[pattern].append(
                bool(
                    multiple_processors
                    and different_processor
                )
            )

    pattern_names = {
        "coordinated_account_group": "Coordinated account groups",
        "circular_transaction_flow": "Circular transaction flows",
        "shared_identity_connection": "Shared identity connections",
        "synthetic_identity_activity": "Synthetic identity activity",
        "cross_provider_coordination": "Cross-provider coordination",
    }

    for pattern, results in pattern_results.items():
        checks[pattern_names[pattern]] = (
            bool(results) and all(results)
        )

    return checks


def run_quality_checks(data_dir):
    """Print validation results and return overall pass/fail."""

    checks = validate_dataset(data_dir)

    print("=" * 65)
    print("FRAUD GRAPH DATA QUALITY REPORT")
    print("=" * 65)

    for name, passed in checks.items():
        print(f"[{'PASS' if passed else 'FAIL'}] {name}")

    passed_count = sum(checks.values())
    total_count = len(checks)

    print("\nSUMMARY")
    print(f"Passed: {passed_count}/{total_count}")
    print(f"Failed: {total_count - passed_count}/{total_count}")

    success = bool(checks) and all(checks.values())

    print(
        "\nRESULT:",
        "ALL QUALITY CHECKS PASSED"
        if success else "QUALITY CHECKS FAILED"
    )

    return success


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Validate a synthetic fraud graph dataset."
    )

    parser.add_argument(
        "--data-dir",
        default="data/samples/sample_v1"
    )

    args = parser.parse_args()

    success = run_quality_checks(args.data_dir)

    raise SystemExit(0 if success else 1)
