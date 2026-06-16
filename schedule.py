"""
Timezone guard and stochastic scheduling.

Ensures scripts only run during realistic human hours and adds
randomness to session timing so patterns can't be detected.

Configure in .env:
  SCHEDULE_TZ=Asia/Kolkata
  SCHEDULE_START_HOUR=8      # earliest action time
  SCHEDULE_END_HOUR=23       # latest action time
  SCHEDULE_SKIP_CHANCE=0.12  # 12% chance to skip any given day entirely
  SCHEDULE_SESSION_JITTER=30  # ±30 min random jitter on session start
"""

import os
import random
import time
import logging
from datetime import datetime

try:
    import zoneinfo
    ZoneInfo = zoneinfo.ZoneInfo
except ImportError:
    # Python < 3.9 fallback
    from backports.zoneinfo import ZoneInfo  # type: ignore

from notify import notify_info

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

TZ_NAME = os.getenv("SCHEDULE_TZ", "Asia/Kolkata")
START_HOUR = int(os.getenv("SCHEDULE_START_HOUR", "8"))
END_HOUR = int(os.getenv("SCHEDULE_END_HOUR", "23"))
SKIP_CHANCE = float(os.getenv("SCHEDULE_SKIP_CHANCE", "0.12"))
SESSION_JITTER_MINUTES = int(os.getenv("SCHEDULE_SESSION_JITTER", "30"))


def get_local_time() -> datetime:
    """Get current time in the configured timezone."""
    tz = ZoneInfo(TZ_NAME)
    return datetime.now(tz)


def is_within_hours() -> bool:
    """Check if current time is within the allowed window."""
    now = get_local_time()
    hour = now.hour + now.minute / 60.0
    return START_HOUR <= hour < END_HOUR


def should_skip_today() -> bool:
    """Randomly decide whether to skip today entirely (mimics human inconsistency)."""
    should_skip = random.random() < SKIP_CHANCE
    if should_skip:
        notify_info(
            "🎲 Skipping today",
            f"Random skip triggered ({SKIP_CHANCE:.0%} chance). "
            f"No actions will be taken today. This mimics human inconsistency."
        )
        logger.info("Random skip: no actions today")
    return should_skip


def apply_session_jitter() -> float:
    """Return a jitter offset in seconds to delay session start."""
    jitter = random.uniform(-SESSION_JITTER_MINUTES, SESSION_JITTER_MINUTES) * 60
    if jitter > 0:
        mins = int(jitter // 60)
        logger.info(f"Session jitter: delaying {mins}m")
        time.sleep(jitter)
    return jitter


def wait_for_window(timeout_minutes: int = 60) -> bool:
    """Wait until we're within the allowed hours. Returns True if window opened, False if timed out."""
    if is_within_hours():
        return True

    now = get_local_time()
    if now.hour >= END_HOUR:
        # Tomorrow's start hour
        tomorrow_start = now.replace(hour=START_HOUR, minute=0, second=0, microsecond=0)
        tomorrow_start = tomorrow_start.replace(day=now.day + 1)
    else:
        # Today's start hour
        tomorrow_start = now.replace(hour=START_HOUR, minute=0, second=0, microsecond=0)

    wait_secs = (tomorrow_start - now).total_seconds()
    timeout_secs = timeout_minutes * 60

    if wait_secs > timeout_secs:
        logger.warning(
            f"Not within hours ({now.strftime('%H:%M')} {TZ_NAME}). "
            f"Next window in {wait_secs / 3600:.1f}h — timeout is {timeout_minutes}m. "
            f"Skipping."
        )
        return False

    mins = int(wait_secs // 60)
    logger.info(f"Outside hours. Waiting {mins}m for {START_HOUR}:00 {TZ_NAME}...")
    time.sleep(wait_secs)
    return True


def status_line() -> str:
    """Return a human-readable status string."""
    now = get_local_time()
    within = is_within_hours()
    skip = should_skip_today()
    status = "✅" if (within and not skip) else "⏸️"
    return (
        f"{status} {now.strftime('%H:%M')} {TZ_NAME} | "
        f"Window: {START_HOUR}:00–{END_HOUR}:00 | "
        f"Active: {within} | Skip today: {skip}"
    )
