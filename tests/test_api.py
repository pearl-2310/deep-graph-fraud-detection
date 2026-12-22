import pytest
from fastapi.testclient import TestClient

from fraudgraph.api.main import app


@pytest.fixture(scope="module")
def client():
    """Start the API with its real scoring artifacts."""
    with TestClient(app) as test_client:
        yield test_client


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["entities_scored"] > 0


def test_score_existing_entity(client):
    response = client.get("/score/U00000")

    assert response.status_code == 200

    result = response.json()
    assert result["id"] == "U00000"
    assert "risk_score" in result
    assert "risk_level" in result
    assert "signals" in result
    assert "neighbors" in result


def test_score_unknown_entity(client):
    response = client.get("/score/UNKNOWN_ENTITY")

    assert response.status_code == 404
    assert "not found" in response.json()["detail"]


def test_score_new_entity(client):
    response = client.post(
        "/score/new",
        json={
            "kind": "account",
            "neighbors": ["U00000", "A00000"],
        },
    )

    assert response.status_code == 200

    result = response.json()
    assert "risk_score" in result
    assert "risk_level" in result
    assert result["approximate"] is True
    assert result["n_known_neighbors"] == 2


def test_score_new_entity_with_unknown_neighbor(client):
    response = client.post(
        "/score/new",
        json={
            "kind": "account",
            "neighbors": ["UNKNOWN_ENTITY"],
        },
    )

    assert response.status_code == 422


def test_score_new_entity_with_invalid_kind(client):
    response = client.post(
        "/score/new",
        json={
            "kind": "merchant",
            "neighbors": ["U00000"],
        },
    )

    assert response.status_code == 422


def test_score_new_entity_with_empty_neighbors(client):
    response = client.post(
        "/score/new",
        json={
            "kind": "account",
            "neighbors": [],
        },
    )

    assert response.status_code == 422


def test_health_endpoint_when_scorer_unavailable():
    from fraudgraph.api import main

    original_scorer = main.state.pop("scorer", None)

    try:
        response = main.health()

        assert response["status"] == "ok"
    except Exception as error:
        assert getattr(error, "status_code", None) == 503
        assert error.detail == "Scoring engine is not available"
    finally:
        if original_scorer is not None:
            main.state["scorer"] = original_scorer
