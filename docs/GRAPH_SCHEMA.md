# Graph Schema — Deep Graph Network Analytics for Syndicated Fraud Detection

## 1. Purpose

This document defines the graph structure for our synthetic syndicated fraud detection dataset.

The graph represents relationships among customers, identities, accounts, providers, and financial transactions. It supports community detection, graph embeddings, circular transaction analysis, network-flow analysis, and coordinated fraud-ring investigation.

All records and fraud patterns are synthetic and reproducible. Ground-truth labels represent deliberately planted patterns for experimentation and evaluation, not confirmed real-world fraud.

## 2. Graph Entities (Nodes)

### 2.1 Customer

Represents an individual or business associated with one or more financial accounts.

Properties:

- customer_id: Unique customer identifier
- customer_type: Individual or business
- registration_date: Customer registration date
- customer_status: Active, inactive, or suspended
- risk_category: Synthetic customer risk category
- fraud_ring_id: Associated synthetic fraud-ring identifier, nullable
- is_fraud_associated: Ground-truth indicator of participation in a planted fraud ring

### 2.2 Identity

Represents an identity record associated with one or more customers.

Properties:

- identity_id: Unique identity identifier
- identity_type: Government ID, tax ID, phone, email, or other
- identity_reference: Synthetic identity reference
- verification_status: Verified, pending, or failed
- is_synthetic_identity: Ground-truth indicator of a deliberately fabricated identity

### 2.3 Account

Represents a financial account held by a customer and maintained by a provider.

Properties:

- account_id: Unique account identifier
- customer_id: Identifier of the owning customer
- provider_id: Identifier of the maintaining provider
- account_type: Savings, current, business, or wallet
- account_created_at: Account creation timestamp
- account_status: Active, inactive, or suspended
- fraud_ring_id: Associated synthetic fraud-ring identifier, nullable
- is_fraud_associated: Ground-truth indicator of participation in a planted fraud ring

### 2.4 Provider

Represents a bank or financial service provider.

Properties:

- provider_id: Unique provider identifier
- provider_name: Synthetic provider name
- provider_type: Bank, payment service, or financial institution
- provider_status: Active or inactive

### 2.5 Transaction

Represents an individual financial transaction between two accounts.

Properties:

- transaction_id: Unique transaction identifier
- transaction_amount: Transaction amount
- transaction_timestamp: Transaction date and time
- transaction_type: Transfer, deposit, or withdrawal
- transaction_status: Completed, pending, or failed
- fraud_ring_id: Associated planted fraud-ring identifier, nullable
- is_fraud_transaction: Ground-truth indicator of a deliberately planted ring transaction

The source account, destination account, and transaction provider are represented through graph relationships rather than duplicated as transaction-node properties.

## 3. Graph Relationships (Edges)

| Relationship | Source | Target | Meaning |
|---|---|---|---|
| OWNS | Customer | Account | Customer owns account |
| USES_IDENTITY | Customer | Identity | Customer is associated with identity |
| MAINTAINS | Provider | Account | Provider maintains account |
| INITIATED | Account | Transaction | Account sends transaction |
| RECEIVED | Transaction | Account | Account receives transaction |
| PROCESSED_BY | Transaction | Provider | Provider processes transaction |

### 3.1 Relationship Data Sources

- OWNS relationships are constructed using `accounts.csv` and its `customer_id` field.
- USES_IDENTITY relationships are constructed from `customer_identity_links.csv`.
- MAINTAINS relationships are constructed using `accounts.csv` and its `provider_id` field.
- INITIATED, RECEIVED, and PROCESSED_BY relationships are constructed using `transactions.csv`.
- The transaction `provider_id` determines its PROCESSED_BY relationship.

Every relationship must reference valid source and target nodes.

## 4. Transaction Flow Representation

A transaction connects a source account to a destination account:

Source Account → Transaction → Destination Account

This representation preserves transaction-level attributes and supports multiple transactions between the same accounts.

For account-level network analysis, transaction records can also be projected into directed, weighted account-to-account edges.

Projected edge properties:

- transaction_count
- total_amount
- average_amount
- first_transaction_timestamp
- last_transaction_timestamp

Only completed transactions should contribute to completed money-flow projections. Pending and failed transactions may be retained for behavioral analysis but must not automatically be interpreted as completed transfers.

## 5. Synthetic Fraud-Ring Design

The generator will include legitimate background activity and deliberately planted synthetic suspicious activity.

The initial design includes five primary fraud-pattern categories:

1. Coordinated account groups: Multiple accounts participating in related transaction activity.
2. Circular transaction flows: Funds moving through several accounts and returning to an earlier account.
3. Shared identities: Multiple customers connected through reused identity records.
4. Synthetic identities: Fabricated identity records associated with selected customers.
5. Cross-provider activity: Connected accounts maintained by different providers.

The initial design targets 50 planted fraud rings distributed across these five categories.

Fraud-ring identifiers and ground-truth labels will support controlled model evaluation.

A synthetic ground-truth label is not a real-world fraud determination.

### 5.1 Fraud Ring Metadata — `fraud_rings.csv`

This file stores reference metadata for planted fraud rings.

Properties:

- fraud_ring_id: Unique planted fraud-ring identifier
- primary_pattern_type: Primary synthetic fraud-pattern category
- ring_size: Number of participating accounts
- planted_transaction_count: Number of deliberately planted transactions

Fraud-ring metadata is retained as a reference dataset and is not represented as a separate graph node in the initial schema.

Ring membership is represented through the relevant customer, account, and transaction properties.

## 6. Graph Construction Rules

- Every node must have a unique identifier within its entity type.
- Every relationship must reference existing source and target nodes.
- Customer-to-account relationships must match the `customer_id` field in `accounts.csv`.
- Customer-to-identity relationships must match the records in `customer_identity_links.csv`.
- Account-to-provider relationships must match the `provider_id` field in `accounts.csv`.
- Transaction source, destination, and provider relationships must match the corresponding fields in `transactions.csv`.
- Transactions must preserve source account, destination account, provider, amount, and timestamp.
- Transaction direction must be maintained.
- Failed or pending transactions must not automatically be treated as completed money transfers.
- Duplicate transaction identifiers are not permitted.
- Missing or invalid relationships must be logged and investigated.
- Raw generated data must remain unchanged during graph construction.
- Ground-truth labels and fraud-ring identifiers must not be used as predictive input features.

## 7. Planned Graph Analytics

The graph structure is designed to support:

- Community detection.
- Circular transaction and cycle detection.
- Shared identity and account relationship analysis.
- Graph embeddings and Graph Neural Networks.
- Network-flow analysis.
- Cross-provider relationship analysis.
- Entity-level and fraud-ring-level risk scoring.

Algorithms will be selected based on the generated data and project requirements.

## 8. Data and Graph Integrity

The graph builder must validate:

- Node uniqueness.
- Relationship endpoint validity.
- Referential integrity.
- Transaction direction and timestamps.
- Transaction amount validity.
- Consistency of synthetic ground-truth labels.
- Fraud-ring membership consistency.
- Reproducibility of graph construction.
- Correct handling of failed and pending transactions.

## 9. Schema Governance

This schema is the initial shared contract for all project members.

Any structural changes must be documented and communicated to the team before implementation.

The final schema must remain consistent across the data generator, graph builder, analytics modules, fraud models, API, and dashboard.

The data dictionary and fraud-pattern design document provide the corresponding dataset fields, label definitions, and generation requirements.