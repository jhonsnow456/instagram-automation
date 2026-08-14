#!/usr/bin/env python3
"""DM everyone who liked a specific post."""

import logging

from src.config import settings
from src.db import init, count_messaged, get_all_messaged_ids
from src.dms import DM_MESSAGE, send_dms
from src.login import login
from src.utils import get_shortcode_from_url, load_skip_accounts, setup_logging
from src.backoff import InstaError, handle_action_block

setup_logging()
logger = logging.getLogger(__name__)


def main():
    if not all([settings.IG_USERNAME, settings.IG_PASSWORD, settings.POST_URL]):
        logger.error("❌ Missing config — check IG_USERNAME, IG_PASSWORD, POST_URL")
        return

    logger.info(f"📸 Target post: {settings.POST_URL}")
    logger.info(f"💬 DM message preview: {DM_MESSAGE[:80]}...")
    logger.info("")

    init()

    try:
        cl = login()
    except Exception:
        return

    try:
        media_pk = cl.media_pk_from_code(get_shortcode_from_url(settings.POST_URL))
        logger.info(f"🔍 Media PK: {media_pk}")
    except Exception as e:
        logger.error(f"❌ Could not get media info: {e}")
        return

    logger.info("⏳ Fetching likers (this may take a moment)...")
    try:
        likers = cl.media_likers(media_pk)
    except Exception as e:
        classified = InstaError(e)
        if classified.type == "action_block":
            handle_action_block(e, "fetch_likers")
        logger.error(f"❌ Could not fetch likers: {e}")
        return

    total = len(likers)
    logger.info(f"👍 Found {total} users who liked this post")

    if total == 0:
        logger.info("No likers found. Exiting.")
        return

    messaged_count = count_messaged()
    logger.info(f"📋 Already messaged: {messaged_count} users")

    skip_list = load_skip_accounts()
    if skip_list:
        logger.info(f"🚫 Skip list: {len(skip_list)} accounts blocked")

    already_messaged = get_all_messaged_ids()
    to_message = [
        u for u in likers
        if str(u.pk) not in already_messaged and u.username.lower() not in skip_list
    ]
    logger.info(f"📤 Will message: {len(to_message)} users\n")

    if not to_message:
        logger.info("✅ Everyone has already been messaged. Nothing to do.")
        return

    skipped_count = len(likers) - len(to_message)
    success_count, fail_count, _ = send_dms(cl, to_message, skip_set=skip_list, already_messaged=already_messaged)

    logger.info("\n" + "=" * 50)
    logger.info(f"🏁 Done! Success: {success_count}, Failed: {fail_count}, Skipped: {skipped_count}")
    logger.info("=" * 50)


if __name__ == "__main__":
    main()
