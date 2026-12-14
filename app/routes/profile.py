"""Student profile viewing, editing, and skill management routes."""

from __future__ import annotations

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.models.achievement import list_achievements_for_user
from app.models.feedback import (
    get_user_rating_breakdown,
    get_user_rating_summary,
    list_feedback_for_user,
)
from app.models.skill import (
    VALID_PROFICIENCIES,
    add_offered_skill,
    add_wanted_skill,
    get_user_offered_skills,
    get_user_wanted_skills,
    remove_offered_skill,
    remove_wanted_skill,
)
from app.models.user import get_user_by_id, update_user_profile
from app.routes.auth import login_required

bp = Blueprint("profile", __name__, url_prefix="/profile")


@bp.route("/")
@login_required
def my_profile():
    return redirect(url_for("profile.view_profile", user_id=int(g.current_user["id"])))


@bp.route("/<int:user_id>")
@login_required
def view_profile(user_id: int):
    student = get_user_by_id(user_id)
    if student is None or not student["is_active"]:
        abort(404)

    offered_skills = get_user_offered_skills(user_id)
    wanted_skills = get_user_wanted_skills(user_id)
    rating_summary = get_user_rating_summary(user_id)
    rating_breakdown = get_user_rating_breakdown(user_id)
    feedback_list = list_feedback_for_user(user_id)
    achievements = list_achievements_for_user(user_id)
    is_owner = int(g.current_user["id"]) == user_id

    return render_template(
        "profile/view.html",
        student=student,
        offered_skills=offered_skills,
        wanted_skills=wanted_skills,
        rating_summary=rating_summary,
        rating_breakdown=rating_breakdown,
        feedback_list=feedback_list,
        achievements=achievements,
        is_owner=is_owner,
    )


@bp.route("/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    uid = int(g.current_user["id"])
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        department = (request.form.get("department") or "").strip()
        bio = (request.form.get("bio") or "").strip()

        if len(name) < 2 or len(name) > 80:
            flash("Name must be between 2 and 80 characters.", "error")
            return redirect(url_for("profile.edit_profile"))
        if len(bio) > 500:
            flash("Bio must be 500 characters or fewer.", "error")
            return redirect(url_for("profile.edit_profile"))

        update_user_profile(uid, name=name, department=department, bio=bio)
        flash("Profile updated.", "success")
        return redirect(url_for("profile.edit_profile"))

    offered_skills = get_user_offered_skills(uid)
    wanted_skills = get_user_wanted_skills(uid)
    return render_template(
        "profile/edit.html",
        student=g.current_user,
        offered_skills=offered_skills,
        wanted_skills=wanted_skills,
        proficiencies=VALID_PROFICIENCIES,
    )


@bp.route("/skills/offered/add", methods=["POST"])
@login_required
def add_offered():
    uid = int(g.current_user["id"])
    name = (request.form.get("skill_name") or "").strip()
    proficiency = (request.form.get("proficiency") or "Intermediate").strip()
    description = (request.form.get("description") or "").strip()

    if not name or len(name) > 80:
        flash("Please enter a skill name (1-80 characters).", "error")
        return redirect(url_for("profile.edit_profile"))
    if len(description) > 300:
        flash("Skill description must be 300 characters or fewer.", "error")
        return redirect(url_for("profile.edit_profile"))

    add_offered_skill(uid, raw_name=name, proficiency=proficiency, description=description)
    flash(f"Added offered skill: {name}", "success")
    return redirect(url_for("profile.edit_profile"))


@bp.route("/skills/offered/<int:entry_id>/remove", methods=["POST"])
@login_required
def remove_offered(entry_id: int):
    uid = int(g.current_user["id"])
    if remove_offered_skill(uid, entry_id):
        flash("Removed offered skill.", "info")
    else:
        flash("Offered skill not found.", "error")
    return redirect(url_for("profile.edit_profile"))


@bp.route("/skills/wanted/add", methods=["POST"])
@login_required
def add_wanted():
    uid = int(g.current_user["id"])
    name = (request.form.get("skill_name") or "").strip()
    description = (request.form.get("description") or "").strip()

    if not name or len(name) > 80:
        flash("Please enter a skill name (1-80 characters).", "error")
        return redirect(url_for("profile.edit_profile"))
    if len(description) > 300:
        flash("Skill description must be 300 characters or fewer.", "error")
        return redirect(url_for("profile.edit_profile"))

    add_wanted_skill(uid, raw_name=name, description=description)
    flash(f"Added wanted skill: {name}", "success")
    return redirect(url_for("profile.edit_profile"))


@bp.route("/skills/wanted/<int:entry_id>/remove", methods=["POST"])
@login_required
def remove_wanted(entry_id: int):
    uid = int(g.current_user["id"])
    if remove_wanted_skill(uid, entry_id):
        flash("Removed wanted skill.", "info")
    else:
        flash("Wanted skill not found.", "error")
    return redirect(url_for("profile.edit_profile"))
