"""
Shared DM logic for dm_likers.py / dm_all_posts.py / followup.py.

Provides the standard DM message and a send_dms() helper that handles
dedup (messaged_users DB + skip list), per-send delays, and error
classification — so scripts don't duplicate this logic.
"""

import logging
import random
import time

from src.db import get_all_messaged_ids, save_messaged
from src.utils import load_skip_accounts
from src.backoff import InstaError, handle_action_block

logger = logging.getLogger(__name__)

DM_MESSAGE = (
    "Hey! 👋 Thanks so much for liking the post, means a lot at this stage 🙏\n"
    "\n"
    "Main local food spots explore karke unke posts apne page pe feature karta hoon — "
    "agar yeh type ka content pasand hai toh follow zaroor karna, "
    "har hafte naye hidden gems milte rehte hain 🍛\n"
    "\n"
    "Aur agar aapka koi favorite spot hai jo cover karna chahiye, wo zaroor batana 😄"
)


def send_dms(
    cl,
    users,
    message: str = DM_MESSAGE,
    delay_range: tuple = (30, 90),
    skip_set: set = None,
    already_messaged: set = None,
) -> tuple:
    """Send a DM to each user, respecting dedup and rate-safety delays.

    Args:
        cl: Authenticated instagrapi Client.
        users: Iterable of instagrapi user objects with .pk and .username.
        message: Text to send.
        delay_range: (min, max) seconds to wait between sends.
        skip_set: Set of usernames to never DM (lowercase).
        already_messaged: Set of user IDs already messaged. Passed in (and
            updated in place) so callers can dedup across multiple batches.

    Returns:
        (success_count, fail_count, skipped_count)
    """
    if skip_set is None:
        skip_set = load_skip_accounts()
    if already_messaged is None:
        already_messaged = get_all_messaged_ids()

    users = list(users)
    total = len(users)
    success = 0
    fail = 0
    skipped = 0

    for i, user in enumerate(users, 1):
        user_id = str(user.pk)
        username = user.username

        if user_id in already_messaged or username.lower() in skip_set:
            skipped += 1
            continue

        try:
            logger.info(f"[{i}/{total}] Sending DM to @{username} ... ")
            cl.direct_send(message, [int(user_id)])
            logger.info("✅")
            save_messaged(user_id, username)
            already_messaged.add(user_id)
            success += 1
        except Exception as e:
            classified = InstaError(e)
            if classified.type == "action_block":
                handle_action_block(e, "dm")
            logger.error(f"❌ ({type(e).__name__}: {e})")
            fail += 1

        if i < total:
            delay = random.uniform(*delay_range)
            mins = int(delay // 60)
            secs = int(delay % 60)
            logger.info(f"⏸️  Waiting {mins}m {secs}s before next DM...\n")
            time.sleep(delay)

    return success, fail, skipped
