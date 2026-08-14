"""
Notification system for Instagram automation.

Supports:
  - Email via SMTP
  - Telegram bot messages
  - Console fallback (for local dev)

Configure in .env (via src.config).
"""

import logging
import smtplib
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from html import escape as html_escape

from src.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def notify(level: str, title: str, message: str = "", force: bool = False):
    """Send a notification if the level meets the threshold.

    force=True bypasses the NOTIFY_MIN_LEVEL threshold (used for daily summaries).
    """
    level_num = getattr(logging, level.upper(), logging.INFO)
    if not force and level_num < settings.NOTIFY_MIN_LEVEL:
        logger.debug(f"[{level}] {title}: {message}")
        return

    body = _build_body(level, title, message)

    _send_email(f"[{level.upper()}] {title}", body)
    _send_telegram(body)

    # Always log locally
    log_fn = getattr(logger, level.lower(), logger.info)
    log_fn(f"{title}: {message}")


def notify_error(title: str, message: str = ""):
    notify("ERROR", title, message)


def notify_warning(title: str, message: str = ""):
    notify("WARNING", title, message)


def notify_info(title: str, message: str = ""):
    notify("INFO", title, message)


def send_daily_summary(script: str, stats: dict):
    """Send a daily summary notification."""
    lines = [f"Script: {script}", ""]
    for key, val in stats.items():
        lines.append(f"  {key}: {val}")
    lines.append("")
    lines.append(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    notify("INFO", f"📊 Daily Summary — {script}", "\n".join(lines), force=True)


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------

def _send_email(subject: str, body: str):
    if not all([settings.NOTIFY_EMAIL_TO, settings.NOTIFY_EMAIL_USER, settings.NOTIFY_EMAIL_PASS]):
        return  # Email not configured

    msg = MIMEMultipart()
    msg["From"] = settings.NOTIFY_EMAIL_FROM
    msg["To"] = settings.NOTIFY_EMAIL_TO
    msg["Subject"] = f"🤖 InstaBot: {subject}"
    msg.attach(MIMEText(body, "plain"))

    try:
        with smtplib.SMTP(settings.NOTIFY_EMAIL_SMTP, settings.NOTIFY_EMAIL_PORT) as server:
            server.starttls()
            server.login(settings.NOTIFY_EMAIL_USER, settings.NOTIFY_EMAIL_PASS)
            server.sendmail(settings.NOTIFY_EMAIL_FROM, settings.NOTIFY_EMAIL_TO, msg.as_string())
        logger.info(f"Email sent: {subject}")
    except Exception as e:
        logger.error(f"Email failed: {e}")


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------

def _send_telegram(text: str):
    if not all([settings.NOTIFY_TELEGRAM_BOT_TOKEN, settings.NOTIFY_TELEGRAM_CHAT_ID]):
        return  # Telegram not configured

    import urllib.request
    import json

    url = f"https://api.telegram.org/bot{settings.NOTIFY_TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = json.dumps({
        "chat_id": settings.NOTIFY_TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
    }).encode()

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                logger.info("Telegram notification sent")
    except Exception as e:
        logger.error(f"Telegram notification failed: {e}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_body(level: str, title: str, message: str) -> str:
    emoji = {"ERROR": "🚨", "WARNING": "⚠️", "INFO": "ℹ️", "CRITICAL": "🔴"}.get(level, "📢")
    safe_title = html_escape(title)
    safe_message = html_escape(message)
    return (
        f"{emoji} <b>{safe_title}</b>\n"
        f"\n"
        f"{safe_message}\n"
        f"\n"
        f"<i>{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</i>"
    )
