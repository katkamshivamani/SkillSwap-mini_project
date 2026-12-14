"""Landing page and authenticated student dashboard routes."""

from __future__ import annotations

from flask import Blueprint, g, redirect, render_template, url_for

from app.models.exchange_request import list_requests_for_user
from app.models.feedback import get_feedback_by_reviewer
from app.models.skill import (
    build_student_profile_for_matching,
    get_user_offered_skills,
    get_user_wanted_skills,
)
from app.models.user import list_active_users
from app.routes.auth import login_required
from app.services.matching_service import find_reciprocal_matches

bp = Blueprint("main", __name__)


@bp.route("/")
@bp.route("/home")
def index():
    return render_template("index.html")


@bp.route("/dashboard")
@login_required
def dashboard():
    uid = int(g.current_user["id"])
    offered_skills = get_user_offered_skills(uid)
    wanted_skills = get_user_wanted_skills(uid)

    current_profile = build_student_profile_for_matching(g.current_user)
    other_users = list_active_users(exclude_user_id=uid)
    candidate_profiles = [build_student_profile_for_matching(u) for u in other_users]
    all_matches = find_reciprocal_matches(current_profile, candidate_profiles)
    matches = all_matches[:6]

    reqs = list_requests_for_user(uid)
    pending_received = [r for r in reqs["received"] if r["status"] == "pending"]
    all_user_reqs = list(reqs["received"]) + list(reqs["sent"])
    accepted_exchanges = [r for r in all_user_reqs if r["status"] == "accepted"]
    completed_exchanges = [r for r in all_user_reqs if r["status"] == "completed"]
    pending_reviews = [
        r for r in completed_exchanges
        if get_feedback_by_reviewer(int(r["id"]), uid) is None
    ]

    return render_template(
        "dashboard.html",
        offered_skills=offered_skills,
        wanted_skills=wanted_skills,
        matches=matches,
        potential_matches_count=len(all_matches),
        pending_received_count=len(pending_received),
        accepted_count=len(accepted_exchanges),
        completed_count=len(completed_exchanges),
        pending_reviews=pending_reviews,
    )
