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

# Follow-up messages in Hinglish — polite, no pressure
FOLLOWUP_MESSAGES = [
    "Hey! 👋 Just checking in — thanks again for liking the post. Agar food content pasand aata hai toh connect kar lena, naye gems aate rehte hain 🍛",
    "Arre bhai, dekha tumne post like kiya tha par humse connect nahi kiya 😅 Koi baat nahi, bas bolna hai toh yahan hoon 🙏",
    "Hey! Noticed you liked our post but didn't get a chance to follow yet — no pressure at all! Just wanted to say thanks for the love 🙏✨",
]

MAX_FOLLOWUP_ATTEMPTS = 3
FOLLOWUP_DELAY_DAYS = 30  # Wait 30 days before first follow-up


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


def has_followed_back(cl: Client, user_id: str) -> bool:
    """Check if a user is following our account."""
    try:
        their_following = cl.user_following(user_id, amount=200)
        my_user_id = cl.user_id_from_username(IG_USERNAME)
        return any(f.pk == my_user_id for f in their_following)
    except Exception:
        return False


def main():
    if not all([IG_USERNAME, IG_PASSWORD]):
        print("❌ Missing config in .env — check IG_USERNAME, IG_PASSWORD")
        return

    # Init
    db.init()
    cl = login(IG_USERNAME, IG_PASSWORD)

    # Get all messaged users
    all_messaged = db.get_all_messaged()
    if not all_messaged:
        print("✅ No messaged users to follow up with.")
        return

    print(f"📋 Total messaged users: {len(all_messaged)}")

    now = time.time()
    thirty_days = FOLLOWUP_DELAY_DAYS * 86400

    to_followup = []
    already_following = 0
    maxed_out = 0
    not_due_yet = 0

    for entry in all_messaged:
        user_id = entry.get("id") or entry.get("user_id")
        username = entry.get("username", "")

        if not user_id:
            continue

        # Check if already following back
        print(f"  🔍 Checking @{username}... ", end="", flush=True)
        if has_followed_back(cl, user_id):
            print("✅ following back")
            already_following += 1
            continue
        print("❌ not following")

        # Check attempt count from DB
        attempt_info = db.get_followup_attempt(user_id)
        current_attempts = attempt_info.get("attempt_count", 0)

        if current_attempts >= MAX_FOLLOWUP_ATTEMPTS:
            print(f"     ⏭️  Max attempts ({MAX_FOLLOWUP_ATTEMPTS}) reached — skipping")
            maxed_out += 1
            continue

        # Check if enough time has passed since last follow-up
        last_attempt_at = attempt_info.get("last_attempt_at", 0)
        if last_attempt_at > 0:
            time_since = now - last_attempt_at
            if time_since < thirty_days:
                days_left = int((thirty_days - time_since) / 86400)
                print(f"     ⏳ Not due yet — {days_left} days remaining")
                not_due_yet += 1
                continue

        to_followup.append({
            "user_id": user_id,
            "username": username,
            "attempts": current_attempts,
        })

    print(f"\n📊 Summary:")
    print(f"   ✅ Already following: {already_following}")
    print(f"   ⏭️  Max attempts reached: {maxed_out}")
    print(f"   ⏳ Not due yet: {not_due_yet}")
    print(f"   📤 Ready for follow-up: {len(to_followup)}")

    if not to_followup:
        print("\n✅ No follow-ups needed right now.")
        return

    # Send follow-ups
    print(f"\n📨 Sending follow-ups...\n")
    success = 0
    fail = 0

    for i, user in enumerate(to_followup, 1):
        user_id = user["user_id"]
        username = user["username"]
        attempt_num = user["attempts"] + 1
        message = FOLLOWUP_MESSAGES[min(attempt_num - 1, len(FOLLOWUP_MESSAGES) - 1)]

        try:
            print(f"[{i}/{len(to_followup)}] Follow-up #{attempt_num} to @{username} ... ", end="", flush=True)
            cl.direct_send(message, [int(user_id)])
            print("✅")

            # Record in DB
            db.record_followup(user_id, username)

            success += 1
        except Exception as e:
            print(f"❌ ({type(e).__name__}: {e})")
            fail += 1

        # Delay between follow-ups
        if i < len(to_followup):
            delay = random.uniform(30, 90)
            mins = int(delay // 60)
            secs = int(delay % 60)
            print(f"  ⏸️  Waiting {mins}m {secs}s...\n")
            time.sleep(delay)

    # Final summary
    print("\n" + "=" * 50)
    print(f"🏁 Follow-up Done!")
    print(f"   ✅ Sent: {success}")
    print(f"   ❌ Failed: {fail}")
    print(f"   📁 Database: instagram.db (followup_attempts table)")
    print("=" * 50)


if __name__ == "__main__":
    main()
