# Graph Loading Performance Benchmark

## 1. Purpose

This benchmark evaluates the database-independent graph loader across different batch sizes.

It measures Python-side graph validation, batching overhead, adapter invocation overhead, and execution throughput.

It does not represent production graph database performance.

## 2. Dataset

The benchmark uses the frozen synthetic sample dataset.

| Entity | Count |
|---|---:|
| Customer | 500 |
| Identity | 550 |
| Account | 700 |
| Provider | 10 |
| Transaction | 2,000 |
| Total nodes | 3,760 |
| Total relationships | 7,958 |
| Total records | 11,718 |

The dataset was not modified during benchmarking.

## 3. Benchmark Configuration

- Adapter: CountingGraphAdapter (mock)
- Batch sizes: 100, 500, 1,000
- Repetitions per batch size: 3
- Total benchmark runs: 9
- Maximum retries: 0
- Each run uses a fresh adapter instance.

## 4. Results

| Batch Size | Successful Runs | Median Time (s) | Median Throughput (records/s) |
|---:|---:|---:|---:|
| 100 | 3/3 | 0.009339 | 1,254,805.37 |
| 500 | 3/3 | 0.008141 | 1,439,433.96 |
| 1,000 | 3/3 | 0.008744 | 1,340,149.59 |

All nine benchmark runs loaded all 3,760 nodes and 7,958 relationships successfully.

No failed batches or retries were recorded.

## 5. Observations

Batch size 500 produced the lowest median execution time and highest median throughput in this experiment.

Batch size 1,000 required fewer batch operations than the other configurations, but its measured median time was higher than batch size 500.

These results describe only the current counting mock adapter and benchmark environment.

They should not be used as a definitive production batch-size recommendation.

## 6. Limitations

The benchmark uses an in-memory counting adapter.

It does not measure:

- Real database transaction latency.
- Network communication.
- Database indexing overhead.
- Disk persistence.
- Database query execution.
- Concurrent database workloads.
- Database memory consumption.

The short execution times are particularly sensitive to local system scheduling and timing variation.

Only three repetitions were performed per batch size.

## 7. Production Benchmarking Plan

After the team selects its graph database:

1. Implement the database-specific GraphAdapter.
2. Verify atomic and idempotent batch writes.
3. Run the same benchmark against the real database.
4. Compare multiple batch sizes and repetitions.
5. Measure database-side execution time and resource usage.
6. Test with larger datasets.
7. Evaluate transaction failures and retry behaviour.
8. Select a production batch size based on measured results.

## 8. Output Artifact

The detailed nine-run benchmark results are saved in:

`reports/graph_loader_benchmark_mock.json`

The JSON report contains individual run measurements, aggregate summaries, batch counts, throughput, and execution status.

## 9. Conclusion

The database-independent benchmark framework is implemented and tested.

All nine mock-adapter benchmark runs completed successfully.

The measured results provide an initial reference for future database-specific performance testing.
