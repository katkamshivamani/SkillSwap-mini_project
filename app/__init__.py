"""Flask application factory for SkillSwap Campus."""

from __future__ import annotations

import secrets

from flask import Flask, abort, g, render_template, request, session

from app.db import close_db, init_db
from app.models.user import get_user_by_id
from config import Config


def _get_or_create_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def create_app(config_object=Config) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_object)

    app.teardown_appcontext(close_db)

    @app.before_request
    def load_current_user_and_check_csrf():
        user_id = session.get("user_id")
        g.current_user = get_user_by_id(user_id) if user_id else None
        if user_id and g.current_user is None:
            session.pop("user_id", None)

        if (
            app.config.get("WTF_CSRF_ENABLED", True)
            and request.method in ("POST", "PUT", "PATCH", "DELETE")
        ):
            session_token = session.get("_csrf_token")
            submitted_token = request.form.get("csrf_token") or request.headers.get(
                "X-CSRFToken"
            )
            if (
                not session_token
                or not submitted_token
                or not secrets.compare_digest(session_token, submitted_token)
            ):
                abort(403)

    @app.template_filter("initials")
    def initials_filter(name: str) -> str:
        parts = [p for p in (name or "").strip().split() if p]
        if not parts:
            return "SS"
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    @app.context_processor
    def inject_template_globals():
        user = getattr(g, "current_user", None)
        pending_count = 0
        if user is not None:
            from app.db import get_db

            row = get_db().execute(
                "SELECT COUNT(*) AS cnt FROM exchange_requests WHERE receiver_id = ? AND status = 'pending'",
                (int(user["id"]),),
            ).fetchone()
            pending_count = int(row["cnt"]) if row else 0
        return {
            "csrf_token": _get_or_create_csrf_token,
            "current_user": user,
            "nav_pending_count": pending_count,
        }

    # Register blueprints
    from app.routes.achievements import bp as achievements_bp
    from app.routes.auth import bp as auth_bp
    from app.routes.feedback import bp as feedback_bp
    from app.routes.main import bp as main_bp
    from app.routes.matching import bp as matching_bp
    from app.routes.profile import bp as profile_bp
    from app.routes.requests import bp as requests_bp
    from app.routes.skills import bp as skills_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(achievements_bp)
    app.register_blueprint(skills_bp)
    app.register_blueprint(matching_bp)
    app.register_blueprint(requests_bp)
    app.register_blueprint(feedback_bp)

    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        return render_template("errors/500.html"), 500

    @app.cli.command("init-db")
    def init_db_command():
        """Initialize the SQLite database schema."""
        init_db()
        print("Initialized the SkillSwap Campus database.")

    with app.app_context():
        init_db()

    return app
