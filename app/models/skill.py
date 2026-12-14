"""Skill, offered-skill, and wanted-skill data access helpers."""

from __future__ import annotations

from app.db import get_db
from app.services.matching_service import SkillItem, StudentProfile
from app.services.skill_normalizer import resolve_skill

VALID_PROFICIENCIES = ("Beginner", "Intermediate", "Advanced")


def get_or_create_skill(raw_name: str, description: str = "") -> int:
    """Resolve a skill name via canonical alias table and return its skill ID."""
    display_name, normalized_name, canonical_name = resolve_skill(raw_name)
    if not normalized_name:
        raise ValueError("Skill name cannot be empty.")

    db = get_db()
    existing = db.execute(
        "SELECT id, canonical_name FROM skills WHERE normalized_name = ?",
        (normalized_name,),
    ).fetchone()
    if existing:
        return int(existing["id"])

    cursor = db.execute(
        """
        INSERT INTO skills (name, normalized_name, canonical_name, description)
        VALUES (?, ?, ?, ?)
        """,
        (display_name, normalized_name, canonical_name, description.strip()),
    )
    db.commit()
    return int(cursor.lastrowid)


def add_offered_skill(
    user_id: int,
    raw_name: str,
    proficiency: str = "Intermediate",
    description: str = "",
) -> int:
    """Add or update an offered skill for a student."""
    if proficiency not in VALID_PROFICIENCIES:
        proficiency = "Intermediate"
    skill_id = get_or_create_skill(raw_name)
    db = get_db()
    db.execute(
        """
        INSERT INTO user_offered_skills (user_id, skill_id, proficiency, description)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, skill_id) DO UPDATE SET
            proficiency = excluded.proficiency,
            description = excluded.description
        """,
        (user_id, skill_id, proficiency, description.strip()),
    )
    db.commit()
    return skill_id


def remove_offered_skill(user_id: int, offered_entry_id: int) -> bool:
    """Remove an offered skill owned by user_id."""
    db = get_db()
    cursor = db.execute(
        "DELETE FROM user_offered_skills WHERE id = ? AND user_id = ?",
        (offered_entry_id, user_id),
    )
    db.commit()
    return cursor.rowcount > 0


def add_wanted_skill(
    user_id: int,
    raw_name: str,
    description: str = "",
) -> int:
    """Add or update a wanted skill for a student."""
    skill_id = get_or_create_skill(raw_name)
    db = get_db()
    db.execute(
        """
        INSERT INTO user_wanted_skills (user_id, skill_id, description)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id, skill_id) DO UPDATE SET
            description = excluded.description
        """,
        (user_id, skill_id, description.strip()),
    )
    db.commit()
    return skill_id


def remove_wanted_skill(user_id: int, wanted_entry_id: int) -> bool:
    """Remove a wanted skill owned by user_id."""
    db = get_db()
    cursor = db.execute(
        "DELETE FROM user_wanted_skills WHERE id = ? AND user_id = ?",
        (wanted_entry_id, user_id),
    )
    db.commit()
    return cursor.rowcount > 0


def get_user_offered_skills(user_id: int):
    """Return all offered skills for a student."""
    db = get_db()
    return db.execute(
        """
        SELECT uos.id AS entry_id, s.id AS skill_id, s.name, s.normalized_name,
               s.canonical_name, uos.proficiency, uos.description, uos.created_at
        FROM user_offered_skills uos
        JOIN skills s ON s.id = uos.skill_id
        WHERE uos.user_id = ?
        ORDER BY s.canonical_name ASC, s.name ASC
        """,
        (user_id,),
    ).fetchall()


def get_user_wanted_skills(user_id: int):
    """Return all wanted skills for a student."""
    db = get_db()
    return db.execute(
        """
        SELECT uws.id AS entry_id, s.id AS skill_id, s.name, s.normalized_name,
               s.canonical_name, uws.description, uws.created_at
        FROM user_wanted_skills uws
        JOIN skills s ON s.id = uws.skill_id
        WHERE uws.user_id = ?
        ORDER BY s.canonical_name ASC, s.name ASC
        """,
        (user_id,),
    ).fetchall()


def build_student_profile_for_matching(user_row) -> StudentProfile:
    """Build a StudentProfile dataclass from a user row and their skills."""
    uid = int(user_row["id"])
    offered_rows = get_user_offered_skills(uid)
    wanted_rows = get_user_wanted_skills(uid)

    offered = tuple(
        SkillItem(
            skill_id=int(r["skill_id"]),
            name=r["name"],
            canonical_name=r["canonical_name"],
            description=r["description"] or "",
            proficiency=r["proficiency"] or "",
        )
        for r in offered_rows
    )
    wanted = tuple(
        SkillItem(
            skill_id=int(r["skill_id"]),
            name=r["name"],
            canonical_name=r["canonical_name"],
            description=r["description"] or "",
        )
        for r in wanted_rows
    )
    return StudentProfile(
        user_id=uid,
        name=user_row["name"],
        department=user_row["department"] or "",
        bio=user_row["bio"] or "",
        is_active=bool(user_row["is_active"]),
        offered_skills=offered,
        wanted_skills=wanted,
    )


def search_students_by_skill(
    query: str = "",
    skill_type: str = "all",
    exclude_user_id: int | None = None,
    page: int = 1,
    page_size: int = 9,
) -> tuple[list[dict], int]:
    """Search active students by skill name/canonical name/description with pagination.

    Returns (items, total_count).
    """
    db = get_db()
    cleaned = query.strip().lower()
    like_pattern = f"%{cleaned}%"

    params: list = []
    where_clauses = ["u.is_active = 1"]
    if exclude_user_id is not None:
        where_clauses.append("u.id != ?")
        params.append(exclude_user_id)

    if cleaned:
        _, _, canonical = resolve_skill(query)
        canonical_like = f"%{canonical.lower()}%"
        offered_cond = """
            EXISTS (
                SELECT 1 FROM user_offered_skills uos
                JOIN skills s ON s.id = uos.skill_id
                WHERE uos.user_id = u.id
                  AND (LOWER(s.name) LIKE ? OR LOWER(s.canonical_name) LIKE ? OR LOWER(uos.description) LIKE ?)
            )
        """
        wanted_cond = """
            EXISTS (
                SELECT 1 FROM user_wanted_skills uws
                JOIN skills s ON s.id = uws.skill_id
                WHERE uws.user_id = u.id
                  AND (LOWER(s.name) LIKE ? OR LOWER(s.canonical_name) LIKE ? OR LOWER(uws.description) LIKE ?)
            )
        """
        if skill_type == "offered":
            where_clauses.append(offered_cond)
            params.extend([like_pattern, canonical_like, like_pattern])
        elif skill_type == "wanted":
            where_clauses.append(wanted_cond)
            params.extend([like_pattern, canonical_like, like_pattern])
        else:
            where_clauses.append(
                f"({offered_cond} OR {wanted_cond} OR LOWER(u.name) LIKE ? OR LOWER(u.department) LIKE ? OR LOWER(u.bio) LIKE ?)"
            )
            params.extend(
                [
                    like_pattern,
                    canonical_like,
                    like_pattern,
                    like_pattern,
                    canonical_like,
                    like_pattern,
                    like_pattern,
                    like_pattern,
                    like_pattern,
                ]
            )
    else:
        if skill_type == "offered":
            where_clauses.append(
                "EXISTS (SELECT 1 FROM user_offered_skills uos WHERE uos.user_id = u.id)"
            )
        elif skill_type == "wanted":
            where_clauses.append(
                "EXISTS (SELECT 1 FROM user_wanted_skills uws WHERE uws.user_id = u.id)"
            )

    where_sql = " AND ".join(where_clauses)
    total_row = db.execute(
        f"SELECT COUNT(*) AS cnt FROM users u WHERE {where_sql}",
        params,
    ).fetchone()
    total_count = int(total_row["cnt"]) if total_row else 0

    offset = max(0, (page - 1) * page_size)
    user_rows = db.execute(
        f"""
        SELECT u.id, u.name, u.department, u.bio, u.created_at
        FROM users u
        WHERE {where_sql}
        ORDER BY u.name ASC
        LIMIT ? OFFSET ?
        """,
        [*params, page_size, offset],
    ).fetchall()

    results: list[dict] = []
    for u in user_rows:
        uid = int(u["id"])
        results.append(
            {
                "user": u,
                "offered": get_user_offered_skills(uid),
                "wanted": get_user_wanted_skills(uid),
            }
        )
    return results, total_count
