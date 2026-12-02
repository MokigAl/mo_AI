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
