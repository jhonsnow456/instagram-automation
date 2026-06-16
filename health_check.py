#!/usr/bin/env python3
"""
Health check — runs every 6 hours to verify the Instagram session is alive.

Does a single benign action (fetch own profile) and alerts if it fails.
Run via cron: 0 */6 * * *  cd /path/to/project && ./health_check.py
"""

import os
import sys
import logging
import time

from dotenv import load_dotenv
from instagrapi import Client

import db
import notify
from backoff import InstaError

load_dotenv()

IG_USERNAME = os.getenv("IG_USERNAME")
IG_PASSWORD = os.getenv("IG_PASSWORD")
IG_VERIFICATION_CODE = os.getenv("IG_VERIFICATION_CODE", "").strip()
SESSION_FILE = "session.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def login() -> Client:
    """Log into Instagram, reusing session if possible."""
    cl = Client()

    if os.path.exists(SESSION_FILE):
        cl.load_settings(SESSION_FILE)
        try:
            cl.get_timeline_feed()
            logger.info("✅ Session is alive")
            return cl
        except Exception as e:
            classified = InstaError(e)
            if classified.is_fatal():
                notify.notify_error(
                    "🔐 Session invalid",
                    f"Health check: session expired or challenge required.\nError: {e}"
                )
            os.remove(SESSION_FILE)

    if not all([IG_USERNAME, IG_PASSWORD]):
        notify.notify_error(
            "🔐 Login failed",
            "Health check: no credentials and no valid session."
        )
        sys.exit(1)

    logger.info("Logging in fresh...")
    verification_code = IG_VERIFICATION_CODE or ""
    cl.login(IG_USERNAME, IG_PASSWORD, verification_code=verification_code)
    cl.dump_settings(SESSION_FILE)
    logger.info("✅ Fresh login successful")
    return cl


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
        user_id = cl.user_id_from_username(IG_USERNAME)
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
        db.init()
        stats = {
            "commented": db.count_commented(),
            "liked": db.count_liked(),
            "followed": db.count_followed(),
            "reposted": db.count_reposted(),
        }
        logger.info(f"📊 DB stats: {stats}")
    except Exception as e:
        notify.notify_warning(
            "⚠️ Health check: Database issue",
            f"Database query failed.\nError: {e}"
        )

    # Test 4: Check session file age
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

    notify.notify_info(
        "✅ Health check passed",
        "All systems operational."
    )


if __name__ == "__main__":
    main()
