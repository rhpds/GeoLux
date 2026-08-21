"""Test health endpoint and basic API startup."""

import pytest


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "geolux"
    assert "mode" in data


def test_liveness_does_not_check_dependencies(unauthenticated_client):
    response = unauthenticated_client.get("/livez")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "geolux"}


def test_readiness_checks_authentication_and_database(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json()["checks"] == {"authentication": True, "database": True}


def test_docs_endpoint(client):
    response = client.get("/docs")
    assert response.status_code == 200


def test_openapi_schema(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "GeoLux"


def test_unknown_api_path_does_not_fall_back_to_frontend(client):
    response = client.get("/stability/not-a-real-endpoint")
    assert response.status_code == 404
