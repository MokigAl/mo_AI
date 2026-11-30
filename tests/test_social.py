import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main
import social
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "social.sqlite3")
    monkeypatch.setattr(main, "COOKIE_SECURE", False)
    monkeypatch.setattr(main, "verify_turnstile", lambda token, expected_action="register": None)
    main.init_db()
    social.init_social_db()
    with TestClient(main.app) as test_client:
        yield test_client


def register(client, username):
    return client.post("/api/register", headers={"Origin": "http://testserver"},
        json={"username": username, "password": "strong-password-123", "turnstile_token": "test"})


def test_registration_creates_social_profile(client):
    assert register(client, "social_user").status_code == 200
    response = client.get("/api/social/profile")
    assert response.status_code == 200
    assert response.json()["username"] == "social_user"
    assert response.json()["display_name"] == "social_user"
    assert response.json()["is_private"] is False


def test_private_profile_follow_requires_approval_and_hides_posts(client):
    assert register(client, "private_owner").status_code == 200
    private_profile = client.patch("/api/social/profile", headers={"Origin": "http://testserver"},
        json={"display_name": "Private", "bio": "", "avatar_url": "", "is_private": True})
    assert private_profile.status_code == 200
    post = client.post("/api/social/posts", headers={"Origin": "http://testserver"},
        json={"body": "Private post"})
    assert post.status_code == 200

    follower = TestClient(main.app)
    try:
        assert register(follower, "reader_user").status_code == 200
        follow = follower.post("/api/social/follow/private_owner", headers={"Origin": "http://testserver"})
        assert follow.status_code == 200
        assert follow.json()["status"] == "pending"
        assert follower.get("/api/social/feed").json() == []
        requests = client.get("/api/social/follow-requests").json()
        assert [item["username"] for item in requests] == ["reader_user"]
        approved = client.patch("/api/social/follow-requests/reader_user",
            headers={"Origin": "http://testserver"}, json={"action": "accept"})
        assert approved.status_code == 200
        feed = follower.get("/api/social/feed").json()
        assert [item["body"] for item in feed] == ["Private post"]
    finally:
        follower.close()


def test_public_posts_appear_in_mixed_feed(client):
    assert register(client, "author_user").status_code == 200
    created = client.post("/api/social/posts", headers={"Origin": "http://testserver"},
        json={"body": "Hello moAI Social"})
    assert created.status_code == 200
    feed = client.get("/api/social/feed").json()
    assert len(feed) == 1
    assert feed[0]["body"] == "Hello moAI Social"
    assert feed[0]["author"]["username"] == "author_user"


def test_social_mutations_reject_cross_origin(client):
    assert register(client, "origin_user").status_code == 200
    response = client.post("/api/social/posts", json={"body": "Blocked"})
    assert response.status_code == 403


def test_post_reactions_and_comments_are_persisted_and_private(client):
    assert register(client, "engagement_owner").status_code == 200
    created = client.post("/api/social/posts", headers={"Origin": "http://testserver"},
        json={"body": "Post with engagement"})
    assert created.status_code == 200
    post_id = created.json()["id"]

    reaction = client.put(f"/api/social/posts/{post_id}/reaction",
        headers={"Origin": "http://testserver"}, json={"reaction": "love"})
    assert reaction.status_code == 200
    assert reaction.json()["reactions_count"] == 1
    feed = client.get("/api/social/feed").json()
    assert feed[0]["my_reaction"] == "love"
    assert feed[0]["reactions_count"] == 1

    comment = client.post(f"/api/social/posts/{post_id}/comments",
        headers={"Origin": "http://testserver"}, json={"body": "Nice post!"})
    assert comment.status_code == 200
    comments = client.get(f"/api/social/posts/{post_id}/comments").json()
    assert len(comments) == 1
    assert comments[0]["body"] == "Nice post!"
    assert comments[0]["author"]["username"] == "engagement_owner"

    removed = client.delete(f"/api/social/posts/{post_id}/reaction",
        headers={"Origin": "http://testserver"})
    assert removed.status_code == 200
    assert client.get("/api/social/feed").json()[0]["reactions_count"] == 0


def test_reactions_and_comments_enforce_origin_and_reaction_allowlist(client):
    assert register(client, "engagement_security").status_code == 200
    created = client.post("/api/social/posts", headers={"Origin": "http://testserver"},
        json={"body": "Secure post"})
    post_id = created.json()["id"]
    blocked = client.put(f"/api/social/posts/{post_id}/reaction", json={"reaction": "like"})
    assert blocked.status_code == 403
    invalid = client.put(f"/api/social/posts/{post_id}/reaction",
        headers={"Origin": "http://testserver"}, json={"reaction": "javascript"})
    assert invalid.status_code == 422
    blocked_comment = client.post(f"/api/social/posts/{post_id}/comments", json={"body": "No origin"})
    assert blocked_comment.status_code == 403
