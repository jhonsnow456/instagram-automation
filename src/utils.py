"""
Shared utilities — file loaders, path constants, text helpers.

All paths are resolved relative to the project root.
"""

import os
import re

from src.config import PROJECT_ROOT

# ── File paths ──

SESSION_FILE = str(PROJECT_ROOT / "data" / "session.json")
DB_FILE = str(PROJECT_ROOT / "data" / "instagram.db")
SKIP_FILE = str(PROJECT_ROOT / "config" / "skip_accounts.txt")
BRANDS_FILE = str(PROJECT_ROOT / "config" / "protected_brands.txt")
REPOST_DIR = str(PROJECT_ROOT / "data" / "_reposts_tmp")
DATA_DIR = str(PROJECT_ROOT / "data")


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
