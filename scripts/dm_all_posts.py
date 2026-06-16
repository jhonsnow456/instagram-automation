#!/usr/bin/env python3
"""Pick posts from your account → DM all likers across them."""

import logging
import random
import re
import sys

from src.config import settings
from src.db import init, save_messaged, get_all_messaged_ids
from src.login import login
from src.utils import load_skip_accounts, truncate
from src.backoff import InstaError, handle_action_block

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
    if not all([settings.IG_USERNAME, settings.IG_PASSWORD]):
        logger.error("❌ Missing config — check IG_USERNAME, IG_PASSWORD")
        return

    init()

    try:
        cl = login()
    except Exception:
        return

    user_id = cl.user_id_from_username(settings.IG_USERNAME)
    logger.info(f"👤 Account: @{settings.IG_USERNAME} (ID: {user_id})")

    num_posts = settings.NUM_POSTS_DM
    logger.info(f"⏳ Fetching last {num_posts} posts...")
    medias = cl.user_medias(user_id, amount=num_posts)
    if not medias:
        logger.error("❌ No posts found.")
        return

    logger.info(f"📸 Found {len(medias)} posts\n")

    posts = []
    for i, media in enumerate(medias, 1):
        code = media.code
        likes = getattr(media, "like_count", "?")
        caption = truncate(getattr(media, "caption_text", ""))
        url = f"https://www.instagram.com/p/{code}/"
        posts.append({"index": i, "media": media, "code": code, "url": url, "likes": likes})
        logger.info(f"  [{i:2d}] {url}")
        logger.info(f"       ❤️ {likes}  |  📝 {caption}")
        logger.info("")

    logger.info("-" * 50)
    logger.info(f"Enter post numbers to process (e.g. 1,3,5) or 'all':")
    choice = input("> ").strip().lower()

    if choice == "all":
        selected = posts
    else:
        try:
            indices = [int(x.strip()) for x in choice.split(",") if x.strip()]
            selected = [p for p in posts if p["index"] in indices]
        except ValueError:
            logger.error("❌ Invalid input. Exiting.")
            return

    if not selected:
        logger.info("❌ No posts selected. Exiting.")
        return

    logger.info(f"\n📋 Processing {len(selected)} selected post(s)\n")

    skip_list = load_skip_accounts()
    already_messaged = get_all_messaged_ids()
    logger.info(f"🚫 Skip list: {len(skip_list)} accounts")
    logger.info(f"📋 Already messaged: {len(already_messaged)} users\n")

    total_success = 0
    total_fail = 0
    total_skipped = 0

    for post in selected:
        media = post["media"]
        url = post["url"]
        logger.info(f"\n{'=' * 50}")
        logger.info(f"📸 Post: {url}")

        try:
            likers = cl.media_likers(media.id)
        except Exception as e:
            classified = InstaError(e)
            if classified.type == "action_block":
                handle_action_block(e, "fetch_likers")
            logger.error(f"❌ Could not fetch likers: {e}")
            continue

        logger.info(f"👍 {len(likers)} likers")

        to_message = [
            u for u in likers
            if str(u.pk) not in already_messaged and u.username.lower() not in skip_list
        ]
        skipped = len(likers) - len(to_message)
        logger.info(f"📤 Will message: {len(to_message)} (skipped {skipped})\n")

        if not to_message:
            logger.info("  ✅ No new users to message\n")
            total_skipped += skipped
            continue

        success = 0
        fail = 0

        for i, user in enumerate(to_message, 1):
            user_id = str(user.pk)
            username = user.username
            try:
                logger.info(f"  [{i}/{len(to_message)}] @{username} ... ")
                cl.direct_send(DM_MESSAGE, [int(user_id)])
                logger.info("✅")
                save_messaged(user_id, username)
                success += 1
            except Exception as e:
                classified = InstaError(e)
                if classified.type == "action_block":
                    handle_action_block(e, "dm")
                logger.error(f"❌ ({type(e).__name__}: {e})")
                fail += 1

            if i < len(to_message):
                delay = random.uniform(60, 180)
                mins = int(delay // 60)
                secs = int(delay % 60)
                logger.info(f"  ⏸️  Waiting {mins}m {secs}s...\n")

        total_success += success
        total_fail += fail
        total_skipped += skipped

    logger.info("\n" + "=" * 50)
    logger.info(f"🏁 ALL DONE")
    logger.info(f"   ✅ Success: {total_success}")
    logger.info(f"   ❌ Failed:  {total_fail}")
    logger.info(f"   🚫 Skipped: {total_skipped}")
    logger.info("=" * 50)


if __name__ == "__main__":
    main()
