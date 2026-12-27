
# Deep Graph Network Analytics for Syndicated Fraud Detection

## 1. Project Overview

Deep Graph Network Analytics for Syndicated Fraud Detection is a graph-based fraud detection system designed to identify suspicious relationships and coordinated activities among users, accounts, devices and transactions.

Traditional rule-based systems often examine one account at a time and may miss coordinated fraud patterns involving multiple connected entities.

This project models transaction relationships as a property graph and combines graph analytics, community detection, node embeddings and machine learning to identify suspicious patterns.

The system also provides a FastAPI backend and a Streamlit investigator dashboard.

## 2. Key Features

- Synthetic transaction data generation.
- Property graph construction using NetworkX.
- Graph metrics and community detection.
- Node embeddings and embedding validation.
- Cycle and round-trip transaction analysis.
- Risk scoring and machine learning.
- Fraud taxonomy classification.
- Automated fraud taxonomy reporting.
- REST API for existing and new entity scoring.
- Interactive investigator dashboard.

## 3. System Architecture

The project follows this processing flow:

1. Generate synthetic transaction data.
2. Build the property graph.
3. Perform graph analytics and community detection.
4. Generate node embeddings and structural features.
5. Detect suspicious cycles and round-trip flows.
6. Train and evaluate machine learning models.
7. Generate fraud taxonomy reports.
8. Serve risk scores through FastAPI.
9. Visualise investigation results through Streamlit.

## 4. Technology Stack

| Area | Technologies |
|---|---|
| Programming | Python |
| Data processing | Pandas, NumPy |
| Graph analytics | NetworkX, SciPy |
| Machine learning | Scikit-learn, XGBoost |
| Embeddings | Gensim |
| API | FastAPI, Uvicorn |
| Dashboard | Streamlit |
| Testing | Pytest |
| Development tools | Git, GitHub |

## 5. Requirements

- Python 3.10 or later
- pip
- Git

The commands below use Python 3.13 on Windows.

## 6. Installation

Clone the repository:

```bash
git clone https://github.com/pearl-2310/deep-graph-fraud-detection.git
cd deep-graph-fraud-detection
```

Create a virtual environment:

```powershell
py -3.13 -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

Upgrade pip:

```powershell
python -m pip install --upgrade pip
```

Install the project with the optional dependencies required for machine learning, API, dashboard and testing:

```powershell
python -m pip install -e ".[ml,api,ui,dev]"
```

## 7. Run the Complete Pipeline

Execute all pipeline stages:

```powershell
py -3.13 -m fraudgraph.pipeline --stage all
```

The pipeline performs:

- Synthetic data generation.
- Graph construction and analysis.
- Community detection.
- Embedding generation.
- Cycle and round-trip analysis.
- Model training and evaluation.
- Fraud taxonomy report generation.

Generated outputs are stored in the `data/`, `artifacts/` and `reports/` directories.

## 8. Launch the Investigator Dashboard

Start Streamlit:

```powershell
py -3.13 -m streamlit run .\dashboard\app.py
```

Open:

http://localhost:8501

The dashboard contains four main sections:

### Overview
Displays network statistics, scored entities, graph information and risk distribution.

### Entity Investigation
Allows investigators to search for users or accounts and examine risk scores, connected entities and network characteristics.

### Community Explorer
Displays detected communities, their network structure, account counts and fraud-rate information.

### Fraud Taxonomy
Displays suspicious cluster classifications, including circular rings, mule networks, synthetic-identity clusters and unclassified clusters.

## 9. Run the FastAPI Server

Start the API:

```powershell
py -3.13 -m uvicorn fraudgraph.api.main:app --reload
```

Open the interactive Swagger documentation:

http://127.0.0.1:8000/docs

### Available API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Checks API health and scoring availability. |
| GET | `/score/{entity_id}` | Retrieves the risk assessment of an existing entity. |
| POST | `/score/new` | Calculates an approximate risk score for a new entity using known neighbours. |

## 10. Run Tests

Execute the complete test suite:

```powershell
py -3.13 -m pytest -v
```

The tests cover API endpoints, graph analysis, model validation, entity scoring, fraud taxonomy classification and reporting.

## 11. Project Limitations

- The current implementation uses synthetic data for development and evaluation.
- Fraud classifications are investigation signals based on defined heuristics, not proof of real-world fraud.
- Model performance on synthetic data does not establish performance on real financial transaction datasets.
- Neo4j integration is optional.

## 12. Project Repository

GitHub:

https://github.com/pearl-2310/deep-graph-fraud-detection
