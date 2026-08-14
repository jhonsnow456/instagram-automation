#!/usr/bin/env python3
"""Send follow-up DMs to users who liked but haven't followed back (after 30 days, max 3 attempts)."""

import logging
import random
import time

from src.config import settings
from src.db import init, get_all_messaged, get_followup_attempt, record_followup
from src.login import login
from src.utils import setup_logging
from src.backoff import InstaError, handle_action_block

FOLLOWUP_MESSAGES = [
    "Hey! 👋 Just checking in — thanks again for liking the post. Agar food content pasand aata hai toh connect kar lena, naye gems aate rehte hain 🍛",
    "Hey! Noticed you liked our post but didn't get a chance to follow yet — no pressure at all! Just wanted to say thanks for the love 🙏✨",
    "Last follow-up from my side! 🙏 Agar content dekh ke pasand aaya ho toh connect kar lena — nahi toh no worries, thanks for the support ✨",
]

MAX_FOLLOWUP_ATTEMPTS = 3
FOLLOWUP_DELAY_DAYS = 30

setup_logging()
logger = logging.getLogger(__name__)


def has_followed_back(cl, user_id: str, my_user_id: int) -> bool:
    """Check if a user is following our account."""
    try:
        their_following = cl.user_following(user_id, amount=200)
        return any(f.pk == my_user_id for f in their_following)
    except Exception:
        return False


def main():
    if not all([settings.IG_USERNAME, settings.IG_PASSWORD]):
        logger.error("❌ Missing config — check IG_USERNAME, IG_PASSWORD")
        return

    init()

    try:
        cl = login()
    except Exception:
        return

    my_user_id = cl.user_id_from_username(settings.IG_USERNAME)

    all_messaged = get_all_messaged()
    if not all_messaged:
        logger.info("✅ No messaged users to follow up with.")
        return

    logger.info(f"📋 Total messaged users: {len(all_messaged)}")

    now = time.time()
    thirty_days = FOLLOWUP_DELAY_DAYS * 86400

    to_followup = []
    already_following = 0
    maxed_out = 0
    not_due_yet = 0

    for entry in all_messaged:
        user_id = entry.get("user_id")
        username = entry.get("username", "")

        if not user_id:
            continue

        logger.info(f"  🔍 Checking @{username}... ")
        if has_followed_back(cl, user_id, my_user_id):
            logger.info("✅ following back")
            already_following += 1
            continue
        logger.info("❌ not following")

        attempt_info = get_followup_attempt(user_id)
        current_attempts = attempt_info.get("attempt_count", 0)

        if current_attempts >= MAX_FOLLOWUP_ATTEMPTS:
            logger.info(f"     ⏭️  Max attempts ({MAX_FOLLOWUP_ATTEMPTS}) reached — skipping")
            maxed_out += 1
            continue

        last_attempt_at = attempt_info.get("last_attempt_at", 0)
        if last_attempt_at > 0:
            time_since = now - last_attempt_at
            if time_since < thirty_days:
                days_left = int((thirty_days - time_since) / 86400)
                logger.info(f"     ⏳ Not due yet — {days_left} days remaining")
                not_due_yet += 1
                continue

        to_followup.append({
            "user_id": user_id,
            "username": username,
            "attempts": current_attempts,
        })

    logger.info(f"\n📊 Summary:")
    logger.info(f"   ✅ Already following: {already_following}")
    logger.info(f"   ⏭️  Max attempts reached: {maxed_out}")
    logger.info(f"   ⏳ Not due yet: {not_due_yet}")
    logger.info(f"   📤 Ready for follow-up: {len(to_followup)}")

    if not to_followup:
        logger.info("\n✅ No follow-ups needed right now.")
        return

    logger.info(f"\n📨 Sending follow-ups...\n")
    success = 0
    fail = 0

    for i, user in enumerate(to_followup, 1):
        user_id = user["user_id"]
        username = user["username"]
        attempt_num = user["attempts"] + 1
        message = FOLLOWUP_MESSAGES[min(attempt_num - 1, len(FOLLOWUP_MESSAGES) - 1)]

        try:
            logger.info(f"[{i}/{len(to_followup)}] Follow-up #{attempt_num} to @{username} ... ")
            cl.direct_send(message, [int(user_id)])
            logger.info("✅")

            record_followup(user_id, username)
            success += 1
        except Exception as e:
            classified = InstaError(e)
            if classified.type == "action_block":
                handle_action_block(e, "followup_dm")
            logger.error(f"❌ ({type(e).__name__}: {e})")
            fail += 1

        if i < len(to_followup):
            delay = random.uniform(30, 90)
            mins = int(delay // 60)
            secs = int(delay % 60)
            logger.info(f"  ⏸️  Waiting {mins}m {secs}s...\n")

    logger.info("\n" + "=" * 50)
    logger.info(f"🏁 Follow-up Done!")
    logger.info(f"   ✅ Sent: {success}")
    logger.info(f"   ❌ Failed: {fail}")
    logger.info("=" * 50)


if __name__ == "__main__":
    main()
