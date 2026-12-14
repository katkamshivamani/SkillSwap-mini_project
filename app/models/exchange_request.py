"""Exchange request and coordination message data access helpers."""

from __future__ import annotations

from app.db import get_db


def has_active_duplicate_request(
    sender_id: int,
    receiver_id: int,
    offered_skill_id: int,
    wanted_skill_id: int,
) -> bool:
    """Return True if an active (pending or accepted) request already exists."""
    db = get_db()
    row = db.execute(
        """
        SELECT id FROM exchange_requests
        WHERE sender_id = ? AND receiver_id = ?
          AND offered_skill_id = ? AND wanted_skill_id = ?
          AND status IN ('pending', 'accepted')
        """,
        (sender_id, receiver_id, offered_skill_id, wanted_skill_id),
    ).fetchone()
    return row is not None


def create_exchange_request(
    sender_id: int,
    receiver_id: int,
    offered_skill_id: int,
    wanted_skill_id: int,
    message: str = "",
) -> int:
    """Insert a new pending exchange request and return its ID."""
    if sender_id == receiver_id:
        raise ValueError("Cannot send an exchange request to yourself.")
    if has_active_duplicate_request(
        sender_id, receiver_id, offered_skill_id, wanted_skill_id
    ):
        raise ValueError("An active request for this skill exchange already exists.")

    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO exchange_requests
            (sender_id, receiver_id, offered_skill_id, wanted_skill_id, message, status)
        VALUES (?, ?, ?, ?, ?, 'pending')
        """,
        (sender_id, receiver_id, offered_skill_id, wanted_skill_id, message.strip()),
    )
    db.commit()
    return int(cursor.lastrowid)


def get_exchange_request_by_id(request_id: int):
    """Fetch a single exchange request joined with participant names and skill names."""
    db = get_db()
    return db.execute(
        """
        SELECT er.*,
               su.name AS sender_name, su.email AS sender_email, su.department AS sender_department,
               ru.name AS receiver_name, ru.email AS receiver_email, ru.department AS receiver_department,
               os.name AS offered_skill_name, os.canonical_name AS offered_canonical_name,
               ws.name AS wanted_skill_name, ws.canonical_name AS wanted_canonical_name
        FROM exchange_requests er
        JOIN users su ON su.id = er.sender_id
        JOIN users ru ON ru.id = er.receiver_id
        JOIN skills os ON os.id = er.offered_skill_id
        JOIN skills ws ON ws.id = er.wanted_skill_id
        WHERE er.id = ?
        """,
        (request_id,),
    ).fetchone()


def list_requests_for_user(user_id: int) -> dict[str, list]:
    """Return sent and received exchange requests for a student."""
    db = get_db()
    base_sql = """
        SELECT er.*,
               su.name AS sender_name, su.department AS sender_department,
               ru.name AS receiver_name, ru.department AS receiver_department,
               os.canonical_name AS offered_skill_name,
               ws.canonical_name AS wanted_skill_name
        FROM exchange_requests er
        JOIN users su ON su.id = er.sender_id
        JOIN users ru ON ru.id = er.receiver_id
        JOIN skills os ON os.id = er.offered_skill_id
        JOIN skills ws ON ws.id = er.wanted_skill_id
    """
    received = db.execute(
        base_sql + " WHERE er.receiver_id = ? ORDER BY er.updated_at DESC, er.id DESC",
        (user_id,),
    ).fetchall()
    sent = db.execute(
        base_sql + " WHERE er.sender_id = ? ORDER BY er.updated_at DESC, er.id DESC",
        (user_id,),
    ).fetchall()
    return {"received": received, "sent": sent}


def update_request_status(request_id: int, actor_id: int, new_status: str) -> tuple[bool, str]:
    """Update exchange request status with server-side authorization checks."""
    req = get_exchange_request_by_id(request_id)
    if req is None:
        return False, "Exchange request not found."

    current_status = req["status"]
    if new_status in ("accepted", "declined"):
        if current_status != "pending":
            return False, f"Request is already {current_status}."
        if int(req["receiver_id"]) != actor_id:
            return False, "Only the recipient can accept or decline this request."
    elif new_status == "cancelled":
        if current_status != "pending":
            return False, f"Request is already {current_status}."
        if int(req["sender_id"]) != actor_id:
            return False, "Only the sender can cancel this request."
    elif new_status == "completed":
        if current_status != "accepted":
            return False, "Only accepted exchanges can be marked as completed."
        if actor_id not in (int(req["sender_id"]), int(req["receiver_id"])):
            return False, "Only exchange participants can mark this exchange completed."
    else:
        return False, "Invalid status transition."

    db = get_db()
    db.execute(
        """
        UPDATE exchange_requests
        SET status = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (new_status, request_id),
    )
    db.commit()
    return True, f"Request {new_status}."


def list_exchange_messages(request_id: int):
    """Return coordination messages for an exchange request."""
    db = get_db()
    return db.execute(
        """
        SELECT em.*, u.name AS sender_name
        FROM exchange_messages em
        JOIN users u ON u.id = em.sender_id
        WHERE em.exchange_request_id = ?
        ORDER BY em.created_at ASC, em.id ASC
        """,
        (request_id,),
    ).fetchall()


def add_exchange_message(request_id: int, sender_id: int, body: str) -> int:
    """Add a coordination message on an accepted exchange request."""
    cleaned = body.strip()
    if not cleaned:
        raise ValueError("Message cannot be empty.")
    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO exchange_messages (exchange_request_id, sender_id, body)
        VALUES (?, ?, ?)
        """,
        (request_id, sender_id, cleaned),
    )
    db.commit()
    return int(cursor.lastrowid)


def get_session_meetup(request_id: int):
    """Fetch the meetup proposal for an exchange request, or None."""
    db = get_db()
    return db.execute(
        """
        SELECT sm.*, u.name AS proposed_by_name
        FROM session_meetups sm
        JOIN users u ON u.id = sm.proposed_by_id
        WHERE sm.exchange_request_id = ?
        """,
        (request_id,),
    ).fetchone()


def upsert_session_meetup(
    request_id: int,
    proposer_id: int,
    sender_id: int,
    location: str,
    meeting_time: str,
    notes: str = "",
) -> None:
    """Propose or update a campus meetup point and reset partner confirmation."""
    sender_conf = 1 if proposer_id == sender_id else 0
    receiver_conf = 0 if proposer_id == sender_id else 1
    db = get_db()
    db.execute(
        """
        INSERT INTO session_meetups (
            exchange_request_id, proposed_by_id, location, meeting_time, notes,
            sender_confirmed, receiver_confirmed, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(exchange_request_id) DO UPDATE SET
            proposed_by_id = excluded.proposed_by_id,
            location = excluded.location,
            meeting_time = excluded.meeting_time,
            notes = excluded.notes,
            sender_confirmed = excluded.sender_confirmed,
            receiver_confirmed = excluded.receiver_confirmed,
            updated_at = CURRENT_TIMESTAMP
        """,
        (
            request_id,
            proposer_id,
            location.strip(),
            meeting_time.strip(),
            notes.strip(),
            sender_conf,
            receiver_conf,
        ),
    )
    db.commit()


def confirm_session_meetup(request_id: int, actor_id: int, sender_id: int) -> bool:
    """Mark the current participant as having confirmed the proposed meetup."""
    meetup = get_session_meetup(request_id)
    if meetup is None:
        return False
    col = "sender_confirmed" if actor_id == sender_id else "receiver_confirmed"
    db = get_db()
    db.execute(
        f"UPDATE session_meetups SET {col} = 1, updated_at = CURRENT_TIMESTAMP WHERE exchange_request_id = ?",
        (request_id,),
    )
    db.commit()
    return True
