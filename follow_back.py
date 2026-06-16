import os
import random
import time

from dotenv import load_dotenv
from instagrapi import Client

import db

load_dotenv()

IG_USERNAME = os.getenv("IG_USERNAME")
IG_PASSWORD = os.getenv("IG_PASSWORD")
IG_VERIFICATION_CODE = os.getenv("IG_VERIFICATION_CODE", "").strip()

SESSION_FILE = "session.json"
BRANDS_FILE = "protected_brands.txt"

# Config
FOLLOW_BACK_DELAY_MIN = int(os.getenv("FOLLOW_BACK_DELAY_MIN", "2"))
FOLLOW_BACK_DELAY_MAX = int(os.getenv("FOLLOW_BACK_DELAY_MAX", "5"))
MAX_FOLLOW_BACKS = int(os.getenv("MAX_FOLLOW_BACKS", "15"))
UNFOLLOW_UNFOLLOWERS_DAYS = 3  # Unfollow back if they unfollow within 3 days
MAX_CHECK_PER_RUN = int(os.getenv("MAX_CHECK_PER_RUN", "10"))


def load_protected_brands() -> set:
    """Load brand usernames that should NEVER be unfollowed."""
    if not os.path.exists(BRANDS_FILE):
        return set()
    with open(BRANDS_FILE, "r") as f:
        return set(line.strip().lower() for line in f if line.strip())


def login(username: str, password: str) -> Client:
    """Log into Instagram, reusing session if possible."""
    cl = Client()

    if os.path.exists(SESSION_FILE):
        cl.load_settings(SESSION_FILE)
        try:
            cl.get_timeline_feed()
            print("✅ Logged in using saved session")
            return cl
        except Exception:
            print("⚠️  Saved session expired, logging in fresh...")
            os.remove(SESSION_FILE)

    verification_code = IG_VERIFICATION_CODE or input("🔐 Enter 2FA verification code: ").strip()

    cl.login(username, password, verification_code=verification_code)
    cl.dump_settings(SESSION_FILE)
    print("✅ Logged in with username/password")
    return cl


def get_followers_set(cl: Client) -> dict:
    """Get all followers as {user_id: username}."""
    print("📥 Fetching your followers...")
    followers = cl.user_followers(cl.user_id_from_username(IG_USERNAME), amount=0)
    return {str(uid): info.username for uid, info in followers.items()}


def get_following_set(cl: Client) -> dict:
    """Get all users you're following as {user_id: username}."""
    print("📤 Fetching who you follow...")
    following = cl.user_following(cl.user_id_from_username(IG_USERNAME), amount=0)
    return {str(uid): info.username for uid, info in following.items()}


def main():
    if not all([IG_USERNAME, IG_PASSWORD]):
        print("❌ Missing config in .env — check IG_USERNAME, IG_PASSWORD")
        return

    db.init()
    cl = login(IG_USERNAME, IG_PASSWORD)

    my_user_id = cl.user_id_from_username(IG_USERNAME)

    # 1. Get followers and following
    followers = get_followers_set(cl)
    following = get_following_set(cl)

    print(f"\n📊 You have {len(followers)} followers, following {len(following)} accounts")

    # 2. Find new followers you haven't followed back yet
    to_follow_back = {
        uid: uname for uid, uname in followers.items()
        if uid not in following
    }

    print(f"👥 {len(to_follow_back)} followers not followed back yet")

    # 3. Follow them back
    followed_back = 0
    if to_follow_back:
        print(f"\n🤝 Following back (max {MAX_FOLLOW_BACKS})...\n")
        follow_list = list(to_follow_back.items())[:MAX_FOLLOW_BACKS]

        for i, (uid, uname) in enumerate(follow_list, 1):
            try:
                print(f"[{i}/{len(follow_list)}] Following back @{uname} ... ", end="", flush=True)
                cl.user_follow(uid)
                db.save_follow_back(uid, uname)
                followed_back += 1
                print("✅")
            except Exception as e:
                print(f"❌ ({e})")

            if i < len(follow_list):
                delay = random.uniform(FOLLOW_BACK_DELAY_MIN * 60, FOLLOW_BACK_DELAY_MAX * 60)
                mins = int(delay // 60)
                secs = int(delay % 60)
                print(f"  ⏸️  Waiting {mins}m {secs}s...\n")
                time.sleep(delay)

    # 4. Check for followers who unfollowed
    print(f"\n🔍 Checking {MAX_CHECK_PER_RUN} followed-back users for unfollows...")
    follow_backs = db.get_all_follow_backs()
    now = time.time()
    three_days = UNFOLLOW_UNFOLLOWERS_DAYS * 86400
    protected = load_protected_brands()

    unfollowed_count = 0
    still_following = 0
    not_time_yet = 0

    for entry in follow_backs[:MAX_CHECK_PER_RUN]:
        uid = entry.get("user_id", "")
        uname = entry.get("username", "")
        followed_at = entry.get("followed_at", 0)
        check_after = entry.get("check_after", 0)

        # Skip if already unfollowed back
        if entry.get("unfollowed"):
            continue

        # Skip if not enough time has passed
        if check_after > now:
            not_time_yet += 1
            continue

        # Skip protected brands
        if uname.lower() in protected:
            db.update_follow_back_check(uid, now + 7 * 86400)
            print(f"  🛡️  @{uname} is protected → skipping")
            continue

        # Check if they're still following us
        print(f"  🔍 Checking @{uname}... ", end="", flush=True)
        try:
            # Re-fetch current followers to check
            is_still_follower = uid in followers

            if not is_still_follower:
                # They unfollowed us, unfollow them back
                print(f"unfollowed us → unfollowing back... ", end="", flush=True)
                try:
                    cl.user_unfollow(uid)
                    db.mark_follow_back_unfollowed(uid)
                    unfollowed_count += 1
                    print("done")
                except Exception as e:
                    print(f"error ({e})")
            else:
                # Still following, extend check period
                new_check = now + random.uniform(24, 48) * 3600
                db.update_follow_back_check(uid, new_check)
                still_following += 1
                print("✅ still following")
        except Exception as e:
            print(f"error ({e})")

    # Summary
    print("\n" + "=" * 50)
    print(f"🏁 Follow-back check complete!")
    print(f"   🤝 Followed back: {followed_back}")
    print(f"   🔻 Unfollowed (they left): {unfollowed_count}")
    print(f"   ✅ Still following: {still_following}")
    print(f"   ⏳ Not due yet: {not_time_yet}")
    print(f"   📁 Database: instagram.db (follow_backs table)")
    print("=" * 50)


if __name__ == "__main__":
    main()
