
from pathlib import Path

import pandas as pd
import networkx as nx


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
    """Run structural and fraud-ground-truth checks on a generated dataset."""

    root = Path(data_dir)
    checks = {}

    # --------------------------------------------------
    # 1. File validation
    # --------------------------------------------------
    missing = [name for name in REQUIRED_FILES if not (root / name).is_file()]

    checks["All required CSV files exist"] = not missing

    if missing:
        return checks

    # --------------------------------------------------
    # 2. Load datasets
    # --------------------------------------------------
    customers = pd.read_csv(root / "customers.csv")
    identities = pd.read_csv(root / "identities.csv")
    accounts = pd.read_csv(root / "accounts.csv")
    providers = pd.read_csv(root / "providers.csv")
    transactions = pd.read_csv(root / "transactions.csv")
    links = pd.read_csv(root / "customer_identity_links.csv")
    rings = pd.read_csv(root / "fraud_rings.csv")

    # --------------------------------------------------
    # 3. Unique identifiers
    # --------------------------------------------------
    checks["Unique customer IDs"] = customers.customer_id.is_unique
    checks["Unique identity IDs"] = identities.identity_id.is_unique
    checks["Unique account IDs"] = accounts.account_id.is_unique
    checks["Unique provider IDs"] = providers.provider_id.is_unique
    checks["Unique transaction IDs"] = transactions.transaction_id.is_unique
    checks["Unique fraud ring IDs"] = rings.fraud_ring_id.is_unique

    # --------------------------------------------------
    # 4. Foreign-key integrity
    # --------------------------------------------------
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

    # --------------------------------------------------
    # 5. Transaction validation
    # --------------------------------------------------
    checks["Positive transaction amounts"] = (
        transactions.transaction_amount.gt(0).all()
    )

    checks["Valid transaction statuses"] = (
        transactions.transaction_status.isin(
            ["completed", "pending", "failed"]
        ).all()
    )

    checks["No self-transfer transactions"] = (
        transactions.source_account_id !=
        transactions.destination_account_id
    ).all()

    checks["Fraud labels match ring IDs"] = (
        transactions.is_fraud_transaction ==
        transactions.fraud_ring_id.notna()
    ).all()

    valid_ring_ids = set(rings.fraud_ring_id)

    checks["Transaction ring IDs are valid"] = (
        set(transactions.fraud_ring_id.dropna()).issubset(valid_ring_ids)
    )

    # --------------------------------------------------
    # 6. Entity ground-truth validation
    # --------------------------------------------------
    checks["Customer ring labels consistent"] = (
        customers.is_fraud_associated ==
        customers.fraud_ring_id.notna()
    ).all()

    checks["Account ring labels consistent"] = (
        accounts.is_fraud_associated ==
        accounts.fraud_ring_id.notna()
    ).all()

    checks["Customer ring IDs are valid"] = (
        set(customers.fraud_ring_id.dropna()).issubset(valid_ring_ids)
    )

    checks["Account ring IDs are valid"] = (
        set(accounts.fraud_ring_id.dropna()).issubset(valid_ring_ids)
    )

    # --------------------------------------------------
    # 7. Fraud ring metadata validation
    # --------------------------------------------------
    planted = transactions[transactions.is_fraud_transaction]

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

    # --------------------------------------------------
    # 8. Circular-flow validation
    # --------------------------------------------------
    circular_rings = rings.loc[
        rings.primary_pattern_type == "circular_transaction_flow",
        "fraud_ring_id"
    ].tolist()

    cycle_results = {}

    for ring_id in circular_rings:
        subset = planted[planted.fraud_ring_id == ring_id].copy()

        subset["transaction_timestamp"] = pd.to_datetime(
            subset["transaction_timestamp"], errors="coerce"
        )

        graph = nx.DiGraph()

        graph.add_edges_from(
            zip(
                subset.source_account_id,
                subset.destination_account_id
            )
        )

        has_cycle = len(list(nx.simple_cycles(graph))) > 0
        chronological = (
            subset.transaction_timestamp.notna().all()
            and subset.transaction_timestamp.is_monotonic_increasing
        )

        cycle_results[ring_id] = has_cycle and chronological

    checks["Circular rings contain chronological cycles"] = (
        bool(cycle_results) and all(cycle_results.values())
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
        "ALL QUALITY CHECKS PASSED" if success else "QUALITY CHECKS FAILED"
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
