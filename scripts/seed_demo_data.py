"""Seed clearly-labeled demo students and skills for local development.

Usage:
    python scripts/seed_demo_data.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app  # noqa: E402
from app.db import get_db  # noqa: E402
from app.models.exchange_request import (  # noqa: E402
    create_exchange_request,
    has_active_duplicate_request,
)
from app.models.feedback import create_feedback, get_feedback_by_reviewer  # noqa: E402
from app.models.skill import (  # noqa: E402
    add_offered_skill,
    add_wanted_skill,
    get_or_create_skill,
)
from app.models.user import create_user, get_user_by_email  # noqa: E402

DEMO_PASSWORD = "DemoUser123!"

DEMO_STUDENTS = [
    {
        "name": "Aarav Sharma (Demo)",
        "email": "aarav.demo@campus.edu",
        "department": "B.Tech Computer Science",
        "bio": "Enjoy building Python backends and exploring ML. Looking to improve frontend web dev.",
        "offered": [
            ("Python", "Advanced", "Flask APIs, scripting, and debugging"),
            ("SQL", "Intermediate", "Relational schema design and queries"),
        ],
        "wanted": [
            ("Web Development", "Responsive HTML/CSS/JS and modern layouts"),
            ("UI/UX Design", "Wireframing and visual hierarchy"),
        ],
    },
    {
        "name": "Meera Nair (Demo)",
        "email": "meera.demo@campus.edu",
        "department": "B.Des Interaction Design",
        "bio": "Design student who loves building clean web interfaces and wants to learn Python.",
        "offered": [
            ("Web Dev", "Advanced", "HTML, CSS, JavaScript, responsive grids"),
            ("UI/UX", "Advanced", "Figma prototypes and user flows"),
        ],
        "wanted": [
            ("Py", "Basics of Python for automation and backend"),
            ("Data Science", "Introductory data analysis with pandas"),
        ],
    },
    {
        "name": "Rohan Verma (Demo)",
        "email": "rohan.demo@campus.edu",
        "department": "B.Tech Data Science",
        "bio": "Working on machine learning projects and preparing for technical interviews.",
        "offered": [
            ("ML", "Advanced", "Scikit-learn, regression, classification"),
            ("DSA", "Intermediate", "Trees, graphs, and dynamic programming"),
        ],
        "wanted": [
            ("Public Speaking", "Confidence for hackathon pitches"),
            ("Flask", "Deploying ML models as simple web apps"),
        ],
    },
    {
        "name": "Ananya Iyer (Demo)",
        "email": "ananya.demo@campus.edu",
        "department": "BBA Analytics",
        "bio": "Debate club member who teaches presentation skills and wants to learn ML.",
        "offered": [
            ("Public Speaking", "Advanced", "Stage confidence, slide storytelling"),
            ("Excel", "Advanced", "Pivot tables, dashboards, formulas"),
        ],
        "wanted": [
            ("Machine Learning", "Supervised learning fundamentals"),
            ("SQL", "Querying databases for business analytics"),
        ],
    },
]


def seed() -> None:
    app = create_app()
    with app.app_context():
        created = 0
        for student in DEMO_STUDENTS:
            existing = get_user_by_email(student["email"])
            if existing is not None:
                continue
            uid = create_user(
                name=student["name"],
                email=student["email"],
                password=DEMO_PASSWORD,
                department=student["department"],
                bio=student["bio"],
            )
            for name, prof, desc in student["offered"]:
                add_offered_skill(uid, raw_name=name, proficiency=prof, description=desc)
            for name, desc in student["wanted"]:
                add_wanted_skill(uid, raw_name=name, description=desc)
            created += 1

        # Seed completed demo exchanges and peer reviews so existing demo members show real feedback
        aarav = get_user_by_email("aarav.demo@campus.edu")
        meera = get_user_by_email("meera.demo@campus.edu")
        rohan = get_user_by_email("rohan.demo@campus.edu")
        ananya = get_user_by_email("ananya.demo@campus.edu")

        db = get_db()
        if aarav and meera:
            py_id = get_or_create_skill("Python")
            web_id = get_or_create_skill("Web Development")
            existing = db.execute(
                """
                SELECT id FROM exchange_requests
                WHERE sender_id = ? AND receiver_id = ? AND offered_skill_id = ? AND wanted_skill_id = ?
                """,
                (int(aarav["id"]), int(meera["id"]), py_id, web_id),
            ).fetchone()
            if existing is None:
                req1 = create_exchange_request(
                    int(aarav["id"]),
                    int(meera["id"]),
                    py_id,
                    web_id,
                    message="Happy to teach Python basics in exchange for CSS Grid tips!",
                )
                db.execute(
                    "UPDATE exchange_requests SET status = 'completed' WHERE id = ?",
                    (req1,),
                )
                db.commit()
            else:
                req1 = int(existing["id"])

            if get_feedback_by_reviewer(req1, int(meera["id"])) is None:
                create_feedback(
                    req1,
                    reviewer_id=int(meera["id"]),
                    reviewee_id=int(aarav["id"]),
                    rating=5,
                    comment="Aarav explained Python functions and Flask routing very clearly!",
                )
            if get_feedback_by_reviewer(req1, int(aarav["id"])) is None:
                create_feedback(
                    req1,
                    reviewer_id=int(aarav["id"]),
                    reviewee_id=int(meera["id"]),
                    rating=5,
                    comment="Meera's CSS layout and Figma walkthrough was super practical.",
                )

        if rohan and ananya:
            ml_id = get_or_create_skill("Machine Learning")
            ps_id = get_or_create_skill("Public Speaking")
            existing2 = db.execute(
                """
                SELECT id FROM exchange_requests
                WHERE sender_id = ? AND receiver_id = ? AND offered_skill_id = ? AND wanted_skill_id = ?
                """,
                (int(rohan["id"]), int(ananya["id"]), ml_id, ps_id),
            ).fetchone()
            if existing2 is None:
                req2 = create_exchange_request(
                    int(rohan["id"]),
                    int(ananya["id"]),
                    ml_id,
                    ps_id,
                    message="Can help with Scikit-learn if you can help me prep my hackathon pitch!",
                )
                db.execute(
                    "UPDATE exchange_requests SET status = 'completed' WHERE id = ?",
                    (req2,),
                )
                db.commit()
            else:
                req2 = int(existing2["id"])

            if get_feedback_by_reviewer(req2, int(ananya["id"])) is None:
                create_feedback(
                    req2,
                    reviewer_id=int(ananya["id"]),
                    reviewee_id=int(rohan["id"]),
                    rating=5,
                    comment="Rohan broke down regression and model evaluation in a really intuitive way.",
                )

        if aarav and rohan:
            sql_id = get_or_create_skill("SQL")
            dsa_id = get_or_create_skill("DSA")
            if not has_active_duplicate_request(int(aarav["id"]), int(rohan["id"]), sql_id, dsa_id):
                req3 = create_exchange_request(
                    int(aarav["id"]),
                    int(rohan["id"]),
                    sql_id,
                    dsa_id,
                    message="Want to practice SQL joins and graph problems together?",
                )
                db.execute(
                    "UPDATE exchange_requests SET status = 'accepted' WHERE id = ?",
                    (req3,),
                )
                db.commit()

        print(f"Demo seed complete: {created} new demo student(s) added, plus completed exchanges & reviews.")
        print(f"Demo login password for all seeded accounts: {DEMO_PASSWORD}")


if __name__ == "__main__":
    seed()
