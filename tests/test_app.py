import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(main, "COOKIE_SECURE", False)
    monkeypatch.setattr(main, "MODEL_API_KEY", "")
    main.init_db()
    with TestClient(main.app) as test_client:
        yield test_client


def same_origin():
    return {"Origin": "http://testserver"}


def test_register_creates_authenticated_session(client):
    response = client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": "test_user", "password": "strong-password-123"},
    )
    assert response.status_code == 200
    assert response.json()["username"] == "test_user"
    assert client.get("/api/me").json()["username"] == "test_user"


def test_cross_origin_logout_is_rejected(client):
    client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": "csrf_user", "password": "strong-password-123"},
    )
    response = client.post("/api/logout")
    assert response.status_code == 403
    assert client.get("/api/me").status_code == 200


def test_login_is_rate_limited(client):
    for _ in range(main.AUTH_MAX_ATTEMPTS):
        response = client.post(
            "/api/login",
            headers=same_origin(),
            json={"username": "missing_user", "password": "wrong-password"},
        )
        assert response.status_code == 401
    blocked = client.post(
        "/api/login",
        headers=same_origin(),
        json={"username": "missing_user", "password": "wrong-password"},
    )
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")


def test_failed_model_call_does_not_create_empty_chat(client):
    client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": "chat_user", "password": "strong-password-123"},
    )
    response = client.post(
        "/api/chat",
        headers=same_origin(),
        json={"message": "Привет"},
    )
    assert response.status_code == 503
    assert client.get("/api/chats").json() == []


def test_chat_is_private_to_its_owner(client):
    first = client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": "owner_user", "password": "strong-password-123"},
    )
    assert first.status_code == 200
    with main.db() as con:
        now = int(time.time())
        cursor = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (1, "Private chat", now, now),
        )
        chat_id = cursor.lastrowid

    second = TestClient(main.app)
    try:
        second.post(
            "/api/register",
            headers=same_origin(),
            json={"username": "other_user", "password": "strong-password-123"},
        )
        assert second.get(f"/api/chats/{chat_id}").status_code == 404
    finally:
        second.close()
