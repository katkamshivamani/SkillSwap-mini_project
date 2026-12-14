"""Feedback, rating submission, and feedback reporting routes."""

from __future__ import annotations

from flask import Blueprint, abort, flash, g, redirect, request, url_for

from app.models.exchange_request import get_exchange_request_by_id
from app.models.feedback import (
    create_feedback,
    flag_feedback,
    get_feedback_by_id,
    get_feedback_by_reviewer,
)
from app.routes.auth import login_required

bp = Blueprint("feedback", __name__, url_prefix="/feedback")


@bp.route("/exchange/<int:request_id>", methods=["POST"])
@login_required
def submit_feedback(request_id: int):
    uid = int(g.current_user["id"])
    req_row = get_exchange_request_by_id(request_id)
    if req_row is None:
        abort(404)

    sender_id = int(req_row["sender_id"])
    receiver_id = int(req_row["receiver_id"])
    if uid not in (sender_id, receiver_id):
        abort(403)

    if req_row["status"] != "completed":
        flash("Feedback can only be submitted after the exchange is marked completed.", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))

    if get_feedback_by_reviewer(request_id, uid) is not None:
        flash("You have already submitted feedback for this exchange.", "warning")
        return redirect(url_for("requests.request_detail", request_id=request_id))

    try:
        rating = int(request.form.get("rating", 0))
    except (TypeError, ValueError):
        rating = 0

    if not (1 <= rating <= 5):
        flash("Rating must be an integer between 1 and 5.", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))

    comment = (request.form.get("comment") or "").strip()
    if len(comment) > 600:
        flash("Feedback comment must be 600 characters or fewer.", "error")
        return redirect(url_for("requests.request_detail", request_id=request_id))

    reviewee_id = receiver_id if uid == sender_id else sender_id
    create_feedback(
        exchange_request_id=request_id,
        reviewer_id=uid,
        reviewee_id=reviewee_id,
        rating=rating,
        comment=comment,
    )
    flash("Thank you! Your feedback has been submitted.", "success")
    return redirect(url_for("requests.request_detail", request_id=request_id))


@bp.route("/<int:feedback_id>/report", methods=["POST"])
@login_required
def report_feedback(feedback_id: int):
    uid = int(g.current_user["id"])
    fb = get_feedback_by_id(feedback_id)
    if fb is None:
        abort(404)
    if int(fb["reviewer_id"]) == uid:
        flash("You cannot report your own feedback.", "warning")
        return redirect(url_for("profile.view_profile", user_id=int(fb["reviewee_id"])))

    reason = (request.form.get("reason") or "Reported as inappropriate").strip()
    flag_feedback(feedback_id, reason=reason)
    flash("Feedback has been flagged for review.", "info")
    return redirect(url_for("profile.view_profile", user_id=int(fb["reviewee_id"])))
