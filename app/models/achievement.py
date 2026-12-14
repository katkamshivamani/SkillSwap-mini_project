"""Achievements & Certifications model and secure certificate upload helpers."""

from __future__ import annotations

import uuid
from pathlib import Path
from urllib.parse import urlparse

from app.db import get_db

ACHIEVEMENT_TYPES = (
    "Certification",
    "Course Completion",
    "Award",
    "Hackathon",
    "Competition",
    "Publication",
    "Other",
)

ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "webp"}


def validate_external_url(raw_url: str) -> tuple[bool, str]:
    """Validate an optional external credential URL (http/https only)."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return True, ""
    if len(cleaned) > 500:
        return False, "Credential URL must be 500 characters or fewer."
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False, "Credential URL must start with http:// or https://."
    return True, cleaned


def _detect_allowed_format(header: bytes) -> str | None:
    """Inspect file magic bytes to determine real format (never trust extension alone)."""
    if header.startswith(b"%PDF-"):
        return "pdf"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    return None


def validate_and_save_certificate(
    file_storage, upload_folder: str, max_bytes: int
) -> str:
    """Validate uploaded certificate image/PDF by magic bytes and size, then save safely.

    Returns the generated safe filename (no directory components).
    Raises ValueError on invalid or oversized files.
    """
    if file_storage is None or not file_storage.filename:
        return ""

    raw_name = file_storage.filename.strip()
    ext = raw_name.rsplit(".", 1)[-1].lower() if "." in raw_name else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Only PDF, PNG, JPG, or WEBP certificate files are allowed.")

    stream = file_storage.stream
    stream.seek(0)
    data = stream.read(max_bytes + 1)
    if len(data) == 0:
        raise ValueError("Uploaded certificate file is empty.")
    if len(data) > max_bytes:
        raise ValueError("Certificate file exceeds the 5 MB size limit.")

    detected_fmt = _detect_allowed_format(data[:16])
    if detected_fmt is None:
        raise ValueError("File content does not match a valid PDF or image format.")

    # Ensure extension matches detected format (jpg/jpeg both map to jpg)
    expected_ext = "jpg" if ext in ("jpg", "jpeg") else ext
    if detected_fmt != expected_ext:
        raise ValueError("File extension does not match its actual content.")

    target_dir = Path(upload_folder).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_filename = f"{uuid.uuid4().hex}.{detected_fmt}"
    target_path = (target_dir / safe_filename).resolve()
    if target_path.parent != target_dir:
        raise ValueError("Invalid upload path.")

    target_path.write_bytes(data)
    return safe_filename


def delete_certificate_file(filename: str, upload_folder: str) -> None:
    """Safely remove a stored certificate file if it exists."""
    if not filename:
        return
    # Strip any directory components defensively
    safe_name = Path(filename).name
    target_dir = Path(upload_folder).resolve()
    target_path = (target_dir / safe_name).resolve()
    if target_path.parent == target_dir and target_path.is_file():
        target_path.unlink()


def create_achievement(
    user_id: int,
    title: str,
    achievement_type: str,
    issuing_organization: str = "",
    issue_date: str = "",
    description: str = "",
    credential_id: str = "",
    credential_url: str = "",
    file_path: str = "",
) -> int:
    """Insert a new achievement/certification and return its ID."""
    if achievement_type not in ACHIEVEMENT_TYPES:
        achievement_type = "Other"
    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO achievements (
            user_id, title, type, issuing_organization, issue_date,
            description, credential_id, credential_url, file_path
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            title.strip(),
            achievement_type,
            issuing_organization.strip(),
            issue_date.strip(),
            description.strip(),
            credential_id.strip(),
            credential_url.strip(),
            file_path.strip(),
        ),
    )
    db.commit()
    return int(cursor.lastrowid)


def get_achievement_by_id(achievement_id: int):
    """Fetch a single achievement row by ID, or None."""
    db = get_db()
    return db.execute(
        """
        SELECT a.*, u.is_active AS owner_active
        FROM achievements a
        JOIN users u ON u.id = a.user_id
        WHERE a.id = ?
        """,
        (achievement_id,),
    ).fetchone()


def list_achievements_for_user(user_id: int):
    """Return all achievements for a student, newest first."""
    db = get_db()
    return db.execute(
        """
        SELECT * FROM achievements
        WHERE user_id = ?
        ORDER BY
            CASE WHEN issue_date != '' THEN 0 ELSE 1 END,
            issue_date DESC,
            id DESC
        """,
        (user_id,),
    ).fetchall()


def update_achievement(
    achievement_id: int,
    user_id: int,
    title: str,
    achievement_type: str,
    issuing_organization: str = "",
    issue_date: str = "",
    description: str = "",
    credential_id: str = "",
    credential_url: str = "",
    file_path: str | None = None,
) -> bool:
    """Update an existing achievement owned by user_id."""
    if achievement_type not in ACHIEVEMENT_TYPES:
        achievement_type = "Other"
    db = get_db()
    if file_path is not None:
        cursor = db.execute(
            """
            UPDATE achievements
            SET title = ?, type = ?, issuing_organization = ?, issue_date = ?,
                description = ?, credential_id = ?, credential_url = ?, file_path = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND user_id = ?
            """,
            (
                title.strip(),
                achievement_type,
                issuing_organization.strip(),
                issue_date.strip(),
                description.strip(),
                credential_id.strip(),
                credential_url.strip(),
                file_path.strip(),
                achievement_id,
                user_id,
            ),
        )
    else:
        cursor = db.execute(
            """
            UPDATE achievements
            SET title = ?, type = ?, issuing_organization = ?, issue_date = ?,
                description = ?, credential_id = ?, credential_url = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND user_id = ?
            """,
            (
                title.strip(),
                achievement_type,
                issuing_organization.strip(),
                issue_date.strip(),
                description.strip(),
                credential_id.strip(),
                credential_url.strip(),
                achievement_id,
                user_id,
            ),
        )
    db.commit()
    return cursor.rowcount > 0


def delete_achievement(achievement_id: int, user_id: int) -> bool:
    """Delete an achievement owned by user_id."""
    db = get_db()
    cursor = db.execute(
        "DELETE FROM achievements WHERE id = ? AND user_id = ?",
        (achievement_id, user_id),
    )
    db.commit()
    return cursor.rowcount > 0
