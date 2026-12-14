"""Authentication routes: registration, login with lockout, and logout."""

from __future__ import annotations

import re
import time
from functools import wraps

from flask import (
    Blueprint,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.models.user import create_user, get_user_by_email, verify_user_password

bp = Blueprint("auth", __name__, url_prefix="/auth")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# In-memory failed login tracker: key -> list of failure timestamps
_FAILED_LOGINS: dict[str, list[float]] = {}


def login_required(view):
    """Redirect unauthenticated requests to the login page."""

    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.current_user is None:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped_view


def _rate_limit_key(email: str) -> str:
    ip = request.remote_addr or "local"
    return f"{ip}:{email.strip().lower()}"


def _is_locked_out(key: str) -> int:
    """Return remaining lockout seconds if locked out, else 0."""
    max_attempts = current_app.config.get("LOGIN_MAX_ATTEMPTS", 5)
    window = current_app.config.get("LOGIN_LOCKOUT_SECONDS", 300)
    now = time.time()
    attempts = [ts for ts in _FAILED_LOGINS.get(key, []) if now - ts < window]
    _FAILED_LOGINS[key] = attempts
    if len(attempts) >= max_attempts:
        oldest = attempts[0]
        return max(1, int(window - (now - oldest)))
    return 0


def _record_failed_login(key: str) -> None:
    _FAILED_LOGINS.setdefault(key, []).append(time.time())


def _clear_failed_logins(key: str) -> None:
    _FAILED_LOGINS.pop(key, None)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.current_user is not None:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        department = (request.form.get("department") or "").strip()
        bio = (request.form.get("bio") or "").strip()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        errors: list[str] = []
        if len(name) < 2 or len(name) > 80:
            errors.append("Name must be between 2 and 80 characters.")
        if not EMAIL_RE.match(email):
            errors.append("Please enter a valid college email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")
        if len(bio) > 500:
            errors.append("Bio must be 500 characters or fewer.")
        if not errors and get_user_by_email(email) is not None:
            errors.append("An account with that email already exists.")

        if errors:
            for err in errors:
                flash(err, "error")
            return (
                render_template(
                    "auth/register.html",
                    form_data={
                        "name": name,
                        "email": email,
                        "department": department,
                        "bio": bio,
                    },
                ),
                400,
            )

        user_id = create_user(
            name=name,
            email=email,
            password=password,
            department=department,
            bio=bio,
        )
        session.clear()
        session["user_id"] = user_id
        session.permanent = True
        flash("Welcome to SkillSwap Campus! Add your skills to start matching.", "success")
        return redirect(url_for("profile.edit_profile"))

    return render_template("auth/register.html", form_data={})


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.current_user is not None:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        key = _rate_limit_key(email)

        remaining = _is_locked_out(key)
        if remaining > 0:
            flash(
                f"Too many failed login attempts. Please wait {remaining} seconds and try again.",
                "error",
            )
            return render_template("auth/login.html", email=email), 429

        user = get_user_by_email(email)
        if user is None or not verify_user_password(user, password):
            _record_failed_login(key)
            flash("Invalid email or password.", "error")
            return render_template("auth/login.html", email=email), 401

        if not user["is_active"]:
            flash("This account is currently inactive.", "error")
            return render_template("auth/login.html", email=email), 403

        _clear_failed_logins(key)
        session.clear()
        session["user_id"] = int(user["id"])
        session.permanent = True

        next_url = request.args.get("next") or ""
        if next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(url_for("main.dashboard"))

    return render_template("auth/login.html", email="")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))
