# Graph Schema — Deep Graph Network Analytics for Syndicated Fraud Detection

## 1. Purpose

This document defines the graph structure for our synthetic syndicated fraud detection dataset.

The graph represents relationships among customers, identities, accounts, providers, and financial transactions. It supports community detection, graph embeddings, circular transaction analysis, and coordinated fraud-ring investigation.

All records and fraud patterns are synthetic.

## 2. Graph Entities (Nodes)

### 2.1 Customer

Represents an individual or organization associated with one or more financial accounts.

Properties:
- customer_id: Unique customer identifier
- customer_type: Individual or organization
- registration_date: Customer registration date
- customer_status: Active, inactive, or suspended
- risk_category: Synthetic risk category
- fraud_ring_id: Synthetic fraud-ring identifier, nullable
- is_fraud_associated: Synthetic ground-truth association label

### 2.2 Identity

Represents an identity record associated with customers.

Properties:
- identity_id: Unique identity identifier
- identity_type: Government ID, tax ID, phone, email, or other
- identity_reference: Synthetic identity reference
- verification_status: Verified, pending, or failed
- is_synthetic_identity: Synthetic identity indicator

### 2.3 Account

Represents a financial account held by a customer.

Properties:
- account_id: Unique account identifier
- account_type: Savings, current, business, or wallet
- account_created_at: Account creation timestamp
- account_status: Active, inactive, or suspended
- fraud_ring_id: Synthetic fraud-ring identifier, nullable
- is_fraud_associated: Synthetic ground-truth association label

### 2.4 Provider

Represents a bank or financial service provider.

Properties:
- provider_id: Unique provider identifier
- provider_name: Synthetic provider name
- provider_type: Bank, payment service, or financial institution
- provider_status: Active or inactive

### 2.5 Transaction

Represents an individual financial transaction.

Properties:
- transaction_id: Unique transaction identifier
- transaction_amount: Transaction amount
- transaction_timestamp: Transaction timestamp
- transaction_type: Transfer, deposit, or withdrawal
- transaction_status: Completed, pending, or failed
- fraud_ring_id: Synthetic fraud-ring identifier, nullable
- is_fraud_transaction: Synthetic ground-truth transaction label

## 3. Graph Relationships (Edges)

| Relationship | Source | Target | Meaning |
|---|---|---|---|
| OWNS | Customer | Account | Customer owns account |
| USES_IDENTITY | Customer | Identity | Customer is associated with identity |
| MAINTAINS | Provider | Account | Provider maintains account |
| INITIATED | Account | Transaction | Account sends transaction |
| RECEIVED | Transaction | Account | Account receives transaction |
| PROCESSED_BY | Transaction | Provider | Provider processes transaction |

## 4. Transaction Flow Representation

A transaction connects a source account to a destination account:

Source Account → Transaction → Destination Account

This preserves transaction-level attributes and supports multiple transactions between the same accounts.

For account-level network analysis, transaction records can also be projected into directed, weighted account-to-account edges.

Projected edge properties:
- transaction_count
- total_amount
- average_amount
- first_transaction_timestamp
- last_transaction_timestamp

## 5. Synthetic Fraud-Ring Design

The generator will include legitimate activity and synthetic suspicious activity.

Planned patterns:

1. Coordinated account groups: Multiple accounts participating in related transaction activity.
2. Circular transaction flows: Funds moving through several accounts and returning to an earlier account.
3. Shared identities: Multiple customers connected through reused identity records.
4. Synthetic identities: Fabricated identity records associated with selected accounts.
5. Cross-provider activity: Connected accounts maintained by different providers.

Fraud-ring identifiers and ground-truth labels will support controlled model evaluation.

A synthetic ground-truth label is not a real-world fraud determination.

## 6. Graph Construction Rules

- Every node must have a unique identifier within its entity type.
- Every relationship must reference existing source and target nodes.
- Transactions must preserve source account, destination account, provider, amount, and timestamp.
- Transaction direction must be maintained.
- Failed or pending transactions must not automatically be treated as completed money transfers.
- Duplicate transaction identifiers are not permitted.
- Missing or invalid relationships must be logged and investigated.
- Raw generated data must remain unchanged during graph construction.

## 7. Planned Graph Analytics

The graph structure is designed to support:

- Community detection.
- Circular transaction and cycle detection.
- Shared identity and account relationship analysis.
- Graph embeddings and Graph Neural Networks.
- Network-flow analysis.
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
- Reproducibility of graph construction.

## 9. Schema Governance

This schema is the initial shared contract for all project members.

Any structural changes must be documented and communicated to the team before implementation.

The final schema must remain consistent across the data generator, graph builder, analytics modules, fraud models, API, and dashboard.