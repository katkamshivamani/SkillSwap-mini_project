"""SQLite database connection management and schema initialization."""

import sqlite3
from pathlib import Path
from flask import current_app, g


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    department TEXT DEFAULT '',
    bio TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL UNIQUE,
    canonical_name TEXT NOT NULL,
    description TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS user_offered_skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    skill_id INTEGER NOT NULL,
    proficiency TEXT NOT NULL DEFAULT 'Intermediate',
    description TEXT DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (skill_id) REFERENCES skills (id) ON DELETE CASCADE,
    UNIQUE (user_id, skill_id)
);

CREATE TABLE IF NOT EXISTS user_wanted_skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    skill_id INTEGER NOT NULL,
    description TEXT DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (skill_id) REFERENCES skills (id) ON DELETE CASCADE,
    UNIQUE (user_id, skill_id)
);

CREATE TABLE IF NOT EXISTS exchange_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id INTEGER NOT NULL,
    receiver_id INTEGER NOT NULL,
    offered_skill_id INTEGER NOT NULL,
    wanted_skill_id INTEGER NOT NULL,
    message TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'accepted', 'completed', 'declined', 'cancelled')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (receiver_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (offered_skill_id) REFERENCES skills (id) ON DELETE CASCADE,
    FOREIGN KEY (wanted_skill_id) REFERENCES skills (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS exchange_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exchange_request_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (exchange_request_id) REFERENCES exchange_requests (id) ON DELETE CASCADE,
    FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS session_meetups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exchange_request_id INTEGER NOT NULL UNIQUE,
    proposed_by_id INTEGER NOT NULL,
    location TEXT NOT NULL,
    meeting_time TEXT NOT NULL,
    notes TEXT DEFAULT '',
    sender_confirmed INTEGER NOT NULL DEFAULT 0,
    receiver_confirmed INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (exchange_request_id) REFERENCES exchange_requests (id) ON DELETE CASCADE,
    FOREIGN KEY (proposed_by_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS match_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sender_id INTEGER NOT NULL,
    receiver_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (receiver_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exchange_request_id INTEGER NOT NULL,
    reviewer_id INTEGER NOT NULL,
    reviewee_id INTEGER NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT DEFAULT '',
    is_flagged INTEGER NOT NULL DEFAULT 0,
    flag_reason TEXT DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (exchange_request_id) REFERENCES exchange_requests (id) ON DELETE CASCADE,
    FOREIGN KEY (reviewer_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (reviewee_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (exchange_request_id, reviewer_id)
);

CREATE TABLE IF NOT EXISTS achievements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'Certification',
    issuing_organization TEXT DEFAULT '',
    issue_date TEXT DEFAULT '',
    description TEXT DEFAULT '',
    credential_id TEXT DEFAULT '',
    credential_url TEXT DEFAULT '',
    file_path TEXT DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_offered_user ON user_offered_skills (user_id);
CREATE INDEX IF NOT EXISTS idx_wanted_user ON user_wanted_skills (user_id);
CREATE INDEX IF NOT EXISTS idx_requests_sender ON exchange_requests (sender_id);
CREATE INDEX IF NOT EXISTS idx_requests_receiver ON exchange_requests (receiver_id);
CREATE INDEX IF NOT EXISTS idx_feedback_reviewee ON feedback (reviewee_id);
CREATE INDEX IF NOT EXISTS idx_achievements_user ON achievements (user_id);
CREATE INDEX IF NOT EXISTS idx_match_messages_pair ON match_messages (sender_id, receiver_id);
"""


def get_db() -> sqlite3.Connection:
    """Return a per-request SQLite connection with row_factory and foreign keys enabled."""
    if "db" not in g:
        db_path = Path(current_app.config["DATABASE_PATH"])
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
    return g.db


def close_db(exception=None) -> None:
    """Close the per-request database connection if open."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Initialize database tables and indexes, and apply safe column migrations."""
    db = get_db()
    db.executescript(SCHEMA_SQL)
    # Safe migration for existing dev databases missing new feedback columns
    fb_cols = {
        row["name"]
        for row in db.execute("PRAGMA table_info(feedback)").fetchall()
    }
    if "is_flagged" not in fb_cols:
        db.execute("ALTER TABLE feedback ADD COLUMN is_flagged INTEGER NOT NULL DEFAULT 0")
    if "flag_reason" not in fb_cols:
        db.execute("ALTER TABLE feedback ADD COLUMN flag_reason TEXT DEFAULT ''")
    # Safe migration if existing exchange_requests table has old CHECK constraint
    er_sql_row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='exchange_requests'"
    ).fetchone()
    if er_sql_row and "'completed'" not in (er_sql_row["sql"] or ""):
        db.executescript(
            """
            PRAGMA foreign_keys = OFF;
            CREATE TABLE exchange_requests_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER NOT NULL,
                receiver_id INTEGER NOT NULL,
                offered_skill_id INTEGER NOT NULL,
                wanted_skill_id INTEGER NOT NULL,
                message TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'accepted', 'completed', 'declined', 'cancelled')),
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (sender_id) REFERENCES users (id) ON DELETE CASCADE,
                FOREIGN KEY (receiver_id) REFERENCES users (id) ON DELETE CASCADE,
                FOREIGN KEY (offered_skill_id) REFERENCES skills (id) ON DELETE CASCADE,
                FOREIGN KEY (wanted_skill_id) REFERENCES skills (id) ON DELETE CASCADE
            );
            INSERT INTO exchange_requests_new SELECT * FROM exchange_requests;
            DROP TABLE exchange_requests;
            ALTER TABLE exchange_requests_new RENAME TO exchange_requests;
            CREATE INDEX IF NOT EXISTS idx_requests_sender ON exchange_requests (sender_id);
            CREATE INDEX IF NOT EXISTS idx_requests_receiver ON exchange_requests (receiver_id);
            PRAGMA foreign_keys = ON;
            """
        )
    db.commit()
