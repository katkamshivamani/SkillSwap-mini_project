"""Tests for exchange requests, completion, authorization, coordination, and feedback."""

from __future__ import annotations

from app.models.exchange_request import list_requests_for_user
from app.models.feedback import get_user_rating_summary, list_feedback_for_user
from app.models.skill import get_user_offered_skills
from app.models.user import get_user_by_email
from tests.conftest import register_and_login


def _setup_two_students(app, client):
    register_and_login(client, "Sender", "sender@campus.edu")
    client.post(
        "/profile/skills/offered/add",
        data={"skill_name": "Python", "proficiency": "Advanced"},
    )
    client.post("/auth/logout")

    register_and_login(client, "Receiver", "receiver@campus.edu")
    client.post(
        "/profile/skills/offered/add",
        data={"skill_name": "Web Development", "proficiency": "Advanced"},
    )
    client.post("/auth/logout")

    with app.app_context():
        sender = get_user_by_email("sender@campus.edu")
        receiver = get_user_by_email("receiver@campus.edu")
        s_skill = get_user_offered_skills(int(sender["id"]))[0]
        r_skill = get_user_offered_skills(int(receiver["id"]))[0]
        return (
            int(sender["id"]),
            int(receiver["id"]),
            int(s_skill["skill_id"]),
            int(r_skill["skill_id"]),
        )


def test_request_lifecycle_completion_bidirectional_feedback_and_reporting(app, client):
    sender_id, receiver_id, s_skill_id, r_skill_id = _setup_two_students(app, client)

    # Empty state on profile with no reviews
    client.post("/auth/login", data={"email": "sender@campus.edu", "password": "Password123!"})
    empty_prof = client.get(f"/profile/{receiver_id}")
    assert b"No peer reviews yet." in empty_prof.data

    # Send request
    resp = client.post(
        "/requests/send",
        data={
            "receiver_id": receiver_id,
            "offered_skill_id": s_skill_id,
            "wanted_skill_id": r_skill_id,
            "message": "Let's swap Python for Web Dev!",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Exchange request sent!" in resp.data

    # Duplicate active request prevented
    dup = client.post(
        "/requests/send",
        data={
            "receiver_id": receiver_id,
            "offered_skill_id": s_skill_id,
            "wanted_skill_id": r_skill_id,
        },
        follow_redirects=True,
    )
    assert b"already exists" in dup.data.lower()

    with app.app_context():
        reqs = list_requests_for_user(sender_id)["sent"]
        assert len(reqs) == 1
        req_id = int(reqs[0]["id"])

    # Sender cannot accept their own sent request
    resp = client.post(
        f"/requests/{req_id}/status",
        data={"status": "accepted"},
        follow_redirects=True,
    )
    assert b"only the recipient" in resp.data.lower()

    # Outsider cannot view, complete, or rate the request
    client.post("/auth/logout")
    register_and_login(client, "Outsider", "outsider@campus.edu")
    assert client.get(f"/requests/{req_id}").status_code == 403
    assert client.post(f"/requests/{req_id}/status", data={"status": "completed"}).status_code == 403
    assert client.post(f"/feedback/exchange/{req_id}", data={"rating": 5}).status_code == 403

    # Receiver accepts and coordinates
    client.post("/auth/logout")
    client.post("/auth/login", data={"email": "receiver@campus.edu", "password": "Password123!"})
    accept_resp = client.post(
        f"/requests/{req_id}/status",
        data={"status": "accepted"},
        follow_redirects=True,
    )
    assert b"Status: Accepted" in accept_resp.data

    msg_resp = client.post(
        f"/requests/{req_id}/message",
        data={"body": "Meet at Library Room 2B on Friday?"},
        follow_redirects=True,
    )
    assert b"Meet at Library Room 2B on Friday?" in msg_resp.data

    # JSON chat endpoint returns the message for participants
    json_chat = client.get(f"/requests/{req_id}/messages.json")
    assert json_chat.status_code == 200
    assert json_chat.get_json()["messages"][0]["body"] == "Meet at Library Room 2B on Friday?"

    # Receiver proposes a campus meetup point
    propose_resp = client.post(
        f"/requests/{req_id}/meetup",
        data={
            "location": "Central Library - Study Room 2B",
            "meeting_time": "2026-12-18T16:00",
            "notes": "Bring laptops",
        },
        follow_redirects=True,
    )
    assert propose_resp.status_code == 200
    assert b"Central Library - Study Room 2B" in propose_resp.data
    assert b"Pending Confirmation" in propose_resp.data

    # Sender confirms the meetup point
    client.post("/auth/logout")
    client.post("/auth/login", data={"email": "sender@campus.edu", "password": "Password123!"})
    confirm_resp = client.post(f"/requests/{req_id}/meetup/confirm", follow_redirects=True)
    assert confirm_resp.status_code == 200
    assert b"Confirmed by Both" in confirm_resp.data

    # Switch back to Receiver for the completion + feedback steps
    client.post("/auth/logout")
    client.post("/auth/login", data={"email": "receiver@campus.edu", "password": "Password123!"})

    # Cannot submit feedback before exchange is marked completed
    early_fb = client.post(
        f"/feedback/exchange/{req_id}",
        data={"rating": 5, "comment": "Too early"},
        follow_redirects=True,
    )
    assert b"marked completed" in early_fb.data.lower()

    # Mark exchange as completed
    comp_resp = client.post(
        f"/requests/{req_id}/status",
        data={"status": "completed"},
        follow_redirects=True,
    )
    assert b"Status: Completed" in comp_resp.data

    # Rating boundaries (0 and 6 rejected)
    for invalid_rating in (0, 6):
        bad_fb = client.post(
            f"/feedback/exchange/{req_id}",
            data={"rating": invalid_rating, "comment": "Out of range"},
            follow_redirects=True,
        )
        assert b"between 1 and 5" in bad_fb.data.lower()

    # Receiver submits valid feedback for Sender (rating 5)
    good_fb = client.post(
        f"/feedback/exchange/{req_id}",
        data={"rating": 5, "comment": "Great Python explanation!"},
        follow_redirects=True,
    )
    assert b"Thank you! Your feedback has been submitted." in good_fb.data

    # Duplicate feedback from Receiver prevented
    dup_fb = client.post(
        f"/feedback/exchange/{req_id}",
        data={"rating": 4, "comment": "Second attempt"},
        follow_redirects=True,
    )
    assert b"already submitted feedback" in dup_fb.data.lower()

    # Sender submits valid feedback for Receiver (rating 4, no comment)
    client.post("/auth/logout")
    client.post("/auth/login", data={"email": "sender@campus.edu", "password": "Password123!"})
    sender_fb = client.post(
        f"/feedback/exchange/{req_id}",
        data={"rating": 4, "comment": ""},
        follow_redirects=True,
    )
    assert b"Thank you! Your feedback has been submitted." in sender_fb.data

    with app.app_context():
        s_summary = get_user_rating_summary(sender_id)
        r_summary = get_user_rating_summary(receiver_id)
        assert s_summary == {"count": 1, "avg_rating": 5.0}
        assert r_summary == {"count": 1, "avg_rating": 4.0}
        fb_id = int(list_feedback_for_user(sender_id)[0]["id"])

    # Sender reports Receiver's feedback for review (review remains visible with Flagged badge)
    report_resp = client.post(
        f"/feedback/{fb_id}/report",
        data={"reason": "Testing report action"},
        follow_redirects=True,
    )
    assert report_resp.status_code == 200
    assert b"flagged for review" in report_resp.data.lower()
    assert b"Flagged" in report_resp.data


def test_direct_match_chat_between_matched_students(app, client):
    sender_id, receiver_id, _, _ = _setup_two_students(app, client)

    client.post("/auth/login", data={"email": "sender@campus.edu", "password": "Password123!"})
    page = client.get(f"/matches/{receiver_id}/chat")
    assert page.status_code == 200
    assert b"Direct Match Chat" in page.data

    post_resp = client.post(
        f"/matches/{receiver_id}/chat",
        data={"body": "Hey! Can we discuss our Python and Web Dev match?"},
        follow_redirects=True,
    )
    assert post_resp.status_code == 200
    assert b"Hey! Can we discuss our Python and Web Dev match?" in post_resp.data

    # Receiver sees the message in chat and chat.json
    client.post("/auth/logout")
    client.post("/auth/login", data={"email": "receiver@campus.edu", "password": "Password123!"})
    chat_json = client.get(f"/matches/{sender_id}/chat.json")
    assert chat_json.status_code == 200
    msgs = chat_json.get_json()["messages"]
    assert len(msgs) == 1
    assert msgs[0]["body"] == "Hey! Can we discuss our Python and Web Dev match?"
    assert msgs[0]["is_mine"] is False

    # Non-existent user returns 404
    assert client.get("/matches/99999/chat").status_code == 404
