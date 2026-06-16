import os
import random
import re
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
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))

# Config
COMMENT_COUNT = int(os.getenv("COMMENT_COUNT", "15"))
COMMENT_DELAY_MIN = int(os.getenv("COMMENT_DELAY_MIN", "3"))
COMMENT_DELAY_MAX = int(os.getenv("COMMENT_DELAY_MAX", "8"))
NUM_POSTS_TO_SCAN = int(os.getenv("NUM_POSTS_TO_SCAN", "12"))
MAX_NICHE_TAGS = int(os.getenv("MAX_NICHE_TAGS", "10"))

# Human-like behavior settings
LIKE_CHANCE = 0.7  # 70% chance to like (not every post)
COMMENT_CHANCE = 0.3  # 30% chance to comment (rare, only on best posts)
FOLLOW_CHANCE = 0.08  # 8% chance to follow (very rare)
REPOST_CHANCE = 0.03  # 3% chance to repost (very rare, only high-quality posts)
PROFILE_VISIT_CHANCE = 0.4  # 40% chance to "visit" the profile first
VIEW_DELAY_MIN = 5  # Min seconds "viewing" the post before acting
VIEW_DELAY_MAX = 20  # Max seconds "viewing" the post
ACTION_BURST_MAX = 2  # Max actions before taking a longer break
LONG_BREAK_MIN = 30  # Min seconds for a "scrolling break"
LONG_BREAK_MAX = 90  # Max seconds for a "scrolling break"
TYPO_CHANCE = 0.08  # 8% chance of a tiny typo in comments (humans make mistakes)
DUO_LIKE_CHANCE = 0.2  # 20% chance to like a second post from same user if available
MAX_FOLLOW_PER_SESSION = 2  # Hard cap: never follow more than this per run
MAX_REPOST_PER_SESSION = 1  # Hard cap: never repost more than 1 per run
REPOST_DIR = os.path.join(PROJECT_DIR, "_reposts_tmp")

# Natural Hinglish comments — no self-promo, varied style
COMMENTS = [
    # Very short & punchy
    "Kya baat hai! 🔥",
    "Bahut badhiya yaar",
    "Ek number 👌",
    "Zabardast!",
    "Sach mein kamaal",
    "Bhaiiii 🤤",
    "This is IT 🔥",
    "Solid solid",
    "No words bro",
    "Craving intensifies 😭",

    # Natural Hinglish - emotional & relatable
    "Yeh dekh ke bhook lag gayi ab toh 🍛",
    "Must try karna padega isey",
    "Kya shot hai yaar! Photography on point 📸",
    "Yeh kaun sa hidden gem khod laya 😱",
    "Arre kya baat hai, sach mein worth it lagta hai",
    "Bookmark kar liya, baad mein visit must 📍",
    "Nahi dekhta hoon aaj kal aise content kisi ne",
    "Itne din se search kar raha tha aise place ka 🙌",
    "Yeh kaun sa vibe hai yahan, muje bhi le chalo 😭",
    "Maza aa gaya bhai, content alag level ka",
    "This kinda dedication respect karni padti hai 🙏",
    "Lagta nahi ye Mumbai/Pune mein hai? Confirm kar",
    "Ab samjh aa gaya kyun yahan ka hype hai itna",
    "Yeh channel follow karna zaroori hogaya ab toh",
    "Kya effort hai content mein, salaam 👏",
    "Pune ka asal treasure yeh nikla 💎",
    "Finally!! Koi toh dikha jo REAL food dikhata hai",
    "Aapka content consistency dekh ke inspire hota hoon",

    # Conversational & engaging
    "Next weekend spoilt ho gaya ab isey 😑",
    "This is the kinda content I open Instagram for 💯",
    "Tag kar diya apne saath jaane wale ko 👀",
    "Aaisa influencer kyu nahi dekha pehle 😭",
    "Seriously kitna authentic hai ye page",
    "Ab tak 50 baar dekh chuka hoon, still craving 🤤",
    "Tell me I'm not the only one coming back to this",

    # Specific & detailed
    "Yeh plating toh michelin restaurant ka level hai 🍽️",
    "Spice levels toh thik lagti hain, notes add kar liya",
    "Photography ka angle perfect hai, iska secrets kya?",
    "Portion dekhke samjh aa gaya value for money real hai",
    "Ye jab tak kholo nahi toh list incomplete hai mere",
    "Owner ka passion dikhta hai har cheez mein 👌",
    "Taste testers ho gaye hain toh bias bolo na 😄",
    "Ye video dekh ke career badal doon? (serious question)",

    # Self-deprecating & humorous (EXPANDED)
    "Ab apne meri diet plan barbaad kar di 😤",
    "Sirf dekhne se weight bad gaya mera 💀",
    "Ghar par attempt karunga fir ghar kharab kar dunga",
    "Ye dekhne ke liye hi Instagram download kiya tha 📱",
    
    # New: Curiosity-driven (makes people check profile)
    "Plot twist: Ye asal mein restaurant ka owner hai jo undercover hai 🕵️",
    "Agar yeh account fake nikla toh mera trust issues relapse ho jayenge 💔",
    "Isko award dena chahiye bas content ke liye",
    "Ye account check kar raha hoon daily, addict ban gaya 🙃",
    "Meri bandi ko pata nahi chalega ke main yahan 'research' kar raha hoon 😶",
    "Finally found a page that doesn't scream 'help me get famous'",
    
    # New: Subtle FOMO + authenticity
    "Ye sab iska hobby hai ya literally kaise time nikalta hai 😩",
    "Follow karte time ka 'notification on' set kar diya immediately",
    "Agar ye band ho gaya toh internet bhi unnecessary ho gaya",
    "Everyone needs a hobby. This person chose EXCELLENCE 🎯",
    "Trending ho gaya hota ye account agar bots nahi hote 🤖",
    "Ye dekh ke samjh gaya ki meri life choices galat hain 😂",
    
    # New: Humorous observations
    "Room bhar lo, ye content toh free hi jaroor milega 💸",
    "Ek din isko zyada followers mile toh main apni bio mein 'woh discover kiya tha' likhunge 😌",
    "Ye account dekh dekh ke main bhi content creator ban gaya... mentally 🧠",
    "Kya feeling hai jab tu ek account ko notice marte ho pehle se jab baaki ko pata chale",
    "Plot twist: Main apni next salary iska appreciation mein donate kar dunga",
    
    # New: Relatable with personality
    "Mera stomach bula raha hai profile dekh ke, yeh crimes against appetite hain 😭",
    "Tag karte time insecure ho gaya apni food photography ki wajah se 📸",
    "Ye dekh ke apne best friend ko unfollow karna padega (no hard feelings but comparison 💀)",
    "Honestly agar ye paid promotion nahi hai toh ye zyada wholesome hai 🥺",
    "This is the content that makes people realise they've been scrolling for 2 hours 🕐",
]


def make_typo(text: str) -> str:
    """Occasionally add a tiny, natural-looking typo."""
    if random.random() >= TYPO_CHANCE:
        return text
    typo_type = random.choice(["double_letter", "missing_letter", "swap"])
    if typo_type == "double_letter" and len(text) > 3:
        pos = random.randint(1, len(text) - 2)
        return text[:pos] + text[pos] + text[pos:]
    elif typo_type == "missing_letter" and len(text) > 4:
        pos = random.randint(1, len(text) - 2)
        return text[:pos] + text[pos + 1:]
    elif typo_type == "swap" and len(text) > 4:
        pos = random.randint(1, len(text) - 3)
        return text[:pos] + text[pos + 1] + text[pos] + text[pos + 2:]
    return text


def load_protected_brands() -> set:
    """Load brand usernames that should NEVER be unfollowed (one per line)."""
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


def extract_hashtags(text: str) -> list:
    """Extract hashtags from a caption string."""
    if not text:
        return []
    return [tag.lstrip("#").lower() for tag in re.findall(r"#(\w+)", text)]


def pick_comment(used_recent: set) -> str:
    """Pick a random comment, avoiding recent repeats. Sometimes add a typo."""
    available = [c for c in COMMENTS if c not in used_recent]
    if not available:
        available = COMMENTS
    comment = random.choice(available)
    return make_typo(comment)


def is_india_post(media, username: str = "") -> bool:
    """Check if a post is from India/Pune based on location, caption, or username."""
    INDIA_KEYWORDS = {
        "pune", "mumbai", "bombay", "delhi", "bangalore", "bengaluru", "hyderabad",
        "chennai", "kolkata", "jaipur", "ahmedabad", "surat", "lucknow", "kanpur",
        "nagpur", "indore", "bhopal", "patna", "vadodara", "goa", "nashik",
        "aurangabad", "kolhapur", "solapur", "thane", "noida", "gurgaon", "ghaziabad",
        "faridabad", "kochi", "cochin", "mangalore", "mysore", "coimbatore",
        "vizag", "visakhapatnam", "bhubaneswar", "chandigarh", "dehradun",
        "rishikesh", "manali", "shimla", "udaipur", "jodhpur", "varanasi",
        "agra", "amritsar", "ludhiana", "raipur", "guwahati",
        "maharashtra", "rajasthan", "kerala", "karnataka", "tamil nadu",
        "gujarat", "madhya pradesh", "uttar pradesh", "bihar", "west bengal",
        "haryana", "punjab", "himachal", "uttarakhand", "goa", "odisha",
        "telangana", "andhra", "assam", "jharkhand", "chhattisgarh",
        "north east", "northeast",
        "india", "bharat", "hindustan", "desi", "indian",
        "indian food", "street food india", "food india",
        "maharashtrian", "marathi",
    }
    text_parts = []

    location = getattr(media, "location", None)
    if location:
        loc_name = getattr(location, "name", "") or ""
        loc_short = getattr(location, "short_name", "") or ""
        text_parts.extend([loc_name.lower(), loc_short.lower()])

    caption = getattr(media, "caption_text", "") or ""
    text_parts.append(caption.lower())
    text_parts.append(username.lower())

    combined = " ".join(text_parts)
    return any(kw in combined for kw in INDIA_KEYWORDS)


def distracted_pause():
    """Simulate getting distracted by a notification or message."""
    if random.random() < 0.15:  # 15% chance
        pause = random.uniform(15, 60)
        print(f"  📱 Distracted for a moment ({pause:.0f}s)...", flush=True)
        time.sleep(pause)


REPOST_CREDITS = [
    "Credit: @{username} — follow them for more 🔥",
    "Found this gem on @{username}'s page 💎 Go check them out!",
    "Via @{username} — absolutely love this content 🙌",
    "Shoutout @{username} for this 📸 Original creator, show some love!",
    "Spotted on @{username}'s profile — had to share this 🔥",
    "From @{username} — this deserves more eyes 👀",
    "Originally posted by the amazing @{username} ✨",
]


def repost_media(cl, media, username: str) -> str:
    """Download and repost a photo/video with credit. Returns new media ID or empty string."""
    os.makedirs(REPOST_DIR, exist_ok=True)

    try:
        # Download the media
        caption_text = getattr(media, "caption_text", "") or ""
        ext = "jpg"
        media_type = getattr(media, "media_type", 1)

        if media_type in (2, "video", "Video"):
            print("downloading video... ", end="", flush=True)
            result = cl.video_download(media.id)
            if isinstance(result, dict):
                video_path = result.get("filepath", "")
            else:
                video_path = str(result)
            if not video_path or not os.path.exists(video_path):
                print("failed (download error) ")
                return ""
            ext = "mp4"
        else:
            print("downloading photo... ", end="", flush=True)
            result = cl.photo_download(media.id)
            if isinstance(result, dict):
                photo_path = result.get("filepath", "")
            else:
                photo_path = str(result)
            if not photo_path or not os.path.exists(photo_path):
                print("failed (download error) ")
                return ""
            video_path = None

        # Build credit caption
        credit_line = random.choice(REPOST_CREDITS).format(username=username)
        repost_caption = f"{credit_line}\n\n"

        # Keep original hashtags
        original_tags = extract_hashtags(caption_text)
        if original_tags:
            repost_caption += " ".join(f"#{t}" for t in original_tags[:15])

        # Upload the repost
        if ext == "mp4":
            print("uploading video repost... ", end="", flush=True)
            new_media = cl.video_upload_to_feed(
                video_path,
                repost_caption,
            )
        else:
            print("uploading photo repost... ", end="", flush=True)
            new_media = cl.photo_upload_to_feed(
                photo_path,
                repost_caption,
            )

        # Get the new media ID
        new_id = ""
        if new_media:
            new_id = str(getattr(new_media, "id", getattr(new_media, "pk", "")))

        # Clean up downloaded files
        if video_path and os.path.exists(video_path):
            os.remove(video_path)
        if photo_path and os.path.exists(photo_path):
            os.remove(photo_path)

        return new_id

    except Exception as e:
        print(f"failed ({type(e).__name__}: {e}) ")
        return ""


def main():
    if not all([IG_USERNAME, IG_PASSWORD]):
        print("❌ Missing config in .env — check IG_USERNAME, IG_PASSWORD")
        return

    # 1. Init database
    db.init()

    # 2. Login
    cl = login(IG_USERNAME, IG_PASSWORD)

    # 3. Get user info
    user_id = cl.user_id_from_username(IG_USERNAME)
    my_user_id_str = str(user_id)
    print(f"👤 Account: @{IG_USERNAME} (ID: {user_id})")

    # 4. Load logs from DB
    commented_count = db.count_commented()
    liked_count_total = db.count_liked()
    followed_count_total = db.count_followed()
    print(f"📋 Already commented on: {commented_count} posts")
    print(f"❤️  Already liked: {liked_count_total} posts")
    print(f"👥 Previously followed: {followed_count_total} users")


    # 4. Fetch user's posts and extract hashtags
    print(f"\n⏳ Scanning your last {NUM_POSTS_TO_SCAN} posts for hashtags...")
    my_medias = cl.user_medias(user_id, amount=NUM_POSTS_TO_SCAN)
    if not my_medias:
        print("❌ No posts found on your account.")
        return

    skip_tags = {"explorepage", "explore", "trending", "viral", "instagram", "instagood",
                 "photooftheday", "like", "follow", "love", "reels", "reelsinstagram",
                 "fyp", "foryou", "foryoupage"}

    all_hashtags = []
    for media in my_medias:
        caption = getattr(media, "caption_text", "") or ""
        tags = extract_hashtags(caption)
        filtered = [t for t in tags if t not in skip_tags]
        if filtered:
            picked = random.choice(filtered)
            all_hashtags.append(picked)

    niche_hashtags = list(dict.fromkeys(all_hashtags))[:MAX_NICHE_TAGS]

    if not niche_hashtags:
        print("⚠️  No niche hashtags found in your posts. Exiting.")
        return

    print(f"🏷️  Found {len(niche_hashtags)} niche hashtags: {', '.join(niche_hashtags)}")

    # 5. Collect posts from hashtags
    print("\n🔍 Searching for popular posts via your hashtags...")
    candidate_posts = {}

    for tag in niche_hashtags:
        try:
            print(f"  📌 #{tag}...", end=" ", flush=True)
            top_medias = cl.hashtag_medias_top(tag, amount=5)
            count = 0
            skipped_india = 0
            for media in top_medias:
                uid = str(getattr(media, "user", None) and getattr(media.user, "pk", None) or "")
                username = getattr(media, "user", None) and getattr(media.user, "username", "") or ""

                if uid == my_user_id_str:
                    continue
                if db.has_commented(media.id) or db.has_liked(media.id):
                    continue
                if not is_india_post(media, username):
                    skipped_india += 1
                    continue

                if media.id not in candidate_posts:
                    candidate_posts[media.id] = {
                        "username": username,
                        "user_id": uid,
                        "media": media,
                        "source": f"#{tag}",
                    }
                    count += 1
            msg = f"{count} new"
            if skipped_india:
                msg += f" ({skipped_india} non-India skipped)"
            print(msg)
        except Exception as e:
            print(f"error ({e})")

    # 6. Also grab from Explore page
    print("\n🌐 Checking Explore page for more posts...")
    try:
        explore_items = cl.explore_page()
        explore_count = 0
        explore_skipped = 0
        for item in explore_items.get("items", []):
            media = item.get("media") or item
            uid = str(media.get("user", {}).get("pk") or "")
            username = media.get("user", {}).get("username", "")
            mid = str(media.get("id") or media.get("pk") or "")

            if uid == my_user_id_str:
                continue
            if db.has_commented(mid) or db.has_liked(mid):
                continue

            media_obj = type("Media", (), {"id": mid, "code": media.get("code", ""), "pk": mid, "caption_text": "", "location": None})()

            caption = media.get("caption", {}) or {}
            if isinstance(caption, dict):
                media_obj.caption_text = caption.get("text", "") or ""

            location = media.get("location", {}) or {}
            if isinstance(location, dict):
                loc_obj = type("Location", (), {"name": location.get("name", ""), "short_name": location.get("short_name", "")})()
                media_obj.location = loc_obj

            if not is_india_post(media_obj, username):
                explore_skipped += 1
                continue

            if mid not in candidate_posts:
                candidate_posts[mid] = {
                    "username": username,
                    "user_id": uid,
                    "media": media_obj,
                    "source": "explore",
                }
                explore_count += 1
        msg = f"  🌐 Explore: {explore_count} new"
        if explore_skipped:
            msg += f" ({explore_skipped} non-India skipped)"
        print(msg)
    except Exception as e:
        print(f"  ⚠️  Explore failed: {e}")

    total_candidates = len(candidate_posts)
    print(f"\n📊 Total candidate posts: {total_candidates}")

    if total_candidates == 0:
        print("✅ No new posts to engage with. Try again later.")
        return

    # 7. Pick posts to engage with
    to_engage = random.sample(list(candidate_posts.items()), min(COMMENT_COUNT, total_candidates))
    print(f"📝 Will engage with: {len(to_engage)} posts\n")

    # Group posts by username (for duo-likes)
    posts_by_user = {}
    for mid, info in to_engage:
        uid = info["user_id"]
        if uid not in posts_by_user:
            posts_by_user[uid] = []
        posts_by_user[uid].append((mid, info))

    # 8. Human-like engagement loop
    used_recent = set()
    liked_count = 0
    comment_count = 0
    followed_count = 0
    reposted_count = 0
    fail_count = 0
    action_streak = 0

    engaged_user_ids = set()  # Track users we've already followed this session

    for i, (media_id, info) in enumerate(to_engage, 1):
        username = info["username"]
        user_id_val = info["user_id"]
        source = info["source"]

        # Sometimes visit the profile first (human-like)
        if random.random() < PROFILE_VISIT_CHANCE:
            print(f"[{i}/{len(to_engage)}] 🏠 Visiting @{username}'s profile... ", end="", flush=True)
            try:
                cl.user_info(user_id_val)
                profile_delay = random.uniform(3, 10)
                print(f"browsing ({profile_delay:.0f}s) ... ", end="", flush=True)
                time.sleep(profile_delay)
            except Exception:
                pass  # Profile visit failed, continue anyway

        # Simulate "viewing" the post
        view_delay = random.uniform(VIEW_DELAY_MIN, VIEW_DELAY_MAX)
        print(f"👀 Viewing post ({view_delay:.0f}s)... ", end="", flush=True)
        time.sleep(view_delay)

        # Random "distracted" moment
        distracted_pause()

        # Decide actions
        will_like = random.random() < LIKE_CHANCE
        will_comment = random.random() < COMMENT_CHANCE if will_like else False
        will_follow = (
            random.random() < FOLLOW_CHANCE
            and user_id_val not in engaged_user_ids
            and followed_count < MAX_FOLLOW_PER_SESSION
        )
        will_repost = (
            random.random() < REPOST_CHANCE
            and not db.has_reposted(media_id)
            and reposted_count < MAX_REPOST_PER_SESSION
        )

        if not will_like:
            will_like = True
            will_comment = False
            will_comment = False

        try:
            actions = []

            if will_like:
                cl.media_like(media_id)
                db.save_liked(media_id, username)
                liked_count += 1
                actions.append("❤️")

                # Sometimes like another post from same user
                if random.random() < DUO_LIKE_CHANCE and user_id_val in posts_by_user:
                    other_posts = posts_by_user[user_id_val]
                    others = [(m, info) for m, info in other_posts if m != media_id]
                    if others:
                        other_id, other_info = random.choice(others)
                        print(f"❤️  Also liked another @{other_info['username']} post... ", end="", flush=True)
                        try:
                            cl.media_like(other_id)
                            db.save_liked(other_id, other_info["username"])
                            liked_count += 1
                            actions.append("❤️×2")
                        except Exception:
                            pass


            if will_comment:
                comment = pick_comment(used_recent)
                used_recent.add(comment)
                if len(used_recent) > 5:
                    used_recent.pop()

                type_delay = random.uniform(2, 6)
                print(f"typing... ", end="", flush=True)
                time.sleep(type_delay)

                cl.media_comment(media_id, comment)
                db.save_commented(media_id, username)
                comment_count += 1
                actions.append(f'💬 "{comment[:30]}..."')

            if will_follow:
                print(f"👥 Following @{username}... ", end="", flush=True)
                cl.user_follow(user_id_val)
                db.save_followed(user_id_val, username, time.time() + random.uniform(24, 48) * 3600)
                followed_count += 1
                engaged_user_ids.add(user_id_val)
                actions.append("➕ followed")

            if will_repost:
                print(f"🔄 Reposting from @{username}... ", end="", flush=True)
                new_media_id = repost_media(cl, info["media"], username)
                if new_media_id:
                    db.save_reposted(media_id, username, new_media_id)
                    reposted_count += 1
                    actions.append("🔄 reposted")
                else:
                    actions.append("🔄 repost failed")

            print(f"{' '.join(actions)}")
            action_streak += 1

        except Exception as e:
            print(f"❌ ({type(e).__name__}: {e})")
            fail_count += 1
            action_streak = 0

        # Human-like breaks
        if i < len(to_engage):
            if action_streak >= ACTION_BURST_MAX:
                break_delay = random.uniform(LONG_BREAK_MIN, LONG_BREAK_MAX)
                action_streak = 0
                print(f"  🧘 Taking a scrolling break ({break_delay:.0f}s)...\n")
            else:
                break_delay = random.uniform(COMMENT_DELAY_MIN * 60, COMMENT_DELAY_MAX * 60)

            mins = int(break_delay // 60)
            secs = int(break_delay % 60)
            print(f"  ⏸️  Next post in {mins}m {secs}s...\n")
            time.sleep(break_delay)

    # Summary
    print("\n" + "=" * 50)
    print(f"🏁 Done!")
    print(f"   ❤️  Liked:     {liked_count}")
    print(f"   💬 Commented: {comment_count}")
    print(f"   ➕ Followed:  {followed_count}")
    print(f"   🔄 Reposted:  {reposted_count}")
    print(f"   ❌ Failed:    {fail_count}")
    print(f"   📁 Database: instagram.db")
    print("=" * 50)


if __name__ == "__main__":
    main()
