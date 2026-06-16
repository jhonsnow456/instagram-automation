#!/usr/bin/env python3
"""
Health check — runs every 6 hours to verify the Instagram session is alive.

Does a single benign action (fetch own profile) and alerts if it fails.
Run via cron: 0 */6 * * *  cd /path/to/project && python -m scripts.health_check
"""

import logging
import sys
import time

from src.config import settings
from src.db import init, count_commented, count_liked, count_followed, count_reposted
from src.login import login
from src.backoff import InstaError
from src import notify

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def main():
    logger.info("=" * 40)
    logger.info("Health check starting")
    logger.info("=" * 40)

    try:
        cl = login()
    except Exception as e:
        notify.notify_error(
            "💀 Health check: Login failed",
            f"Could not log into Instagram.\nError: {e}"
        )
        return

    # Test 1: Fetch own profile
    try:
        user_id = cl.user_id_from_username(settings.IG_USERNAME)
        cl.user_info(user_id)
        logger.info("✅ Profile fetch OK")
    except Exception as e:
        notify.notify_error(
            "⚠️ Health check: Profile fetch failed",
            f"Could not fetch own profile.\nError: {e}"
        )
        return

    # Test 2: Fetch explore (tests read permissions)
    try:
        cl.explore_page()
        logger.info("✅ Explore page OK")
    except Exception as e:
        notify.notify_warning(
            "⚠️ Health check: Explore failed",
            f"Explore page returned an error (may be temporary).\nError: {e}"
        )

    # Test 3: Database integrity
    try:
        init()
        stats = {
            "commented": count_commented(),
            "liked": count_liked(),
            "followed": count_followed(),
            "reposted": count_reposted(),
        }
        logger.info(f"📊 DB stats: {stats}")
    except Exception as e:
        notify.notify_warning(
            "⚠️ Health check: Database issue",
            f"Database query failed.\nError: {e}"
        )

    # Test 4: Check session file age
    try:
        import os
        from src.utils import SESSION_FILE
        if os.path.exists(SESSION_FILE):
            age_hours = (time.time() - os.path.getmtime(SESSION_FILE)) / 3600
            if age_hours > 72:
                notify.notify_warning(
                    "🔄 Session aging",
                    f"Session file is {age_hours:.0f} hours old (>72h). "
                    f"May need re-login soon."
                )
            else:
                logger.info(f"✅ Session fresh ({age_hours:.0f}h old)")
    except Exception:
        pass

    notify.notify_info("✅ Health check passed", "All systems operational.")


if __name__ == "__main__":
    main()
