"""Tests for the RubbleLoop FastAPI foundation."""

from fastapi.testclient import TestClient

from rubbleloop.backend import main


client = TestClient(main.app)


def test_root():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["name"] == "RubbleLoop API"
    assert response.json()["version"] == "0.1.0"
    assert response.json()["documentation"] == "/docs"


def test_health_check():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_get_layers(monkeypatch):
    sample_layers = {
        "osm_roads_gaza": True,
        "osm_buildings_gaza": True,
        "unep_debris_gaza": False,
    }

    def fake_list_available_layers(root):
        assert root == main.PROJECT_ROOT
        return sample_layers

    monkeypatch.setattr(
        main,
        "list_available_layers",
        fake_list_available_layers,
    )

    response = client.get("/layers")

    assert response.status_code == 200
    assert response.json() == sample_layers


def test_api_documentation():
    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "/" in paths
    assert "/health" in paths
    assert "/layers" in paths