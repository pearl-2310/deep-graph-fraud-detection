
# Graph Database Integration Readiness

## 1. Decision

**Selected graph database: Neo4j**

The project graph schema and loader interface remain unchanged.

The Neo4j implementation is being integrated through the existing `GraphAdapter` protocol.

## 2. Existing Graph Schema

### Node labels

- Customer
- Identity
- Account
- Provider
- Transaction

### Relationship types

| Type | Source | Target |
|---|---|---|
| OWNS | Customer | Account |
| USES_IDENTITY | Customer | Identity |
| MAINTAINS | Provider | Account |
| INITIATED | Account | Transaction |
| RECEIVED | Transaction | Account |
| PROCESSED_BY | Transaction | Provider |

The existing canonical schema remains documented in `docs/GRAPH_SCHEMA.md`.

Ground-truth fields must remain separate from predictive properties.

## 3. Implementation Status

| Requirement | Status |
|---|---|
| GraphAdapter protocol | Implemented |
| Graph mapping and validation | Implemented |
| Batch loader | Implemented |
| Retry and failure reporting | Implemented |
| Adapter compatibility checks | Implemented |
| Neo4j Python driver | Installed: 6.4.1 |
| Neo4j adapter | Implemented |
| Node MERGE writes | Implemented |
| Relationship MERGE writes | Implemented |
| Node uniqueness constraint creation | Implemented; live verification pending |
| Relationship endpoint validation | Implemented |
| Relationship direction preservation | Implemented |
| Ground-truth separation | Implemented |
| Adapter unit tests | 13 passed |
| Full regression suite | 113 passed |
| Live Neo4j connectivity | Verified against AuraDB |
| Live node and relationship write smoke tests | Verified; temporary records cleaned up |
| Live missing-endpoint rejection and atomic rollback | Verified |
| Live repeated relationship write / idempotency | Verified; no duplicates |
| Database-backed performance testing | Pending |

## 4. Adapter Design

Implementation:

`src/fraudgraph/graph/neo4j_adapter.py`

Tests:

`tests/test_neo4j_adapter.py`

Documentation:

`docs/NEO4J_INTEGRATION.md`

The adapter uses:

- Fixed allowlists for node labels and relationship types.
- Parameterized Cypher values.
- MERGE for idempotent node and relationship writes.
- One transaction per node batch.
- One transaction per relationship batch.
- Endpoint validation before relationship creation.
- Uniqueness constraints on node IDs.
- A `ground_truth__` prefix for ground-truth properties.

The adapter declares uniqueness enforcement only after `ensure_constraints()` succeeds.

## 5. Existing Scale Validation

Previous mock-based scale validation covered a five-times dataset scale:

| Metric | Count |
|---|---:|
| Nodes | 18,800 |
| Relationships | 39,790 |
| Total records | 58,590 |

These results validate the mock-based loader workflow only.

They do not establish Neo4j throughput, persistent storage capacity, or production performance.

## 6. Test Evidence

Latest combined regression command:

```powershell
$env:PYTHONPATH = (Resolve-Path .\src).Path + ";" + (Resolve-Path .\graph_analytics\src).Path

pytest -q tests graph_analytics\test
```

Latest result:

`113 passed in 17.25s (2026-12-23)`

Additional checks:

- Neo4j adapter tests: 13 passed.
- `python -m pip check`: No broken requirements found.
- `git diff --check`: Passed; Git displayed a Windows line-ending warning for requirements.txt.

## 7. Environment Limitation

The Docker CLI and Docker Compose are installed.

However, the Docker daemon was unavailable during the initial environment inspection because Docker Desktop was not running and its executable was not found at the checked standard installation path.

Consequently, a live Neo4j instance has not yet been started or verified.

## 8. Remaining Work

1. Create and inspect uniqueness constraints (requires separate approval).
2. Run database-backed performance and resource benchmarks.
3. Record benchmark conditions and actual database resource observations.

## 9. Dataset Governance

The frozen dataset remains unchanged.

`data/samples/sample_v1` must remain immutable.

Any future dataset or canonical schema changes require team agreement and must not be bundled into the database adapter implementation.

## 10. Overall Assessment

**Adapter implementation: Unit-tested**

**Project regression: Passed**

**Live Neo4j integration: Pending**

Latest environment update (2026-12-24):
- AuraDB instance resumed.
- DNS resolution successful.
- Python connectivity blocked by SSL certificate verification.
- Authentication, constraints, persistent writes, rollback/retry, and performance checks remain pending.

The project has a tested Neo4j adapter implementation, but database integration must not be marked complete until live database validation succeeds.

## 11. AuraDB Recovery Investigation (2026-12-24)

- Browser Query access verified.
- Database currently reports zero nodes and zero relationships.
- No constraints were found.
- Only default token lookup indexes were observed.
- Python SSL verification fixed.
- Python authentication remains pending.
- Existing Free instance preserved; no deletion or paid upgrade performed.

Live database integration remains unverified.


## 12. Live AuraDB Adapter Verification (2026-12-25)

Verified successfully against the running AuraDB Free instance:

- Python driver connectivity and authentication.
- Adapter node write and read-back.
- Adapter directed `OWNS` relationship write and read-back.
- Cleanup of all temporary test records.

Both live adapter smoke tests passed. The existing project dataset was not
modified.

Still pending:
- Live uniqueness constraint creation and verification.
- Live rollback and retry validation.
- Database-backed performance and resource benchmarks.

Live connectivity and basic node/relationship adapter operations are verified.
Full production readiness is not yet established.


## 13. Live AuraDB Transaction Validation (2026-12-25)

Additional live transaction checks completed successfully:

| Check | Result |
|---|---|
| Temporary node creation | Passed |
| Missing relationship endpoint rejection | Passed |
| Atomic relationship-batch rollback | Passed |
| Repeated relationship write | Passed; no duplicates |
| Temporary test-data cleanup | Passed |

The missing `Transaction` label warning was emitted during the
intentional missing-endpoint test. The test itself passed.

No uniqueness constraints were created. The project dataset remains
untouched.

**Verified:** Live connectivity, node and relationship writes,
directed relationship behavior, missing-endpoint rejection,
transaction rollback, idempotent repeated writes, and cleanup.

**Pending:** Live uniqueness constraint creation and verification,
plus database-backed performance and resource benchmarks.

**Assessment:** Live adapter transaction behavior is verified.
Production readiness is not established.
