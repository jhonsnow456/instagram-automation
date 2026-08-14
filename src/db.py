import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from src.utils import DB_FILE

DB_PATH = Path(DB_FILE)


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

            CREATE TABLE IF NOT EXISTS follow_backs (
                user_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                followed_at REAL NOT NULL,
                check_after REAL NOT NULL,
                unfollowed INTEGER DEFAULT 0,
                unfollowed_at REAL
            );

            CREATE TABLE IF NOT EXISTS followup_attempts (
                user_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                attempt_count INTEGER DEFAULT 0,
                last_attempt_at REAL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS reposted_posts (
                media_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                reposted_media_id TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)


# --- Generic helpers (table/column names are internal, never user input) ---

def _exists(table: str, key_col: str, key: str) -> bool:
    with _connect() as conn:
        row = conn.execute(
            f"SELECT 1 FROM {table} WHERE {key_col} = ?", (str(key),)
        ).fetchone()
        return row is not None


def _count(table: str, where: str = "", params: tuple = ()) -> int:
    with _connect() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table} {where}", params).fetchone()[0]


def _insert_ignore(table: str, columns: tuple, values: tuple):
    cols = ", ".join(columns)
    placeholders = ", ".join("?" for _ in columns)
    with _connect() as conn:
        conn.execute(
            f"INSERT OR IGNORE INTO {table} ({cols}) VALUES ({placeholders})",
            values,
        )


def _get_all(table: str, order_by: str = "") -> list:
    with _connect() as conn:
        rows = conn.execute(f"SELECT * FROM {table} {order_by}").fetchall()
        return [dict(r) for r in rows]


def _update(table: str, set_sql: str, params: tuple):
    with _connect() as conn:
        conn.execute(f"UPDATE {table} SET {set_sql}", params)


# --- Commented posts ---

def has_commented(media_id: str) -> bool:
    return _exists("commented_posts", "media_id", media_id)


def save_commented(media_id: str, username: str):
    _insert_ignore("commented_posts", ("media_id", "username"), (str(media_id), username))


def count_commented() -> int:
    return _count("commented_posts")


# --- Liked posts ---

def has_liked(media_id: str) -> bool:
    return _exists("liked_posts", "media_id", media_id)


def save_liked(media_id: str, username: str):
    _insert_ignore("liked_posts", ("media_id", "username"), (str(media_id), username))


def count_liked() -> int:
    return _count("liked_posts")


# --- Followed users (engagement follows from auto_engage) ---

def save_followed(user_id: str, username: str, check_after: float):
    _insert_ignore(
        "followed_users",
        ("user_id", "username", "followed_at", "check_after"),
        (str(user_id), username, time.time(), check_after),
    )


def count_followed() -> int:
    return _count("followed_users", "WHERE unfollowed = 0")


# --- Messaged users (for dm_likers.py / dm_all_posts.py / followup.py) ---

def has_messaged(user_id: str) -> bool:
    return _exists("messaged_users", "user_id", user_id)


def save_messaged(user_id: str, username: str):
    _insert_ignore("messaged_users", ("user_id", "username"), (str(user_id), username))


def count_messaged() -> int:
    return _count("messaged_users")


def get_all_messaged_ids() -> set:
    """Get all messaged user IDs as a set (for fast lookups)."""
    with _connect() as conn:
        rows = conn.execute("SELECT user_id FROM messaged_users").fetchall()
        return set(str(r[0]) for r in rows)


def get_all_messaged() -> list:
    """Get all messaged users joined with follow-up attempt info.

    Returns dicts with user_id, username, attempt_count, last_attempt_at.
    Used by followup.py to decide who to send follow-up DMs to.
    """
    with _connect() as conn:
        rows = conn.execute(
            """SELECT m.user_id, m.username,
                      COALESCE(f.attempt_count, 0) AS attempt_count,
                      COALESCE(f.last_attempt_at, 0) AS last_attempt_at
               FROM messaged_users m
               LEFT JOIN followup_attempts f ON f.user_id = m.user_id
               ORDER BY m.created_at DESC"""
        ).fetchall()
        return [dict(r) for r in rows]


# --- Follow-back tracking ---

def save_follow_back(user_id: str, username: str):
    """Record that we followed a follower back."""
    _insert_ignore(
        "follow_backs",
        ("user_id", "username", "followed_at", "check_after"),
        (str(user_id), username, time.time(), time.time() + 3 * 86400),
    )


def get_all_follow_backs() -> list:
    """Get all follow-back records."""
    return _get_all("follow_backs", "ORDER BY followed_at DESC")


def mark_follow_back_unfollowed(user_id: str):
    """Mark a follow-back as unfollowed (they unfollowed us)."""
    _update("follow_backs", "unfollowed = 1, unfollowed_at = ?", (time.time(), str(user_id)))


def update_follow_back_check(user_id: str, check_after: float):
    """Update the next check time for a follow-back."""
    _update("follow_backs", "check_after = ?", (check_after, str(user_id)))


def count_follow_backs() -> int:
    return _count("follow_backs", "WHERE unfollowed = 0")


# --- Follow-up attempts ---

def get_followup_attempt(user_id: str) -> dict:
    """Get follow-up attempt info for a user."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM followup_attempts WHERE user_id = ?", (str(user_id),)
        ).fetchone()
        if row:
            return dict(row)
        return {"user_id": str(user_id), "attempt_count": 0, "last_attempt_at": 0}


def record_followup(user_id: str, username: str):
    """Increment follow-up attempt count."""
    with _connect() as conn:
        conn.execute(
            """INSERT INTO followup_attempts (user_id, username, attempt_count, last_attempt_at)
               VALUES (?, ?, 1, ?)
               ON CONFLICT(user_id) DO UPDATE SET
                   attempt_count = attempt_count + 1,
                   last_attempt_at = excluded.last_attempt_at""",
            (str(user_id), username, time.time()),
        )


# --- Reposted posts ---

def has_reposted(media_id: str) -> bool:
    return _exists("reposted_posts", "media_id", media_id)


def save_reposted(original_media_id: str, username: str, reposted_media_id: str = ""):
    _insert_ignore(
        "reposted_posts",
        ("media_id", "username", "reposted_media_id"),
        (str(original_media_id), username, reposted_media_id),
    )


def count_reposted() -> int:
    return _count("reposted_posts")

