# Dataset Handoff Guide
## Deep Graph Network Analytics for Syndicated Fraud Detection

## 1. Purpose

This document explains the shared synthetic sample dataset and
provides instructions for all project members.

Dataset location: `data/samples/sample_v1/`
Dataset ID: `sample_v1`
Profile: sample
Generation seed: 42

All records and fraud patterns are synthetic. Ground-truth labels
are intended for experimentation, not real-world fraud decisions.

## 2. Dataset Inventory

| File | Rows | Description |
|---|---:|---|
| customers.csv | 500 | Customer records |
| identities.csv | 550 | Identity records |
| accounts.csv | 700 | Financial accounts |
| providers.csv | 10 | Financial providers |
| transactions.csv | 2000 | Financial transactions |
| customer_identity_links.csv | 558 | Customer-identity links |
| fraud_rings.csv | 10 | Planted fraud-ring metadata |

The sample contains five fraud-pattern categories:
- Coordinated account groups
- Circular transaction flows
- Shared identity connections
- Synthetic identity activity
- Cross-provider coordination

There are 10 planted fraud rings, with 20 planted transactions
per ring.

## 3. Graph Entities

The graph contains five node types:

- Customer
- Identity
- Account
- Provider
- Transaction

Fraud-ring metadata remains in fraud_rings.csv.
The initial graph schema does not create FraudRing nodes.

## 4. Graph Relationships

| Relationship | Source | Target | Source file |
|---|---|---|---|
| OWNS | Customer | Account | accounts.csv |
| USES_IDENTITY | Customer | Identity | customer_identity_links.csv |
| MAINTAINS | Provider | Account | accounts.csv |
| INITIATED | Account | Transaction | transactions.csv |
| RECEIVED | Transaction | Account | transactions.csv |
| PROCESSED_BY | Transaction | Provider | transactions.csv |

Important:
- accounts.csv provider_id identifies the maintaining provider.
- transactions.csv provider_id identifies the processing provider.
- These providers may differ.
- Transaction direction must be preserved.

## 5. Ground-Truth Labels

Important fields:

- customers.csv: fraud_ring_id, is_fraud_associated
- accounts.csv: fraud_ring_id, is_fraud_associated
- identities.csv: is_synthetic_identity
- transactions.csv: fraud_ring_id, is_fraud_transaction
- fraud_rings.csv: primary_pattern_type, ring_size,
  planted_transaction_count

These fields represent synthetic ground truth.

Do not use fraud labels or fraud_ring_id as predictive model
input features.

An entity associated with a planted ring does not mean every
transaction involving that entity is fraudulent.

## 6. Data Handling Rules

1. Treat sample_v1 as a shared project data contract.
2. Do not regenerate, overwrite, or modify its CSV files.
3. Do not change the agreed graph schema without team approval.
4. Preserve transaction IDs, direction, timestamps, and amounts.
5. Validate relationship endpoints before graph insertion.
6. Keep pending and failed transactions distinct from completed ones.
7. Log invalid records rather than silently discarding them.
8. Keep graph construction separate from the original CSV files.

## 7. Integrity Verification

The manifest.json file records the SHA-256 hash, row count,
and file size of each CSV file.

Run the following from the repository root in PowerShell:

    $manifest = Get-Content "data/samples/sample_v1/manifest.json" -Raw | ConvertFrom-Json

    foreach ($item in $manifest.files) {
        $path = "data/samples/sample_v1/$($item.file)"
        $actual = (Get-FileHash $path -Algorithm SHA256).Hash

        if ($actual -eq $item.sha256) {
            Write-Host "$($item.file): PASS" -ForegroundColor Green
        } else {
            Write-Host "$($item.file): FAIL" -ForegroundColor Red
        }
    }

All seven CSV files should report PASS.

## 8. Existing Validation Results

Recorded validation results:

- Data quality: 31/31 checks passed.
- Automated tests: 8/8 passed.
- Reproducibility verification: passed.
- Integrity verification: 7/7 hashes passed.

Repeat these checks after obtaining a fresh checkout.

## 9. Team Responsibilities

- Member 1: Data and Graph Database.
- Member 2: Graph Analytics and Embeddings.
- Member 3: Detection and Modelling.
- Member 4: Serving, Dashboard and Reporting.

All members should use the same dataset and graph schema.

## 10. Database Loading

The current source package contains the dataset generator
and quality validator. A graph database loader has not yet
been implemented in the inspected source package.

Database selection and loading instructions must be agreed
with the team before database-specific implementation.

## 11. Dataset Freeze

Following the December 2, 2026 team handoff:

- The shared sample CSV files are frozen.
- manifest.json is the integrity reference.
- The agreed graph schema is frozen.
- Changes require explicit team agreement.
- New analytics, models, tests, and integration modules
  should be developed separately from the frozen dataset.

---

This document is the handoff reference for sample_v1.
