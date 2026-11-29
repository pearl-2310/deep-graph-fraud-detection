# Synthetic Fraud Pattern Design

## 1. Purpose

This document defines how the synthetic dataset will represent normal financial activity and deliberately planted coordinated fraud patterns for the Deep Graph Network Analytics for Syndicated Fraud Detection project.

All records are synthetically generated. Fraud labels represent known planted patterns in this dataset and must not be interpreted as confirmed real-world fraud.

## 2. Initial Dataset Targets

| Dataset | Target records |
|---|---:|
| Customers | 5,000 |
| Identities | 5,500 |
| Accounts | 7,000 |
| Providers | 10 |
| Transactions | 100,000 |
| Planted fraud rings | 50 |

These are generation targets, not verified counts. Final counts will be checked after generation.

## 3. Fraud Ring Design

We will plant 50 coordinated fraud rings.

| Primary pattern | Number of rings |
|---|---:|
| Coordinated account groups | 15 |
| Circular transaction flows | 10 |
| Shared identity connections | 10 |
| Synthetic identity activity | 10 |
| Cross-provider coordination | 5 |
| **Total** | **50** |

Each ring will involve approximately 4–10 participating accounts.

The pattern categories describe each ring's primary construction. A ring may contain additional suspicious characteristics.

## 4. Fraud Pattern Definitions

### 4.1 Coordinated Account Groups

Multiple accounts participate in coordinated transactions within a defined time window.

Expected characteristics:
- Repeated transfers between participating accounts.
- Concentrated transaction activity.
- Shared timing or behavioral patterns.
- Connected accounts forming identifiable graph communities.

### 4.2 Circular Transaction Flows

Transactions form directed cycles in which funds move through multiple accounts and may eventually return to an earlier account.

Expected characteristics:
- Three or more participating accounts.
- Directed transaction paths.
- Chronologically valid transfers.
- Verifiable cycles in the generated transaction graph.

### 4.3 Shared Identity Connections

Multiple customers use the same identity record or identity reference.

Expected characteristics:
- Shared identity relationships.
- Multiple customer-to-identity links.
- Connected accounts belonging to the participating customers.
- Detectable identity-based graph connections.

### 4.4 Synthetic Identity Activity

Fabricated identity records are deliberately introduced into selected planted rings.

Expected characteristics:
- Identity records marked as synthetic in the ground truth.
- Validly structured but artificially generated identity attributes.
- Connections to participating customers and accounts.
- Distinction between a synthetic identity and a confirmed fraudulent transaction.

### 4.5 Cross-Provider Coordination

Accounts associated with multiple providers participate in coordinated transaction activity.

Expected characteristics:
- Transactions involving accounts across providers.
- Coordinated activity within a defined time window.
- Multiple provider relationships represented in the graph.
- Detectable cross-provider network patterns.

## 5. Transaction Distribution

The initial target is:

- 5,000 deliberately planted ring transactions.
- 95,000 background transactions.

The 5,000 planted transactions will be distributed across the 50 rings, targeting approximately 100 per ring.

Background transactions will represent ordinary financial activity, including transfers between unrelated customers and accounts.

These figures are generation targets. Actual distributions will be measured and documented after generation.

## 6. Ground-Truth Labels

### Transaction-level labels

- `is_fraud_transaction`: True only for transactions deliberately planted as part of a fraud ring.
- `fraud_ring_id`: Identifies the planted ring for ring transactions; otherwise null.

### Account-level labels

- `is_fraud_associated`: True when an account participates in a planted ring.
- `fraud_ring_id`: Identifies its associated ring; otherwise null.

### Customer-level labels

- `is_fraud_associated`: True when a customer participates in a planted ring.
- `fraud_ring_id`: Identifies its associated ring; otherwise null.

### Identity-level labels

- `is_synthetic_identity`: True when an identity was deliberately generated as a fabricated identity.
- Synthetic identity status does not automatically mean that every transaction connected to that identity is fraudulent.

### Ring-level labels

The `fraud_rings.csv` file will describe each planted ring, including its ring ID, primary pattern type, and ground-truth metadata.

## 7. Relationship Data

Customer-to-identity relationships will be stored separately in:

`customer_identity_links.csv`

This allows:
- One customer to have multiple identities.
- One identity to be linked to multiple customers.
- Shared identity patterns to be represented without duplicating identity nodes.

The relationship file will contain customer IDs and identity IDs and will be validated against the corresponding entity tables.

## 8. Label Integrity and Data Leakage Prevention

- Ground-truth labels are for evaluation and validation.
- Fraud labels and ring IDs must not be used as predictive input features.
- A ring-associated account may also perform legitimate background transactions.
- Do not label every transaction involving a ring-associated account as fraudulent.
- Suspicious graph connections alone do not establish a fraud label.
- Preserve ground-truth labels separately from model feature preparation.
- Evaluation splits should consider ring membership when testing generalization to unseen rings.

## 9. Reproducibility

- Use a fixed random seed.
- Generate the same records when the same configuration and seed are used.
- Keep raw generated CSV files unchanged after creation.
- Store processed outputs separately.
- Document generation parameters and record counts.
- Avoid silently replacing existing generated datasets.

## 10. Data Quality and Validation

The generator and validation process must check:

- Unique primary IDs in each entity table.
- Valid foreign-key references.
- Valid customer-to-identity relationships.
- Valid account ownership and provider relationships.
- Positive transaction amounts.
- Valid timestamps and transaction statuses.
- No invalid or unintended duplicate records.
- Correct planted fraud-ring counts.
- Correct label-to-ring consistency.
- Chronological validity of circular transaction flows.
- Existence of intended graph patterns.
- Expected background and planted transaction distributions.

Any failed checks must be reported rather than silently ignored.

## 11. Limitations

This is a controlled synthetic dataset. Its planted patterns are designed to test graph construction, network analytics, and fraud-detection methods.

Strong performance on this dataset does not prove that the system will detect real-world fraud. Results must be reported with this limitation clearly stated.