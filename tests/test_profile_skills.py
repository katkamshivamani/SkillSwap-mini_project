"""Tests for student profiles, offered/wanted skills, and skill discovery."""

from __future__ import annotations

from app.models.skill import get_user_offered_skills, get_user_wanted_skills
from app.models.user import get_user_by_email
from tests.conftest import register_and_login


def test_profile_edit_and_separate_skill_lists(app, client):
    register_and_login(client, "Clara", "clara@campus.edu")

    # Update profile
    resp = client.post(
        "/profile/edit",
        data={"name": "Clara K.", "department": "Data Science", "bio": "Updated bio"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Profile updated" in resp.data

    # Add offered and wanted skills independently
    client.post(
        "/profile/skills/offered/add",
        data={"skill_name": "ML", "proficiency": "Advanced", "description": "Scikit-learn"},
        follow_redirects=True,
    )
    client.post(
        "/profile/skills/wanted/add",
        data={"skill_name": "Web Dev", "description": "CSS Grid and JS"},
        follow_redirects=True,
    )

    with app.app_context():
        user = get_user_by_email("clara@campus.edu")
        offered = get_user_offered_skills(int(user["id"]))
        wanted = get_user_wanted_skills(int(user["id"]))
        assert len(offered) == 1
        assert offered[0]["canonical_name"] == "Machine Learning"
        assert offered[0]["proficiency"] == "Advanced"
        assert len(wanted) == 1
        assert wanted[0]["canonical_name"] == "Web Development"

        # Remove offered skill
        entry_id = int(offered[0]["entry_id"])

    resp = client.post(f"/profile/skills/offered/{entry_id}/remove", follow_redirects=True)
    assert resp.status_code == 200
    with app.app_context():
        user = get_user_by_email("clara@campus.edu")
        assert len(get_user_offered_skills(int(user["id"]))) == 0
        assert len(get_user_wanted_skills(int(user["id"]))) == 1


def test_discover_search_finds_canonical_alias(client):
    register_and_login(client, "Teacher One", "t1@campus.edu")
    client.post(
        "/profile/skills/offered/add",
        data={"skill_name": "Machine Learning", "proficiency": "Advanced"},
    )
    client.post("/auth/logout")

    register_and_login(client, "Searcher", "searcher@campus.edu")
    resp = client.get("/discover/?q=ML&type=offered")
    assert resp.status_code == 200
    assert b"Teacher One" in resp.data

    empty_resp = client.get("/discover/?q=UnderwaterBasketWeaving")
    assert empty_resp.status_code == 200
    assert b"No matching students found" in empty_resp.data
