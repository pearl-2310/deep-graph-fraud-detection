# Data Dictionary
## Deep Graph Network Analytics for Syndicated Fraud Detection

### 1. Purpose

This document defines the entities, attributes, and relationship data used to identify coordinated fraud patterns across customers, accounts, providers, identities, and financial transactions.

The project uses a reproducible, self-generated synthetic dataset. All fraud labels represent deliberately planted ground truth for experimentation and evaluation, not confirmed real-world fraud.

### 2. Core Data Entities

#### 2.1 Customers — `customers.csv`

| Field | Description |
|---|---|
| customer_id | Unique customer identifier |
| customer_type | Individual or business |
| registration_date | Customer registration date |
| customer_status | Current customer status |
| risk_category | Synthetic customer risk category |
| fraud_ring_id | Associated planted fraud ring identifier; nullable |
| is_fraud_associated | Ground-truth indicator of participation in a planted ring |

#### 2.2 Accounts — `accounts.csv`

| Field | Description |
|---|---|
| account_id | Unique account identifier |
| customer_id | Associated customer identifier |
| account_type | Type of account |
| provider_id | Associated provider identifier |
| account_created_at | Account creation timestamp |
| account_status | Current account status |
| fraud_ring_id | Associated planted fraud ring identifier; nullable |
| is_fraud_associated | Ground-truth indicator of participation in a planted ring |

#### 2.3 Providers — `providers.csv`

| Field | Description |
|---|---|
| provider_id | Unique provider identifier |
| provider_type | Provider category |
| provider_name | Synthetic provider name |
| provider_status | Provider status |

#### 2.4 Identities — `identities.csv`

| Field | Description |
|---|---|
| identity_id | Unique identity identifier |
| identity_type | Type of identity |
| identity_reference | Synthetic identity reference |
| verification_status | Identity verification status |
| is_synthetic_identity | Ground-truth indicator of a deliberately fabricated identity |

#### 2.5 Transactions — `transactions.csv`

| Field | Description |
|---|---|
| transaction_id | Unique transaction identifier |
| source_account_id | Sending account identifier |
| destination_account_id | Receiving account identifier |
| provider_id | Transaction provider identifier |
| transaction_amount | Transaction amount |
| transaction_timestamp | Transaction date and time |
| transaction_type | Transfer, deposit, or withdrawal |
| transaction_status | Completed, pending, or failed |
| fraud_ring_id | Associated planted fraud ring identifier; nullable |
| is_fraud_transaction | Ground-truth indicator of a deliberately planted ring transaction |

### 3. Relationship Data

#### 3.1 Customer Identity Links — `customer_identity_links.csv`

This file represents the many-to-many relationship between customers and identities.

| Field | Description |
|---|---|
| customer_id | References a customer in `customers.csv` |
| identity_id | References an identity in `identities.csv` |

Relationship rules:
- One customer may be associated with multiple identities.
- One identity may be associated with multiple customers.
- Shared identity connections will be used to construct selected planted fraud patterns.
- Both identifiers must reference existing records.

### 4. Fraud Ring Metadata

#### 4.1 Fraud Rings — `fraud_rings.csv`

| Field | Description |
|---|---|
| fraud_ring_id | Unique planted fraud ring identifier |
| primary_pattern_type | Primary synthetic fraud pattern category |
| ring_size | Number of participating accounts |
| planted_transaction_count | Number of deliberately planted transactions |

The initial dataset design targets 50 planted rings across five primary pattern categories.

### 5. Ground-Truth Label Definitions

| Entity | Ground-truth field | Meaning |
|---|---|---|
| Customer | is_fraud_associated | Customer participates in a planted ring |
| Account | is_fraud_associated | Account participates in a planted ring |
| Identity | is_synthetic_identity | Identity was deliberately fabricated |
| Transaction | is_fraud_transaction | Transaction was deliberately planted as a ring transaction |
| Customer, Account, Transaction | fraud_ring_id | Identifies the associated planted ring |

Important rules:
- A ring-associated account may also perform legitimate background transactions.
- Not every transaction involving a ring-associated account is fraudulent.
- A synthetic identity does not automatically make every connected transaction fraudulent.
- Null ring IDs indicate no assigned planted-ring membership.
- Suspicious network activity alone does not establish a fraud label.

### 6. Key Analytical Requirements

- Identify relationships across multiple entity types.
- Detect shared identity and account connections.
- Analyze transaction flows between connected accounts.
- Identify suspicious communities and coordinated activity.
- Investigate circular transaction patterns.
- Analyze cross-provider relationships.
- Evaluate detection against the planted ground-truth labels.

### 7. Data Quality Requirements

- Validate required fields and data types.
- Identify missing and duplicate records.
- Validate unique entity and transaction identifiers.
- Validate all foreign-key and relationship references.
- Check transaction amounts and timestamps.
- Verify customer-to-identity relationships.
- Validate fraud-ring membership and ground-truth labels.
- Verify intended circular transaction patterns.
- Preserve original raw generated data.
- Maintain an auditable record of data cleaning and processing.

### 8. Data Leakage Prevention

Ground-truth fields are intended for validation and evaluation.

The following fields must not be used as predictive input features:

- `fraud_ring_id`
- `is_fraud_associated`
- `is_fraud_transaction`
- `is_synthetic_identity`

Feature preparation and evaluation must keep ground-truth labels separate from model inputs.

### 9. Initial Dataset Targets

| Dataset | Target records |
|---|---:|
| Customers | 5,000 |
| Identities | 5,500 |
| Accounts | 7,000 |
| Providers | 10 |
| Transactions | 100,000 |
| Planted fraud rings | 50 |

The initial transaction target consists of approximately 5,000 planted ring transactions and 95,000 background transactions.

These are design targets. Actual generated counts and distributions must be verified and documented.

### 10. Important Notes

- All records are synthetic and reproducible using a fixed random seed.
- Raw generated data must remain unchanged after generation.
- Processed datasets must be stored separately.
- Ground-truth labels represent planted patterns, not confirmed real-world fraud.
- Model performance on synthetic data does not guarantee real-world fraud detection performance.