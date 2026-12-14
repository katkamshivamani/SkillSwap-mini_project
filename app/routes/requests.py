"""Exchange request lifecycle and accepted-exchange coordination routes."""

from __future__ import annotations

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

from app.models.exchange_request import (
    add_exchange_message,
    confirm_session_meetup,
    create_exchange_request,
    get_exchange_request_by_id,
    get_session_meetup,
    list_exchange_messages,
    list_requests_for_user,
    update_request_status,
    upsert_session_meetup,
)
from app.models.feedback import get_feedback_by_reviewer, list_feedback_for_exchange
from app.models.skill import get_user_offered_skills
from app.models.user import get_user_by_id
from app.routes.auth import login_required

bp = Blueprint("requests", __name__, url_prefix="/requests")


def _ensure_participant(req_row, user_id: int) -> None:
    if req_row is None:
        abort(404)
    if user_id not in (int(req_row["sender_id"]), int(req_row["receiver_id"])):
        abort(403)


@bp.route("/")
@login_required
def list_requests():
    uid = int(g.current_user["id"])
    reqs = list_requests_for_user(uid)
    return render_template(
        "requests/list.html",
        received_requests=reqs["received"],
        sent_requests=reqs["sent"],
    )


@bp.route("/send", methods=["POST"])
@login_required
def send_request():
    uid = int(g.current_user["id"])
    try:
        receiver_id = int(request.form.get("receiver_id", 0))
        offered_skill_id = int(request.form.get("offered_skill_id", 0))
        wanted_skill_id = int(request.form.get("wanted_skill_id", 0))
    except (TypeError, ValueError):
        flash("Invalid exchange request parameters.", "error")
        return redirect(url_for("main.dashboard"))

    message = (request.form.get("message") or "").strip()
    if len(message) > 500:
        flash("Message must be 500 characters or fewer.", "error")
        return redirect(url_for("matching.match_detail", user_id=receiver_id))

    receiver = get_user_by_id(receiver_id)
    if receiver is None or not receiver["is_active"]:
        flash("Recipient student not found.", "error")
        return redirect(url_for("main.dashboard"))

    # Verify sender actually offers offered_skill_id and receiver offers wanted_skill_id
    my_offered_ids = {int(s["skill_id"]) for s in get_user_offered_skills(uid)}
    their_offered_ids = {int(s["skill_id"]) for s in get_user_offered_skills(receiver_id)}
    if offered_skill_id not in my_offered_ids:
        flash("Please select a skill from your offered skills.", "error")
        return redirect(url_for("matching.match_detail", user_id=receiver_id))
    if wanted_skill_id not in their_offered_ids:
        flash("Please select a skill that this student offers.", "error")
        return redirect(url_for("matching.match_detail", user_id=receiver_id))

    try:
        req_id = create_exchange_request(
            sender_id=uid,
            receiver_id=receiver_id,
            offered_skill_id=offered_skill_id,
            wanted_skill_id=wanted_skill_id,
            message=message,
        )
    except ValueError as exc:
        flash(str(exc), "warning")
        return redirect(url_for("matching.match_detail", user_id=receiver_id))

    flash("Exchange request sent!", "success")
    return redirect(url_for("requests.request_detail", request_id=req_id))


@bp.route("/<int:request_id>")
@login_required
def request_detail(request_id: int):
    uid = int(g.current_user["id"])
    req_row = get_exchange_request_by_id(request_id)
    _ensure_participant(req_row, uid)

    messages = list_exchange_messages(request_id)
    existing_feedback = get_feedback_by_reviewer(request_id, uid)
    partner_id = (
        int(req_row["receiver_id"])
        if uid == int(req_row["sender_id"])
        else int(req_row["sender_id"])
    )
    partner_feedback = get_feedback_by_reviewer(request_id, partner_id)
    all_feedback = list_feedback_for_exchange(request_id)
    meetup = get_session_meetup(request_id)

    return render_template(
        "requests/detail.html",
        req=req_row,
        messages=messages,
        meetup=meetup,
        existing_feedback=existing_feedback,
        partner_feedback=partner_feedback,
        all_feedback=all_feedback,
    )


@bp.route("/<int:request_id>/status", methods=["POST"])
@login_required
def change_status(request_id: int):
    uid = int(g.current_user["id"])
    req_row = get_exchange_request_by_id(request_id)
    _ensure_participant(req_row, uid)

    new_status = (request.form.get("status") or "").strip().lower()
    ok, msg = update_request_status(request_id, actor_id=uid, new_status=new_status)
    flash(msg, "success" if ok else "error")
    return redirect(url_for("requests.request_detail", request_id=request_id))


@bp.route("/<int:request_id>/message", methods=["POST"])
@login_required
def post_message(request_id: int):
    uid = int(g.current_user["id"])
    req_row = get_exchange_request_by_id(request_id)
    _ensure_participant(req_row, uid)

    if req_row["status"] not in ("accepted", "completed"):
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"error": "Coordination messages are only available for accepted or completed exchanges."}), 400
        flash("Coordination messages are only available for accepted or completed exchanges.", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))

    body = (request.form.get("body") or "").strip()
    if not body or len(body) > 1000:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"error": "Message must be between 1 and 1000 characters."}), 400
        flash("Message must be between 1 and 1000 characters.", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))

    add_exchange_message(request_id, sender_id=uid, body=body)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"ok": True}), 201
    flash("Message sent.", "success")
    return redirect(url_for("requests.request_detail", request_id=request_id))


@bp.route("/<int:request_id>/messages.json")
@login_required
def messages_json(request_id: int):
    uid = int(g.current_user["id"])
    req_row = get_exchange_request_by_id(request_id)
    _ensure_participant(req_row, uid)

    rows = list_exchange_messages(request_id)
    return jsonify(
        {
            "messages": [
                {
                    "id": int(m["id"]),
                    "sender_id": int(m["sender_id"]),
                    "sender_name": m["sender_name"],
                    "body": m["body"],
                    "created_at": str(m["created_at"]),
                    "is_mine": int(m["sender_id"]) == uid,
                }
                for m in rows
            ]
        }
    )


@bp.route("/<int:request_id>/meetup", methods=["POST"])
@login_required
def propose_meetup(request_id: int):
    uid = int(g.current_user["id"])
    req_row = get_exchange_request_by_id(request_id)
    _ensure_participant(req_row, uid)

    if req_row["status"] != "accepted":
        flash("Meetup points can only be scheduled on accepted exchanges.", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))

    location = (request.form.get("location") or "").strip()
    meeting_time = (request.form.get("meeting_time") or "").strip()
    notes = (request.form.get("notes") or "").strip()

    if len(location) < 2 or len(location) > 120:
        flash("Please enter a campus meetup location (2-120 characters).", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))
    if not meeting_time or len(meeting_time) > 60:
        flash("Please choose a valid meetup date and time.", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))
    if len(notes) > 300:
        flash("Meetup notes must be 300 characters or fewer.", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))

    upsert_session_meetup(
        request_id=request_id,
        proposer_id=uid,
        sender_id=int(req_row["sender_id"]),
        location=location,
        meeting_time=meeting_time,
        notes=notes,
    )
    flash("Meetup point proposed! Waiting for your peer to confirm.", "success")
    return redirect(url_for("requests.request_detail", request_id=request_id))


@bp.route("/<int:request_id>/meetup/confirm", methods=["POST"])
@login_required
def confirm_meetup(request_id: int):
    uid = int(g.current_user["id"])
    req_row = get_exchange_request_by_id(request_id)
    _ensure_participant(req_row, uid)

    if req_row["status"] != "accepted":
        flash("Meetup confirmation is only available for accepted exchanges.", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))

    if confirm_session_meetup(request_id, actor_id=uid, sender_id=int(req_row["sender_id"])):
        flash("Meetup confirmed! You are both set to meet.", "success")
    else:
        flash("No meetup proposal found yet.", "error")
    return redirect(url_for("requests.request_detail", request_id=request_id))
