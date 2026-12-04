"""Week 4: real-time fraud-risk scoring API.

Run:  uvicorn fraudgraph.api.main:app --reload      then open  http://localhost:8000/docs
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fraudgraph.scoring import Scorer


state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["scorer"] = Scorer()      # loads artifacts/ produced by `python -m fraudgraph.pipeline`
    yield
    state.clear()


app = FastAPI(title="Syndicated Fraud Graph API", version="0.1.0", lifespan=lifespan)
