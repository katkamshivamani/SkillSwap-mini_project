"""Tests for authentication, password hashing, protected routes, and login lockout."""

from __future__ import annotations

from app.models.user import get_user_by_email
from tests.conftest import register_and_login


def test_register_login_logout_and_password_hashing(app, client):
    resp = register_and_login(client, "Alice Student", "alice@campus.edu", "SecretPass123")
    assert resp.status_code == 200
    assert b"Edit Profile" in resp.data

    with app.app_context():
        user = get_user_by_email("alice@campus.edu")
        assert user is not None
        assert user["password_hash"] != "SecretPass123"
        assert "SecretPass123" not in user["password_hash"]

    # Logout
    resp = client.post("/auth/logout", follow_redirects=True)
    assert resp.status_code == 200
    assert b"logged out" in resp.data.lower()

    # Protected route redirects when unauthenticated
    resp = client.get("/dashboard", follow_redirects=False)
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]

    # Login again
    resp = client.post(
        "/auth/login",
        data={"email": "alice@campus.edu", "password": "SecretPass123"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Welcome back, Alice Student" in resp.data


def test_duplicate_email_rejected(client):
    register_and_login(client, "Alice", "dup@campus.edu")
    client.post("/auth/logout")
    resp = register_and_login(client, "Alice Two", "dup@campus.edu")
    assert resp.status_code == 400
    assert b"already exists" in resp.data.lower()


def test_login_lockout_after_repeated_failures(client):
    register_and_login(client, "Bob", "bob@campus.edu", "CorrectPass123")
    client.post("/auth/logout")

    for _ in range(5):
        resp = client.post(
            "/auth/login",
            data={"email": "bob@campus.edu", "password": "WrongPassword"},
        )
        assert resp.status_code == 401

    locked_resp = client.post(
        "/auth/login",
        data={"email": "bob@campus.edu", "password": "CorrectPass123"},
    )
    assert locked_resp.status_code == 429
    assert b"too many failed login attempts" in locked_resp.data.lower()
