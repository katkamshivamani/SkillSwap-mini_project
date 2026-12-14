"""Skill discovery and paginated search routes."""

from __future__ import annotations

import math

from flask import Blueprint, current_app, g, render_template, request

from app.models.skill import search_students_by_skill
from app.routes.auth import login_required

bp = Blueprint("skills", __name__, url_prefix="/discover")


@bp.route("/")
@login_required
def discover():
    query = (request.args.get("q") or "").strip()
    skill_type = (request.args.get("type") or "all").strip().lower()
    if skill_type not in ("all", "offered", "wanted"):
        skill_type = "all"

    try:
        page = max(1, int(request.args.get("page", 1)))
    except ValueError:
        page = 1

    page_size = current_app.config.get("SEARCH_PAGE_SIZE", 9)
    uid = int(g.current_user["id"])

    students, total_count = search_students_by_skill(
        query=query,
        skill_type=skill_type,
        exclude_user_id=uid,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total_count / page_size))

    return render_template(
        "skills/discover.html",
        students=students,
        query=query,
        skill_type=skill_type,
        page=page,
        total_pages=total_pages,
        total_count=total_count,
    )
