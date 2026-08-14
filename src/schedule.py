"""
Timezone guard and stochastic scheduling.

Ensures scripts only run during realistic human hours and adds
randomness to session timing so patterns can't be detected.

Configure in .env (via src.config).
"""

import random
import logging
from datetime import datetime

try:
    import zoneinfo
    ZoneInfo = zoneinfo.ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore

from src.notify import notify_info
from src.config import settings

logger = logging.getLogger(__name__)


def get_local_time() -> datetime:
    """Get current time in the configured timezone."""
    tz = ZoneInfo(settings.SCHEDULE_TZ)
    return datetime.now(tz)


def is_within_hours() -> bool:
    """Check if current time is within the allowed window."""
    now = get_local_time()
    hour = now.hour + now.minute / 60.0
    return settings.SCHEDULE_START_HOUR <= hour < settings.SCHEDULE_END_HOUR


def should_skip_today() -> bool:
    """Randomly decide whether to skip today entirely (mimics human inconsistency)."""
    should_skip = random.random() < settings.SCHEDULE_SKIP_CHANCE
    if should_skip:
        notify_info(
            "🎲 Skipping today",
            f"Random skip triggered ({settings.SCHEDULE_SKIP_CHANCE:.0%} chance). "
            f"No actions will be taken today. This mimics human inconsistency."
        )
        logger.info("Random skip: no actions today")
    return should_skip
