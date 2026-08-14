"""
Instagram login — handles session reuse and 2FA.

Usage:
    from src.login import login
    cl = login()  # uses settings from .env
"""

import os
import logging

from instagrapi import Client

from src.config import settings
from src.utils import SESSION_FILE
from src.backoff import InstaError

logger = logging.getLogger(__name__)

try:
    import fcntl
except ImportError:  # non-POSIX fallback (no cross-process locking)
    fcntl = None


def _acquire_session_lock():
    """Lock the session file so concurrent processes can't write it at once."""
    lock_path = f"{SESSION_FILE}.lock"
    lock_fd = open(lock_path, "w")
    if fcntl:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
    return lock_fd


def login(
    username: str = "",
    password: str = "",
    verification_code: str = "",
    client: Client = None,
) -> Client:
    """Log into Instagram, reusing session if possible.

    Args:
        username: Instagram username (defaults to settings.IG_USERNAME)
        password: Instagram password (defaults to settings.IG_PASSWORD)
        verification_code: 2FA code (defaults to settings.IG_VERIFICATION_CODE)
        client: Optional pre-configured Client instance

    Returns:
        Authenticated Client instance

    Raises:
        ValueError: If credentials are missing or 2FA is required but not provided
    """
    username = username or settings.IG_USERNAME
    password = password or settings.IG_PASSWORD
    verification_code = verification_code or settings.IG_VERIFICATION_CODE

    cl = client or Client()

    # Try to reuse existing session
    if os.path.exists(SESSION_FILE):
        cl.load_settings(SESSION_FILE)
        try:
            cl.get_timeline_feed()
            logger.info("✅ Logged in using saved session")
            return cl
        except Exception as e:
            classified = InstaError(e)
            if classified.is_fatal():
                raise
            logger.warning("⚠️ Saved session expired, logging in fresh...")
            os.remove(SESSION_FILE)

    # Fresh login
    if not all([username, password]):
        raise ValueError("Missing IG_USERNAME or IG_PASSWORD in .env")

    # Lock so concurrent orchestrator processes don't write session.json at once
    lock = _acquire_session_lock()
    try:
        try:
            cl.login(username, password, verification_code=verification_code)
        except Exception as e:
            classified = InstaError(e)
            if classified.type != "challenge":
                raise
            # 2FA is required — only prompt if we don't already have a code
            if not verification_code:
                try:
                    verification_code = input("🔐 Enter 2FA verification code: ").strip()
                except (EOFError, KeyboardInterrupt):
                    raise ValueError(
                        "2FA code required but none provided. "
                        "Set IG_VERIFICATION_CODE in .env for headless mode."
                    )
            cl.login(username, password, verification_code=verification_code)

        cl.dump_settings(SESSION_FILE)
    finally:
        lock.close()

    logger.info("✅ Logged in with username/password")
    return cl
