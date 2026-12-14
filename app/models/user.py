"""User data access and authentication helpers."""

from __future__ import annotations

from werkzeug.security import check_password_hash, generate_password_hash

from app.db import get_db


def create_user(
    name: str,
    email: str,
    password: str,
    department: str = "",
    bio: str = "",
) -> int:
    """Create a new student account and return the inserted user ID."""
    db = get_db()
    password_hash = generate_password_hash(password)
    cursor = db.execute(
        """
        INSERT INTO users (name, email, password_hash, department, bio)
        VALUES (?, ?, ?, ?, ?)
        """,
        (name.strip(), email.strip().lower(), password_hash, department.strip(), bio.strip()),
    )
    db.commit()
    return int(cursor.lastrowid)


def get_user_by_id(user_id: int):
    """Fetch a single user row by ID, or None."""
    db = get_db()
    return db.execute(
        """
        SELECT id, name, email, password_hash, department, bio, is_active, created_at
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()


def get_user_by_email(email: str):
    """Fetch a single user row by normalized email, or None."""
    db = get_db()
    return db.execute(
        """
        SELECT id, name, email, password_hash, department, bio, is_active, created_at
        FROM users
        WHERE email = ?
        """,
        (email.strip().lower(),),
    ).fetchone()


def verify_user_password(user_row, password: str) -> bool:
    """Verify plaintext password against stored hash."""
    if user_row is None:
        return False
    return check_password_hash(user_row["password_hash"], password)


def update_user_profile(
    user_id: int,
    name: str,
    department: str,
    bio: str,
) -> None:
    """Update editable profile fields for a student."""
    db = get_db()
    db.execute(
        """
        UPDATE users
        SET name = ?, department = ?, bio = ?
        WHERE id = ?
        """,
        (name.strip(), department.strip(), bio.strip(), user_id),
    )
    db.commit()


def list_active_users(exclude_user_id: int | None = None):
    """Return active users, optionally excluding one user ID."""
    db = get_db()
    if exclude_user_id is not None:
        return db.execute(
            """
            SELECT id, name, email, department, bio, is_active, created_at
            FROM users
            WHERE is_active = 1 AND id != ?
            ORDER BY name ASC
            """,
            (exclude_user_id,),
        ).fetchall()
    return db.execute(
        """
        SELECT id, name, email, department, bio, is_active, created_at
        FROM users
        WHERE is_active = 1
        ORDER BY name ASC
        """
    ).fetchall()
