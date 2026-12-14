"""Pytest fixtures for SkillSwap Campus."""

from __future__ import annotations

import pytest

from app import create_app
from app.routes.auth import _FAILED_LOGINS
from config import TestConfig


@pytest.fixture
def app(tmp_path):
    """Create a fresh Flask app backed by a temporary SQLite database."""
    db_file = tmp_path / "test_skillswap.db"

    class LocalTestConfig(TestConfig):
        DATABASE_PATH = str(db_file)
        UPLOAD_FOLDER = str(tmp_path / "uploads")

    _FAILED_LOGINS.clear()
    application = create_app(LocalTestConfig)
    yield application
    _FAILED_LOGINS.clear()


@pytest.fixture
def client(app):
    """Return a Flask test client."""
    return app.test_client()


def register_and_login(
    client,
    name: str,
    email: str,
    password: str = "Password123!",
    department: str = "Computer Science",
):
    """Helper to register a user (which logs them in) via the auth route."""
    return client.post(
        "/auth/register",
        data={
            "name": name,
            "email": email,
            "department": department,
            "bio": f"Bio for {name}",
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=True,
    )
