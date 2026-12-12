# Model card: fraud-risk classifier

## Intended use
Decision support for human fraud investigators: rank users and accounts by structural risk so analysts review the most
suspicious clusters first. It is not an automated decision-maker and a flag is not proof of fraud.

## Training data
Features are derived only from graph structure (degree, clustering, community statistics, shared device / IP exposure,
cycle participation, round-trip flow and node embeddings). No feature reads the fraud label.

