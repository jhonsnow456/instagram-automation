"""
Notification system for Instagram automation.

Supports:
  - Email via SMTP
  - Telegram bot messages
  - Console fallback (for local dev)

Configure in .env:
  NOTIFY_EMAIL_TO=you@example.com
  NOTIFY_EMAIL_FROM=alerts@yourdomain.com
  NOTIFY_EMAIL_SMTP=smtp.gmail.com
  NOTIFY_EMAIL_PORT=587
  NOTIFY_EMAIL_USER=alerts@yourdomain.com
  NOTIFY_EMAIL_PASS=your-app-password

  NOTIFY_TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
  NOTIFY_TELEGRAM_CHAT_ID=-1001234567890
"""

import os
import smtplib
import logging
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

EMAIL_TO = os.getenv("NOTIFY_EMAIL_TO", "")
EMAIL_FROM = os.getenv("NOTIFY_EMAIL_FROM", EMAIL_TO)
EMAIL_SMTP = os.getenv("NOTIFY_EMAIL_SMTP", "smtp.gmail.com")
EMAIL_PORT = int(os.getenv("NOTIFY_EMAIL_PORT", "587"))
EMAIL_USER = os.getenv("NOTIFY_EMAIL_USER", EMAIL_FROM)
EMAIL_PASS = os.getenv("NOTIFY_EMAIL_PASS", "")

TG_TOKEN = os.getenv("NOTIFY_TELEGRAM_BOT_TOKEN", "")
TG_CHAT_ID = os.getenv("NOTIFY_TELEGRAM_CHAT_ID", "")

# Level threshold: only send notifications at or above this level
# DEBUG=10, INFO=20, WARNING=30, ERROR=40, CRITICAL=50
MIN_LEVEL = int(os.getenv("NOTIFY_MIN_LEVEL", "30"))  # default: WARNING+


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def notify(level: str, title: str, message: str = ""):
    """Send a notification if the level meets the threshold."""
    level_num = getattr(logging, level.upper(), logging.INFO)
    if level_num < MIN_LEVEL:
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

    notify("INFO", f"📊 Daily Summary — {script}", "\n".join(lines))


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------

def _send_email(subject: str, body: str):
    if not all([EMAIL_TO, EMAIL_USER, EMAIL_PASS]):
        return  # Email not configured

    msg = MIMEMultipart()
    msg["From"] = EMAIL_FROM
    msg["To"] = EMAIL_TO
    msg["Subject"] = f"🤖 InstaBot: {subject}"
    msg.attach(MIMEText(body, "plain"))

    try:
        with smtplib.SMTP(EMAIL_SMTP, EMAIL_PORT) as server:
            server.starttls()
            server.login(EMAIL_USER, EMAIL_PASS)
            server.sendmail(EMAIL_FROM, EMAIL_TO, msg.as_string())
        logger.info(f"Email sent: {subject}")
    except Exception as e:
        logger.error(f"Email failed: {e}")


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------

def _send_telegram(text: str):
    if not all([TG_TOKEN, TG_CHAT_ID]):
        return  # Telegram not configured

    import urllib.request
    import json

    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    payload = json.dumps({
        "chat_id": TG_CHAT_ID,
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
    return (
        f"{emoji} <b>{title}</b>\n"
        f"\n"
        f"{message}\n"
        f"\n"
        f"<i>{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</i>"
    )
