import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "instagram.db"


@contextmanager
def _connect():
    """Get a database connection with row factory."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init():
    """Create tables if they don't exist."""
    with _connect() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS commented_posts (
                media_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS liked_posts (
                media_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS followed_users (
                user_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                followed_at REAL NOT NULL,
                check_after REAL NOT NULL,
                unfollowed INTEGER DEFAULT 0,
                unfollowed_at REAL
            );

            CREATE TABLE IF NOT EXISTS messaged_users (
                user_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)


# --- Commented posts ---

def has_commented(media_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM commented_posts WHERE media_id = ?", (str(media_id),)
        ).fetchone()
        return row is not None


def save_commented(media_id: str, username: str):
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO commented_posts (media_id, username) VALUES (?, ?)",
            (str(media_id), username),
        )


def count_commented() -> int:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM commented_posts").fetchone()[0]


# --- Liked posts ---

def has_liked(media_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM liked_posts WHERE media_id = ?", (str(media_id),)
        ).fetchone()
        return row is not None


def save_liked(media_id: str, username: str):
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO liked_posts (media_id, username) VALUES (?, ?)",
            (str(media_id), username),
        )


def count_liked() -> int:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM liked_posts").fetchone()[0]


# --- Followed users ---

def get_all_followed() -> list:
    """Return list of dicts for all followed users."""
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM followed_users").fetchall()
        return [dict(r) for r in rows]


def save_followed(user_id: str, username: str, check_after: float):
    with _connect() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO followed_users
               (user_id, username, followed_at, check_after)
               VALUES (?, ?, ?, ?)""",
            (str(user_id), username, time.time(), check_after),
        )


def mark_unfollowed(user_id: str):
    """Mark a user as unfollowed."""
    with _connect() as conn:
        conn.execute(
            "UPDATE followed_users SET unfollowed = 1, unfollowed_at = ? WHERE user_id = ?",
            (time.time(), str(user_id)),
        )


def update_check_after(user_id: str, check_after: float):
    with _connect() as conn:
        conn.execute(
            "UPDATE followed_users SET check_after = ? WHERE user_id = ?",
            (check_after, str(user_id)),
        )


def count_followed() -> int:
    with _connect() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM followed_users WHERE unfollowed = 0"
        ).fetchone()[0]


# --- Messaged users (for dm_likers.py / dm_all_posts.py) ---

def has_messaged(user_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM messaged_users WHERE user_id = ?", (str(user_id),)
        ).fetchone()
        return row is not None


def save_messaged(user_id: str, username: str):
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO messaged_users (user_id, username) VALUES (?, ?)",
            (str(user_id), username),
        )


def count_messaged() -> int:
    with _connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM messaged_users").fetchone()[0]
