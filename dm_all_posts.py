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
POST_URL = os.getenv("POST_URL")
DM_MESSAGE = (
    "Hey! 👋 Thanks so much for liking the post, means a lot at this stage 🙏\n"
    "\n"
    "Main local food spots explore karke unke posts apne page pe feature karta hoon — "
    "agar yeh type ka content pasand hai toh follow zaroor karna, "
    "har hafte naye hidden gems milte rehte hain 🍛\n"
    "\n"
    "Aur agar aapka koi favorite spot hai jo cover karna chahiye, wo zaroor batana 😄"
)

SESSION_FILE = "session.json"
LOG_FILE = "liker_ids.json"
SKIP_FILE = "skip_accounts.txt"
NUM_POSTS = 3  # How many recent posts to fetch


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


def truncate(text: str, length: int = 50) -> str:
    """Truncate text to max length."""
    if not text:
        return "(no caption)"
    clean = re.sub(r"[#\s]+", " ", text).strip()
    return f"{clean[:length]}..." if len(clean) > length else clean


def main():
    if not all([IG_USERNAME, IG_PASSWORD]):
        print("❌ Missing config in .env — check IG_USERNAME, IG_PASSWORD")
        return

    # 1. Login
    cl = login(IG_USERNAME, IG_PASSWORD)

    # 2. Get user info
    user_id = cl.user_id_from_username(IG_USERNAME)
    print(f"👤 Account: @{IG_USERNAME} (ID: {user_id})")

    # 3. Fetch recent posts
    print(f"⏳ Fetching last {NUM_POSTS} posts...")
    medias = cl.user_medias(user_id, amount=NUM_POSTS)
    if not medias:
        print("❌ No posts found.")
        return

    print(f"📸 Found {len(medias)} posts\n")

    # 4. Show post list
    posts = []
    for i, media in enumerate(medias, 1):
        code = media.code
        likes = getattr(media, "like_count", "?")
        caption = truncate(getattr(media, "caption_text", ""))
        url = f"https://www.instagram.com/p/{code}/"
        posts.append({"index": i, "media": media, "code": code, "url": url, "likes": likes})
        print(f"  [{i:2d}] {url}")
        print(f"       ❤️ {likes}  |  📝 {caption}")
        print()

    # 5. Let user pick posts
    print("-" * 50)
    print("Enter post numbers to process (e.g. 1,3,5) or 'all' for every post:")
    choice = input("> ").strip().lower()

    if choice == "all":
        selected = posts
    else:
        try:
            indices = [int(x.strip()) for x in choice.split(",") if x.strip()]
            selected = [p for p in posts if p["index"] in indices]
        except ValueError:
            print("❌ Invalid input. Exiting.")
            return

    if not selected:
        print("❌ No posts selected. Exiting.")
        return

    print(f"\n📋 Processing {len(selected)} selected post(s)\n")

    # 6. Load skip list and already-messaged
    skip_list = load_skip_accounts()
    already_done = load_already_messaged()
    print(f"🚫 Skip list: {len(skip_list)} accounts")
    print(f"📋 Already messaged: {len(already_done)} users\n")

    # 7. Process each post
    total_success = 0
    total_fail = 0
    total_skipped = 0

    for post in selected:
        media = post["media"]
        code = post["code"]
        url = post["url"]
        print(f"\n{'=' * 50}")
        print(f"📸 Post: {url}")

        try:
            likers = cl.media_likers(media.id)
        except Exception as e:
            print(f"❌ Could not fetch likers: {e}")
            continue

        print(f"👍 {len(likers)} likers")

        to_message = [
            u for u in likers
            if str(u.pk) not in already_done and u.username.lower() not in skip_list
        ]
        skipped = len(likers) - len(to_message)
        print(f"📤 Will message: {len(to_message)} (skipped {skipped})\n")

        if not to_message:
            print("  ✅ No new users to message\n")
            total_skipped += skipped
            continue

        success = 0
        fail = 0

        for i, user in enumerate(to_message, 1):
            user_id = str(user.pk)
            username = user.username
            try:
                print(f"  [{i}/{len(to_message)}] @{username} ... ", end="", flush=True)
                cl.direct_send(DM_MESSAGE, [int(user_id)])
                print("✅")
                save_messaged(user_id, username)
                success += 1
            except Exception as e:
                print(f"❌ ({type(e).__name__}: {e})")
                fail += 1

            # Longer delay between DMs (1–3 minutes) for safety
            if i < len(to_message):
                delay = random.uniform(60, 180)
                mins = int(delay // 60)
                secs = int(delay % 60)
                print(f"  ⏸️  Waiting {mins}m {secs}s...\n")
                time.sleep(delay)

        total_success += success
        total_fail += fail
        total_skipped += skipped

    # Final summary
    print("\n" + "=" * 50)
    print(f"🏁 ALL DONE")
    print(f"   ✅ Success: {total_success}")
    print(f"   ❌ Failed:  {total_fail}")
    print(f"   🚫 Skipped: {total_skipped}")
    print(f"   📁 Log: {LOG_FILE}")
    print("=" * 50)


if __name__ == "__main__":
    main()
