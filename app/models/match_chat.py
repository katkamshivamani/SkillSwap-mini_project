"""Direct match chat persistence between matched students."""

from __future__ import annotations

from app.db import get_db


def list_match_messages(user_a: int, user_b: int):
    """Return all direct match chat messages between user_a and user_b chronologically."""
    db = get_db()
    return db.execute(
        """
        SELECT mm.*, u.name AS sender_name
        FROM match_messages mm
        JOIN users u ON u.id = mm.sender_id
        WHERE (mm.sender_id = ? AND mm.receiver_id = ?)
           OR (mm.sender_id = ? AND mm.receiver_id = ?)
        ORDER BY mm.created_at ASC, mm.id ASC
        """,
        (user_a, user_b, user_b, user_a),
    ).fetchall()


def add_match_message(sender_id: int, receiver_id: int, body: str) -> int:
    """Insert a direct match chat message and return its ID."""
    cleaned = body.strip()
    if not cleaned:
        raise ValueError("Message cannot be empty.")
    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO match_messages (sender_id, receiver_id, body)
        VALUES (?, ?, ?)
        """,
        (sender_id, receiver_id, cleaned),
    )
    db.commit()
    return int(cursor.lastrowid)
