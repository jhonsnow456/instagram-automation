#!/usr/bin/env python3
"""DM everyone who liked a specific post."""

import logging
import random
import sys

from src.config import settings
from src.db import init, has_messaged, save_messaged, count_messaged
from src.login import login
from src.utils import get_shortcode_from_url, load_skip_accounts
from src.backoff import InstaError, handle_action_block, handle_challenge

DM_MESSAGE = (
    "Hey! 👋 Thanks so much for liking the post, means a lot at this stage 🙏\n"
    "\n"
    "Main local food spots explore karke unke posts apne page pe feature karta hoon — "
    "agar yeh type ka content pasand hai toh follow zaroor karna, "
    "har hafte naye hidden gems milte rehte hain 🍛\n"
    "\n"
    "Aur agar aapka koi favorite spot hai jo cover karna chahiye, wo zaroor batana 😄"
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def main():
    if not all([settings.IG_USERNAME, settings.IG_PASSWORD, settings.POST_URL, DM_MESSAGE]):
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
        shortcode = get_shortcode_from_url(settings.POST_URL)
        media_id = cl.media_id(cl.media_pk_from_code(shortcode))
        logger.info(f"🔍 Media ID: {media_id}")
    except Exception as e:
        logger.error(f"❌ Could not get media info: {e}")
        return

    logger.info("⏳ Fetching likers (this may take a moment)...")
    try:
        likers = cl.media_likers(media_id)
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

    to_message = [
        u for u in likers
        if not has_messaged(str(u.pk)) and u.username.lower() not in skip_list
    ]
    logger.info(f"📤 Will message: {len(to_message)} users\n")

    if not to_message:
        logger.info("✅ Everyone has already been messaged. Nothing to do.")
        return

    skipped_count = len([u for u in likers if u.username.lower() in skip_list])

    success_count = 0
    fail_count = 0

    for i, user in enumerate(to_message, 1):
        user_id = str(user.pk)
        username = user.username
        try:
            logger.info(f"[{i}/{len(to_message)}] Sending DM to @{username} ... ")
            cl.direct_send(DM_MESSAGE, [int(user_id)])
            logger.info("✅")
            save_messaged(user_id, username)
            success_count += 1
        except Exception as e:
            classified = InstaError(e)
            if classified.type == "action_block":
                handle_action_block(e, "dm")
            logger.error(f"❌ ({type(e).__name__}: {e})")
            fail_count += 1

        if i < len(to_message):
            delay = random.uniform(30, 90)
            mins = int(delay // 60)
            secs = int(delay % 60)
            logger.info(f"⏸️  Waiting {mins}m {secs}s before next DM...\n")

    logger.info("\n" + "=" * 50)
    logger.info(f"🏁 Done! Success: {success_count}, Failed: {fail_count}, Skipped: {skipped_count}")
    logger.info("=" * 50)


if __name__ == "__main__":
    main()
