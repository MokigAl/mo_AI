import asyncio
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
    monkeypatch.setattr(main, "verify_turnstile", lambda token, expected_action="register": None)
    main.init_db()
    with TestClient(main.app) as test_client:
        yield test_client


def same_origin():
    return {"Origin": "http://testserver"}


def register_account(client, username):
    response = client.post(
        "/api/register",
        headers=same_origin(),
        json={
            "username": username,
            "password": "strong-password-123",
            "turnstile_token": "test-token",
                    },
    )
    return response


def test_register_creates_authenticated_session(client):
    response = register_account(client, "test_user")
    assert response.status_code == 200
    assert response.json()["username"] == "test_user"
    assert client.get("/api/me").json()["username"] == "test_user"


def test_cross_origin_logout_is_rejected(client):
    register_account(client, "csrf_user")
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
    register_account(client, "chat_user")
    response = client.post(
        "/api/chat",
        headers=same_origin(),
        json={"message": "Привет"},
    )
    assert response.status_code == 503
    assert client.get("/api/chats").json() == []



def test_stream_chat_returns_sse_and_persists_completed_messages(client, monkeypatch):
    register_account(client, "stream_user")
    monkeypatch.setattr(main, "anna_provider_config", lambda: ("https://provider.test/v1", "test-key", "test-model"))

    async def fake_stream(messages, model, agent):
        assert agent == "anna"
        assert model == "test-model"
        yield "Привет"
        yield ", мир!"

    monkeypatch.setattr(main, "stream_model_completion", fake_stream)
    response = client.post(
        "/api/chat/stream",
        headers=same_origin(),
        json={"message": "Поздоровайся", "agent": "anna"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'event: token\ndata: {"text": "Привет"}' in response.text
    assert 'event: done\ndata:' in response.text
    assert '"answer": "Привет, мир!"' in response.text
    with main.db() as con:
        rows = con.execute("SELECT role, content FROM messages ORDER BY id").fetchall()
    assert [(row["role"], row["content"]) for row in rows] == [
        ("user", "Поздоровайся"),
        ("assistant", "Привет, мир!"),
    ]


def test_stream_chat_rejects_cross_origin_requests(client):
    register_account(client, "stream_csrf")
    response = client.post(
        "/api/chat/stream",
        headers={"Origin": "https://attacker.example"},
        json={"message": "Привет", "agent": "anna"},
    )
    assert response.status_code == 403



def test_interrupted_stream_does_not_save_partial_chat(client, monkeypatch):
    register_account(client, "stream_disconnect")
    monkeypatch.setattr(main, "anna_provider_config", lambda: ("https://provider.test/v1", "test-key", "test-model"))

    async def broken_stream(messages, model, agent):
        yield "Незавершённый фрагмент"
        raise main.httpx.ReadError("upstream disconnected")

    monkeypatch.setattr(main, "stream_model_completion", broken_stream)
    response = client.post(
        "/api/chat/stream",
        headers=same_origin(),
        json={"message": "Длинный запрос", "agent": "anna"},
    )
    assert response.status_code == 200
    assert "Незавершённый фрагмент" in response.text
    assert "event: error" in response.text
    assert client.get("/api/chats").json() == []


def test_chat_is_private_to_its_owner(client):
    first = register_account(client, "owner_user")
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
        register_account(second, "other_user")
        assert second.get(f"/api/chats/{chat_id}").status_code == 404
    finally:
        second.close()



def test_memory_queue_is_persistent_and_processable(client, monkeypatch):
    register_account(client, "memory_user")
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

def test_logout_revokes_the_current_session(client):
    register_account(client, "logout_user")
    response = client.post("/api/logout", headers=same_origin())
    assert response.status_code == 200
    assert client.get("/api/me").status_code == 401


def test_removed_agents_are_migrated_to_anna_and_rejected_as_choices(client):
    register_account(client, "agent_migration")
    with main.db() as con:
        con.execute(
            "UPDATE users SET preferences_json = ? WHERE username = ?",
            ('{"agent":"arina"}', "agent_migration"),
        )
    settings = client.get("/api/settings")
    assert settings.status_code == 200
    assert settings.json()["agent"] == "anna"

    rejected_setting = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={"agent": "arina"},
    )
    assert rejected_setting.status_code == 422
    rejected_chat = client.post(
        "/api/chat",
        headers=same_origin(),
        json={"message": "Привет", "agent": "nikita"},
    )
    assert rejected_chat.status_code == 422

    root = Path(__file__).resolve().parents[1]
    html = (root / "static" / "index.html").read_text(encoding="utf-8")
    js = (root / "static" / "app.js").read_text(encoding="utf-8")
    assert 'data-agent="arina"' not in html
    assert 'data-agent="nikita"' not in html
    assert "Арина" not in html
    assert "Никита" not in html
    assert "Арина" not in js
    assert "Никита" not in js


def test_personalization_settings_are_validated_and_persisted(client):
    register_account(client, "settings_user")
    updated = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={"agent": "anna", "theme": "light", "response_length": "concise"},
    )
    assert updated.status_code == 200
    settings = client.get("/api/settings").json()
    assert settings["agent"] == "anna"
    assert settings["theme"] == "light"
    assert settings["response_length"] == "concise"

    invalid_location = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={"location_enabled": True},
    )
    assert invalid_location.status_code == 422

    personality = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={
            "personality_friendliness": 90,
            "personality_enthusiasm": 75,
            "personality_structure": 30,
            "personality_emojis": 0,
            "location_enabled": True,
            "location_lat": 55.75,
            "location_lon": 37.61,
        },
    )
    assert personality.status_code == 200
    saved = client.get("/api/settings").json()
    assert saved["personality_friendliness"] == 90
    assert saved["personality_emojis"] == 0
    assert saved["location_enabled"] is True
    assert saved["location_lat"] == 55.75

    disabled = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={"location_enabled": False},
    )
    assert disabled.status_code == 200
    cleared = client.get("/api/settings").json()
    assert cleared["location_enabled"] is False
    assert cleared["location_lat"] is None
    assert cleared["location_lon"] is None

    invalid_slider = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={"personality_enthusiasm": 120},
    )
    assert invalid_slider.status_code == 422

    invalid = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={"agent": "unknown-agent"},
    )
    assert invalid.status_code == 422

def test_chat_history_pagination_returns_latest_then_older_messages(client):
    register_account(client, "history_user")
    now = int(time.time())
    with main.db() as con:
        chat_id = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?) RETURNING id",
            (1, "History", now, now),
        ).fetchone()["id"]
        for index in range(45):
            con.execute(
                "INSERT INTO messages(chat_id, user_id, role, content, created_at) VALUES (?, ?, 'user', ?, ?)",
                (chat_id, 1, f"message-{index}", now + index),
            )

    latest = client.get(f"/api/chats/{chat_id}?limit=20").json()
    assert [item["content"] for item in latest["messages"]] == [f"message-{index}" for index in range(25, 45)]
    assert latest["has_more"] is True

    older = client.get(
        f"/api/chats/{chat_id}?before={latest['next_before']}&limit=20"
    ).json()
    assert [item["content"] for item in older["messages"]] == [f"message-{index}" for index in range(5, 25)]


def test_feedback_is_single_choice_per_assistant_message(client):
    register_account(client, "feedback_user")
    now = int(time.time())
    with main.db() as con:
        chat_id = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?) RETURNING id",
            (1, "Feedback", now, now),
        ).fetchone()["id"]
        message_id = con.execute(
            "INSERT INTO messages(chat_id, user_id, role, content, created_at) VALUES (?, ?, 'assistant', ?, ?) RETURNING id",
            (chat_id, 1, "A test answer", now),
        ).fetchone()["id"]

    payload = {"rating": 1, "chat_id": chat_id, "message_id": message_id}
    first = client.post("/api/feedback", headers=same_origin(), json=payload)
    second = client.post("/api/feedback", headers=same_origin(), json={**payload, "rating": -1})
    assert first.status_code == 200
    assert second.status_code == 409

def test_chat_history_keeps_the_agent_that_wrote_each_answer(client):
    register_account(client, "agent_history")
    now = int(time.time())
    with main.db() as con:
        chat_id = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?) RETURNING id",
            (1, "Agent history", now, now),
        ).fetchone()["id"]
        con.execute(
            "INSERT INTO messages(chat_id, user_id, role, content, agent, created_at) VALUES (?, ?, 'assistant', ?, ?, ?)",
            (chat_id, 1, "Code answer", "nikita", now),
        )
        for index in range(20):
            con.execute(
                "INSERT INTO messages(chat_id, user_id, role, content, created_at) VALUES (?, ?, 'user', ?, ?)",
                (chat_id, 1, f"later-{index}", now + index + 1),
            )

    latest = client.get(f"/api/chats/{chat_id}?limit=20").json()
    assert latest["has_more"] is True
    older = client.get(
        f"/api/chats/{chat_id}?before={latest['next_before']}&limit=20"
    ).json()
    assert older["messages"][0]["agent"] == "nikita"

def test_retention_cleanup_removes_old_chats_but_keeps_personal_memory(client):
    register_account(client, "retention_user")
    now = int(time.time())
    old_time = now - main.CHAT_RETENTION_DAYS * 86400 - 1
    with main.db() as con:
        old_chat = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?) RETURNING id",
            (1, "Expired chat", old_time, old_time),
        ).fetchone()["id"]
        fresh_chat = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?) RETURNING id",
            (1, "Fresh chat", now, now),
        ).fetchone()["id"]
        con.execute(
            "INSERT INTO memories(user_id, category, content, importance, created_at, updated_at) VALUES (?, 'preference', ?, 5, ?, ?)",
            (1, "Любит фиолетовый цвет", old_time, old_time),
        )
        con.execute(
            "INSERT INTO sessions(user_id, token_hash, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (1, main.token_digest("expired-session"), now - 1, old_time),
        )

    main.cleanup_expired_records(now)

    visible_chats = {item["id"] for item in client.get("/api/chats").json()}
    assert old_chat not in visible_chats
    assert fresh_chat in visible_chats
    assert client.get("/api/memory").json()["items"][0]["content"] == "Любит фиолетовый цвет"
    with main.db() as con:
        assert con.execute(
            "SELECT COUNT(*) AS n FROM sessions WHERE token_hash = ?",
            (main.token_digest("expired-session"),),
        ).fetchone()["n"] == 0

def test_public_search_rejects_private_and_malformed_urls():
    for url in (
        "http://127.0.0.1",
        "http://10.0.0.1",
        "http://localhost",
        "http://[::1]",
        "file:///etc/passwd",
        "http://[malformed",
    ):
        assert main.is_public_web_url(url) is False
    assert main.resolve_search_url("http://[malformed") == ""


def test_weather_location_parser_handles_common_russian_phrasing():
    assert main.extract_weather_location("Какая погода в Москве сегодня?") == "Москва"
    assert main.extract_weather_location("Погода в Саранске") == "Саранск"
    assert main.extract_weather_location("Какая погода?") == ""

def test_automatic_memory_rejects_sensitive_candidates():
    assert main.is_sensitive_memory_candidate("Мой пароль")
    assert main.is_sensitive_memory_candidate("My password: password-123")
    assert main.is_sensitive_memory_candidate("У меня астма")
    assert main.is_sensitive_memory_candidate("Мой email: user@example.com")
    assert main.is_sensitive_memory_candidate("Мой номер +7 999 123-45-67")
    assert not main.is_sensitive_memory_candidate("Пользователь любит фиолетовый цвет")


def test_frontend_api_handles_proxy_html_errors_without_exposing_markup():
    root = Path(__file__).resolve().parents[1]
    frontend = (root / "static" / "core" / "api.js").read_text(encoding="utf-8")
    assert "Сервер moAI временно недоступен (502)." in frontend
    assert "const html=" in frontend
    app_bundle = (root / "static" / "app.js").read_text(encoding="utf-8")
    markdown = (root / "static" / "core" / "markdown.js").read_text(encoding="utf-8")
    assert "const api=window.moAIApi" in app_bundle
    assert "window.moAIMarkdown={renderMarkdown,enhanceCodeBlocks,streamAssistantMessage}" in markdown
    assert "raw.slice(0,180)" not in frontend
    styles = (root / "static" / "moai-premium.css").read_text(encoding="utf-8")
    assert ".side{position:fixed!important}" in styles
    assert ".top{position:sticky!important;top:0}" in styles
    assert "padding-bottom:78px" not in styles
    assert 'href="/static/moai-premium.css?v=' in (root / "static" / "index.html").read_text(encoding="utf-8")


def test_health_endpoint_checks_database(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_frontend_is_split_into_cacheable_assets(client):
    page = client.get("/")
    assert page.status_code == 200
    assert '/static/moai-premium.css?v=' in page.text
    assert page.text.count('rel="stylesheet"') == 1
    assert "/static/app.js?v=" in page.text
    assert "<style>" not in page.text
    assert "<script>" not in page.text

    stylesheet = client.get("/static/moai-premium.css")
    script = client.get("/static/app.js")
    api_client = client.get("/static/core/api.js")
    markdown = client.get("/static/core/markdown.js")
    assert stylesheet.status_code == 200
    assert script.status_code == 200
    assert api_client.status_code == 200
    assert markdown.status_code == 200
    assert "--accent:#0A84FF" in stylesheet.text or "--accent:#007AFF" in stylesheet.text
    assert "async function send" in script.text
    assert "timeoutMs=30000" in api_client.text
    assert "async function apiStream" in api_client.text
    assert "TextDecoder" in api_client.text
    assert "window.moAIApiStream=apiStream" in api_client.text
    assert "apiStream('/api/chat/stream'" in script.text
    assert "renderMarkdown(source)" in markdown.text
    assert "timeoutMs:240000" in script.text

def test_liquid_glass_agent_palettes_are_present():
    css_path = Path(__file__).resolve().parents[1] / "static" / "moai-premium.css"
    css = css_path.read_text(encoding="utf-8")
    assert ":root[data-agent=anna]" in css
    assert ":root[data-agent=mark]" in css
    assert "--accent:#0A84FF" in css
    assert "rgba(141,121,199" not in css
    assert ":root[data-agent=arina]" not in css
    assert ":root[data-agent=nikita]" not in css
    assert "prefers-reduced-motion:reduce" in css

def test_ios_keyboard_and_header_stability_rules():
    css_path = Path(__file__).resolve().parents[1] / "static" / "moai-premium.css"
    js_path = Path(__file__).resolve().parents[1] / "static" / "app.js"
    css = css_path.read_text(encoding="utf-8")
    js = js_path.read_text(encoding="utf-8")
    assert "input,textarea,select{font-size:16px!important}" in css
    assert ".agent-menu{position:fixed" in css
    assert "position:sticky;top:0;z-index:25" in css
    assert "requestAnimationFrame" in js
    assert "visualViewport" in js
    assert "baselineHeight-height>120" in js
    assert "Math.abs(height-lastHeight)>=1" in js
    assert "Math.abs(top-lastTop)>=1" in js
    assert "window.addEventListener('resize',update,{passive:true})" in js
    assert "focusin" in js and "focusout" in js



def test_legacy_mixed_agent_chat_is_split_without_losing_messages(client):
    register_account(client, "split_agents")
    now = int(time.time())
    with main.db() as con:
        chat_id = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?) RETURNING id",
            (1, "Old shared chat", now, now),
        ).fetchone()["id"]
        con.execute(
            "INSERT INTO messages(chat_id, user_id, role, content, agent, created_at) VALUES (?, ?, 'user', ?, 'mark', ?)",
            (chat_id, 1, "Hello Mark", now),
        )
        con.execute(
            "INSERT INTO messages(chat_id, user_id, role, content, agent, created_at) VALUES (?, ?, 'assistant', ?, 'arina', ?)",
            (chat_id, 1, "Hello from Arina", now + 1),
        )
        con.execute(
            "INSERT INTO messages(chat_id, user_id, role, content, agent, created_at) VALUES (?, ?, 'user', ?, 'arina', ?)",
            (chat_id, 1, "Arina follow-up", now + 2),
        )

    main.init_db()

    chats = client.get("/api/chats").json()
    assert len(chats) == 2
    assert {chat["agent"] for chat in chats} == {"mark", "anna"}
    for chat in chats:
        detail = client.get(f"/api/chats/{chat['id']}").json()
        assert detail["chat"]["agent"] == chat["agent"]
        assert all(message["agent"] == chat["agent"] for message in detail["messages"])
    all_contents = {
        message["content"]
        for chat in chats
        for message in client.get(f"/api/chats/{chat['id']}").json()["messages"]
    }
    assert all_contents == {"Hello Mark", "Hello from Arina", "Arina follow-up"}


def test_export_endpoint_is_removed(client):
    register_account(client, "no_export")
    assert client.get("/api/export").status_code == 404


def test_agent_chat_frontend_isolated_and_export_free():
    root = Path(__file__).resolve().parents[1]
    app_js = (root / "static" / "app.js").read_text(encoding="utf-8")
    index_html = (root / "static" / "index.html").read_text(encoding="utf-8")
    assert "exportData" not in app_js
    assert "Экспорт данных" not in index_html
    assert "agent:requestAgent" in app_js
    assert "chat-group" in app_js



def test_groq_tool_choice_failure_is_detected():
    class FakeResponse:
        def json(self):
            return {"error": {
                "code": "tool_use_failed",
                "message": "Tool choice is none, but model called a tool",
            }}

    assert main.is_groq_tool_choice_error(FakeResponse())


def test_groq_fallback_is_limited_to_groq_endpoint(monkeypatch):
    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(main, "MODEL_FALLBACK_NAME", "llama-3.3-70b-versatile")
    assert main.groq_fallback_model("openai/gpt-oss-20b") == "llama-3.3-70b-versatile"
    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://example.com/v1")
    assert main.groq_fallback_model("openai/gpt-oss-20b") == ""


def test_model_request_retries_tool_call_failure_with_text_fallback(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(main, "MODEL_FALLBACK_NAME", "llama-3.3-70b-versatile")

    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self.payload = payload

        def json(self):
            return self.payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise AssertionError("Fallback response should be successful")

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append(json)
            if len(self.calls) == 1:
                return FakeResponse(400, {"error": {
                    "code": "tool_use_failed",
                    "message": "Tool choice is none, but model called a tool",
                }})
            return FakeResponse(200, {"choices": [{"message": {"content": "Готово"}}]})

    fake = FakeClient()
    payload, used_model = asyncio.run(main.request_model_completion(fake, [{"role": "user", "content": "Привет"}], "openai/gpt-oss-20b", "mark"))
    assert payload["choices"][0]["message"]["content"] == "Готово"
    assert used_model == "llama-3.3-70b-versatile"
    assert len(fake.calls) == 2
    assert fake.calls[0]["tool_choice"] == "none"
    assert fake.calls[0]["reasoning_effort"] == "medium"
    assert "reasoning_effort" not in fake.calls[1]


def test_agent_learning_uses_only_that_agents_explicit_feedback(client):
    register_account(client, "agent_learning")
    now = int(time.time())
    with main.db() as con:
        mark_chat = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at, agent) VALUES (?, ?, ?, ?, 'mark') RETURNING id",
            (1, "Mark", now, now),
        ).fetchone()["id"]
        arina_chat = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at, agent) VALUES (?, ?, ?, ?, 'arina') RETURNING id",
            (1, "Arina", now, now),
        ).fetchone()["id"]
        for chat_id, agent, prompt, answer, rating in (
            (mark_chat, "mark", "Объясни просто", "Слишком сложно", -1),
            (arina_chat, "arina", "Сравни варианты", "Сравнение с плюсами и минусами", 1),
        ):
            user_id = con.execute(
                "INSERT INTO messages(chat_id, user_id, role, content, agent, created_at) VALUES (?, 1, 'user', ?, ?, ?) RETURNING id",
                (chat_id, prompt, agent, now),
            ).fetchone()["id"]
            answer_id = con.execute(
                "INSERT INTO messages(chat_id, user_id, role, content, agent, created_at) VALUES (?, 1, 'assistant', ?, ?, ?) RETURNING id",
                (chat_id, answer, agent, now + 1),
            ).fetchone()["id"]
            con.execute(
                "INSERT INTO feedback(user_id, chat_id, message_id, rating, note, created_at) VALUES (1, ?, ?, ?, '', ?)",
                (chat_id, answer_id, rating, now + 2),
            )

    mark_context = main.get_agent_feedback_context(1, "mark")
    arina_context = main.get_agent_feedback_context(1, "arina")
    assert "ответ не помог" in mark_context
    assert "Слишком сложно" in mark_context
    assert "Сравнение с плюсами" not in mark_context
    assert "полезный ответ" in arina_context
    assert "Объясни просто" not in arina_context


def test_agent_replies_can_render_safe_video_and_audio_media():
    root = Path(__file__).resolve().parents[1]
    app_js = (root / "static" / "app.js").read_text(encoding="utf-8")
    markdown_js = (root / "static" / "core" / "markdown.js").read_text(encoding="utf-8")
    index_html = (root / "static" / "index.html").read_text(encoding="utf-8")
    assert "const {renderMarkdown,enhanceCodeBlocks,streamAssistantMessage}=window.moAIMarkdown" in app_js
    assert "shared-video" in markdown_js
    assert "shared-audio" in markdown_js
    assert "safeUrl(url)" in markdown_js
    assert "mp4|webm|mov|m4v|ogv" in markdown_js
    assert "mp3|m4a|aac|wav|ogg|flac" in markdown_js
    assert "/static/core/markdown.js?v=" in index_html
    assert "/static/app.js?v=" in index_html
    backend = (root / "main.py").read_text(encoding="utf-8")
    assert "reasoning_effort" in backend
    assert "get_agent_feedback_context" in backend

# Frontend cache-busting version checks are updated with the app shell.


def test_memory_can_be_added_and_cleared(client):
    register_account(client, "memory_manage")
    created = client.post(
        "/api/memory",
        headers=same_origin(),
        json={"content": "Предпочитает краткие ответы", "category": "preference"},
    )
    assert created.status_code == 200
    assert len(client.get("/api/memory").json()["items"]) == 1
    duplicate = client.post(
        "/api/memory",
        headers=same_origin(),
        json={"content": "Предпочитает краткие ответы", "category": "preference"},
    )
    assert duplicate.status_code == 409
    cleared = client.delete("/api/memory", headers=same_origin())
    assert cleared.status_code == 200
    assert cleared.json()["deleted"] == 1
    assert client.get("/api/memory").json()["items"] == []


def test_manual_memory_rejects_sensitive_content(client):
    register_account(client, "memory_sensitive")
    response = client.post(
        "/api/memory",
        headers=same_origin(),
        json={"content": "Мой пароль: password-123", "category": "other"},
    )
    assert response.status_code == 422


def test_release_notes_version_is_saved_per_account(client):
    register_account(client, "release_notes_user")
    updated = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={"release_notes_seen": "3.1.0"},
    )
    assert updated.status_code == 200
    assert client.get("/api/settings").json()["release_notes_seen"] == "3.1.0"
    invalid = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={"release_notes_seen": "new-version"},
    )
    assert invalid.status_code == 422


def test_anna_accepts_text_and_rejects_images_for_nonvisual_agents(client, monkeypatch):
    register_account(client, "anna_rules")
    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "https://moai-model.example/v1")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "private-test-key")
    async def fake_completion(api_client, messages, model, agent):
        return {"choices": [{"message": {"content": "Анна ответила."}}]}, model
    monkeypatch.setattr(main, "request_model_completion", fake_completion)
    text_only = client.post(
        "/api/chat",
        headers=same_origin(),
        json={"message": "Привет", "agent": "anna"},
    )
    assert text_only.status_code == 200
    wrong_agent = client.post(
        "/api/chat",
        headers=same_origin(),
        json={"message": "Привет", "agent": "mark", "images": ["not-an-image"]},
    )
    assert wrong_agent.status_code == 422
    wrong_agent_stream = client.post(
        "/api/chat/stream",
        headers=same_origin(),
        json={"message": "Привет", "agent": "mark", "images": ["not-an-image"]},
    )
    assert wrong_agent_stream.status_code == 422


def test_mark_vision_stream_forwards_attached_photo_to_vision_model(client, monkeypatch):
    register_account(client, "mark_vision")
    monkeypatch.setattr(main, "MODEL_API_KEY", "mark-test-key")
    monkeypatch.setattr(main, "MARK_VISION_MODEL", "qwen/qwen3.8-27b")
    captured = {}

    async def fake_stream(messages, model, agent):
        captured["messages"] = messages
        captured["model"] = model
        captured["agent"] = agent
        yield "На фотографии тестовый объект."

    monkeypatch.setattr(main, "stream_model_completion", fake_stream)
    image = "data:image/jpeg;base64,/9j/"
    response = client.post(
        "/api/chat/stream",
        headers=same_origin(),
        json={"message": "Что на фото?", "agent": "mark", "images": [image]},
    )

    assert response.status_code == 200
    assert "На фотографии тестовый объект." in response.text
    assert "event: done" in response.text
    assert captured["agent"] == "mark"
    assert captured["model"] == "qwen/qwen3.8-27b"
    visual_content = captured["messages"][-1]["content"]
    assert visual_content[0] == {"type": "text", "text": "Что на фото?"}
    assert visual_content[1] == {"type": "image_url", "image_url": {"url": image}}
    with main.db() as con:
        saved = con.execute(
            "SELECT content FROM messages WHERE role = 'user' ORDER BY id DESC LIMIT 1"
        ).fetchone()["content"]
    assert "Изображений: 1" in saved
    assert image not in saved


def test_anna_vision_request_uses_private_moai_model_and_sends_image(client, monkeypatch):
    register_account(client, "anna_vision")
    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "https://moai-model.example/v1")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "private-test-key")
    monkeypatch.setattr(main, "MOAI_MODEL_NAME", "moai-anna-test")
    captured = {}

    async def fake_completion(api_client, messages, model, agent):
        captured["messages"] = messages
        captured["model"] = model
        captured["agent"] = agent
        return {"choices": [{"message": {"content": "На фото изображён тестовый объект."}}]}, model

    monkeypatch.setattr(main, "request_model_completion", fake_completion)
    image = "data:image/jpeg;base64,/9j/"
    response = client.post(
        "/api/chat",
        headers=same_origin(),
        json={"message": "Что на фото?", "agent": "anna", "images": [image]},
    )
    assert response.status_code == 200
    assert response.json()["agent"] == "anna"
    assert captured["agent"] == "anna"
    assert captured["model"] == "moai-anna-test"
    visual_content = captured["messages"][-1]["content"]
    assert visual_content[0]["text"] == "Что на фото?"
    assert visual_content[1]["image_url"]["url"] == image
    with main.db() as con:
        saved = con.execute(
            "SELECT content FROM messages WHERE role = 'user' ORDER BY id DESC LIMIT 1"
        ).fetchone()["content"]
    assert "Изображений: 1" in saved
    assert image not in saved


def test_anna_completion_uses_only_the_private_moai_endpoint(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "https://private-moai.example/v1")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "private-test-key")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "fallback-zai-test-key")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "Ответ собственной модели"}}]}

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append((url, headers, json))
            return FakeResponse()

    fake = FakeClient()
    payload, used_model = asyncio.run(
        main.request_model_completion(
            fake,
            [{"role": "user", "content": "Проверь фото"}],
            "moai-anna",
            "anna",
        )
    )
    assert fake.calls[0][0] == "https://private-moai.example/v1/chat/completions"
    assert fake.calls[0][1]["Authorization"] == "Bearer private-test-key"
    assert fake.calls[0][2]["model"] == "moai-anna"
    assert used_model == "moai-anna"
    assert payload["choices"][0]["message"]["content"] == "Ответ собственной модели"
    assert len(fake.calls) == 1


def test_anna_uses_gemini_vision_model_when_private_server_is_absent(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "")
    monkeypatch.setattr(main, "ANNA_GEMINI_API_KEY", "anna-gemini-test-key")
    monkeypatch.setattr(main, "ANNA_GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "anna-zai-backup-key")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "Ответ Gemini"}}]}

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append((url, headers, json))
            return FakeResponse()

    image = "data:image/jpeg;base64,/9j/test"
    messages = [{"role": "user", "content": [
        {"type": "text", "text": "Что на фото?"},
        {"type": "image_url", "image_url": {"url": image}},
    ]}]
    fake = FakeClient()
    payload, used_model = asyncio.run(
        main.request_model_completion(fake, messages, "unused-default", "anna")
    )
    url, headers, body = fake.calls[0]
    assert url == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert headers["Authorization"] == "Bearer anna-gemini-test-key"
    assert body["model"] == "gemini-3.8-flash"
    assert body["messages"] == messages
    assert used_model == "gemini-3.8-flash"
    assert payload["choices"][0]["message"]["content"] == "Ответ Gemini"



def test_anna_retries_gemini_overload_then_falls_back_to_zai(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "")
    monkeypatch.setattr(main, "ANNA_GEMINI_API_KEY", "anna-gemini-test-key")
    monkeypatch.setattr(main, "ANNA_GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "anna-zai-backup-key")
    monkeypatch.setattr(main, "ANNA_ZAI_MODEL", "glm-4.6v-flash")

    class FakeResponse:
        def __init__(self, status_code, payload, headers=None):
            self.status_code = status_code
            self.payload = payload
            self.headers = headers or {}

        def json(self):
            return self.payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise AssertionError(f"Unexpected final HTTP status: {self.status_code}")

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append((url, headers, json))
            if "generativelanguage.googleapis.com" in url:
                return FakeResponse(503, {"error": {"status": "UNAVAILABLE"}}, {"Retry-After": "0"})
            return FakeResponse(200, {"choices": [{"message": {"content": "Ответ от резервной модели"}}]})

    sleeps = []
    async def fake_sleep(delay):
        sleeps.append(delay)

    monkeypatch.setattr(main.asyncio, "sleep", fake_sleep)
    fake = FakeClient()
    payload, used_model = asyncio.run(
        main.request_model_completion(fake, [{"role": "user", "content": "Привет"}], "unused", "anna")
    )

    assert len(fake.calls) == 4  # Three Gemini attempts, then one Z.AI attempt.
    assert [call[0] for call in fake.calls[:3]] == [
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    ] * 3
    assert fake.calls[3][0] == "https://api.z.ai/api/paas/v4/chat/completions"
    assert fake.calls[3][2]["model"] == "glm-4.6v-flash"
    assert sleeps == [0.0, 0.0]
    assert used_model == "glm-4.6v-flash"
    assert payload["choices"][0]["message"]["content"] == "Ответ от резервной модели"

def test_anna_uses_zai_free_vision_model_when_private_server_is_absent(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "anna-zai-test-key")
    monkeypatch.setattr(main, "ANNA_ZAI_MODEL", "glm-4.6v-flash")

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "Ответ модели Z.AI"}}]}

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append((url, headers, json))
            return FakeResponse()

    image = "data:image/jpeg;base64,/9j/test"
    messages = [{"role": "user", "content": [
        {"type": "text", "text": "Что на фото?"},
        {"type": "image_url", "image_url": {"url": image}},
    ]}]
    fake = FakeClient()
    payload, used_model = asyncio.run(
        main.request_model_completion(fake, messages, "unused-default", "anna")
    )
    url, headers, body = fake.calls[0]
    assert url == "https://api.z.ai/api/paas/v4/chat/completions"
    assert headers["Authorization"] == "Bearer anna-zai-test-key"
    assert body["model"] == "glm-4.6v-flash"
    assert body["messages"] == messages
    assert "reasoning_effort" not in body
    assert used_model == "glm-4.6v-flash"
    assert payload["choices"][0]["message"]["content"] == "Ответ модели Z.AI"


def test_anna_retries_zai_temporary_overload(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "anna-zai-test-key")

    class FakeResponse:
        def __init__(self, status_code, payload, headers=None):
            self.status_code = status_code
            self.payload = payload
            self.headers = headers or {}

        def json(self):
            return self.payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise AssertionError("The successful response should be returned")

    class FakeClient:
        def __init__(self):
            self.calls = 0

        async def post(self, url, headers, json):
            self.calls += 1
            if self.calls < 3:
                return FakeResponse(
                    429,
                    {"error": {"code": "1305", "message": "The service may be temporarily overloaded, please try again later"}},
                    {"Retry-After": "0"},
                )
            return FakeResponse(200, {"choices": [{"message": {"content": "Анна снова работает"}}]})

    sleeps = []
    async def fake_sleep(delay):
        sleeps.append(delay)

    monkeypatch.setattr(main.asyncio, "sleep", fake_sleep)
    fake = FakeClient()
    payload, used_model = asyncio.run(
        main.request_model_completion(fake, [{"role": "user", "content": "Привет"}], "unused", "anna")
    )

    assert fake.calls == 3
    assert sleeps == [0.0, 0.0]
    assert used_model == "glm-4.6v-flash"
    assert payload["choices"][0]["message"]["content"] == "Анна снова работает"


def test_anna_requires_explicit_provider_key_and_does_not_reuse_mark_key(client, monkeypatch):
    register_account(client, "anna_no_provider")
    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "")
    monkeypatch.setattr(main, "ANNA_GEMINI_API_KEY", "")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "")
    monkeypatch.setattr(main, "MODEL_API_KEY", "legacy-provider-key")
    response = client.post(
        "/api/chat",
        headers=same_origin(),
        json={"message": "Привет", "agent": "anna"},
    )
    assert response.status_code == 503
    assert "ANNA_GEMINI_API_KEY" in response.json()["detail"]


def test_anna_setting_is_allowed(client):
    register_account(client, "anna_settings")
    response = client.patch(
        "/api/settings",
        headers=same_origin(),
        json={"agent": "anna"},
    )
    assert response.status_code == 200
    assert response.json()["settings"]["agent"] == "anna"


def test_agent_tier_daily_limits_and_visual_permissions():
    root = Path(__file__).resolve().parents[1]
    source = (root / "main.py").read_text(encoding="utf-8")
    assert '"mark": None, "anna": 50' in source
    assert "agent_daily_usage" in source
    assert '"max_tokens": {"mark": 500, "anna": 3600}' in source
    assert 'MARK_VISION_MODEL = os.getenv("MARK_VISION_MODEL"' in source
    assert '(MARK_VISION_MODEL if validated_images else MODEL_NAME)' in source
    assert 'agent not in {"mark", "anna"}' in source
    frontend = (root / "static" / "app.js").read_text(encoding="utf-8")
    assert "Без дневного лимита" in frontend
    shell = (root / "static" / "index.html").read_text(encoding="utf-8")
    assert shell.index('id="agentBadge"') > shell.index('id="chatForm"')

def test_video_analysis_is_anna_only_and_frame_based():
    root = Path(__file__).resolve().parents[1]
    js = (root / "static" / "app.js").read_text(encoding="utf-8")
    css = (root / "static" / "moai-premium.css").read_text(encoding="utf-8")
    html = (root / "static" / "index.html").read_text(encoding="utf-8")
    assert "extractVideoFrames" in js
    assert "Анализ видео доступен только Анне." in js
    assert "кадры из одного видео" in js
    assert "Анализ видео доступен только Анне." in js
    assert ":root[data-agent=mark] .composer .media-picker{display:block!important}" in css
    assert "Марк может работать только с фотографиями." in js
    assert "MARK_VISION_MODEL" in (root / "main.py").read_text(encoding="utf-8")
    assert 'id="fileInput"' in html
    assert 'id="videoBtn"' not in html
    assert 'id="videoInput"' in html
    assert "videoInput.disabled=a==='mark'" in js
    assert "videoAction.hidden=a==='mark'" in js


def test_anna_falls_back_to_zai_when_gemini_rejects_image_payload(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "")
    monkeypatch.setattr(main, "ANNA_GEMINI_API_KEY", "anna-gemini-test-key")
    monkeypatch.setattr(main, "ANNA_GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "anna-zai-backup-key")
    monkeypatch.setattr(main, "ANNA_ZAI_MODEL", "glm-4.6v-flash")

    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self.payload = payload
            self.headers = {}

        def json(self):
            return self.payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise AssertionError(f"Unexpected final HTTP status: {self.status_code}")

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append((url, headers, json))
            if "generativelanguage.googleapis.com" in url:
                return FakeResponse(400, {"error": {"message": "Image payload is not supported"}})
            return FakeResponse(200, {"choices": [{"message": {"content": "Разбор изображения"}}]})

    fake = FakeClient()
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": "Что на фото?"},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,/9j/"}},
        ],
    }]
    payload, used_model = asyncio.run(
        main.request_model_completion(fake, messages, "unused", "anna")
    )

    assert len(fake.calls) == 2
    assert "generativelanguage.googleapis.com" in fake.calls[0][0]
    assert fake.calls[1][0] == "https://api.z.ai/api/paas/v4/chat/completions"
    assert fake.calls[1][2]["model"] == "glm-4.6v-flash"
    assert used_model == "glm-4.6v-flash"
    assert payload["choices"][0]["message"]["content"] == "Разбор изображения"


def test_agent_picker_has_one_media_button_and_clear_provider_learning_truth():
    root = Path(__file__).resolve().parents[1]
    html = (root / "static" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "static" / "app.js").read_text(encoding="utf-8")
    css = (root / "static" / "moai-premium.css").read_text(encoding="utf-8")
    backend = (root / "main.py").read_text(encoding="utf-8")

    assert 'id="photoAttachBtn"' in html
    assert 'id="photoCameraBtn"' not in html
    assert 'id="photoGalleryBtn"' not in html
    assert 'id="mediaMenu"' in html
    assert "function toggleMediaMenu" in app_js
    assert ".agent-picker-button{display:inline-flex!important" in css
    assert ".agent-option-status" in css
    assert ".agent-picker-name" in css
    assert 'id="galleryMediaInput"' in html
    assert "def provider_disclosure(agent: str)" in backend
    assert "не говори, что moAI совсем не учится" in backend
    assert "закрытой базы данных OpenAI" in backend


def test_provider_disclosure_explains_gpt_oss_hosting_without_claiming_openai_database(monkeypatch):
    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(main, "MODEL_NAME", "openai/gpt-oss-20b")

    disclosure = main.provider_disclosure("mark")

    assert "gpt-oss" in disclosure
    assert "инфраструктуру Groq" in disclosure
    assert "закрытой базы данных OpenAI" in disclosure


def test_multiple_accounts_can_be_created_and_switched_without_email(client):
    for username in ("account_one", "account_two", "account_three", "account_four"):
        assert register_account(client, username).status_code == 200
    switched = client.post(
        "/api/accounts/switch", headers=same_origin(),
        json={"username":"account_one","password":"strong-password-123"},
    )
    assert switched.status_code == 200
    assert client.get("/api/me").json()["username"] == "account_one"


def test_new_account_is_usable_immediately_without_email_verification(client):
    response = register_account(client, "instant_user")
    assert response.status_code == 200
    assert client.get("/api/me").json()["username"] == "instant_user"
    assert client.get("/api/chats").status_code == 200


def test_account_password_change_requires_current_password_and_revokes_old_credentials(client):
    assert register_account(client, "password_change").status_code == 200
    headers = same_origin()
    wrong = client.patch(
        "/api/account/password", headers=headers,
        json={"current_password": "wrong-password-123", "new_password": "new-strong-password-456"},
    )
    assert wrong.status_code == 401
    weak = client.patch(
        "/api/account/password", headers=headers,
        json={"current_password": "strong-password-123", "new_password": "qwerty123456"},
    )
    assert weak.status_code == 400
    changed = client.patch(
        "/api/account/password", headers=headers,
        json={"current_password": "strong-password-123", "new_password": "new-strong-password-456"},
    )
    assert changed.status_code == 200
    assert client.get("/api/me").status_code == 200
    old_login = client.post("/api/login", headers=headers, json={"username": "password_change", "password": "strong-password-123"})
    assert old_login.status_code == 401
    new_login = client.post("/api/login", headers=headers, json={"username": "password_change", "password": "new-strong-password-456"})
    assert new_login.status_code == 200


def test_account_deletion_removes_user_and_revokes_session(client):
    assert register_account(client, "delete_me").status_code == 200
    with main.db() as con:
        con.execute(
            "INSERT INTO chats(user_id,title,created_at,updated_at) VALUES (1,'Delete test',?,?)",
            (int(time.time()), int(time.time())),
        )
    wrong_password = client.request("DELETE", "/api/account", headers=same_origin(), json={"password": "wrong-password-123"})
    assert wrong_password.status_code == 401
    deleted = client.request("DELETE", "/api/account", headers=same_origin(), json={"password": "strong-password-123"})
    assert deleted.status_code == 200
    assert client.get("/api/me").status_code == 401
    with main.db() as con:
        assert con.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0
        assert con.execute("SELECT COUNT(*) AS n FROM chats").fetchone()["n"] == 0



def test_username_change_requires_free_id_and_has_seven_day_cooldown(client):
    assert register_account(client, "account_one").status_code == 200
    assert register_account(client, "change_me").status_code == 200
    headers = same_origin()
    duplicate = client.patch(
        "/api/account/username", headers=headers,
        json={"username": "account_one", "password": "strong-password-123"},
    )
    assert duplicate.status_code == 409
    changed = client.patch(
        "/api/account/username", headers=headers,
        json={"username": "fresh_id", "password": "strong-password-123"},
    )
    assert changed.status_code == 200
    assert changed.json()["username"] == "fresh_id"
    assert client.get("/api/me").json()["username"] == "fresh_id"
    blocked = client.patch(
        "/api/account/username", headers=headers,
        json={"username": "another_id", "password": "strong-password-123"},
    )
    assert blocked.status_code == 429


def test_username_change_requires_current_password(client):
    assert register_account(client, "password_guard").status_code == 200
    response = client.patch(
        "/api/account/username", headers=same_origin(),
        json={"username": "changed_guard", "password": "incorrect-password"},
    )
    assert response.status_code == 401
    assert client.get("/api/me").json()["username"] == "password_guard"


def test_personal_data_consent_is_removed_from_registration_and_email_gate(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "registerConsent" not in page.text
    assert "gateConsent" not in page.text
    assert "/personal-data-consent" not in page.text
    assert client.get("/personal-data-consent").status_code == 404
    registration = register_account(client, "no_consent_user")
    assert registration.status_code == 200


def test_turnstile_rejects_expired_or_reused_token_with_actionable_message(monkeypatch):
    class FakeResponse:
        def raise_for_status(self): pass
        def json(self): return {"success":False,"error-codes":["timeout-or-duplicate"]}
    monkeypatch.setattr(main,"TURNSTILE_SITE_KEY","test-site-key")
    monkeypatch.setattr(main,"TURNSTILE_SECRET_KEY","test-secret")
    monkeypatch.setattr(main,"TURNSTILE_ALLOWED_HOSTNAMES",{"testserver"})
    monkeypatch.setattr(main.httpx,"post",lambda *args,**kwargs: FakeResponse())
    with pytest.raises(main.HTTPException) as exc: main.verify_turnstile("single-use-token")
    assert exc.value.status_code == 400
    assert "Обнови проверку" in exc.value.detail


def test_liquid_glass_experience_assets_are_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "/static/moai-premium.css?v=" in page.text
    assert "/static/app-experience.css?v=" not in page.text
    assert "/static/app-experience.js?v=" in page.text
    assert "/static/app.js?v=" in page.text
    for asset in ("/static/moai-premium.css", "/static/app-experience.js"):
        response = client.get(asset)
        assert response.status_code == 200
        assert response.content


def test_release_notes_overlay_is_removed(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "releaseNotesOverlay" not in page.text
    app_script = client.get("/static/app.js")
    assert app_script.status_code == 200
    assert "showReleaseNotes" not in app_script.text
    assert "finishReleaseNotes" not in app_script.text


def test_ai_messenger_remains_available_without_social_network(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "/static/app.js?v=" in page.text
    assert "/static/social.js" not in page.text
    app_script = client.get("/static/app.js").text
    assert "window.moAIMessenger" in app_script
    backend = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert "/api/social" not in backend


def test_mark_retries_groq_overload_then_uses_current_fallback_model(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(main, "MODEL_API_KEY", "mark-test-key")
    monkeypatch.setattr(main, "MODEL_FALLBACK_NAME", "openai/gpt-oss-120b")

    class FakeResponse:
        def __init__(self, status_code, content=""):
            self.status_code = status_code
            self.headers = {"Retry-After": "0"}
            self.content = content

        def json(self):
            return {"choices": [{"message": {"content": self.content}}]}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise AssertionError(f"Unexpected final HTTP status: {self.status_code}")

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append(json)
            if json["model"] == "openai/gpt-oss-20b":
                return FakeResponse(503)
            return FakeResponse(200, "Марк снова отвечает")

    async def no_wait(_delay):
        return None

    monkeypatch.setattr(main.asyncio, "sleep", no_wait)
    fake = FakeClient()
    payload, used_model = asyncio.run(
        main.request_model_completion(
            fake, [{"role": "user", "content": "Привет"}],
            "openai/gpt-oss-20b", "mark"
        )
    )

    assert len(fake.calls) == 4  # Primary + two retries + fallback.
    assert [call["model"] for call in fake.calls] == [
        "openai/gpt-oss-20b", "openai/gpt-oss-20b",
        "openai/gpt-oss-20b", "openai/gpt-oss-120b",
    ]
    assert used_model == "openai/gpt-oss-120b"
    assert payload["choices"][0]["message"]["content"] == "Марк снова отвечает"


def test_anna_migrates_from_gemini_25_404_to_gemini_38(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "")
    monkeypatch.setattr(main, "ANNA_GEMINI_API_KEY", "anna-gemini-test-key")
    monkeypatch.setattr(main, "ANNA_GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "")

    class FakeResponse:
        def __init__(self, status_code, content=""):
            self.status_code = status_code
            self.headers = {}
            self.content = content

        def json(self):
            return {"choices": [{"message": {"content": self.content}}]}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise AssertionError(f"Unexpected final HTTP status: {self.status_code}")

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append(json)
            if json["model"] == "gemini-2.5-flash":
                return FakeResponse(404)
            return FakeResponse(200, "Анна снова отвечает")

    fake = FakeClient()
    payload, used_model = asyncio.run(
        main.request_model_completion(
            fake, [{"role": "user", "content": "Привет"}], "unused", "anna"
        )
    )

    assert [call["model"] for call in fake.calls] == [
        "gemini-2.5-flash", "gemini-3.8-flash"
    ]
    assert used_model == "gemini-3.8-flash"
    assert payload["choices"][0]["message"]["content"] == "Анна снова отвечает"


def test_anna_gemini_overload_falls_back_to_groq_without_zai(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "")
    monkeypatch.setattr(main, "ANNA_GEMINI_API_KEY", "anna-gemini-test-key")
    monkeypatch.setattr(main, "ANNA_GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "")
    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(main, "MODEL_API_KEY", "shared-groq-test-key")
    monkeypatch.setattr(main, "MODEL_NAME", "openai/gpt-oss-20b")

    class FakeResponse:
        def __init__(self, status_code, content=""):
            self.status_code = status_code
            self.headers = {"Retry-After": "0"}
            self.content = content

        def json(self):
            return {"choices": [{"message": {"content": self.content}}]}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise AssertionError(f"Unexpected final HTTP status: {self.status_code}")

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append((url, json))
            if "generativelanguage.googleapis.com" in url:
                return FakeResponse(503)
            return FakeResponse(200, "Анна ответила через резервную модель")

    async def no_wait(_delay):
        return None

    monkeypatch.setattr(main.asyncio, "sleep", no_wait)
    fake = FakeClient()
    payload, used_model = asyncio.run(
        main.request_model_completion(
            fake, [{"role": "user", "content": "Привет"}], "gemini-3.8-flash", "anna"
        )
    )

    assert len(fake.calls) == 4  # Gemini + two retries + Groq fallback.
    assert "generativelanguage.googleapis.com" in fake.calls[0][0]
    assert fake.calls[-1][1]["model"] == "openai/gpt-oss-120b"
    assert used_model == "openai/gpt-oss-120b"
    assert payload["choices"][0]["message"]["content"] == "Анна ответила через резервную модель"


def test_registration_requires_twelve_character_password(client):
    response = client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": "short_pass", "password": "short123", "turnstile_token": "test-token"},
    )
    assert response.status_code == 422


def test_agent_usage_endpoint_reports_live_quota(client):
    register_account(client, "quota_user")
    response = client.get("/api/usage")
    assert response.status_code == 200
    payload = response.json()
    assert payload["agents"]["anna"]["limit"] == main.AGENT_DAILY_LIMITS["anna"]
    assert payload["agents"]["anna"]["remaining"] == main.AGENT_DAILY_LIMITS["anna"]
    assert payload["agents"]["mark"]["unlimited"] is True


def test_agent_usage_endpoint_tracks_daily_requests(client):
    register_account(client, "quota_used")
    day_key = time.strftime("%Y-%m-%d", time.gmtime())
    with main.db() as con:
        con.execute(
            "INSERT INTO agent_daily_usage(user_id, agent, day_key, requests) VALUES (?, ?, ?, ?)",
            (1, "anna", day_key, 7),
        )
    payload = client.get("/api/usage").json()
    assert payload["agents"]["anna"]["used"] == 7
    assert payload["agents"]["anna"]["remaining"] == max(0, main.AGENT_DAILY_LIMITS["anna"] - 7)
    assert payload["reset_at"] > int(time.time())


def test_registration_rejects_repetitive_password(client):
    response = client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": "repeat_pass", "password": "aaaaaaaaaaaa", "turnstile_token": "test-token"},
    )
    assert response.status_code == 400
    assert "предсказуем" in response.json()["detail"]


def test_archive_owns_mixed_media_and_chat_composer_is_agent_aware():
    root = Path(__file__).resolve().parents[1]
    html = (root / "static" / "index.html").read_text(encoding="utf-8")
    app_js = (root / "static" / "app.js").read_text(encoding="utf-8")
    experience = (root / "static" / "app-experience.js").read_text(encoding="utf-8")
    css = (root / "static" / "moai-premium.css").read_text(encoding="utf-8")

    assert 'id="gallerySettingsMount"' in html and 'data-archive-tab="media"' not in html
    assert "mount.append(screen)" in experience
    assert 'id="profileOverlay"' in html and 'settings-account-card' not in html
    assert 'id="accountControls"' in html
    assert "if(document.documentElement.dataset.agent==='mark')return;" in experience
    assert "Router.go('gallery')" not in experience
    assert "addDockItem" not in experience
    assert "Router.current='history'" not in app_js
    assert 'id="composer-toolbar"' not in html
    assert 'id="composerAgentCaption"' in html
    assert 'id="fileInput"' in html
    assert "function handleFileSelection" in app_js
    assert ".composer-input-row" in css
    assert "#mediaMenu button" in css


def test_anna_falls_back_to_gemini_when_private_provider_rejects_multimodal_schema(monkeypatch):
    import asyncio

    monkeypatch.setattr(main, "MOAI_MODEL_BASE_URL", "https://private-moai.example/v1")
    monkeypatch.setattr(main, "MOAI_MODEL_API_KEY", "private-test-key")
    monkeypatch.setattr(main, "MOAI_MODEL_NAME", "moai-anna")
    monkeypatch.setattr(main, "ANNA_GEMINI_API_KEY", "gemini-test-key")
    monkeypatch.setattr(main, "ANNA_GEMINI_MODEL", "gemini-3.8-flash")
    monkeypatch.setattr(main, "ANNA_ZAI_API_KEY", "")

    class FakeResponse:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self.payload = payload
            self.headers = {}

        def json(self):
            return self.payload

        def raise_for_status(self):
            if self.status_code >= 400:
                raise AssertionError(f"Unexpected final HTTP status: {self.status_code}")

    class FakeClient:
        def __init__(self):
            self.calls = []

        async def post(self, url, headers, json):
            self.calls.append((url, headers, json))
            if "private-moai.example" in url:
                return FakeResponse(400, {"error": {"message": "messages[3].content must be a string"}})
            return FakeResponse(200, {"choices": [{"message": {"content": "На фото изображён кот."}}]})

    fake = FakeClient()
    image = "data:image/jpeg;base64,/9j/test"
    messages = [
        {"role": "system", "content": "Ты Анна."},
        {"role": "user", "content": "Привет"},
        {"role": "assistant", "content": "Привет!"},
        {"role": "user", "content": [
            {"type": "text", "text": "Что на фото?"},
            {"type": "image_url", "image_url": {"url": image}},
        ]},
    ]

    payload, used_model = asyncio.run(
        main.request_model_completion(fake, messages, "unused", "anna")
    )

    assert len(fake.calls) == 2
    assert "private-moai.example" in fake.calls[0][0]
    assert fake.calls[1][0] == main.ANNA_GEMINI_BASE_URL + "/chat/completions"
    assert fake.calls[1][2]["model"] == "gemini-3.8-flash"
    assert fake.calls[1][2]["messages"][3]["content"][1]["image_url"]["url"] == image
    assert used_model == "gemini-3.8-flash"
    assert payload["choices"][0]["message"]["content"] == "На фото изображён кот."


def test_public_link_extraction_and_emergency_search_routing():
    links = main.extract_message_urls(
        "Разбери https://example.com/a и https://example.org/b)."
    )
    assert links == ["https://example.com/a", "https://example.org/b"]
    assert main.should_search_web("Почему воет сирена в Москве?")
    assert main.should_search_web("Есть ли сейчас тревога в регионе?")


def test_chat_input_accepts_optional_edit_message_id():
    request = main.ChatInput(message="Новая формулировка", chat_id=7, edit_message_id=42)
    assert request.edit_message_id == 42
    with pytest.raises(Exception):
        main.ChatInput(message="Пустой ID", chat_id=7, edit_message_id=0)


def test_image_generation_routes_storage_and_helpers_are_removed(client):
    assert not hasattr(main, "generate_image_with_gemini")
    assert not hasattr(main, "is_image_generation_request")
    assert not hasattr(main, "handle_image_generation")
    assert not any(route.path.startswith("/api/generated-images") for route in main.app.routes)
    with main.db() as con:
        table = con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'generated_images'").fetchone()
    assert table is None


def test_legacy_generated_image_markers_are_removed_from_chat_history(client):
    register_account(client, "legacy_image_history")
    with main.db() as con:
        user = con.execute("SELECT id FROM users WHERE username = ?", ("legacy_image_history",)).fetchone()
        chat = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at, agent) VALUES (?, ?, ?, ?, ?) RETURNING id",
            (user["id"], "Legacy chat", int(time.time()), int(time.time()), "anna"),
        ).fetchone()
        con.execute(
            "INSERT INTO messages(chat_id, user_id, role, content, created_at, agent) VALUES (?, ?, ?, ?, ?, ?)",
            (chat["id"], user["id"], "assistant", "Готово. [[MOAI_GENERATED_IMAGE:42]]", int(time.time()), "anna"),
        )
    main.init_db()
    with main.db() as con:
        message = con.execute("SELECT content FROM messages WHERE chat_id = ?", (chat["id"],)).fetchone()
    assert message["content"] == "Готово."


def test_task_guidance_activates_real_workflows():
    beginner = main.build_task_guidance_prompt("Объясни мне это как для новичка")
    coding = main.build_task_guidance_prompt("Помоги исправить ошибку в Python и сделать рефакторинг")
    compare = main.build_task_guidance_prompt("Сравни эти варианты, покажи плюсы и минусы")
    steps = main.build_task_guidance_prompt("Дай пошаговую инструкцию по установке")
    research = main.build_task_guidance_prompt("Сделай глубокий анализ https://example.com/article")
    long_text = main.build_task_guidance_prompt("А" * 3600)
    assert "РЕЖИМ ОБЪЯСНЕНИЯ ДЛЯ НОВИЧКА" in beginner
    assert "РАБОЧИЙ РЕЖИМ ПРОГРАММИРОВАНИЯ" in coding
    assert "РЕЖИМ СРАВНЕНИЯ" in compare
    assert "ПОШАГОВЫЙ РЕЖИМ" in steps
    assert "ГЛУБОКИЙ АНАЛИЗ" in research
    assert "ГЛУБОКИЙ АНАЛИЗ" in long_text




def test_transcription_uses_existing_groq_credentials_as_fallback(monkeypatch):
    monkeypatch.setattr(main, "TRANSCRIPTION_BASE_URL", "")
    monkeypatch.setattr(main, "TRANSCRIPTION_MODEL", "")
    monkeypatch.setattr(main, "TRANSCRIPTION_API_KEY", "")
    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(main, "MODEL_API_KEY", "existing-model-key")
    assert main.transcription_provider_config() == (
        "https://api.groq.com/openai/v1",
        "existing-model-key",
        "whisper-large-v3-turbo",
    )


def test_transcription_prefers_explicit_provider_configuration(monkeypatch):
    monkeypatch.setattr(main, "TRANSCRIPTION_BASE_URL", "https://speech.example/v1")
    monkeypatch.setattr(main, "TRANSCRIPTION_MODEL", "custom-whisper")
    monkeypatch.setattr(main, "TRANSCRIPTION_API_KEY", "speech-key")
    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setattr(main, "MODEL_API_KEY", "existing-model-key")
    assert main.transcription_provider_config() == (
        "https://speech.example/v1",
        "speech-key",
        "custom-whisper",
    )


def test_transcription_is_disabled_when_no_compatible_provider_is_configured(monkeypatch):
    monkeypatch.setattr(main, "TRANSCRIPTION_BASE_URL", "")
    monkeypatch.setattr(main, "TRANSCRIPTION_MODEL", "")
    monkeypatch.setattr(main, "TRANSCRIPTION_API_KEY", "")
    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://models.example/v1")
    monkeypatch.setattr(main, "MODEL_API_KEY", "model-key")
    assert main.transcription_provider_config() == ("", "", "")


def test_stream_model_completion_retries_transient_provider_errors_without_duplicate_tokens(monkeypatch):
    calls = []

    class FakeResponse:
        def __init__(self, status_code):
            self.status_code = status_code
            self.headers = {"Retry-After": "0"}

        async def aread(self):
            return b""

        def raise_for_status(self):
            request = main.httpx.Request("POST", "https://provider.test/v1/chat/completions")
            response = main.httpx.Response(self.status_code, request=request, headers=self.headers)
            raise main.httpx.HTTPStatusError("temporary provider overload", request=request, response=response)

        async def aiter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"Ответ"}}]}'
            yield "data: [DONE]"

    class FakeStream:
        def __init__(self, response):
            self.response = response

        async def __aenter__(self):
            return self.response

        async def __aexit__(self, *args):
            return False

    class FakeClient:
        def __init__(self, timeout=None):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, method, url, headers, json):
            calls.append({"method": method, "url": url, "headers": headers, "body": json})
            return FakeStream(FakeResponse(429 if len(calls) == 1 else 200))

    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://provider.test/v1")
    monkeypatch.setattr(main, "MODEL_API_KEY", "mark-key")
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)

    async def collect():
        return [token async for token in main.stream_model_completion(
            [{"role": "user", "content": "Привет"}], "mark-model", "mark"
        )]

    assert asyncio.run(collect()) == ["Ответ"]
    assert len(calls) == 2
    assert calls[0]["body"]["model"] == "mark-model"
    assert calls[1]["headers"]["Authorization"] == "Bearer mark-key"


def test_stream_model_completion_routes_anna_and_mark_to_separate_providers(monkeypatch):
    calls = []

    class FakeResponse:
        status_code = 200

        async def aread(self):
            return b""

        def raise_for_status(self):
            raise AssertionError("Unexpected provider error")

        async def aiter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"OK"}}]}'
            yield "data: [DONE]"

    class FakeStream:
        async def __aenter__(self):
            return FakeResponse()

        async def __aexit__(self, *args):
            return False

    class FakeClient:
        def __init__(self, timeout=None):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        def stream(self, method, url, headers, json):
            calls.append((url, headers.get("Authorization"), json["model"]))
            return FakeStream()

    monkeypatch.setattr(main, "anna_provider_config", lambda: (
        "https://anna-provider.test/v1", "anna-secret", "anna-model"
    ))
    monkeypatch.setattr(main, "MODEL_BASE_URL", "https://mark-provider.test/v1")
    monkeypatch.setattr(main, "MODEL_API_KEY", "mark-secret")
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)

    async def collect(agent):
        return [token async for token in main.stream_model_completion(
            [{"role": "user", "content": "Проверка"}], "ignored-model", agent
        )]

    assert asyncio.run(collect("anna")) == ["OK"]
    assert asyncio.run(collect("mark")) == ["OK"]
    assert calls == [
        ("https://anna-provider.test/v1/chat/completions", "Bearer anna-secret", "anna-model"),
        ("https://mark-provider.test/v1/chat/completions", "Bearer mark-secret", "ignored-model"),
    ]


def test_agent_response_guidance_keeps_roles_distinct_and_shared_context_rules():
    anna = main.build_response_depth_prompt("detailed", "anna")
    mark = main.build_response_depth_prompt("concise", "mark")
    assert "ПРИОРИТЕТ АННЫ" in anna
    assert "ПРИОРИТЕТ МАРКА" in mark
    assert "сохраняй ранее заданные ограничения" in anna
    assert "сохраняй ранее заданные ограничения" in mark
    assert "точность и полнота решения важнее скорости" in anna
    assert "быстрое и понятное решение" in mark


def test_mark_stream_chat_uses_its_own_model_profile_and_persists_agent_identity(client, monkeypatch):
    register_account(client, "mark_stream")
    monkeypatch.setattr(main, "MODEL_API_KEY", "mark-test-key")
    monkeypatch.setattr(main, "MODEL_NAME", "mark-test-model")
    monkeypatch.setattr(main, "anna_provider_config", lambda: (
        "https://anna-provider.test/v1", "anna-test-key", "anna-test-model"
    ))

    async def fake_stream(messages, model, agent):
        assert agent == "mark"
        assert model == "mark-test-model"
        assert "Ты Марк" in messages[0]["content"]
        assert "Ты Анна" not in messages[0]["content"]
        assert messages[-1]["content"] == "Проверка отдельного профиля"
        yield "Ответ Марка"

    monkeypatch.setattr(main, "stream_model_completion", fake_stream)
    response = client.post(
        "/api/chat/stream",
        headers=same_origin(),
        json={"message": "Проверка отдельного профиля", "agent": "mark"},
    )
    assert response.status_code == 200
    assert '"agent": "mark"' in response.text
    chats = client.get("/api/chats").json()
    assert len(chats) == 1
    assert chats[0]["agent"] == "mark"
    detail = client.get(f"/api/chats/{chats[0]['id']}").json()
    assert [item["agent"] for item in detail["messages"]] == ["mark", "mark"]


def test_agent_chat_history_is_scoped_to_the_selected_chat_and_agent(client, monkeypatch):
    register_account(client, "agent_context")
    now = int(time.time())
    with main.db() as con:
        anna_chat = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at, agent) VALUES (1, 'Anna', ?, ?, 'anna') RETURNING id",
            (now, now),
        ).fetchone()["id"]
        mark_chat = con.execute(
            "INSERT INTO chats(user_id, title, created_at, updated_at, agent) VALUES (1, 'Mark', ?, ?, 'mark') RETURNING id",
            (now, now),
        ).fetchone()["id"]
        for chat_id, agent, content in (
            (anna_chat, "anna", "Секретный контекст Анны"),
            (mark_chat, "mark", "Отдельный контекст Марка"),
        ):
            con.execute(
                "INSERT INTO messages(chat_id, user_id, role, content, agent, created_at) VALUES (?, 1, 'user', ?, ?, ?)",
                (chat_id, content, agent, now),
            )

    monkeypatch.setattr(main, "MODEL_API_KEY", "mark-test-key")
    captured = {}

    async def fake_stream(messages, model, agent):
        captured["agent"] = agent
        captured["messages"] = messages
        yield "Продолжение"

    monkeypatch.setattr(main, "stream_model_completion", fake_stream)
    response = client.post(
        "/api/chat/stream",
        headers=same_origin(),
        json={"message": "Продолжи", "chat_id": mark_chat, "agent": "mark"},
    )
    assert response.status_code == 200
    serialized = str(captured["messages"])
    assert captured["agent"] == "mark"
    assert "Отдельный контекст Марка" in serialized
    assert "Секретный контекст Анны" not in serialized
    rejected = client.post(
        "/api/chat/stream",
        headers=same_origin(),
        json={"message": "Не переключай чат", "chat_id": anna_chat, "agent": "mark"},
    )
    assert rejected.status_code == 409


def test_transcribe_endpoint_uses_authenticated_configured_provider(client, monkeypatch):
    register_account(client, "dictation_user")
    async def fake_transcribe(audio_data, audio_mime, audio_name, language=None):
        assert audio_mime == "audio/webm"
        assert language == "ru"
        return "Проверка голосового ввода"
    monkeypatch.setattr(main, "transcribe_audio_data", fake_transcribe)
    response = client.post(
        "/api/transcribe",
        headers=same_origin(),
        json={"audio_data": "data:audio/webm;base64,QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=", "audio_mime": "audio/webm", "audio_name": "dictation.webm", "language": "ru"},
    )
    assert response.status_code == 200
    assert response.json() == {"text": "Проверка голосового ввода"}


def test_transcribe_endpoint_rejects_cross_origin(client):
    register_account(client, "dictation_csrf")
    response = client.post(
        "/api/transcribe",
        headers={"Origin": "https://attacker.example"},
        json={"audio_data": "data:audio/webm;base64,QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo="},
    )
    assert response.status_code == 403
