"""End-to-end pipeline:  python -m fraudgraph.pipeline [--stage all|generate|analyze|train|report] [--neo4j]

Artifacts are written to ./artifacts so the API and dashboard can load them without recomputing.
"""
from __future__ import annotations

from fraudgraph.data import generate as gen


def stage_generate():
    out = gen.save(gen.generate())
    print(f"[generate] wrote CSVs to {out}")
