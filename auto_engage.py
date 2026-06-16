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

SESSION_FILE = "session.json"
COMMENT_LOG = "commented_posts.json"
LIKE_LOG = "liked_posts.json"

# Config
COMMENT_COUNT = int(os.getenv("COMMENT_COUNT", "25"))
COMMENT_DELAY_MIN = int(os.getenv("COMMENT_DELAY_MIN", "2"))
COMMENT_DELAY_MAX = int(os.getenv("COMMENT_DELAY_MAX", "5"))
NUM_POSTS_TO_SCAN = 12  # How many of your posts to scan for hashtags
MAX_NICHE_TAGS = int(os.getenv("MAX_NICHE_TAGS", "10"))  # Max hashtags to use for search

# Human-like behavior settings
LIKE_CHANCE = 0.7  # 70% chance to like (not every post)
COMMENT_CHANCE = 0.3  # 30% chance to comment (rare, only on best posts)
VIEW_DELAY_MIN = 5  # Min seconds "viewing" the post before acting
VIEW_DELAY_MAX = 20  # Max seconds "viewing" the post
ACTION_BURST_MAX = 2  # Max actions before taking a longer break
LONG_BREAK_MIN = 30  # Min seconds for a "scrolling break"
LONG_BREAK_MAX = 90  # Max seconds for a "scrolling break"

# Natural Hinglish comments — no self-promo, varied style
# Short, genuine reactions that look like real humans wrote them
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
    "Aise hi content drop karo toh life ban jayegi",
    "Nahi dekhta hoon aaj kal aise content kisi ne",
    "Itne din se search kar raha tha aise place ka 🙌",
    "Yeh kaun sa vibe hai yahan, muje bhi le chalo 😭",
    "Maza aa gaya bhai, content alag level ka",
    "This kinda dedication respect karni padti hai 🙏",
    "Lagta nahi ye Mumbai/Pune mein hai? Confirms kar",
    "Ab samjh aa gaya kyun yahan ka hype hai itna",
    "Bhai kya food hai, taste toh nahi aaya par 👅",
    "Yeh channel follow karna zaroori hogaya ab toh",
    "Kya effort hai content mein, salaam 👏",
    "Pune ka asal treasure yeh nikla 💎",
    "Finally!! Koi toh dikha jo REAL food dikhata hai",
    "Aapka content consistency dekh ke inspire hota hoon",
    
    # Conversational & engaging
    "Yaar isme kya special hai? 🤔 ...oh wait, SABH KUCH",
    "Ghar par aise banao toh wife ki fataak jayegi 😂",
    "Mere budget ka nahi lol pero bookmark kar liya",
    "Next weekend spoilt ho gaya ab isey 😑",
    "This is the kinda content I open Instagram for 💯",
    "Tag kar diya apne saath jaane wale ko 👀",
    "Isko influencer kyu nahi dekha pehle 😭",
    "Seriously kitna authentic hai ye page",
    "Ab tak 50 baar dekh chuka hoon, still craving 🤤",
    "Tell me I'm not the only one coming back to this",
    
    # Specific & detailed
    "Yeh plating toh michelin restaurant ka level hai 🍽️",
    "Spice levels toh thik lagti hain, notes add kar diya",
    "Photography ka angle perfect hai, iska secrets kya?",
    "Portion dekhke samjh aa gaya value for money real hai",
    "Ye jab tak kholo nahi toh list incomplete hai mere",
    "Owner ka passion dikhta hai har cheez mein 👌",
    "Taste testers ho gaye hain toh bias bolo na 😄",
    "Ye video dekh ke career badal doon? (serious question)",
    
    # Self-deprecating & humorous
    "Ab apne meri diet plan barbaad kar di 😤",
    "Sirf dekhne se weight bad gaya mera 💀",
    "Ghar par attempt karunga fir ghar kharab kar dunga",
    "Ye dekhne ke liye hi Instagram download kiya tha 📱",
    "Ye comment likhte likhte mera paisa khoch ho gaya 😅",
]

# India/Pune location keywords to filter relevant posts
INDIA_KEYWORDS = {
    # Cities
    "pune", "mumbai", "bombay", "delhi", "bangalore", "bengaluru", "hyderabad",
    "chennai", "kolkata", "jaipur", "ahmedabad", "surat", "lucknow", "kanpur",
    "nagpur", "indore", "bhopal", "patna", "vadodara", "goa", "nashik",
    "aurangabad", "kolhapur", "solapur", "thane", "noida", "gurgaon", "ghaziabad",
    "faridabad", "kochi", "cochin", "mangalore", "mysore", "coimbatore",
    "vizag", "visakhapatnam", "bhubaneswar", "chandigarh", "dehradun",
    "rishikesh", "manali", "shimla", "udaipur", "jodhpur", "varanasi",
    "agra", "amritsar", "ludhiana", "raipur", "guwahati",
    # States/regions
    "maharashtra", "rajasthan", "kerala", "karnataka", "tamil nadu",
    "gujarat", "madhya pradesh", "uttar pradesh", "bihar", "west bengal",
    "haryana", "punjab", "himachal", "uttarakhand", "goa", "odisha",
    "telangana", "andhra", "assam", "jharkhand", "chhattisgarh",
    "north east", "northeast",
    # General
    "india", "bharat", "hindustan", "desi", "indian",
    "indian food", "street food india", "food india",
    "maharashtrian", "marathi",
}


def is_india_post(media, username: str = "") -> bool:
    """Check if a post is from India/Pune based on location, caption, or username."""
    text_parts = []

    # Check location name
    location = getattr(media, "location", None)
    if location:
        loc_name = getattr(location, "name", "") or ""
        loc_short = getattr(location, "short_name", "") or ""
        text_parts.extend([loc_name.lower(), loc_short.lower()])

    # Check caption
    caption = getattr(media, "caption_text", "") or ""
    text_parts.append(caption.lower())

    # Check username
    text_parts.append(username.lower())

    combined = " ".join(text_parts)
    return any(kw in combined for kw in INDIA_KEYWORDS)


def load_commented() -> set:
    """Load set of media IDs we've already commented on."""
    if not os.path.exists(COMMENT_LOG):
        return set()
    with open(COMMENT_LOG, "r") as f:
        data = json.load(f)
    return set(str(x) for x in data)


def save_commented(media_id: str, username: str):
    """Append a commented post to the log file."""
    data = []
    if os.path.exists(COMMENT_LOG):
        with open(COMMENT_LOG, "r") as f:
            data = json.load(f)
    data.append({"media_id": media_id, "username": username})
    with open(COMMENT_LOG, "w") as f:
        json.dump(data, f, indent=2)


def load_liked() -> set:
    """Load set of media IDs we've already liked."""
    if not os.path.exists(LIKE_LOG):
        return set()
    with open(LIKE_LOG, "r") as f:
        data = json.load(f)
    return set(str(x) for x in data)


def save_liked(media_id: str, username: str):
    """Append a liked post to the log file."""
    data = []
    if os.path.exists(LIKE_LOG):
        with open(LIKE_LOG, "r") as f:
            data = json.load(f)
    data.append({"media_id": media_id, "username": username})
    with open(LIKE_LOG, "w") as f:
        json.dump(data, f, indent=2)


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
    """Pick a random comment, avoiding recent repeats."""
    available = [c for c in COMMENTS if c not in used_recent]
    if not available:
        available = COMMENTS  # fallback if pool exhausted
    return random.choice(available)


def main():
    if not all([IG_USERNAME, IG_PASSWORD]):
        print("❌ Missing config in .env — check IG_USERNAME, IG_PASSWORD")
        return

    # 1. Login
    cl = login(IG_USERNAME, IG_PASSWORD)

    # 2. Get user info
    user_id = cl.user_id_from_username(IG_USERNAME)
    my_user_id_str = str(user_id)
    print(f"👤 Account: @{IG_USERNAME} (ID: {user_id})")

    # 3. Load already-commented and liked posts
    already_commented = load_commented()
    already_liked = load_liked()
    already_done = already_commented | already_liked
    print(f"📋 Already commented on: {len(already_commented)} posts")
    print(f"❤️  Already liked: {len(already_liked)} posts")

    # 4. Fetch user's posts and extract hashtags
    print(f"⏳ Scanning your last {NUM_POSTS_TO_SCAN} posts for hashtags...")
    my_medias = cl.user_medias(user_id, amount=NUM_POSTS_TO_SCAN)
    if not my_medias:
        print("❌ No posts found on your account.")
        return

    # Filter out very common/generic hashtags
    skip_tags = {"explorepage", "explore", "trending", "viral", "instagram", "instagood",
                 "photooftheday", "like", "follow", "love", "reels", "reelsinstagram",
                 "fyp", "foryou", "foryoupage"}

    all_hashtags = []
    for media in my_medias:
        caption = getattr(media, "caption_text", "") or ""
        tags = extract_hashtags(caption)
        # Pick one random hashtag per post for variety
        filtered = [t for t in tags if t not in skip_tags]
        if filtered:
            picked = random.choice(filtered)
            all_hashtags.append(picked)

    # Deduplicate but limit to MAX_NICHE_TAGS
    niche_hashtags = list(dict.fromkeys(all_hashtags))[:MAX_NICHE_TAGS]

    if not niche_hashtags:
        print("⚠️  No niche hashtags found in your posts. Exiting.")
        return

    print(f"🏷️  Found {len(niche_hashtags)} niche hashtags: {', '.join(niche_hashtags[:10])}{'...' if len(niche_hashtags) > 10 else ''}")

    # 5. Collect posts to comment on from hashtags
    print("\n🔍 Searching for popular posts via your hashtags...")
    candidate_posts = {}  # media_id -> {username, media, source}

    for tag in niche_hashtags:
        try:
            print(f"  📌 #{tag}...", end=" ", flush=True)
            top_medias = cl.hashtag_medias_top(tag, amount=5)
            count = 0
            skipped_india = 0
            for media in top_medias:
                uid = str(getattr(media, "user", None) and getattr(media.user, "pk", None) or "")
                username = getattr(media, "user", None) and getattr(media.user, "username", "") or ""

                # Skip own posts
                if uid == my_user_id_str:
                    continue
                # Skip already commented or liked
                if media.id in already_done:
                    continue
                # Skip non-India posts
                if not is_india_post(media, username):
                    skipped_india += 1
                    continue

                if media.id not in candidate_posts:
                    candidate_posts[media.id] = {
                        "username": username,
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
            if mid in already_done:
                continue

            # Build a minimal media object for India check
            media_obj = type("Media", (), {
                "id": mid,
                "code": media.get("code", ""),
                "pk": mid,
                "caption_text": "",
                "location": None,
            })()

            # Check India location via caption in the raw media dict
            caption = media.get("caption", {}) or {}
            if isinstance(caption, dict):
                media_obj.caption_text = caption.get("text", "") or ""

            location = media.get("location", {}) or {}
            if isinstance(location, dict):
                loc_obj = type("Location", (), {
                    "name": location.get("name", ""),
                    "short_name": location.get("short_name", ""),
                })()
                media_obj.location = loc_obj

            if not is_india_post(media_obj, username):
                explore_skipped += 1
                continue

            if mid not in candidate_posts:
                candidate_posts[mid] = {
                    "username": username,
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
        print("✅ No new posts to comment on. Try again later with fresh content.")
        return

    # 7. Pick posts to engage with
    to_engage = random.sample(list(candidate_posts.items()), min(COMMENT_COUNT, total_candidates))
    print(f"📝 Will engage with: {len(to_engage)} posts\n")

    # 8. Human-like engagement loop
    used_recent = set()
    liked_count = 0
    comment_count = 0
    skipped_count = 0
    fail_count = 0
    action_streak = 0

    for i, (media_id, info) in enumerate(to_engage, 1):
        username = info["username"]
        source = info["source"]

        # Simulate "viewing" the post first (human-like delay)
        view_delay = random.uniform(VIEW_DELAY_MIN, VIEW_DELAY_MAX)
        print(f"[{i}/{len(to_engage)}] 👀 Viewing @{username}'s post ({source})... ", end="", flush=True)
        time.sleep(view_delay)

        # Decide what actions to take
        will_like = random.random() < LIKE_CHANCE
        will_comment = random.random() < COMMENT_CHANCE if will_like else False

        # At least do one action per post (always like if nothing chosen)
        if not will_like:
            will_like = True
            will_comment = False

        try:
            actions = []

            # Like the post
            if will_like:
                cl.media_like(media_id)
                save_liked(media_id, username)
                liked_count += 1
                actions.append("❤️ liked")

            # Comment on the post (after like, naturally)
            if will_comment:
                comment = pick_comment(used_recent)
                used_recent.add(comment)
                if len(used_recent) > 5:
                    used_recent.pop()

                # Small pause between like and comment (like a human typing)
                type_delay = random.uniform(2, 6)
                print(f"{', '.join(actions)}... typing comment... ", end="", flush=True)
                time.sleep(type_delay)

                cl.media_comment(media_id, comment)
                save_commented(media_id, username)
                comment_count += 1
                actions.append(f'💬 "{comment[:35]}..."')

            print(f"✅ {', '.join(actions)}")
            action_streak += 1

        except Exception as e:
            print(f"❌ ({type(e).__name__}: {e})")
            fail_count += 1
            action_streak = 0

        # Human-like breaks between actions
        if i < len(to_engage):
            # After a burst of actions, take a longer "scrolling break"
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
    print(f"   ❌ Failed:    {fail_count}")
    print(f"   📁 Like log:  {LIKE_LOG}")
    print(f"   📁 Comment log: {COMMENT_LOG}")
    print("=" * 50)


if __name__ == "__main__":
    main()
