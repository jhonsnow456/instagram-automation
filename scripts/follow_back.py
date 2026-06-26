#!/usr/bin/env python3
"""Auto follow-back new followers → unfollow if they leave within 3 days."""

import logging
import random
import sys
import time

from src.config import settings
from src.db import init, save_follow_back, get_all_follow_backs
from src.db import mark_follow_back_unfollowed, update_follow_back_check
from src.login import login
from src.utils import load_protected_brands
from src.backoff import InstaError, handle_action_block

UNFOLLOW_UNFOLLOWERS_DAYS = 3

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)


def get_followers_set(cl) -> dict:
    """Get all followers as {user_id: username}."""
    logger.info("📥 Fetching your followers...")
    followers = cl.user_followers(cl.user_id_from_username(settings.IG_USERNAME), amount=0)
    return {str(uid): info.username for uid, info in followers.items()}


def get_following_set(cl) -> dict:
    """Get all users you're following as {user_id: username}."""
    logger.info("📤 Fetching who you follow...")
    following = cl.user_following(cl.user_id_from_username(settings.IG_USERNAME), amount=0)
    return {str(uid): info.username for uid, info in following.items()}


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

    followers = get_followers_set(cl)
    following = get_following_set(cl)

    logger.info(f"\n📊 You have {len(followers)} followers, following {len(following)} accounts")

    to_follow_back = {
        uid: uname for uid, uname in followers.items()
        if uid not in following
    }

    logger.info(f"👥 {len(to_follow_back)} followers not followed back yet")

    followed_back = 0
    if to_follow_back:
        max_fb = settings.MAX_FOLLOW_BACKS
        logger.info(f"\n🤝 Following back (max {max_fb})...\n")
        follow_list = list(to_follow_back.items())[:max_fb]

        for i, (uid, uname) in enumerate(follow_list, 1):
            try:
                logger.info(f"[{i}/{len(follow_list)}] Following back @{uname} ... ")
                cl.user_follow(uid)
                save_follow_back(uid, uname)
                followed_back += 1
                logger.info("✅")
            except Exception as e:
                classified = InstaError(e)
                if classified.type == "action_block":
                    handle_action_block(e, "follow_back")
                logger.error(f"❌ ({e})")

            if i < len(follow_list):
                delay = random.uniform(
                    settings.FOLLOW_BACK_DELAY_MIN * 60,
                    settings.FOLLOW_BACK_DELAY_MAX * 60,
                )
                mins = int(delay // 60)
                secs = int(delay % 60)
                logger.info(f"  ⏸️  Waiting {mins}m {secs}s...\n")

    logger.info(f"\n🔍 Checking {settings.MAX_CHECK_PER_RUN} followed-back users for unfollows...")
    follow_backs = get_all_follow_backs()
    now = time.time()
    protected = load_protected_brands()

    unfollowed_count = 0
    still_following = 0
    not_time_yet = 0

    for entry in follow_backs[:settings.MAX_CHECK_PER_RUN]:
        uid = entry.get("user_id", "")
        uname = entry.get("username", "")
        check_after = entry.get("check_after", 0)

        if entry.get("unfollowed"):
            continue

        if check_after > now:
            not_time_yet += 1
            continue

        if uname.lower() in protected:
            update_follow_back_check(uid, now + 7 * 86400)
            logger.info(f"  🛡️  @{uname} is protected → skipping")
            continue

        logger.info(f"  🔍 Checking @{uname}... ")
        try:
            is_still_follower = uid in followers

            if not is_still_follower:
                logger.info("unfollowed us → unfollowing back... ")
                try:
                    cl.user_unfollow(uid)
                    mark_follow_back_unfollowed(uid)
                    unfollowed_count += 1
                    logger.info("done")
                except Exception as e:
                    classified = InstaError(e)
                    if classified.type == "action_block":
                        handle_action_block(e, "unfollow")
                    logger.error(f"error ({e})")
            else:
                new_check = now + random.uniform(24, 48) * 3600
                update_follow_back_check(uid, new_check)
                still_following += 1
                logger.info("✅ still following")
        except Exception as e:
            logger.error(f"error ({e})")

    logger.info("\n" + "=" * 50)
    logger.info(f"🏁 Follow-back check complete!")
    logger.info(f"   🤝 Followed back: {followed_back}")
    logger.info(f"   🔻 Unfollowed (they left): {unfollowed_count}")
    logger.info(f"   ✅ Still following: {still_following}")
    logger.info(f"   ⏳ Not due yet: {not_time_yet}")
    logger.info("=" * 50)


if __name__ == "__main__":
    main()
