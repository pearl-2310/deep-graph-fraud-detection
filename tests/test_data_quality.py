
from pathlib import Path
import shutil

import pandas as pd

from fraudgraph.data.quality import validate_dataset


SAMPLE_DIR = Path("data/samples/sample_v1")


def test_sample_dataset_passes_all_quality_checks():
    """Verify that the original sample passes every quality check."""

    checks = validate_dataset(SAMPLE_DIR)

    assert checks, "No quality checks were executed."

    failed_checks = {
        name: passed
        for name, passed in checks.items()
        if not passed
    }

    assert not failed_checks, (
        f"Sample dataset failed quality checks: {failed_checks}"
    )


def test_missing_file_is_detected(tmp_path):
    """Verify that a missing required CSV file is detected."""

    test_dir = tmp_path / "missing_file_dataset"

    shutil.copytree(SAMPLE_DIR, test_dir)

    (test_dir / "providers.csv").unlink()

    checks = validate_dataset(test_dir)

    assert not checks["All required CSV files exist"]


def test_invalid_transaction_reference_is_detected(tmp_path):
    """Verify that an invalid source account reference is detected."""

    test_dir = tmp_path / "invalid_reference_dataset"

    shutil.copytree(SAMPLE_DIR, test_dir)

    transactions_path = test_dir / "transactions.csv"

    transactions = pd.read_csv(transactions_path)

    transactions.loc[0, "source_account_id"] = "INVALID_ACCOUNT"

    transactions.to_csv(transactions_path, index=False)

    checks = validate_dataset(test_dir)

    assert not checks["Transaction source references"]
