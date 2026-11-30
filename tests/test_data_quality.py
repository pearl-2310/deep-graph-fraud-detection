
from pathlib import Path
import shutil

import pandas as pd

from fraudgraph.data.quality import validate_dataset


SAMPLE_DIR = Path("data/samples/sample_v1")


def make_dataset_copy(tmp_path, name):
    test_dir = tmp_path / name
    shutil.copytree(SAMPLE_DIR, test_dir)
    return test_dir


def test_sample_dataset_passes_all_quality_checks():
    checks = validate_dataset(SAMPLE_DIR)

    assert checks

    failed_checks = {
        name: passed
        for name, passed in checks.items()
        if not passed
    }

    assert not failed_checks, failed_checks


def test_missing_file_is_detected(tmp_path):
    test_dir = make_dataset_copy(tmp_path, "missing_file")

    (test_dir / "providers.csv").unlink()

    checks = validate_dataset(test_dir)

    assert not checks["All required CSV files exist"]


def test_invalid_transaction_reference_is_detected(tmp_path):
    test_dir = make_dataset_copy(tmp_path, "invalid_reference")

    path = test_dir / "transactions.csv"
    transactions = pd.read_csv(path)

    transactions.loc[0, "source_account_id"] = "INVALID_ACCOUNT"
    transactions.to_csv(path, index=False)

    checks = validate_dataset(test_dir)

    assert not checks["Transaction source references"]


def test_coordinated_account_group_detects_external_account(tmp_path):
    test_dir = make_dataset_copy(tmp_path, "invalid_coordinated")

    accounts = pd.read_csv(test_dir / "accounts.csv")
    transactions = pd.read_csv(test_dir / "transactions.csv")

    ring_id = "FR001"

    external_account = accounts.loc[
        accounts.fraud_ring_id.isna(), "account_id"
    ].iloc[0]

    mask = transactions.fraud_ring_id == ring_id

    transactions.loc[mask, "source_account_id"] = external_account

    transactions.to_csv(
        test_dir / "transactions.csv", index=False
    )

    checks = validate_dataset(test_dir)

    assert not checks["Coordinated account groups"]


def test_circular_flow_detects_broken_cycle(tmp_path):
    test_dir = make_dataset_copy(tmp_path, "invalid_cycle")

    transactions = pd.read_csv(test_dir / "transactions.csv")
    accounts = pd.read_csv(test_dir / "accounts.csv")

    ring_id = "FR004"

    ring_accounts = accounts.loc[
        accounts.fraud_ring_id == ring_id, "account_id"
    ].tolist()

    mask = transactions.fraud_ring_id == ring_id

    transactions.loc[mask, "source_account_id"] = ring_accounts[0]
    transactions.loc[mask, "destination_account_id"] = ring_accounts[1]

    transactions.to_csv(
        test_dir / "transactions.csv", index=False
    )

    checks = validate_dataset(test_dir)

    assert not checks["Circular transaction flows"]


def test_shared_identity_detects_missing_shared_links(tmp_path):
    test_dir = make_dataset_copy(tmp_path, "invalid_shared_identity")

    customers = pd.read_csv(test_dir / "customers.csv")
    links = pd.read_csv(test_dir / "customer_identity_links.csv")

    ring_id = "FR006"

    ring_customers = set(
        customers.loc[
            customers.fraud_ring_id == ring_id, "customer_id"
        ]
    )

    ring_links = links[
        links.customer_id.isin(ring_customers)
    ]

    shared_identity = (
        ring_links.groupby("identity_id")["customer_id"]
        .nunique()
        .idxmax()
    )

    links = links[
        links.identity_id != shared_identity
    ]

    links.to_csv(
        test_dir / "customer_identity_links.csv", index=False
    )

    checks = validate_dataset(test_dir)

    assert not checks["Shared identity connections"]


def test_synthetic_identity_detects_missing_labels(tmp_path):
    test_dir = make_dataset_copy(tmp_path, "invalid_synthetic")

    customers = pd.read_csv(test_dir / "customers.csv")
    links = pd.read_csv(test_dir / "customer_identity_links.csv")
    identities = pd.read_csv(test_dir / "identities.csv")

    ring_id = "FR008"

    ring_customers = set(
        customers.loc[
            customers.fraud_ring_id == ring_id, "customer_id"
        ]
    )

    linked_ids = set(
        links.loc[
            links.customer_id.isin(ring_customers),
            "identity_id"
        ]
    )

    identities.loc[
        identities.identity_id.isin(linked_ids),
        "is_synthetic_identity"
    ] = False

    identities.to_csv(
        test_dir / "identities.csv", index=False
    )

    checks = validate_dataset(test_dir)

    assert not checks["Synthetic identity activity"]


def test_cross_provider_detects_no_external_processing(tmp_path):
    test_dir = make_dataset_copy(tmp_path, "invalid_cross_provider")

    accounts = pd.read_csv(test_dir / "accounts.csv")
    transactions = pd.read_csv(test_dir / "transactions.csv")

    ring_id = "FR010"

    account_provider = accounts.set_index(
        "account_id"
    )["provider_id"]

    mask = transactions.fraud_ring_id == ring_id

    transactions.loc[mask, "provider_id"] = (
        transactions.loc[mask, "source_account_id"]
        .map(account_provider)
        .values
    )

    transactions.to_csv(
        test_dir / "transactions.csv", index=False
    )

    checks = validate_dataset(test_dir)

    assert not checks["Cross-provider coordination"]
