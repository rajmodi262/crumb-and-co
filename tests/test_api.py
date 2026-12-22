"""test_api.py — FastAPI TestClient tests for all Section 11 endpoints.

Tests response shapes match Pydantic models.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

from backend.api import app


@pytest.fixture(autouse=True)
def no_background_pipeline(monkeypatch):
    """Keep endpoint tests hermetic: POST /runs must not launch a real
    pipeline in the background (a real run overwrites outputs/assets)."""
    async def _noop(run_id, auto_approve=False, offline=False, business_source=None):
        return None

    monkeypatch.setattr("backend.api._run_pipeline_background", _noop)
    # Endpoint tests create several 'running' rows back-to-back — the
    # one-bake-at-a-time guard must not apply to hermetic tests
    monkeypatch.setattr("backend.api._ensure_oven_free", lambda: None)


@pytest.fixture
def client():
    return TestClient(app)


def test_health(client):
    """GET /health should return healthy status."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "version" in data


def test_list_runs_empty(client):
    """GET /runs should return a list (possibly empty)."""
    response = client.get("/runs")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_start_run(client):
    """POST /runs should start a run and return run_id."""
    response = client.post("/runs", json={"auto_approve": True, "offline": True})
    assert response.status_code == 200
    data = response.json()
    assert "run_id" in data
    assert data["run_id"]
    assert data["status"] == "started"


def test_get_run(client):
    """GET /runs/{id} should return run state or 404."""
    # Start a run first
    start_resp = client.post("/runs", json={"auto_approve": True, "offline": True})
    run_id = start_resp.json()["run_id"]

    # Get the run
    response = client.get(f"/runs/{run_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["run_id"] == run_id


def test_get_run_not_found(client):
    """GET /runs/{id} with invalid ID should return 404."""
    response = client.get("/runs/nonexistent-id")
    assert response.status_code == 404


def test_hitl_invalid_gate(client):
    """POST /runs/{id}/hitl/{gate} with invalid gate should return 400."""
    start_resp = client.post("/runs", json={"auto_approve": True, "offline": True})
    run_id = start_resp.json()["run_id"]

    response = client.post(
        f"/runs/{run_id}/hitl/invalid_gate",
        json={"action": "approve", "feedback": "test"},
    )
    assert response.status_code == 400


def test_get_assets(client):
    """GET /runs/{id}/assets should return list."""
    start_resp = client.post("/runs", json={"auto_approve": True, "offline": True})
    run_id = start_resp.json()["run_id"]

    response = client.get(f"/runs/{run_id}/assets")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_openapi_docs(client):
    """GET /docs should return the OpenAPI docs page."""
    response = client.get("/docs")
    assert response.status_code == 200
