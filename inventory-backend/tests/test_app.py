import pytest

from app import app


@pytest.fixture
def client():
    app.config["TESTING"] = True

    with app.test_client() as client:
        yield client


def test_index(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json["service"] == "Inventory API"


def test_health(client, monkeypatch):
    monkeypatch.setenv(
        "FAIL_HEALTHCHECK", "false"
    )

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json["status"] == "healthy"


def test_failed_health(client, monkeypatch):
    monkeypatch.setenv(
        "FAIL_HEALTHCHECK", "true"
    )

    response = client.get("/health")

    assert response.status_code == 500
    assert response.json["status"] == "unhealthy"


def test_version(client):
    response = client.get("/version")

    assert response.status_code == 200
    assert "version" in response.json
    assert "hostname" in response.json


def test_create_without_required_fields(client):
    response = client.post(
        "/equipment",
        json={"name": "Laptop"},
    )

    assert response.status_code == 400


def test_invalid_status(client):
    response = client.post(
        "/equipment",
        json={
            "name": "Laptop",
            "category": "Computer",
            "serial_number": "SN-001",
            "location": "Office",
            "status": "unknown",
        },
    )

    assert response.status_code == 400


def test_invalid_status_update(client):
    response = client.patch(
        "/equipment/1/status",
        json={"status": "unknown"},
    )

    assert response.status_code == 400


def test_response_headers(client):
    response = client.get("/health")

    assert "X-App-Version" in response.headers
    assert "X-Backend-Host" in response.headers