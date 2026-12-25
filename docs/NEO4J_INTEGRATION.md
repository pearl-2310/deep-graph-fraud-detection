
# Neo4j Integration

## 1. Overview

This project uses Neo4j as its graph database target.

The Neo4j adapter implements the existing `GraphAdapter` protocol and supports:

- Customer, Identity, Account, Provider and Transaction nodes.
- OWNS, USES_IDENTITY, MAINTAINS, INITIATED, RECEIVED and PROCESSED_BY relationships.
- Batch-based node and relationship writes.
- Idempotent writes using Cypher MERGE.
- Node uniqueness constraints.
- Relationship endpoint validation.
- Directed relationships.
- Separate storage of ground-truth properties.

## 2. Dependencies

The Neo4j Python driver is pinned in `requirements.txt`:

```text
neo4j==6.4.1
```

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

## 3. Configuration

Configure the following environment variables before connecting:

| Variable | Description |
|---|---|
| NEO4J_URI | Neo4j connection URI |
| NEO4J_USERNAME | Database username |
| NEO4J_PASSWORD | Database password |
| NEO4J_DATABASE | Database name; defaults to `neo4j` |

Example PowerShell configuration:

```powershell
$env:NEO4J_URI = "bolt://localhost:7687"
$env:NEO4J_USERNAME = "neo4j"
$env:NEO4J_PASSWORD = "<your-password>"
$env:NEO4J_DATABASE = "neo4j"
```

Do not commit credentials or populated environment files to Git.

## 4. Database Preparation

Start a Neo4j database and verify that its Bolt endpoint is accessible.

The adapter exposes:

- `verify_connectivity()` to verify database connectivity.
- `ensure_constraints()` to create uniqueness constraints for all supported node labels.

Call `ensure_constraints()` successfully before running the adapter compatibility check.

The adapter reports node-key uniqueness as enforced only after all required constraints have been created successfully.

## 5. Adapter Usage

The adapter is located at:

`src/fraudgraph/graph/neo4j_adapter.py`

Example connection:

```python
from fraudgraph.graph.neo4j_adapter import Neo4jGraphAdapter

adapter = Neo4jGraphAdapter()

try:
    adapter.verify_connectivity()
    adapter.ensure_constraints()
finally:
    adapter.close()
```

The existing graph loader can use this adapter through the `GraphAdapter` protocol.

The adapter accepts the existing `GraphNode` and `GraphRelationship` structures. It does not introduce a new dataset schema.

## 6. Node Storage

Nodes are merged using their `id` property.

The adapter uses allowlisted node labels and parameterized property values.

Ground-truth fields are stored separately using the prefix:

`ground_truth__`

For example:

- `fraud_ring_id` becomes `ground_truth__fraud_ring_id`.
- `is_fraud_associated` becomes `ground_truth__is_fraud_associated`.

This keeps ground-truth information distinct from ordinary node properties.

## 7. Relationship Storage

Relationships are created using their canonical types and directions.

| Relationship | Source | Target |
|---|---|---|
| OWNS | Customer | Account |
| USES_IDENTITY | Customer | Identity |
| MAINTAINS | Provider | Account |
| INITIATED | Account | Transaction |
| RECEIVED | Transaction | Account |
| PROCESSED_BY | Transaction | Provider |

Before writing relationships, the adapter checks that both endpoint nodes exist.

Missing endpoints raise an error, causing the transaction to roll back.

## 8. Transaction and Reliability Behaviour

- Each node batch is written in one Neo4j transaction.
- Each relationship batch is written in one Neo4j transaction.
- Relationship endpoint validation and relationship creation occur in the same transaction.
- MERGE supports idempotent writes.
- The existing graph loader handles batch retries.
- Supported labels and relationship types are allowlisted before being interpolated into Cypher.

## 9. Testing

Run the adapter tests:

```powershell
pytest -q tests/test_neo4j_adapter.py
```

Run the full project regression suite:

```powershell
$env:PYTHONPATH = (Resolve-Path .\src).Path + ";" + (Resolve-Path .\graph_analytics\src).Path

pytest -q tests graph_analytics\test
```

The adapter unit tests use mocked database interactions. They do not replace live Neo4j integration testing.

## 10. Current Verification Status

Verified:

- Neo4j Python driver 6.4.1 installed.
- Adapter import successful.
- Adapter capability declaration inspected.
- 13 adapter unit tests passed.
- 113 combined project tests passed on 2026-12-23 (17.25s).
- Dependency consistency check passed.
- Git whitespace check passed.
- AuraDB instance resumed successfully on 2026-12-24.
- AuraDB DNS resolution verified successfully.
- Python driver connection attempted; SSL certificate verification failed.
- Authentication and live database operations remain unverified.

Pending:

- Live Neo4j connectivity.
- Actual constraint creation and verification.
- Persistent node and relationship writes.
- Live rollback and retry validation.
- Database-backed performance and resource benchmarks.

Do not describe the database integration as production-verified until these pending checks are completed.


## 11. AuraDB Recovery Investigation (2026-12-24)

Verified:
- AuraDB Free instance is RUNNING.
- Browser Query connection works.
- `RETURN 1 AS connection_test` succeeded.
- `SHOW CURRENT USER` returned the Aura console-admin role.
- `SHOW CONSTRAINTS` returned no records.
- `SHOW INDEXES` showed two default token lookup indexes.
- Graph data count: 0 nodes and 0 relationships.
- Python SSL certificate verification now succeeds.
- Python authentication is still rejected with Unauthorized.

Pending:
- Resolve Python database authentication.
- Verify live Neo4j connectivity through Python.
- Verify constraints and persistent graph writes.
- Validate rollback, retry, and performance.

The existing Free instance has not been deleted or modified.


## 12. Live AuraDB Adapter Verification (2026-12-25)

Verified successfully against the running AuraDB Free instance using the
Neo4j Python driver and the project adapter:

- Python driver connectivity and authentication.
- Temporary Customer node creation through `write_nodes()`.
- Node read-back and property verification.
- Temporary node cleanup and cleanup verification.
- Temporary Customer-to-Account `OWNS` relationship creation through
  `write_relationships()`.
- Directed relationship read-back verification.
- Cleanup of both temporary relationship-test nodes.

Both live smoke tests passed. All temporary test records were removed.
The existing project dataset was not modified.

Still pending:
- Live uniqueness constraint creation and verification.
- Live rollback and retry validation.
- Database-backed performance and resource benchmarks.

These smoke tests verify live connectivity and basic node/relationship
adapter operations. They do not establish production readiness.

## 13. Live AuraDB Transaction Validation (2026-12-25)

Additional transaction-level verification was completed successfully
against the running AuraDB Free instance.

Verified:
- Temporary test nodes created successfully.
- A relationship with a missing endpoint was rejected.
- Atomic rollback was verified for the failed relationship batch.
- Repeating an identical relationship write did not create duplicates.
- All temporary test data was removed successfully.

The missing `Transaction` label notification occurred during the
intentional missing-endpoint test. It did not cause the test to fail.

No uniqueness constraints were created. No project dataset records
were imported or modified.

Remaining:
- Live uniqueness constraint creation and verification (requires
  separate approval).
- Database-backed performance and resource benchmarks.

Live connectivity, node writes, directed relationship writes,
rollback, retry/idempotency, and temporary-data cleanup are verified.
Production readiness is not established.
