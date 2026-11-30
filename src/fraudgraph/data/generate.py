
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


PATTERN_COUNTS_FULL = {
    "coordinated_account_group": 15,
    "circular_transaction_flow": 10,
    "shared_identity_connection": 10,
    "synthetic_identity_activity": 10,
    "cross_provider_coordination": 5,
}

PATTERN_COUNTS_SAMPLE = {
    "coordinated_account_group": 3,
    "circular_transaction_flow": 2,
    "shared_identity_connection": 2,
    "synthetic_identity_activity": 2,
    "cross_provider_coordination": 1,
}


@dataclass(frozen=True)
class GenerationConfig:
    customers: int
    identities: int
    accounts: int
    providers: int
    transactions: int
    rings: int
    planted_per_ring: int
    pattern_counts: dict[str, int]


SAMPLE_CONFIG = GenerationConfig(
    customers=500,
    identities=550,
    accounts=700,
    providers=10,
    transactions=2_000,
    rings=10,
    planted_per_ring=20,
    pattern_counts=PATTERN_COUNTS_SAMPLE,
)

FULL_CONFIG = GenerationConfig(
    customers=5_000,
    identities=5_500,
    accounts=7_000,
    providers=10,
    transactions=100_000,
    rings=50,
    planted_per_ring=100,
    pattern_counts=PATTERN_COUNTS_FULL,
)


def validate_config(config: GenerationConfig) -> None:
    if sum(config.pattern_counts.values()) != config.rings:
        raise ValueError("Pattern counts must add up to the ring count.")

    if config.identities < config.customers:
        raise ValueError("Identities must be at least equal to customers.")

    if config.accounts < config.customers:
        raise ValueError("Accounts must be at least equal to customers.")

    if config.providers < 2:
        raise ValueError("At least two providers are required.")

    if config.transactions < config.rings * config.planted_per_ring:
        raise ValueError("Transaction count is too small for planted activity.")

    minimum_ring_accounts = 4 * config.rings
    maximum_ring_accounts = 10 * config.rings

    if minimum_ring_accounts > config.customers:
        raise ValueError("Not enough customers for unique ring membership.")

    if maximum_ring_accounts > config.accounts:
        raise ValueError("Not enough accounts for ring membership.")


def generate_dataset(
    config: GenerationConfig,
    seed: int = 42,
) -> dict[str, pd.DataFrame]:

    validate_config(config)
    rng = np.random.default_rng(seed)

    customer_ids = [
        f"C{i:06d}" for i in range(1, config.customers + 1)
    ]
    identity_ids = [
        f"I{i:06d}" for i in range(1, config.identities + 1)
    ]
    account_ids = [
        f"A{i:06d}" for i in range(1, config.accounts + 1)
    ]
    provider_ids = [
        f"P{i:03d}" for i in range(1, config.providers + 1)
    ]

    # ---------------------------------------------------------
    # 1. PROVIDERS
    # ---------------------------------------------------------

    provider_types = ["bank", "payment_service", "financial_institution"]

    providers = pd.DataFrame({
        "provider_id": provider_ids,
        "provider_type": rng.choice(provider_types, config.providers),
        "provider_name": [
            f"Synthetic Provider {i:02d}"
            for i in range(1, config.providers + 1)
        ],
        "provider_status": ["active"] * config.providers,
    })

    # ---------------------------------------------------------
    # 2. CUSTOMERS
    # ---------------------------------------------------------

    registration_dates = (
        pd.Timestamp("2020-01-01")
        + pd.to_timedelta(
            rng.integers(0, 1800, config.customers), unit="D"
        )
    )

    customers = pd.DataFrame({
        "customer_id": customer_ids,
        "customer_type": rng.choice(
            ["individual", "business"],
            config.customers,
            p=[0.85, 0.15],
        ),
        "registration_date": registration_dates,
        "customer_status": rng.choice(
            ["active", "inactive", "suspended"],
            config.customers,
            p=[0.90, 0.07, 0.03],
        ),
        "risk_category": rng.choice(
            ["low", "medium", "high"],
            config.customers,
            p=[0.65, 0.28, 0.07],
        ),
        "fraud_ring_id": None,
        "is_fraud_associated": False,
    })

    # ---------------------------------------------------------
    # 3. ACCOUNTS
    # First account belongs to each customer.
    # Additional accounts are assigned to existing customers.
    # ---------------------------------------------------------

    account_owners = list(customer_ids)

    extra_accounts = config.accounts - config.customers

    if extra_accounts:
        account_owners.extend(
            rng.choice(customer_ids, extra_accounts).tolist()
        )

    account_providers = rng.choice(
        provider_ids, config.accounts
    ).tolist()

    account_ring_ids = [None] * config.accounts
    account_fraud_labels = [False] * config.accounts

    account_created_dates = (
        pd.Timestamp("2020-01-01")
        + pd.to_timedelta(
            rng.integers(0, 2200, config.accounts), unit="D"
        )
    )

    # ---------------------------------------------------------
    # 4. FRAUD RINGS AND MEMBERSHIP
    # Ring members use distinct customers and accounts.
    # ---------------------------------------------------------

    pattern_sequence = []

    for pattern, count in config.pattern_counts.items():
        pattern_sequence.extend([pattern] * count)

    ring_records = []
    ring_members = {}
    ring_customer_ids = {}
    ring_patterns = {}

    account_cursor = 0
    ring_sizes = rng.integers(4, 11, config.rings)

    for ring_number, pattern in enumerate(pattern_sequence, start=1):
        ring_id = f"FR{ring_number:03d}"
        ring_size = int(ring_sizes[ring_number - 1])

        member_accounts = list(
            range(account_cursor, account_cursor + ring_size)
        )
        account_cursor += ring_size

        member_customers = [
            account_owners[index] for index in member_accounts
        ]

        if len(set(member_customers)) != ring_size:
            raise ValueError("Ring members must have unique customers.")

        ring_members[ring_id] = member_accounts
        ring_customer_ids[ring_id] = member_customers
        ring_patterns[ring_id] = pattern

        for account_index in member_accounts:
            account_ring_ids[account_index] = ring_id
            account_fraud_labels[account_index] = True

        if pattern == "cross_provider_coordination":
            # Guarantee at least two different account providers.
            for position, account_index in enumerate(member_accounts):
                account_providers[account_index] = provider_ids[
                    position % config.providers
                ]

        ring_records.append({
            "fraud_ring_id": ring_id,
            "primary_pattern_type": pattern,
            "ring_size": ring_size,
            "planted_transaction_count": config.planted_per_ring,
        })

    customers["fraud_ring_id"] = customers["customer_id"].map(
        {
            customer_id: ring_id
            for ring_id, members in ring_customer_ids.items()
            for customer_id in members
        }
    )
    customers["is_fraud_associated"] = (
        customers["fraud_ring_id"].notna()
    )

    accounts = pd.DataFrame({
        "account_id": account_ids,
        "customer_id": account_owners,
        "account_type": rng.choice(
            ["savings", "current", "business", "wallet"],
            config.accounts,
        ),
        "provider_id": account_providers,
        "account_created_at": account_created_dates,
        "account_status": rng.choice(
            ["active", "inactive", "suspended"],
            config.accounts,
            p=[0.90, 0.07, 0.03],
        ),
        "fraud_ring_id": account_ring_ids,
        "is_fraud_associated": account_fraud_labels,
    })

    fraud_rings = pd.DataFrame(ring_records)

    # ---------------------------------------------------------
    # 5. IDENTITIES AND CUSTOMER-IDENTITY LINKS
    # Each customer gets one base identity.
    # Shared identity patterns receive additional shared records.
    # ---------------------------------------------------------

    synthetic_customer_set = set()

    for ring_id, pattern in ring_patterns.items():
        if pattern == "synthetic_identity_activity":
            synthetic_customer_set.update(ring_customer_ids[ring_id])

    identity_synthetic_labels = [False] * config.identities

    for index, customer_id in enumerate(customer_ids):
        if customer_id in synthetic_customer_set:
            identity_synthetic_labels[index] = True

    identity_types = ["government_id", "tax_id", "phone", "email"]

    identities = pd.DataFrame({
        "identity_id": identity_ids,
        "identity_type": rng.choice(identity_types, config.identities),
        "identity_reference": [
            f"SYN-ID-{i:07d}"
            for i in range(1, config.identities + 1)
        ],
        "verification_status": rng.choice(
            ["verified", "pending", "failed"],
            config.identities,
            p=[0.75, 0.18, 0.07],
        ),
        "is_synthetic_identity": identity_synthetic_labels,
    })

    identity_links = [
        {
            "customer_id": customer_id,
            "identity_id": identity_ids[index],
        }
        for index, customer_id in enumerate(customer_ids)
    ]

    next_extra_identity = config.customers

    # Shared identity connections for the relevant rings.
    for ring_id, pattern in ring_patterns.items():
        if pattern == "shared_identity_connection":
            shared_identity_id = identity_ids[next_extra_identity]
            next_extra_identity += 1

            for customer_id in ring_customer_ids[ring_id]:
                identity_links.append({
                    "customer_id": customer_id,
                    "identity_id": shared_identity_id,
                })

    # Link all remaining extra identity records to customers.
    for identity_index in range(
        next_extra_identity, config.identities
    ):
        customer_id = rng.choice(customer_ids)

        identity_links.append({
            "customer_id": customer_id,
            "identity_id": identity_ids[identity_index],
        })

    customer_identity_links = pd.DataFrame(identity_links).drop_duplicates()

    # ---------------------------------------------------------
    # 6. TRANSACTIONS
    # All generated records are transfers so that every record
    # has a source and destination account for graph construction.
    # ---------------------------------------------------------

    transaction_records = []
    transaction_counter = 1

    base_time = pd.Timestamp("2025-01-01")

    for ring_id, member_accounts in ring_members.items():
        pattern = ring_patterns[ring_id]
        ring_size = len(member_accounts)

        for transaction_number in range(config.planted_per_ring):

            if pattern == "circular_transaction_flow":
                source_position = transaction_number % ring_size
                destination_position = (source_position + 1) % ring_size

            elif pattern == "cross_provider_coordination":
                source_position = transaction_number % ring_size
                destination_position = (source_position + 1) % ring_size

            else:
                source_position = int(rng.integers(0, ring_size))
                destination_position = int(rng.integers(0, ring_size - 1))

                if destination_position >= source_position:
                    destination_position += 1

            source_index = member_accounts[source_position]
            destination_index = member_accounts[destination_position]

            source_account = account_ids[source_index]
            destination_account = account_ids[destination_index]

            timestamp = (
                base_time
                + pd.Timedelta(days=ring_number - 1)
                + pd.Timedelta(seconds=transaction_number * 60)
            )

            transaction_records.append({
                "transaction_id": f"T{transaction_counter:07d}",
                "source_account_id": source_account,
                "destination_account_id": destination_account,
                "provider_id": (
                    account_providers[source_index]
                    if pattern != "cross_provider_coordination"
                    else provider_ids[
                        transaction_number % config.providers
                    ]
                ),
                "transaction_amount": round(
                    float(rng.uniform(100, 25000)), 2
                ),
                "transaction_timestamp": timestamp,
                "transaction_type": "transfer",
                "transaction_status": "completed",
                "fraud_ring_id": ring_id,
                "is_fraud_transaction": True,
            })

            transaction_counter += 1

    planted_count = len(transaction_records)
    background_count = config.transactions - planted_count

    for _ in range(background_count):
        source_index = int(rng.integers(0, config.accounts))
        destination_index = int(rng.integers(0, config.accounts - 1))

        if destination_index >= source_index:
            destination_index += 1

        transaction_records.append({
            "transaction_id": f"T{transaction_counter:07d}",
            "source_account_id": account_ids[source_index],
            "destination_account_id": account_ids[destination_index],
            "provider_id": str(rng.choice(provider_ids)),
            "transaction_amount": round(
                float(rng.lognormal(mean=7.0, sigma=1.0)), 2
            ),
            "transaction_timestamp": (
                base_time
                + pd.Timedelta(
                    seconds=int(rng.integers(0, 365 * 24 * 60 * 60))
                )
            ),
            "transaction_type": "transfer",
            "transaction_status": str(
                rng.choice(
                    ["completed", "pending", "failed"],
                    p=[0.92, 0.05, 0.03],
                )
            ),
            "fraud_ring_id": None,
            "is_fraud_transaction": False,
        })

        transaction_counter += 1

    transactions = pd.DataFrame(transaction_records)

    return {
        "customers": customers,
        "identities": identities,
        "accounts": accounts,
        "providers": providers,
        "transactions": transactions,
        "customer_identity_links": customer_identity_links,
        "fraud_rings": fraud_rings,
    }


def save_dataset(
    datasets: dict[str, pd.DataFrame],
    output_dir: Path,
    overwrite: bool = False,
) -> None:

    if output_dir.exists() and any(output_dir.iterdir()) and not overwrite:
        raise FileExistsError(
            f"Output directory is not empty: {output_dir}. "
            "Choose another directory or explicitly use --overwrite."
        )

    output_dir.mkdir(parents=True, exist_ok=True)

    for name, dataframe in datasets.items():
        path = output_dir / f"{name}.csv"
        dataframe.to_csv(path, index=False)

    print("\nDATASET GENERATION COMPLETE")
    print("=" * 55)

    for name, dataframe in datasets.items():
        print(f"{name:28s} {len(dataframe):>10,} rows")

    print(f"\nOutput directory: {output_dir.resolve()}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate reproducible synthetic fraud graph data."
    )

    parser.add_argument(
        "--profile",
        choices=["sample", "full"],
        default="sample",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/samples/sample_v1"),
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow overwriting files in a non-empty output directory.",
    )

    args = parser.parse_args()

    config = (
        SAMPLE_CONFIG if args.profile == "sample" else FULL_CONFIG
    )

    print("SYNTHETIC FRAUD DATA GENERATOR")
    print("=" * 55)
    print(f"Profile: {args.profile}")
    print(f"Seed: {args.seed}")
    print(f"Target transactions: {config.transactions:,}")

    datasets = generate_dataset(config, seed=args.seed)
    save_dataset(datasets, args.output_dir, overwrite=args.overwrite)


if __name__ == "__main__":
    main()
