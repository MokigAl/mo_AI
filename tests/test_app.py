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



def test_memory_queue_is_persistent_and_processable(client, monkeypatch):
    client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": "memory_user", "password": "strong-password-123"},
    )
    with main.db() as con:
        now = int(time.time())
        chat_id = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?) RETURNING id",
            (1, "Memory test", now, now),
        ).fetchone()["id"]
        con.execute(
            "INSERT INTO memory_jobs(user_id, chat_id, status, attempts, created_at) VALUES (?, ?, 'pending', 0, ?)",
            (1, chat_id, now),
        )

    async def successful_extraction(user_id, queued_chat_id):
        assert user_id == 1
        assert queued_chat_id == chat_id
        return True

    monkeypatch.setattr(main, "extract_memory", successful_extraction)

    import asyncio
    asyncio.run(main.process_memory_queue())

    with main.db() as con:
        assert con.execute("SELECT COUNT(*) AS n FROM memory_jobs").fetchone()["n"] == 0


def test_memory_retrieval_prioritizes_relevant_facts():
    now = int(time.time())
    rows = [
        {"category": "project", "content": "Пользователь разрабатывает игру на Unity", "importance": 4, "updated_at": now},
        {"category": "preference", "content": "Пользователь любит фиолетовый цвет", "importance": 5, "updated_at": now},
        {"category": "context", "content": "Пользователь живёт в Саранске", "importance": 3, "updated_at": now},
    ]
    selected = main.select_relevant_memories(rows, "Помоги продолжить разработку игры на Unity", limit=2)
    assert selected[0]["content"] == "Пользователь разрабатывает игру на Unity"

def test_rate_limit_counts_atomically_and_resets_after_window(client, monkeypatch):
    clock = [1_000]
    monkeypatch.setattr(main.time, "time", lambda: clock[0])

    for _ in range(3):
        main.enforce_rate_limit("chat:42", window_seconds=60, max_attempts=3)

    with pytest.raises(main.HTTPException) as blocked:
        main.enforce_rate_limit("chat:42", window_seconds=60, max_attempts=3)
    assert blocked.value.status_code == 429
    assert blocked.value.headers["Retry-After"] == "60"

    clock[0] += 61
    main.enforce_rate_limit("chat:42", window_seconds=60, max_attempts=3)
