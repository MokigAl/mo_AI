import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "settings.sqlite3")
    monkeypatch.setattr(main, "COOKIE_SECURE", False)
    monkeypatch.setattr(main, "verify_turnstile", lambda token, expected_action="register": None)
    main.init_db()
    with TestClient(main.app) as test_client:
        yield test_client


def same_origin():
    return {"Origin": "http://testserver"}


def test_personalization_settings_survive_logout_and_login(client):
    username = "settings_owner"
    password = "strong-password-123"
    registered = client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": username, "password": password, "turnstile_token": "test-token"},
    )
    assert registered.status_code == 200

    changes = {
        "nickname": "Мотя",
        "about": "Люблю рисовать и создавать проекты.",
        "response_style": "professional",
        "response_tone": "direct",
        "response_format": "structured",
        "response_length": "detailed",
        "formality_level": 75,
        "explanation_level": "expert",
        "use_emojis": False,
        "proactive": False,
        "web_search_enabled": False,
        "important_alerts_enabled": False,
        "emergency_assistance_enabled": False,
        "location_enabled": True,
        "location_lat": 54.18,
        "location_lon": 45.17,
        "theme": "light",
        "interface_language": "ru",
        "response_language": "en",
        "personality_friendliness": 45,
        "personality_enthusiasm": 30,
        "personality_structure": 80,
        "personality_emojis": 0,
        "custom_instructions": "Сначала вывод, затем обоснование.",
    }
    saved = client.patch("/api/settings", headers=same_origin(), json=changes)
    assert saved.status_code == 200
    assert saved.json()["settings"]["response_format"] == "structured"

    logged_out = client.post("/api/logout", headers=same_origin())
    assert logged_out.status_code == 200
    assert client.get("/api/settings").status_code == 401

    logged_in = client.post(
        "/api/login",
        headers=same_origin(),
        json={"username": username, "password": password},
    )
    assert logged_in.status_code == 200

    restored = client.get("/api/settings")
    assert restored.status_code == 200
    for key, expected in changes.items():
        assert restored.json()[key] == expected, key


def test_settings_patch_rejects_invalid_theme_and_language(client):
    registered = client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": "settings_validation", "password": "strong-password-123", "turnstile_token": "test-token"},
    )
    assert registered.status_code == 200
    assert client.patch("/api/settings", headers=same_origin(), json={"theme": "neon"}).status_code == 422
    assert client.patch("/api/settings", headers=same_origin(), json={"response_language": "not-a-language"}).status_code == 422



def test_memory_and_emergency_notification_preferences_persist(client):
    username = "settings_extra"
    password = "strong-password-123"
    registered = client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": username, "password": password, "turnstile_token": "test-token"},
    )
    assert registered.status_code == 200

    memory = client.patch("/api/memory/settings", headers=same_origin(), json={"enabled": False})
    assert memory.status_code == 200
    assert memory.json()["enabled"] is False

    region = next(iter(main.REGION_CATALOG))
    alerts = client.patch(
        "/api/emergency/settings",
        headers=same_origin(),
        json={"region": region, "notifications_enabled": True},
    )
    assert alerts.status_code == 200

    client.post("/api/logout", headers=same_origin())
    logged_in = client.post(
        "/api/login",
        headers=same_origin(),
        json={"username": username, "password": password},
    )
    assert logged_in.status_code == 200
    assert client.get("/api/memory").json()["enabled"] is False
    restored = client.get("/api/settings").json()
    assert restored["emergency_region"] == region
    assert restored["emergency_notifications_enabled"] is True



def test_personalization_is_injected_into_both_agent_prompts(client, monkeypatch):
    username = "settings_prompt"
    password = "strong-password-123"
    registered = client.post(
        "/api/register",
        headers=same_origin(),
        json={"username": username, "password": password, "turnstile_token": "test-token"},
    )
    assert registered.status_code == 200
    changes = {
        "response_style": "professional",
        "response_tone": "direct",
        "response_format": "structured",
        "response_length": "concise",
        "formality_level": 80,
        "explanation_level": "expert",
        "custom_instructions": "Сначала сформулируй итог, затем обоснование.",
    }
    assert client.patch("/api/settings", headers=same_origin(), json=changes).status_code == 200

    monkeypatch.setattr(main, "MODEL_API_KEY", "test-model-key")
    monkeypatch.setattr(main, "MODEL_NAME", "test-model")
    monkeypatch.setattr(main, "anna_provider_config", lambda: ("https://provider.test/v1", "test-key", "anna-test-model"))
    captured = {}

    async def fake_stream(messages, model, agent):
        captured[agent] = messages
        yield "Проверка настроек."

    monkeypatch.setattr(main, "stream_model_completion", fake_stream)
    for agent in ("anna", "mark"):
        response = client.post(
            "/api/chat/stream",
            headers=same_origin(),
            json={"message": "Проверь мои настройки ответа", "agent": agent},
        )
        assert response.status_code == 200

    for agent, messages in captured.items():
        system = messages[0]["content"]
        assert "Предпочитаемый стиль: профессиональный и деловой." in system
        assert "Длина ответов: кратко и по делу." in system
        assert "Формат сообщений: структурированные разделы" in system
        assert "Формат ответа по настройке: используй ясные разделы, списки и таблицы" in system
        assert "ПРИОРИТЕТ НАСТРОЕК ПОЛЬЗОВАТЕЛЯ" in system
        assert "Формальность: 80/100." in system
        assert "прямой и лаконичный" in system
        assert "профессиональную терминологию и глубокие технические детали" in system
        assert "Сначала сформулируй итог, затем обоснование." in system
        assert "КРАТКИЙ РЕЖИМ" in system
    assert "ПРИОРИТЕТ АННЫ" in captured["anna"][0]["content"]
    assert "ПРИОРИТЕТ МАРКА" in captured["mark"][0]["content"]
