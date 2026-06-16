import json
import os
import random
import re
import time

from dotenv import load_dotenv
from instagrapi import Client

load_dotenv()

IG_USERNAME = os.getenv("IG_USERNAME")
IG_PASSWORD = os.getenv("IG_PASSWORD")
IG_VERIFICATION_CODE = os.getenv("IG_VERIFICATION_CODE", "").strip()
DM_MESSAGE = (
    "Hey! 👋 Thanks so much for liking the post, means a lot at this stage 🙏\n"
    "\n"
    "Main local food spots explore karke unke posts apne page pe feature karta hoon — "
    "agar yeh type ka content pasand hai toh follow zaroor karna, "
    "har hafte naye hidden gems milte rehte hain 🍛\n"
    "\n"
    "Aur agar aapka koi favorite spot hai jo cover karna chahiye, wo zaroor batana 😄"
)
POST_URL = os.getenv("POST_URL")


SESSION_FILE = "session.json"
LOG_FILE = "liker_ids.json"
SKIP_FILE = "skip_accounts.txt"


def get_shortcode_from_url(url: str) -> str:
    """Extract the media shortcode from an Instagram post URL."""
    match = re.search(r"/p/([A-Za-z0-9_-]+)", url)
    if not match:
        raise ValueError(f"Could not extract shortcode from URL: {url}")
    return match.group(1)


def load_skip_accounts() -> set:
    """Load set of usernames to skip from skip_accounts.txt (one per line)."""
    if not os.path.exists(SKIP_FILE):
        return set()
    with open(SKIP_FILE, "r") as f:
        return set(line.strip().lower() for line in f if line.strip())


def load_already_messaged() -> set:
    """Load set of user IDs we've already sent a DM to (idempotent re-runs)."""
    if not os.path.exists(LOG_FILE):
        return set()
    with open(LOG_FILE, "r") as f:
        data = json.load(f)
    return set(str(x) for x in data)


def save_messaged(user_id: str, username: str):
    """Append a messaged user to the log file."""
    data = []
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, "r") as f:
            data = json.load(f)
    data.append({"user_id": user_id, "username": username})
    with open(LOG_FILE, "w") as f:
        json.dump(data, f, indent=2)


def login(username: str, password: str) -> Client:
    """Log into Instagram, reusing session if possible."""
    cl = Client()

    # Try to reuse an existing session to avoid login every time
    if os.path.exists(SESSION_FILE):
        cl.load_settings(SESSION_FILE)
        try:
            cl.get_timeline_feed()  # quick check if session is valid
            print("✅ Logged in using saved session")
            return cl
        except Exception:
            print("⚠️  Saved session expired, logging in fresh...")
            os.remove(SESSION_FILE)

    # Handle 2FA if verification code is provided
    verification_code = IG_VERIFICATION_CODE or input("🔐 Enter 2FA verification code: ").strip()

    cl.login(username, password, verification_code=verification_code)
    cl.dump_settings(SESSION_FILE)
    print("✅ Logged in with username/password")
    return cl


def main():
    if not all([IG_USERNAME, IG_PASSWORD, POST_URL, DM_MESSAGE]):
        print("❌ Missing config in .env — check IG_USERNAME, IG_PASSWORD, POST_URL, DM_MESSAGE")
        return

    print(f"📸 Target post: {POST_URL}")
    print(f"💬 DM message preview: {DM_MESSAGE[:80]}...")
    print()

    # 1. Login
    cl = login(IG_USERNAME, IG_PASSWORD)

    # 2. Get media info
    shortcode = get_shortcode_from_url(POST_URL)
    media_id = cl.media_id(cl.media_pk_from_code(shortcode))
    print(f"🔍 Media ID: {media_id}")

    # 3. Fetch likers
    print("⏳ Fetching likers (this may take a moment)...")
    likers = cl.media_likers(media_id)
    total = len(likers)
    print(f"👍 Found {total} users who liked this post")

    if total == 0:
        print("No likers found. Exiting.")
        return

    # 4. Load already-messaged set (idempotent)
    already_done = load_already_messaged()
    print(f"📋 Already messaged: {len(already_done)} users")

    # 5. Load skip list (accounts that should never be messaged)
    skip_list = load_skip_accounts()
    if skip_list:
        print(f"🚫 Skip list: {len(skip_list)} accounts blocked")

    # 6. Send DMs
    to_message = [
        u for u in likers
        if str(u.pk) not in already_done and u.username.lower() not in skip_list
    ]
    print(f"📤 Will message: {len(to_message)} users\n")

    if not to_message:
        print("✅ Everyone has already been messaged. Nothing to do.")
        return

    skipped_count = len([u for u in likers if u.username.lower() in skip_list])

    success_count = 0
    fail_count = 0

    for i, user in enumerate(to_message, 1):
        user_id = str(user.pk)
        username = user.username
        try:
            print(f"[{i}/{len(to_message)}] Sending DM to @{username} ... ", end="", flush=True)
            cl.direct_send(DM_MESSAGE, [int(user_id)])
            print("✅")
            save_messaged(user_id, username)
            success_count += 1
        except Exception as e:
            print(f"❌ ({type(e).__name__}: {e})")
            fail_count += 1

        # Random delay between DMs (30–90 seconds) for safety
        if i < len(to_message):
            delay = random.uniform(30, 90)
            mins = int(delay // 60)
            secs = int(delay % 60)
            print(f"⏸️  Waiting {mins}m {secs}s before next DM...\n")
            time.sleep(delay)

    # Summary
    print("\n" + "=" * 50)
    print(f"🏁 Done! Success: {success_count}, Failed: {fail_count}, Skipped: {skipped_count}")
    print(f"📁 Log saved to {LOG_FILE}")
    print("=" * 50)


if __name__ == "__main__":
    main()
