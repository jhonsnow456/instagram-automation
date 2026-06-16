"""
Error handling with exponential backoff and Instagram-specific error detection.

Catches and classifies Instagram API errors:
  - Rate limit / action block  → pause for hours
  - Challenge / 2FA required  → notify immediately, pause
  - Session expired            → notify, attempt re-login
  - Transient network error   → retry with backoff
  - Permanent error            → log, skip, continue
"""

import time
import random
import logging
from functools import wraps

from notify import notify_error, notify_warning

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Error classification
# ---------------------------------------------------------------------------

ACTION_BLOCK_KEYWORDS = {
    "feedback_required",
    "feedback_message",
    "try again later",
    "action_blocked",
    "rate_limit",
    "rate limited",
    "spam",
    "challenge_required",
    "two_factor_required",
    "login_required",
    "checkpoint_required",
    "please wait",
    "sorry, we",
    "temporarily blocked",
}


class InstaError:
    """Classified Instagram error."""

    def __init__(self, error: Exception):
        self.original = error
        self.msg = str(error).lower()
        self.type = self._classify()

    def _classify(self) -> str:
        msg = self.msg
        if "challenge" in msg or "checkpoint" in msg:
            return "challenge"
        if "two_factor" in msg or "2fa" in msg or "verification" in msg:
            return "challenge"
        if "login_required" in msg or "session" in msg or "logged out" in msg:
            return "session_expired"
        if "connection" in msg or "timeout" in msg or "network" in msg:
            return "network"
        if any(kw in msg for kw in ACTION_BLOCK_KEYWORDS):
            return "action_block"
        if "media" in msg and ("deleted" in msg or "not found" in msg):
            return "not_found"
        return "unknown"

    def is_fatal(self) -> bool:
        return self.type in ("challenge", "session_expired")

    def is_transient(self) -> bool:
        return self.type in ("network", "action_block")


# ---------------------------------------------------------------------------
# Backoff state (module-level singleton)
# ---------------------------------------------------------------------------

_global_paused_until = 0.0


def pause_until(timestamp: float):
    """Pause all actions until a given Unix timestamp."""
    global _global_paused_until
    _global_paused_until = timestamp
    wait = timestamp - time.time()
    if wait > 0:
        mins = int(wait // 60)
        secs = int(wait % 60)
        notify_warning(
            "⏸️ Action block detected",
            f"Pausing all actions for {mins}m {secs}s",
        )
        logger.warning(f"Global pause until {time.strftime('%H:%M:%S', time.localtime(timestamp))}")


def is_paused() -> bool:
    return time.time() < _global_paused_until


def pause_remaining() -> float:
    return max(0, _global_paused_until - time.time())


def wait_if_paused():
    """Block until the global pause is over. Returns True if we waited."""
    remaining = pause_remaining()
    if remaining <= 0:
        return False

    mins = int(remaining // 60)
    secs = int(remaining % 60)
    logger.info(f"Waiting out pause: {mins}m {secs}s remaining...")
    time.sleep(remaining)
    return True


# ---------------------------------------------------------------------------
# Retry decorator
# ---------------------------------------------------------------------------

def retry(
    max_retries: int = 3,
    base_delay: float = 5,
    max_delay: float = 120,
    jitter: float = 0.3,
):
    """Retry a function with exponential backoff on transient errors.

    Usage:
        @retry(max_retries=3)
        def like_post(media_id):
            cl.media_like(media_id)
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            last_err = None
            for attempt in range(1, max_retries + 1):
                try:
                    return fn(*args, **kwargs)
                except Exception as e:
                    classified = InstaError(e)
                    last_err = e

                    if classified.is_fatal():
                        logger.error(f"Fatal error in {fn.__name__}: {e}")
                        raise

                    if classified.is_transient():
                        delay = min(base_delay * (2 ** (attempt - 1)), max_delay)
                        delay *= random.uniform(1 - jitter, 1 + jitter)
                        logger.warning(
                            f"Retry {attempt}/{max_retries} for {fn.__name__} "
                            f"({classified.type}): {e}. Waiting {delay:.0f}s"
                        )
                        time.sleep(delay)
                    else:
                        logger.error(f"Unknown error in {fn.__name__}: {e}")
                        raise

            raise last_err
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Action block handler
# ---------------------------------------------------------------------------

ACTION_BLOCK_PENALTY_HOURS = int(
    __import__("os").getenv("ACTION_BLOCK_PENALTY_HOURS", "6")
)


def handle_action_block(error: Exception, action_name: str = ""):
    """Handle a detected action block: pause and notify."""
    classified = InstaError(error)
    pause_hours = ACTION_BLOCK_PENALTY_HOURS + random.uniform(0, 2)
    pause_secs = pause_hours * 3600
    until = time.time() + pause_secs

    pause_until(until)

    name = action_name or "unknown action"
    notify_error(
        f"🚫 Action block on: {name}",
        f"Error: {error}\n"
        f"Type: {classified.type}\n"
        f"Paused for {pause_hours:.1f} hours (until {time.strftime('%H:%M:%S', time.localtime(until))})"
    )

    logger.warning(f"Action block on {name}: pausing {pause_hours:.1f}h")


def handle_challenge(error: Exception):
    """Handle a challenge/2FA request: notify immediately and pause indefinitely."""
    notify_error(
        "🔐 Challenge / 2FA Required",
        f"Instagram is demanding verification.\n"
        f"Error: {error}\n"
        f"You need to manually resolve this by logging in on a browser or device.\n"
        f"The script will stop until this is resolved."
    )

    # Pause for 24 hours — user needs to intervene
    pause_until(time.time() + 86400)

    logger.critical(f"Challenge required: {error}")
