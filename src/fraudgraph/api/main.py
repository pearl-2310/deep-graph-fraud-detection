"""Week 4: real-time fraud-risk scoring API.

Run: uvicorn fraudgraph.api.main:app --reload
Then open: http://localhost:8000/docs
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from fraudgraph.scoring import Scorer

state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["scorer"] = Scorer()
    yield
    state.clear()


app = FastAPI(
    title="Syndicated Fraud Graph API",
    version="0.1.0",
    lifespan=lifespan,
)


class NewEntity(BaseModel):
    kind: str = Field("account", pattern="^(user|account)$")
    neighbors: list[str] = Field(
        ...,
        min_length=1,
        description=("IDs of existing nodes this entity is linked to (its owner, device, IP, counterparties)."),
    )


@app.get("/health")
def health():
    scorer = state.get("scorer")

    if scorer is None:
        raise HTTPException(
            status_code=503,
            detail="Scoring engine is not available",
        )

    return {
        "status": "ok",
        "entities_scored": int(len(scorer.scores)),
    }


@app.get("/score/{entity_id}")
def score(entity_id: str):
    """Risk score and explanation for an existing entity."""
    try:
        return state["scorer"].score_entity(entity_id)
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail=(f"entity '{entity_id}' not found (only users and accounts are scored)"),
        )


@app.post("/score/new")
def score_new(body: NewEntity):
    """Approximate risk score using an entity's immediate neighbourhood."""
    try:
        return state["scorer"].score_new_entity(
            body.kind,
            body.neighbors,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
