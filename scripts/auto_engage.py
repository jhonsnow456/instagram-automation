#!/usr/bin/env python3
"""
Auto-engage: Find posts via your hashtags + explore, then like/comment/follow/repost.

Server-hardened version with:
  - Rate limiting (src.ratelimit)
  - Error backoff (src.backoff)
  - Schedule guard (src.schedule)
  - Notifications (src.notify)
"""

import logging
import os
import random
import re
import sys
import time

from instagrapi import Client

from src.config import settings
from src.db import init
from src.db import has_commented, has_liked, has_reposted
from src.db import save_liked, save_commented, save_followed, save_reposted
from src.db import count_commented, count_liked, count_followed, count_reposted
from src.login import login
from src.utils import REPOST_DIR, extract_hashtags as _extract_hashtags
from src import notify
from src.backoff import InstaError, handle_action_block, handle_challenge, is_paused, wait_if_paused
from src.ratelimit import check_rate, record_action, limiter
from src.schedule import get_local_time, is_within_hours, should_skip_today

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# Human-like behavior settings
LIKE_CHANCE = 0.7
COMMENT_CHANCE = 0.3
FOLLOW_CHANCE = 0.08
REPOST_CHANCE = 0.02
PROFILE_VISIT_CHANCE = 0.4
VIEW_DELAY_MIN = 5
VIEW_DELAY_MAX = 20
ACTION_BURST_MAX = 2
LONG_BREAK_MIN = 30
LONG_BREAK_MAX = 90
TYPO_CHANCE = 0.08
DUO_LIKE_CHANCE = 0.2
MAX_FOLLOW_PER_SESSION = 2
MAX_REPOST_PER_SESSION = 1

# Natural Hinglish comments
COMMENTS = [
    "Kya baat hai! 🔥", "Bahut badhiya yaar", "Ek number 👌", "Zabardast!",
    "Sach mein kamaal", "Bhaiiii 🤤", "This is IT 🔥", "Solid solid",
    "No words bro", "Craving intensifies 😭",
    "Yeh dekh ke bhook lag gayi ab toh 🍛", "Must try karna padega isey",
    "Kya shot hai yaar! Photography on point 📸", "Yeh kaun sa hidden gem khod laya 😱",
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
    "Next weekend spoilt ho gaya ab isey 😑",
    "This is the kinda content I open Instagram for 💯",
    "Tag kar diya apne saath jaane wale ko 👀",
    "Aaisa influencer kyu nahi dekha pehle 😭",
    "Seriously kitna authentic hai ye page",
    "Ab tak 50 baar dekh chuka hoon, still craving 🤤",
    "Tell me I'm not the only one coming back to this",
    "Yeh plating toh michelin restaurant ka level hai 🍽️",
    "Spice levels toh thik lagti hain, notes add kar liya",
    "Photography ka angle perfect hai, iska secrets kya?",
    "Portion dekhke samjh aa gaya value for money real hai",
    "Ye jab tak kholo nahi toh list incomplete hai mere",
    "Owner ka passion dikhta hai har cheez mein 👌",
    "Taste testers ho gaye hain toh bias bolo na 😄",
    "Ye video dekh ke career badal doon? (serious question)",
    "Ab apne meri diet plan barbaad kar di 😤",
    "Sirf dekhne se weight bad gaya mera 💀",
    "Ghar par attempt karunga fir ghar kharab kar dunga",
    "Ye dekhne ke liye hi Instagram download kiya tha 📱",
    "Plot twist: Ye asal mein restaurant ka owner hai jo undercover hai 🕵️",
    "Agar yeh account fake nikla toh mera trust issues relapse ho jayenge 💔",
    "Isko award dena chahiye bas content ke liye",
    "Ye account check kar raha hoon daily, addict ban gaya 🙃",
    "Meri bandi ko pata nahi chalega ke main yahan 'research' kar raha hoon 😶",
    "Finally found a page that doesn't scream 'help me get famous'",
    "Ye sab iska hobby hai ya literally kaise time nikalta hai 😩",
    "Follow karte time ka 'notification on' set kar diya immediately",
    "Agar ye band ho gaya toh internet bhi unnecessary ho gaya",
    "Everyone needs a hobby. This person chose EXCELLENCE 🎯",
    "Trending ho gaya hota ye account agar bots nahi hote 🤖",
    "Ye dekh ke samjh gaya ki meri life choices galat hain 😂",
    "Room bhar lo, ye content toh free hi jaroor milega 💸",
    "Ek din isko zyada followers mile toh main apni bio mein 'woh discover kiya tha' likhunge 😌",
    "Ye account dekh dekh ke main bhi content creator ban gaya... mentally 🧠",
    "Kya feeling hai jab tu ek account ko notice marte ho pehle se jab baaki ko pata chale",
    "Plot twist: Main apni next salary iska appreciation mein donate kar dunga",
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
    if random.random() < 0.15:
        pause = random.uniform(15, 60)
        logger.info(f"  📱 Distracted for a moment ({pause:.0f}s)...")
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
        caption_text = getattr(media, "caption_text", "") or ""
        media_type = getattr(media, "media_type", 1)

        if media_type in (2, "video", "Video"):
            logger.info("downloading video...")
            result = cl.video_download(media.id)
            if isinstance(result, dict):
                media_path = result.get("filepath", "")
            else:
                media_path = str(result)
            if not media_path or not os.path.exists(media_path):
                logger.warning("failed (download error)")
                return ""
            ext = "mp4"
        else:
            logger.info("downloading photo...")
            result = cl.photo_download(media.id)
            if isinstance(result, dict):
                media_path = result.get("filepath", "")
            else:
                media_path = str(result)
            if not media_path or not os.path.exists(media_path):
                logger.warning("failed (download error)")
                return ""
            ext = "jpg"

        credit_line = random.choice(REPOST_CREDITS).format(username=username)
        repost_caption = f"{credit_line}\n\n"

        original_tags = _extract_hashtags(caption_text)
        if original_tags:
            repost_caption += " ".join(f"#{t}" for t in original_tags[:15])

        if ext == "mp4":
            logger.info("uploading video repost...")
            new_media = cl.video_upload_to_feed(media_path, repost_caption)
        else:
            logger.info("uploading photo repost...")
            new_media = cl.photo_upload_to_feed(media_path, repost_caption)

        new_id = ""
        if new_media:
            new_id = str(getattr(new_media, "id", getattr(new_media, "pk", "")))

        if os.path.exists(media_path):
            os.remove(media_path)

        return new_id

    except Exception as e:
        classified = InstaError(e)
        if classified.type == "action_block":
            handle_action_block(e, "repost")
        logger.error(f"repost failed ({type(e).__name__}: {e})")
        return ""


def safe_action(fn, action_type: str, label: str = ""):
    """Execute an Instagram action with rate limit check and error handling."""
    if is_paused():
        wait_if_paused()

    if not check_rate(action_type):
        logger.warning(f"Skipping {label or action_type}: rate limited")
        return False

    try:
        result = fn()
        record_action(action_type)
        return True
    except Exception as e:
        classified = InstaError(e)

        if classified.type == "action_block":
            handle_action_block(e, label or action_type)
        elif classified.type == "challenge":
            handle_challenge(e)
            raise
        elif classified.type == "session_expired":
            notify.notify_error(
                "🔐 Session expired during action",
                f"Action: {label or action_type}\nError: {e}"
            )
            raise
        else:
            logger.warning(f"Action failed ({label or action_type}): {e}")

        return False


def main():
    # Pre-flight checks
    if not all([settings.IG_USERNAME, settings.IG_PASSWORD]):
        logger.error("❌ Missing config — check IG_USERNAME, IG_PASSWORD")
        notify.notify_error("❌ Config Error", "Missing IG_USERNAME or IG_PASSWORD in .env")
        return

    if should_skip_today():
        logger.info("🎲 Skipping today (random skip)")
        return

    if not is_within_hours():
        logger.warning(
            f"⏸️ Outside allowed hours ({get_local_time().strftime('%H:%M')}). "
            f"Window: {settings.SCHEDULE_START_HOUR}:00-"
            f"{settings.SCHEDULE_END_HOUR}:00. Exiting."
        )
        return

    init()

    try:
        cl = login()
    except Exception:
        return

    user_id = cl.user_id_from_username(settings.IG_USERNAME)
    my_user_id_str = str(user_id)
    logger.info(f"👤 Account: @{settings.IG_USERNAME} (ID: {user_id})")

    logger.info(f"📋 Already commented on: {count_commented()} posts")
    logger.info(f"❤️  Already liked: {count_liked()} posts")
    logger.info(f"👥 Previously followed: {count_followed()} users")

    # Fetch user's posts and extract hashtags
    logger.info(f"\n⏳ Scanning your last {settings.NUM_POSTS_TO_SCAN} posts for hashtags...")
    my_medias = cl.user_medias(user_id, amount=settings.NUM_POSTS_TO_SCAN)
    if not my_medias:
        logger.error("❌ No posts found on your account.")
        return

    skip_tags = {"explorepage", "explore", "trending", "viral", "instagram", "instagood",
                 "photooftheday", "like", "follow", "love", "reels", "reelsinstagram",
                 "fyp", "foryou", "foryoupage"}

    all_hashtags = []
    for media in my_medias:
        caption = getattr(media, "caption_text", "") or ""
        tags = _extract_hashtags(caption)
        filtered = [t for t in tags if t not in skip_tags]
        if filtered:
            picked = random.choice(filtered)
            all_hashtags.append(picked)

    niche_hashtags = list(dict.fromkeys(all_hashtags))[:settings.MAX_NICHE_TAGS]

    if not niche_hashtags:
        logger.warning("⚠️ No niche hashtags found in your posts. Exiting.")
        return

    logger.info(f"🏷️  Found {len(niche_hashtags)} niche hashtags: {', '.join(niche_hashtags)}")

    # Collect posts from hashtags
    logger.info("\n🔍 Searching for popular posts via your hashtags...")
    candidate_posts = {}

    for tag in niche_hashtags:
        try:
            logger.info(f"  📌 #{tag}...")
            top_medias = cl.hashtag_medias_top(tag, amount=5)
            count = 0
            skipped_india = 0
            for media in top_medias:
                uid = str(getattr(media, "user", None) and getattr(media.user, "pk", None) or "")
                username = getattr(media, "user", None) and getattr(media.user, "username", "") or ""

                if uid == my_user_id_str:
                    continue
                if has_commented(media.id) or has_liked(media.id):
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
            msg = f"    {count} new"
            if skipped_india:
                msg += f" ({skipped_india} non-India skipped)"
            logger.info(msg)
        except Exception as e:
            classified = InstaError(e)
            if classified.type == "action_block":
                handle_action_block(e, f"hashtag_scan:{tag}")
            logger.warning(f"    error ({e})")

    # Also grab from Explore page
    logger.info("\n🌐 Checking Explore page for more posts...")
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
            if has_commented(mid) or has_liked(mid):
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
        logger.info(msg)
    except Exception as e:
        logger.warning(f"  ⚠️  Explore failed: {e}")

    total_candidates = len(candidate_posts)
    logger.info(f"\n📊 Total candidate posts: {total_candidates}")

    if total_candidates == 0:
        logger.info("✅ No new posts to engage with. Try again later.")
        return

    to_engage = random.sample(list(candidate_posts.items()), min(settings.COMMENT_COUNT, total_candidates))
    logger.info(f"📝 Will engage with: {len(to_engage)} posts\n")

    posts_by_user = {}
    for mid, info in to_engage:
        uid = info["user_id"]
        if uid not in posts_by_user:
            posts_by_user[uid] = []
        posts_by_user[uid].append((mid, info))

    # Engagement loop
    used_recent = set()
    liked_count = 0
    comment_count = 0
    followed_count = 0
    reposted_count = 0
    fail_count = 0
    action_streak = 0

    engaged_user_ids = set()

    for i, (media_id, info) in enumerate(to_engage, 1):
        username = info["username"]
        user_id_val = info["user_id"]

        if is_paused():
            logger.info("⏸️ Global pause active, waiting...")
            if not wait_if_paused():
                logger.info("Pause lifted, continuing.")

        if random.random() < PROFILE_VISIT_CHANCE:
            logger.info(f"[{i}/{len(to_engage)}] 🏠 Visiting @{username}'s profile...")
            try:
                cl.user_info(user_id_val)
                profile_delay = random.uniform(3, 10)
                logger.info(f"browsing ({profile_delay:.0f}s)...")
                time.sleep(profile_delay)
            except Exception:
                pass

        view_delay = random.uniform(VIEW_DELAY_MIN, VIEW_DELAY_MAX)
        logger.info(f"👀 Viewing post ({view_delay:.0f}s)...")
        time.sleep(view_delay)

        distracted_pause()

        will_like = random.random() < LIKE_CHANCE
        will_comment = random.random() < COMMENT_CHANCE if will_like else False
        will_follow = (
            random.random() < FOLLOW_CHANCE
            and user_id_val not in engaged_user_ids
            and followed_count < MAX_FOLLOW_PER_SESSION
        )
        will_repost = (
            random.random() < REPOST_CHANCE
            and not has_reposted(media_id)
            and reposted_count < MAX_REPOST_PER_SESSION
        )

        if not will_like:
            will_like = True
            will_comment = False

        actions = []

        if will_like:
            ok = safe_action(lambda: cl.media_like(media_id), "like", f"like:@{username}")
            if ok:
                save_liked(media_id, username)
                liked_count += 1
                actions.append("❤️")

                if random.random() < DUO_LIKE_CHANCE and user_id_val in posts_by_user:
                    other_posts = posts_by_user[user_id_val]
                    others = [(m, inf) for m, inf in other_posts if m != media_id]
                    if others:
                        other_id, other_info = random.choice(others)
                        ok2 = safe_action(lambda: cl.media_like(other_id), "like", f"duo-like:@{other_info['username']}")
                        if ok2:
                            save_liked(other_id, other_info["username"])
                            liked_count += 1
                            actions.append("❤️×2")

        if will_comment:
            comment = pick_comment(used_recent)
            used_recent.add(comment)
            if len(used_recent) > 5:
                used_recent.pop()

            type_delay = random.uniform(2, 6)
            logger.info(f"typing ({type_delay:.0f}s)...")
            time.sleep(type_delay)

            ok = safe_action(lambda: cl.media_comment(media_id, comment), "comment", f"comment:@{username}")
            if ok:
                save_commented(media_id, username)
                comment_count += 1
                actions.append(f'💬 "{comment[:30]}..."')

        if will_follow:
            ok = safe_action(lambda: cl.user_follow(user_id_val), "follow", f"follow:@{username}")
            if ok:
                save_followed(user_id_val, username, time.time() + random.uniform(24, 48) * 3600)
                followed_count += 1
                engaged_user_ids.add(user_id_val)
                actions.append("➕ followed")

        if will_repost:
            logger.info(f"🔄 Reposting from @{username}...")
            new_media_id = repost_media(cl, info["media"], username)
            if new_media_id:
                save_reposted(media_id, username, new_media_id)
                reposted_count += 1
                actions.append("🔄 reposted")
            else:
                actions.append("🔄 repost failed")

        if actions:
            logger.info(f"{' '.join(actions)}")
            action_streak += 1
        else:
            logger.info("no actions taken")

        if i < len(to_engage):
            if action_streak >= ACTION_BURST_MAX:
                break_delay = random.uniform(LONG_BREAK_MIN, LONG_BREAK_MAX)
                action_streak = 0
                logger.info(f"  🧘 Taking a scrolling break ({break_delay:.0f}s)...\n")
            else:
                break_delay = random.uniform(settings.COMMENT_DELAY_MIN * 60, settings.COMMENT_DELAY_MAX * 60)

            mins = int(break_delay // 60)
            secs = int(break_delay % 60)
            logger.info(f"  ⏸️  Next post in {mins}m {secs}s...\n")
            time.sleep(break_delay)

    stats = {
        "Liked": liked_count,
        "Commented": comment_count,
        "Followed": followed_count,
        "Reposted": reposted_count,
        "Failed": fail_count,
        "Rate limits": limiter.status(),
    }

    logger.info("\n" + "=" * 50)
    logger.info("🏁 Done!")
    for key, val in stats.items():
        logger.info(f"   {key}: {val}")
    logger.info("=" * 50)

    notify.send_daily_summary("auto_engage", stats)


if __name__ == "__main__":
    main()
