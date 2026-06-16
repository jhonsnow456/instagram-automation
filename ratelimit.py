"""
Dynamic rate limiter for Instagram actions.

Tracks actions per rolling window and enforces safe hourly/daily limits.
When limits are approached, automatically increases delays between actions.

Default safe limits (per hour):
  - Likes:      15
  - Comments:    4
  - Follows:     2
  - Reposts:     1

Configure in .env:
  RATE_LIKES_PER_HOUR=15
  RATE_COMMENTS_PER_HOUR=4
  RATE_FOLLOWS_PER_HOUR=2
  RATE_REPOSTS_PER_HOUR=1
  RATE_DAILY_TOTAL=80       # total actions per day
  RATE_COOLDOWN_FACTOR=2.0  # multiplier for delays when approaching limits
"""

import os
import time
import logging
from collections import defaultdict

from notify import notify_warning, notify_error

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

HOURLY_LIMITS = {
    "like": int(os.getenv("RATE_LIKES_PER_HOUR", "15")),
    "comment": int(os.getenv("RATE_COMMENTS_PER_HOUR", "4")),
    "follow": int(os.getenv("RATE_FOLLOWS_PER_HOUR", "2")),
    "repost": int(os.getenv("RATE_REPOSTS_PER_HOUR", "1")),
}

DAILY_TOTAL_LIMIT = int(os.getenv("RATE_DAILY_TOTAL", "80"))
COOLDOWN_FACTOR = float(os.getenv("RATE_COOLDOWN_FACTOR", "2.0"))


# ---------------------------------------------------------------------------
# Rate limiter state
# ---------------------------------------------------------------------------

class RateLimiter:
    """Tracks action counts in rolling windows."""

    def __init__(self):
        self._hourly_events: dict[str, list[float]] = defaultdict(list)
        self._daily_count = 0
        self._daily_reset = self._next_day_boundary()

    @staticmethod
    def _next_day_boundary() -> float:
        """Return the Unix timestamp of the next midnight."""
        now = time.time()
        return now + (86400 - (now % 86400))

    def _reset_daily_if_needed(self):
        if time.time() >= self._daily_reset:
            self._daily_count = 0
            self._daily_reset = self._next_day_boundary()

    def _clean_old(self, action_type: str):
        """Remove events older than 1 hour."""
        cutoff = time.time() - 3600
        self._hourly_events[action_type] = [
            t for t in self._hourly_events[action_type] if t > cutoff
        ]

    def record(self, action_type: str):
        """Record that an action was performed."""
        self._reset_daily_if_needed()
        self._clean_old(action_type)
        self._hourly_events[action_type].append(time.time())
        self._daily_count += 1

    def hourly_count(self, action_type: str) -> int:
        self._clean_old(action_type)
        return len(self._hourly_events[action_type])

    def daily_count(self) -> int:
        self._reset_daily_if_needed()
        return self._daily_count

    def can_act(self, action_type: str) -> tuple[bool, str]:
        """Check if an action is allowed. Returns (allowed, reason)."""
        self._reset_daily_if_needed()
        self._clean_old(action_type)

        limit = HOURLY_LIMITS.get(action_type, 10)
        hourly = len(self._hourly_events[action_type])

        if hourly >= limit:
            return False, f"Hourly limit for {action_type}: {hourly}/{limit}"

        if self._daily_count >= DAILY_TOTAL_LIMIT:
            return False, f"Daily total limit reached: {self._daily_count}/{DAILY_TOTAL_LIMIT}"

        if hourly >= limit * 0.8:
            return True, f"Approaching limit: {hourly}/{limit} — use longer delays"

        return True, "ok"

    def recommended_delay(self, action_type: str, base_delay: float) -> float:
        """Return a delay multiplier based on current rate usage."""
        self._clean_old(action_type)
        limit = HOURLY_LIMITS.get(action_type, 10)
        hourly = len(self._hourly_events[action_type])

        if hourly >= limit * 0.8:
            multiplier = COOLDOWN_FACTOR * (1 + (hourly / limit))
            logger.warning(
                f"Rate cooling: {action_type} at {hourly}/{limit}/hr — "
                f"delay multiplier {multiplier:.1f}x"
            )
            return base_delay * multiplier

        if hourly >= limit * 0.6:
            return base_delay * 1.3

        return base_delay

    def status(self) -> dict:
        """Return current rate limit status."""
        self._reset_daily_if_needed()
        result = {"daily": f"{self._daily_count}/{DAILY_TOTAL_LIMIT}"}
        for action_type, limit in HOURLY_LIMITS.items():
            count = self.hourly_count(action_type)
            result[action_type] = f"{count}/{limit}/hr"
        return result


# Module-level singleton
limiter = RateLimiter()


def check_rate(action_type: str) -> bool:
    """Check if an action is allowed. Returns False if rate limited."""
    allowed, reason = limiter.can_act(action_type)
    if not allowed:
        logger.warning(f"Rate limited: {reason}")
        return False
    if "Approaching" in reason:
        notify_warning("⚠️ Rate approaching limit", reason)
    return True


def record_action(action_type: str):
    """Record an action after it succeeds."""
    limiter.record(action_type)
