"""Routes for student Achievements & Certifications management and file viewing."""

from __future__ import annotations

import io
import mimetypes
import re
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

from app.models.achievement import (
    ACHIEVEMENT_TYPES,
    create_achievement,
    delete_achievement,
    delete_certificate_file,
    get_achievement_by_id,
    update_achievement,
    validate_and_save_certificate,
    validate_external_url,
)
from app.routes.auth import login_required

bp = Blueprint("achievements", __name__, url_prefix="/achievements")

DATE_RE = re.compile(r"^\d{4}-\d{2}(-\d{2})?$")


def _parse_and_validate_form():
    title = (request.form.get("title") or "").strip()
    achievement_type = (request.form.get("type") or "Certification").strip()
    issuing_organization = (request.form.get("issuing_organization") or "").strip()
    issue_date = (request.form.get("issue_date") or "").strip()
    description = (request.form.get("description") or "").strip()
    credential_id = (request.form.get("credential_id") or "").strip()
    raw_url = (request.form.get("credential_url") or "").strip()

    errors: list[str] = []
    if len(title) < 2 or len(title) > 120:
        errors.append("Title must be between 2 and 120 characters.")
    if achievement_type not in ACHIEVEMENT_TYPES:
        errors.append("Please select a valid achievement type.")
    if len(issuing_organization) > 120:
        errors.append("Issuing organization must be 120 characters or fewer.")
    if issue_date and not DATE_RE.match(issue_date):
        errors.append("Issue date must be in YYYY-MM or YYYY-MM-DD format.")
    if len(description) > 500:
        errors.append("Description must be 500 characters or fewer.")
    if len(credential_id) > 100:
        errors.append("Credential ID must be 100 characters or fewer.")

    url_ok, url_or_err = validate_external_url(raw_url)
    if not url_ok:
        errors.append(url_or_err)
        credential_url = raw_url
    else:
        credential_url = url_or_err

    data = {
        "title": title,
        "type": achievement_type,
        "issuing_organization": issuing_organization,
        "issue_date": issue_date,
        "description": description,
        "credential_id": credential_id,
        "credential_url": credential_url,
    }
    return data, errors


@bp.route("/add", methods=["GET", "POST"])
@login_required
def add_achievement():
    uid = int(g.current_user["id"])
    if request.method == "POST":
        data, errors = _parse_and_validate_form()
        file_storage = request.files.get("certificate_file")
        saved_filename = ""

        if not errors and file_storage and file_storage.filename:
            try:
                saved_filename = validate_and_save_certificate(
                    file_storage,
                    upload_folder=current_app.config["UPLOAD_FOLDER"],
                    max_bytes=current_app.config.get("MAX_CERTIFICATE_BYTES", 5 * 1024 * 1024),
                )
            except ValueError as exc:
                errors.append(str(exc))

        if errors:
            for err in errors:
                flash(err, "error")
            return (
                render_template(
                    "achievements/form.html",
                    mode="add",
                    form_data=data,
                    achievement_types=ACHIEVEMENT_TYPES,
                ),
                400,
            )

        create_achievement(
            user_id=uid,
            title=data["title"],
            achievement_type=data["type"],
            issuing_organization=data["issuing_organization"],
            issue_date=data["issue_date"],
            description=data["description"],
            credential_id=data["credential_id"],
            credential_url=data["credential_url"],
            file_path=saved_filename,
        )
        flash("Achievement added to your profile.", "success")
        return redirect(url_for("profile.view_profile", user_id=uid) + "#achievements")

    return render_template(
        "achievements/form.html",
        mode="add",
        form_data={},
        achievement_types=ACHIEVEMENT_TYPES,
    )


@bp.route("/<int:achievement_id>/edit", methods=["GET", "POST"])
@login_required
def edit_achievement(achievement_id: int):
    uid = int(g.current_user["id"])
    ach = get_achievement_by_id(achievement_id)
    if ach is None:
        abort(404)
    if int(ach["user_id"]) != uid:
        abort(403)

    if request.method == "POST":
        data, errors = _parse_and_validate_form()
        remove_file = request.form.get("remove_file") == "1"
        file_storage = request.files.get("certificate_file")

        new_filename: str | None = None
        if not errors and file_storage and file_storage.filename:
            try:
                new_filename = validate_and_save_certificate(
                    file_storage,
                    upload_folder=current_app.config["UPLOAD_FOLDER"],
                    max_bytes=current_app.config.get("MAX_CERTIFICATE_BYTES", 5 * 1024 * 1024),
                )
            except ValueError as exc:
                errors.append(str(exc))
        elif remove_file:
            new_filename = ""

        if errors:
            for err in errors:
                flash(err, "error")
            return (
                render_template(
                    "achievements/form.html",
                    mode="edit",
                    achievement=ach,
                    form_data=data,
                    achievement_types=ACHIEVEMENT_TYPES,
                ),
                400,
            )

        old_file = ach["file_path"] or ""
        update_achievement(
            achievement_id=achievement_id,
            user_id=uid,
            title=data["title"],
            achievement_type=data["type"],
            issuing_organization=data["issuing_organization"],
            issue_date=data["issue_date"],
            description=data["description"],
            credential_id=data["credential_id"],
            credential_url=data["credential_url"],
            file_path=new_filename,
        )
        if new_filename is not None and old_file and old_file != new_filename:
            delete_certificate_file(old_file, current_app.config["UPLOAD_FOLDER"])

        flash("Achievement updated.", "success")
        return redirect(url_for("profile.view_profile", user_id=uid) + "#achievements")

    return render_template(
        "achievements/form.html",
        mode="edit",
        achievement=ach,
        form_data=dict(ach),
        achievement_types=ACHIEVEMENT_TYPES,
    )


@bp.route("/<int:achievement_id>/delete", methods=["POST"])
@login_required
def remove_achievement(achievement_id: int):
    uid = int(g.current_user["id"])
    ach = get_achievement_by_id(achievement_id)
    if ach is None:
        abort(404)
    if int(ach["user_id"]) != uid:
        abort(403)

    old_file = ach["file_path"] or ""
    if delete_achievement(achievement_id, user_id=uid):
        if old_file:
            delete_certificate_file(old_file, current_app.config["UPLOAD_FOLDER"])
        flash("Achievement deleted.", "info")
    return redirect(url_for("profile.view_profile", user_id=uid) + "#achievements")


@bp.route("/file/<int:achievement_id>")
@login_required
def view_certificate(achievement_id: int):
    ach = get_achievement_by_id(achievement_id)
    if ach is None or not ach["owner_active"] or not ach["file_path"]:
        abort(404)

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    safe_name = Path(ach["file_path"]).name
    target = (upload_dir / safe_name).resolve()
    if target.parent != upload_dir or not target.is_file():
        abort(404)

    mime_type, _ = mimetypes.guess_type(safe_name)
    response = send_file(
        io.BytesIO(target.read_bytes()),
        mimetype=mime_type or "application/octet-stream",
        as_attachment=False,
        download_name=safe_name,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
