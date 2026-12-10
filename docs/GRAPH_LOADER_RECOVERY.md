# Graph Loader Execution and Recovery Guide

## 1. Purpose

This document describes the database-independent graph loading framework, its execution reports, logging events, retry behaviour, and recovery procedures.

The loader processes graph nodes and relationships through a GraphAdapter interface.

Database-specific implementation is intentionally deferred until the team selects a graph database.

## 2. Loading Sequence

The loader follows this sequence:

1. Validate the graph mapping.
2. Load customer, identity, account, provider, and transaction nodes.
3. Divide records into configurable batches.
4. Record batch execution events.
5. Retry failed batches according to the configured retry policy.
6. Load relationships only when all node batches succeed.
7. Generate a LoadSummary containing execution statistics and failures.

The original synthetic CSV dataset remains unchanged.

## 3. Batch Processing

The default batch size is 500 records.

The batch size can be configured when calling load_graph_mapping().

Nodes are loaded before relationships to preserve endpoint availability.

Relationships are not attempted when any node batch permanently fails.

## 4. Retry Policy

The loader supports configurable retries.

Default configuration:

- Maximum retries: 2
- Initial retry delay: 0.5 seconds
- Backoff strategy: Exponential
- Maximum attempts: 3, including the initial attempt

The retry delay increases after each failed attempt.

Retry operations require atomic and idempotent adapter writes.

Database adapters must prevent duplicate records when the same batch is submitted again.

## 5. Structured Logging

The loader records the following event types:

- graph_load_started
- graph_batch_started
- graph_batch_succeeded
- graph_batch_retry_scheduled
- graph_batch_failed
- graph_load_finished

These events support batch-level monitoring and troubleshooting.

The application must configure an appropriate Python logging handler to persist logs to a file or external logging system.

## 6. Execution Summary

LoadSummary records:

- Total, loaded, failed, and skipped nodes.
- Total, loaded, failed, and skipped relationships.
- Batches attempted, succeeded, and failed.
- Retry attempts.
- Failure details.
- Execution start and finish timestamps.
- Total execution duration.
- Overall PASS or FAIL status.

The summary can be converted into a JSON-compatible dictionary using to_dict().

The write_json() method exports the execution summary to a JSON file.

## 7. Failure Investigation

For every permanent batch failure, inspect:

- Loading phase: nodes or relationships.
- Target node label or relationship group.
- Batch number.
- Record count.
- Number of attempts.
- Exception type.
- Error message.

### Node loading failure

If a node batch permanently fails:

1. Inspect the failure details.
2. Check database connectivity and adapter configuration.
3. Verify that the batch write is atomic.
4. Confirm that the adapter supports idempotent writes.
5. Correct the underlying issue before rerunning the mapping.

Relationships are not loaded when any node batch permanently fails.

### Relationship loading failure

If a relationship batch permanently fails:

1. Inspect its batch number and error message.
2. Verify that both endpoint nodes exist.
3. Check the relationship type and direction.
4. Verify database permissions and adapter behaviour.
5. Correct the underlying issue before rerunning.

Previously successful batches may already have been committed.

## 8. Safe Recovery Procedure

1. Preserve the execution JSON report and relevant logs.
2. Identify the failed phase and batch.
3. Inspect the exception and underlying cause.
4. Correct the database or adapter issue.
5. Confirm that adapter writes are atomic and idempotent.
6. Rerun the graph mapping.
7. Verify node and relationship counts.
8. Run graph integrity validation.
9. Save the new execution summary.

### Important recovery limitation

The current loader does not maintain persistent batch checkpoints.

A new invocation starts loading from the beginning rather than automatically resuming from the last successful batch.

Therefore, adapters must support idempotent writes to make full reruns safe.

## 9. Data Integrity Safeguards

- The shared synthetic dataset is frozen.
- Graph mapping validation runs before loading.
- Node records are loaded before relationships.
- Invalid graph structures are rejected before adapter writes.
- Failed node batches prevent relationship loading.
- Ground-truth fields remain separate from ordinary node properties.
- No database-specific credentials are stored in the loader.

## 10. Current Implementation Status

Completed components:

- Database-independent graph mapping.
- Graph integrity validation.
- Graph construction audit.
- Database adapter interface.
- Batch-based node and relationship loading.
- Retry and exponential backoff.
- Structured execution logging.
- JSON execution summaries.
- Automated tests using mock graph adapters.

No production graph database connection has been established by this framework yet.

Database-specific implementation remains dependent on the team's database selection.
