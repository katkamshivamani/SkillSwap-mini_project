"""Feedback and rating data access helpers."""

from __future__ import annotations

from app.db import get_db


def create_feedback(
    exchange_request_id: int,
    reviewer_id: int,
    reviewee_id: int,
    rating: int,
    comment: str = "",
) -> int:
    """Create feedback for an accepted exchange request."""
    if not (1 <= rating <= 5):
        raise ValueError("Rating must be between 1 and 5.")
    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO feedback (exchange_request_id, reviewer_id, reviewee_id, rating, comment)
        VALUES (?, ?, ?, ?, ?)
        """,
        (exchange_request_id, reviewer_id, reviewee_id, rating, comment.strip()),
    )
    db.commit()
    return int(cursor.lastrowid)


def get_feedback_by_reviewer(exchange_request_id: int, reviewer_id: int):
    """Return existing feedback submitted by reviewer_id for this exchange, if any."""
    db = get_db()
    return db.execute(
        """
        SELECT * FROM feedback
        WHERE exchange_request_id = ? AND reviewer_id = ?
        """,
        (exchange_request_id, reviewer_id),
    ).fetchone()


def list_feedback_for_exchange(exchange_request_id: int):
    """Return all feedback entries for an exchange request."""
    db = get_db()
    return db.execute(
        """
        SELECT f.*, ru.name AS reviewer_name, eu.name AS reviewee_name
        FROM feedback f
        JOIN users ru ON ru.id = f.reviewer_id
        JOIN users eu ON eu.id = f.reviewee_id
        WHERE f.exchange_request_id = ?
        ORDER BY f.created_at DESC
        """,
        (exchange_request_id,),
    ).fetchall()


def list_feedback_for_user(reviewee_id: int):
    """Return all feedback received by a student."""
    db = get_db()
    return db.execute(
        """
        SELECT f.*, ru.name AS reviewer_name,
               os.canonical_name AS offered_skill_name,
               ws.canonical_name AS wanted_skill_name
        FROM feedback f
        JOIN users ru ON ru.id = f.reviewer_id
        JOIN exchange_requests er ON er.id = f.exchange_request_id
        JOIN skills os ON os.id = er.offered_skill_id
        JOIN skills ws ON ws.id = er.wanted_skill_id
        WHERE f.reviewee_id = ?
        ORDER BY f.created_at DESC
        """,
        (reviewee_id,),
    ).fetchall()


def get_user_rating_summary(reviewee_id: int) -> dict:
    """Return average rating and count for a student."""
    db = get_db()
    row = db.execute(
        """
        SELECT COUNT(*) AS count, AVG(rating) AS avg_rating
        FROM feedback
        WHERE reviewee_id = ?
        """,
        (reviewee_id,),
    ).fetchone()
    count = int(row["count"]) if row else 0
    avg_rating = round(float(row["avg_rating"]), 1) if row and row["avg_rating"] is not None else None
    return {"count": count, "avg_rating": avg_rating}


def get_user_rating_breakdown(reviewee_id: int) -> list[dict]:
    """Return 5-to-1 star distribution counts and percentages for a student."""
    db = get_db()
    rows = db.execute(
        """
        SELECT rating, COUNT(*) AS cnt
        FROM feedback
        WHERE reviewee_id = ?
        GROUP BY rating
        """,
        (reviewee_id,),
    ).fetchall()
    counts = {int(r["rating"]): int(r["cnt"]) for r in rows}
    total = sum(counts.values())
    breakdown = []
    for star in (5, 4, 3, 2, 1):
        cnt = counts.get(star, 0)
        pct = int(round((cnt / total) * 100)) if total > 0 else 0
        breakdown.append({"star": star, "count": cnt, "percent": pct})
    return breakdown


def get_feedback_by_id(feedback_id: int):
    """Fetch a single feedback record by ID."""
    db = get_db()
    return db.execute("SELECT * FROM feedback WHERE id = ?", (feedback_id,)).fetchone()


def flag_feedback(feedback_id: int, reason: str = "") -> bool:
    """Flag a feedback entry for review without hiding or deleting it."""
    db = get_db()
    cursor = db.execute(
        """
        UPDATE feedback
        SET is_flagged = 1, flag_reason = ?
        WHERE id = ?
        """,
        (reason.strip()[:300], feedback_id),
    )
    db.commit()
    return cursor.rowcount > 0
