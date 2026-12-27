from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.main import app


@pytest.fixture
def auth_client(database: Session) -> Iterator[TestClient]:
    """TestClient без override get_current_user — с реальной авторизацией."""
    # conftest.py вставляет User с явными id=1,2 — это не сдвигает sequence.
    # Сбрасываем sequence, чтобы /auth/register получил свободный id.
    database.execute(text("ALTER SEQUENCE users_id_seq RESTART WITH 100"))
    database.commit()
    with TestClient(app) as test_client:
        yield test_client


def test_register_creates_user(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/auth/register",
        json={"username": "auth_user", "password": "supersecret123"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body == {"id": 100, "username": "auth_user"}


def test_register_duplicate_username(auth_client: TestClient) -> None:
    auth_client.post(
        "/auth/register",
        json={"username": "dup_user", "password": "supersecret123"},
    )
    response = auth_client.post(
        "/auth/register",
        json={"username": "dup_user", "password": "anotherpass123"},
    )
    assert response.status_code == 409


def test_register_short_password_is_rejected(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/auth/register",
        json={"username": "short_user", "password": "short"},
    )
    assert response.status_code == 422


def test_login_returns_token(auth_client: TestClient) -> None:
    auth_client.post(
        "/auth/register",
        json={"username": "login_user", "password": "supersecret123"},
    )
    response = auth_client.post(
        "/auth/token",
        data={"username": "login_user", "password": "supersecret123"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["expires_in"] > 0


def test_login_wrong_password(auth_client: TestClient) -> None:
    auth_client.post(
        "/auth/register",
        json={"username": "wrongpass_user", "password": "supersecret123"},
    )
    response = auth_client.post(
        "/auth/token",
        data={"username": "wrongpass_user", "password": "wrongpass123"},
    )
    assert response.status_code == 401


def test_login_unknown_user(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/auth/token",
        data={"username": "nobody", "password": "supersecret123"},
    )
    assert response.status_code == 401


def test_protected_route_without_token(auth_client: TestClient) -> None:
    assert auth_client.get("/history").status_code == 401
    assert auth_client.get("/stats").status_code == 401


def test_protected_route_with_invalid_token(auth_client: TestClient) -> None:
    response = auth_client.get(
        "/history",
        headers={"Authorization": "Bearer definitely-not-a-jwt"},
    )
    assert response.status_code == 401


def test_full_auth_flow(auth_client: TestClient) -> None:
    """Регистрация → логин → защищённый роут."""
    auth_client.post(
        "/auth/register",
        json={"username": "flow_user", "password": "supersecret123"},
    )
    token = auth_client.post(
        "/auth/token",
        data={"username": "flow_user", "password": "supersecret123"},
    ).json()["access_token"]
    response = auth_client.get(
        "/history",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 0

def test_register_username_with_null_byte(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/auth/register",
        json={"username": "a\x00b", "password": "supersecret123"},
    )
    assert response.status_code == 422


def test_login_username_with_null_byte(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/auth/token",
        data={"username": "a\x00b", "password": "supersecret123"},
    )
    assert response.status_code == 422


def test_register_invalid_username_characters(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/auth/register",
        json={"username": "user with spaces", "password": "supersecret123"},
    )
    assert response.status_code == 422
