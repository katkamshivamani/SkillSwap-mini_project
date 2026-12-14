"""Match detail view showing compatibility breakdown and exchange request form."""

from __future__ import annotations

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

from app.models.feedback import get_user_rating_summary
from app.models.match_chat import add_match_message, list_match_messages
from app.models.skill import (
    build_student_profile_for_matching,
    get_user_offered_skills,
    get_user_wanted_skills,
)
from app.models.user import get_user_by_id, list_active_users
from app.routes.auth import login_required
from app.services.matching_service import compute_directional_score, find_reciprocal_matches

bp = Blueprint("matching", __name__, url_prefix="/matches")


@bp.route("/")
@login_required
def my_matches():
    uid = int(g.current_user["id"])
    current_profile = build_student_profile_for_matching(g.current_user)
    other_users = list_active_users(exclude_user_id=uid)
    candidate_profiles = [build_student_profile_for_matching(u) for u in other_users]
    matches = find_reciprocal_matches(current_profile, candidate_profiles)
    reciprocal_count = sum(1 for m in matches if m.is_reciprocal)
    return render_template(
        "matching/index.html",
        matches=matches,
        reciprocal_count=reciprocal_count,
    )


@bp.route("/<int:user_id>")
@login_required
def match_detail(user_id: int):
    uid = int(g.current_user["id"])
    if user_id == uid:
        return redirect(url_for("profile.my_profile"))

    candidate_row = get_user_by_id(user_id)
    if candidate_row is None or not candidate_row["is_active"]:
        abort(404)

    current_profile = build_student_profile_for_matching(g.current_user)
    candidate_profile = build_student_profile_for_matching(candidate_row)

    a_to_b, a_to_b_matches = compute_directional_score(
        current_profile.offered_skills, candidate_profile.wanted_skills
    )
    b_to_a, b_to_a_matches = compute_directional_score(
        candidate_profile.offered_skills, current_profile.wanted_skills
    )
    is_reciprocal = a_to_b > 0.0 and b_to_a > 0.0
    raw_score = (a_to_b + b_to_a) / 2.0
    effective_score = raw_score if is_reciprocal else raw_score * 0.45
    score_percent = int(round(effective_score * 100))

    my_offered = get_user_offered_skills(uid)
    their_offered = get_user_offered_skills(user_id)
    their_wanted = get_user_wanted_skills(user_id)
    rating_summary = get_user_rating_summary(user_id)

    # Pre-select top matched skill IDs if available
    default_offered_id = (
        a_to_b_matches[0].offered_skill.skill_id if a_to_b_matches else None
    )
    default_wanted_id = (
        b_to_a_matches[0].offered_skill.skill_id if b_to_a_matches else None
    )

    return render_template(
        "matching/detail.html",
        candidate=candidate_row,
        candidate_profile=candidate_profile,
        a_to_b_percent=int(round(a_to_b * 100)),
        b_to_a_percent=int(round(b_to_a * 100)),
        score_percent=score_percent,
        is_reciprocal=is_reciprocal,
        a_to_b_matches=a_to_b_matches,
        b_to_a_matches=b_to_a_matches,
        my_offered=my_offered,
        their_offered=their_offered,
        their_wanted=their_wanted,
        rating_summary=rating_summary,
        default_offered_id=default_offered_id,
        default_wanted_id=default_wanted_id,
    )


@bp.route("/<int:user_id>/chat", methods=["GET", "POST"])
@login_required
def match_chat(user_id: int):
    uid = int(g.current_user["id"])
    if user_id == uid:
        return redirect(url_for("matching.my_matches"))

    candidate_row = get_user_by_id(user_id)
    if candidate_row is None or not candidate_row["is_active"]:
        abort(404)

    if request.method == "POST":
        body = (request.form.get("body") or "").strip()
        if not body or len(body) > 1000:
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return jsonify({"error": "Message must be between 1 and 1000 characters."}), 400
            flash("Message must be between 1 and 1000 characters.", "error")
            return redirect(url_for("matching.match_chat", user_id=user_id))

        add_match_message(sender_id=uid, receiver_id=user_id, body=body)
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": True}), 201
        return redirect(url_for("matching.match_chat", user_id=user_id))

    current_profile = build_student_profile_for_matching(g.current_user)
    candidate_profile = build_student_profile_for_matching(candidate_row)
    a_to_b, a_to_b_matches = compute_directional_score(
        current_profile.offered_skills, candidate_profile.wanted_skills
    )
    b_to_a, b_to_a_matches = compute_directional_score(
        candidate_profile.offered_skills, current_profile.wanted_skills
    )
    is_reciprocal = a_to_b > 0.0 and b_to_a > 0.0
    raw_score = (a_to_b + b_to_a) / 2.0
    score_percent = int(round((raw_score if is_reciprocal else raw_score * 0.45) * 100))

    messages = list_match_messages(uid, user_id)
    return render_template(
        "matching/chat.html",
        candidate=candidate_row,
        score_percent=score_percent,
        is_reciprocal=is_reciprocal,
        a_to_b_matches=a_to_b_matches,
        b_to_a_matches=b_to_a_matches,
        messages=messages,
    )


@bp.route("/<int:user_id>/chat.json")
@login_required
def match_chat_json(user_id: int):
    uid = int(g.current_user["id"])
    if user_id == uid:
        abort(400)
    candidate_row = get_user_by_id(user_id)
    if candidate_row is None or not candidate_row["is_active"]:
        abort(404)

    rows = list_match_messages(uid, user_id)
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
