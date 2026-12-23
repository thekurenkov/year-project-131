from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_ok():
    with TestClient(app) as client:
        response = client.get("/health", follow_redirects=False)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_info_returns_model_description():
    with TestClient(app) as client:
        response = client.get("/info")

    assert response.status_code == 200
    assert response.json()["model"]
