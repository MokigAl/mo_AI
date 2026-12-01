import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "styles.sqlite3")
    monkeypatch.setattr(main, "COOKIE_SECURE", False)
    monkeypatch.setattr(main, "verify_turnstile", lambda token, expected_action="register": None)
    main.init_db()
    with TestClient(main.app) as test_client:
        yield test_client


def same_origin():
    return {"Origin": "http://testserver"}


def register(client, username):
    return client.post("/api/register", headers=same_origin(), json={
        "username": username, "password": "strong-password-123", "turnstile_token": "test-token"
    })


def test_custom_style_can_be_created_applied_updated_and_deleted(client):
    register(client, "style_owner")
    created = client.post("/api/styles", headers=same_origin(), json={
        "name": "Краткий эксперт",
        "settings": {
            "response_style": "professional", "response_length": "concise",
            "response_tone": "direct", "response_format": "compact",
            "formality_level": 85, "explanation_level": "expert",
            "use_emojis": False, "personality_emojis": 0,
            "custom_instructions": "Сначала вывод, затем только необходимые детали."
        }
    })
    assert created.status_code == 200
    style_id = created.json()["style"]["id"]
    activated = client.post(f"/api/styles/{style_id}/activate", headers=same_origin(), json={})
    assert activated.status_code == 200
    settings = client.get("/api/settings").json()
    assert settings["response_length"] == "concise"
    assert settings["response_tone"] == "direct"
    assert settings["response_format"] == "compact"
    assert settings["formality_level"] == 85
    assert settings["use_emojis"] is False
    assert settings["active_style_id"] == style_id

    updated = client.patch(f"/api/styles/{style_id}", headers=same_origin(), json={
        "name": "Краткий эксперт v2",
        "settings": {"response_length": "detailed", "response_format": "structured", "formality_level": 60}
    })
    assert updated.status_code == 200
    assert updated.json()["style"]["name"] == "Краткий эксперт v2"
    assert client.post(f"/api/styles/{style_id}/activate", headers=same_origin(), json={}).json()["settings"]["response_length"] == "detailed"
    deleted = client.delete(f"/api/styles/{style_id}", headers=same_origin())
    assert deleted.status_code == 200
    assert client.get("/api/styles").json()["styles"] == []


def test_custom_styles_are_isolated_between_users(client):
    register(client, "style_first")
    created = client.post("/api/styles", headers=same_origin(), json={"name": "Личный стиль"})
    assert created.status_code == 200
    second = TestClient(main.app)
    try:
        register(second, "style_second")
        assert second.get("/api/styles").json()["styles"] == []
        assert second.post(f"/api/styles/{created.json()['style']['id']}/activate", headers=same_origin(), json={}).status_code == 404
    finally:
        second.close()


def test_style_settings_reject_invalid_format_and_formality(client):
    register(client, "style_validation")
    invalid_format = client.patch("/api/settings", headers=same_origin(), json={"response_format": "html"})
    assert invalid_format.status_code == 422
    invalid_formality = client.patch("/api/settings", headers=same_origin(), json={"formality_level": 101})
    assert invalid_formality.status_code == 422
