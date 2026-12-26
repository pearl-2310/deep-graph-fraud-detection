# Model card: fraud-risk classifier

## Intended use
Decision support for human fraud investigators: rank users and accounts by structural risk so analysts review the most
suspicious clusters first. It is not an automated decision-maker and a flag is not proof of fraud.

## Training data
Features are derived only from graph structure (degree, clustering, community statistics, shared device / IP exposure,
cycle participation, round-trip flow and node embeddings). No feature reads the fraud label.

## Evaluation
Evaluated on held-out *rings* (stratified by ring type) so test fraud comes from syndicates never seen in training, repeated
over several splits. See `artifacts/metrics.json` after running the pipeline, and the ablation table in the taxonomy report.

## Limitations and risks
The bundled dataset is synthetic; real rings are noisier. Precision at a fixed threshold depends on the base fraud rate.
Shared devices (families, offices) can create false positives. New-entity scoring is an approximation.

## Maintenance
Re-train when the graph changes materially, re-check the threshold on recent confirmed cases, and monitor flagged-cluster
precision reported by investigators.
