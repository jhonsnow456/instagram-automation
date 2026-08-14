"""
Shared utilities — file loaders, path constants, text helpers, logging setup.

All paths are resolved relative to the project root.
"""

import logging
import os
import re
import sys

from src.config import PROJECT_ROOT
from src.backoff import InstaError, handle_action_block

# ── File paths ──

SESSION_FILE = str(PROJECT_ROOT / "data" / "session.json")
DB_FILE = str(PROJECT_ROOT / "data" / "instagram.db")
SKIP_FILE = str(PROJECT_ROOT / "config" / "skip_accounts.txt")
BRANDS_FILE = str(PROJECT_ROOT / "config" / "protected_brands.txt")
REPOST_DIR = str(PROJECT_ROOT / "data" / "_reposts_tmp")
DATA_DIR = str(PROJECT_ROOT / "data")


# ── Logging setup ──

def setup_logging(level: int = logging.INFO):
    """Configure root logging to stdout (shared by all scripts)."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


# ── File loaders ──

def load_skip_accounts() -> set:
    """Load set of usernames to skip from skip_accounts.txt (one per line)."""
    if not os.path.exists(SKIP_FILE):
        return set()
    with open(SKIP_FILE, "r") as f:
        return set(line.strip().lower() for line in f if line.strip())


def load_protected_brands() -> set:
    """Load brand usernames that should NEVER be unfollowed (one per line)."""
    if not os.path.exists(BRANDS_FILE):
        return set()
    with open(BRANDS_FILE, "r") as f:
        return set(line.strip().lower() for line in f if line.strip())


# ── Text helpers ──

def fetch_followers_set(cl, username: str) -> dict:
    """Fetch all followers as {user_id: username}."""
    logger = logging.getLogger(__name__)
    logger.info(f"📥 Fetching @{username}'s followers (this may take a while)...")
    try:
        followers = cl.user_followers(cl.user_id_from_username(username), amount=0)
        return {str(uid): info.username for uid, info in followers.items()}
    except Exception as e:
        classified = InstaError(e)
        if classified.type == "action_block":
            handle_action_block(e, "fetch_followers")
        raise


def fetch_following_set(cl, username: str) -> dict:
    """Fetch all users the account follows as {user_id: username}."""
    logger = logging.getLogger(__name__)
    logger.info(f"📤 Fetching who @{username} follows (this may take a while)...")
    try:
        following = cl.user_following(cl.user_id_from_username(username), amount=0)
        return {str(uid): info.username for uid, info in following.items()}
    except Exception as e:
        classified = InstaError(e)
        if classified.type == "action_block":
            handle_action_block(e, "fetch_following")
        raise


def truncate(text: str, length: int = 50) -> str:
    """Truncate text to max length."""
    if not text:
        return "(no caption)"
    clean = re.sub(r"[#\s]+", " ", text).strip()
    return f"{clean[:length]}..." if len(clean) > length else clean


def extract_hashtags(text: str) -> list:
    """Extract hashtags from a caption string."""
    if not text:
        return []
    return [tag.lstrip("#").lower() for tag in re.findall(r"#(\w+)", text)]


def get_shortcode_from_url(url: str) -> str:
    """Extract the media shortcode from an Instagram post URL."""
    match = re.search(r"/p/([A-Za-z0-9_-]+)", url)
    if not match:
        raise ValueError(f"Could not extract shortcode from URL: {url}")
    return match.group(1)
