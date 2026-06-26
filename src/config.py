"""
Centralized configuration — loads .env once and exposes all settings.

Import from any script:
    from src.config import settings

All config is loaded from .env in the project root.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Resolve project root (parent of this file's directory, i.e. parent of src/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Load .env from project root (only once)
load_dotenv(PROJECT_ROOT / ".env")


class Settings:
    """Lazy-loaded environment settings."""

    # ── Account ──
    @property
    def IG_USERNAME(self) -> str:
        return os.getenv("IG_USERNAME", "")

    @property
    def IG_PASSWORD(self) -> str:
        return os.getenv("IG_PASSWORD", "")

    @property
    def IG_VERIFICATION_CODE(self) -> str:
        return os.getenv("IG_VERIFICATION_CODE", "").strip()

    # ── Single post DM ──
    @property
    def POST_URL(self) -> str:
        return os.getenv("POST_URL", "")

    # ── Engagement ──
    @property
    def COMMENT_COUNT(self) -> int:
        return int(os.getenv("COMMENT_COUNT", "8"))

    @property
    def NUM_POSTS_TO_SCAN(self) -> int:
        return int(os.getenv("NUM_POSTS_TO_SCAN", "12"))

    @property
    def NUM_POSTS_DM(self) -> int:
        return int(os.getenv("NUM_POSTS_DM", "3"))

    @property
    def MAX_NICHE_TAGS(self) -> int:
        return int(os.getenv("MAX_NICHE_TAGS", "10"))

    @property
    def COMMENT_DELAY_MIN(self) -> int:
        return int(os.getenv("COMMENT_DELAY_MIN", "5"))

    @property
    def COMMENT_DELAY_MAX(self) -> int:
        return int(os.getenv("COMMENT_DELAY_MAX", "10"))

    # ── Follow-back ──
    @property
    def MAX_FOLLOW_BACKS(self) -> int:
        return int(os.getenv("MAX_FOLLOW_BACKS", "15"))

    @property
    def FOLLOW_BACK_DELAY_MIN(self) -> int:
        return int(os.getenv("FOLLOW_BACK_DELAY_MIN", "2"))

    @property
    def FOLLOW_BACK_DELAY_MAX(self) -> int:
        return int(os.getenv("FOLLOW_BACK_DELAY_MAX", "5"))

    @property
    def MAX_CHECK_PER_RUN(self) -> int:
        return int(os.getenv("MAX_CHECK_PER_RUN", "10"))

    # ── Notifications ──
    @property
    def NOTIFY_EMAIL_TO(self) -> str:
        return os.getenv("NOTIFY_EMAIL_TO", "")

    @property
    def NOTIFY_EMAIL_FROM(self) -> str:
        return os.getenv("NOTIFY_EMAIL_FROM", self.NOTIFY_EMAIL_TO)

    @property
    def NOTIFY_EMAIL_SMTP(self) -> str:
        return os.getenv("NOTIFY_EMAIL_SMTP", "smtp.gmail.com")

    @property
    def NOTIFY_EMAIL_PORT(self) -> int:
        return int(os.getenv("NOTIFY_EMAIL_PORT", "587"))

    @property
    def NOTIFY_EMAIL_USER(self) -> str:
        return os.getenv("NOTIFY_EMAIL_USER", self.NOTIFY_EMAIL_FROM)

    @property
    def NOTIFY_EMAIL_PASS(self) -> str:
        return os.getenv("NOTIFY_EMAIL_PASS", "")

    @property
    def NOTIFY_TELEGRAM_BOT_TOKEN(self) -> str:
        return os.getenv("NOTIFY_TELEGRAM_BOT_TOKEN", "")

    @property
    def NOTIFY_TELEGRAM_CHAT_ID(self) -> str:
        return os.getenv("NOTIFY_TELEGRAM_CHAT_ID", "")

    @property
    def NOTIFY_MIN_LEVEL(self) -> int:
        return int(os.getenv("NOTIFY_MIN_LEVEL", "30"))

    # ── Scheduling ──
    @property
    def SCHEDULE_TZ(self) -> str:
        return os.getenv("SCHEDULE_TZ", "Asia/Kolkata")

    @property
    def SCHEDULE_START_HOUR(self) -> int:
        return int(os.getenv("SCHEDULE_START_HOUR", "8"))

    @property
    def SCHEDULE_END_HOUR(self) -> int:
        return int(os.getenv("SCHEDULE_END_HOUR", "23"))

    @property
    def SCHEDULE_SKIP_CHANCE(self) -> float:
        return float(os.getenv("SCHEDULE_SKIP_CHANCE", "0.12"))

    @property
    def SCHEDULE_SESSION_JITTER(self) -> int:
        return int(os.getenv("SCHEDULE_SESSION_JITTER", "30"))

    # ── Rate limits ──
    @property
    def RATE_LIKES_PER_HOUR(self) -> int:
        return int(os.getenv("RATE_LIKES_PER_HOUR", "15"))

    @property
    def RATE_COMMENTS_PER_HOUR(self) -> int:
        return int(os.getenv("RATE_COMMENTS_PER_HOUR", "4"))

    @property
    def RATE_FOLLOWS_PER_HOUR(self) -> int:
        return int(os.getenv("RATE_FOLLOWS_PER_HOUR", "2"))

    @property
    def RATE_REPOSTS_PER_HOUR(self) -> int:
        return int(os.getenv("RATE_REPOSTS_PER_HOUR", "1"))

    @property
    def RATE_DAILY_TOTAL(self) -> int:
        return int(os.getenv("RATE_DAILY_TOTAL", "80"))

    @property
    def ACTION_BLOCK_PENALTY_HOURS(self) -> int:
        return int(os.getenv("ACTION_BLOCK_PENALTY_HOURS", "6"))


settings = Settings()
