"""Week 4: real-time fraud-risk scoring API.

Run:  uvicorn fraudgraph.api.main:app --reload      then open  http://localhost:8000/docs
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from fraudgraph.scoring import Scorer

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["scorer"] = Scorer()      # loads artifacts/ produced by `python -m fraudgraph.pipeline`
    yield
    state.clear()


app = FastAPI(title="Syndicated Fraud Graph API", version="0.1.0", lifespan=lifespan)


class NewEntity(BaseModel):
    kind: str = Field("account", pattern="^(user|account)$")
    neighbors: list[str] = Field(..., min_length=1, description="IDs of existing nodes this entity is linked to "
                                 "(its owner, device, IP, counterparties).")


@app.get("/health")
def health():
    return {"status": "ok", "entities_scored": int(len(state["scorer"].scores))}


@app.get("/score/{entity_id}")
def score(entity_id: str):
    """Risk score + explanation for an entity already in the graph."""
    try:
        return state["scorer"].score_entity(entity_id)
    except KeyError:
        raise HTTPException(404, f"entity '{entity_id}' not found (only users and accounts are scored)")


@app.post("/score/new")
def score_new(body: NewEntity):
    """Risk score for an entity that is not in the graph yet, from its immediate neighbourhood only."""
    try:
        return state["scorer"].score_new_entity(body.kind, body.neighbors)
    except ValueError as e:
        raise HTTPException(422, str(e))
