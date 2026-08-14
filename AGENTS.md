# Instagram Automation — AGENTS.md

## Overview

Instagram growth automation bot using `instagrapi` (unofficial Instagram API). Runs engagement (likes/comments/follows/reposts), DMs likers, auto follow-backs, follow-up DMs, and follower auditing.

**Stack**: Python 3.14+, instagrapi, SQLite, no web framework. Designed for headless server deployment.

## Architecture

```
├── main.py                     # Interactive launcher (menu, not used in prod)
├── panel.py                    # Textual terminal UI (control panel, run via python panel.py)
├── deploy.sh                   # Server start script (uses orchestrator)
├── instagram-automation.service # systemd unit file for Linux servers
├── config/
│   ├── skip_accounts.txt       # Never DM these usernames (one per line)
│   └── protected_brands.txt    # Never unfollow these usernames
├── data/                       # Runtime state (gitignored)
│   ├── instagram.db            # SQLite DB
│   ├── session.json            # Saved Instagram session
│   └── exports/                # CSV exports from followers_audit
├── src/                        # Shared library (imported by scripts/)
│   ├── config.py               # Settings from .env (lazy properties)
│   ├── login.py                # Instagram auth with session reuse + 2FA
│   ├── db.py                   # SQLite CRUD helpers (one func per query)
│   ├── dms.py                  # Shared DM message + send_dms() helper (dedup/delays)
│   ├── utils.py                # Path constants, file loaders, text helpers, fetch sets
│   ├── backoff.py              # Error classification + action-block handling
│   ├── ratelimit.py            # Rolling-window rate limiter (per hour/day)
│   ├── schedule.py             # Timezone guard + stochastic scheduling
│   └── notify.py               # Email + Telegram notifications
└── scripts/                    # Runnable entry points (python -m scripts.<name>)
    ├── auto_engage.py          # Like/comment/follow/repost via hashtags + explore
    ├── dm_likers.py            # DM likers of a single post
    ├── dm_all_posts.py         # DM likers across multiple selected posts
    ├── follow_back.py          # Auto follow-back + unfollow detection
    ├── followup.py             # Follow-up DMs (30-day cooldown, max 3)
    ├── followers_audit.py      # Audit followers, CSV export, unfollow
    ├── health_check.py         # Session/API health check
    └── orchestrate.py          # Server orchestrator (runs scripts concurrently)
```

## Key Patterns

### Script structure
Every script in `scripts/` is a module with a `main()` function, run via `python -m scripts.<name>`. Scripts import shared functionality from `src/`.

### Login pattern
```python
from src.login import login
cl = login()  # auto-reuses session.json, handles 2FA
```

### Error handling pattern
```python
from src.backoff import InstaError, handle_action_block, handle_challenge

try:
    cl.media_like(media_id)
except Exception as e:
    classified = InstaError(e)
    if classified.type == "action_block":
        handle_action_block(e, "like")
    elif classified.type == "challenge":
        handle_challenge(e)
        raise
    elif classified.type == "session_expired":
        notify.notify_error("Session expired", str(e))
        raise
    # else: log and continue
```

### Safe action wrapper (used in auto_engage)
```python
from src.ratelimit import check_rate, record_action

def safe_action(fn, action_type, label=""):
    if is_paused():
        wait_if_paused()
    if not check_rate(action_type):
        return False
    try:
        result = fn()
        record_action(action_type)
        return True
    except Exception as e:
        # handle via InstaError classification
```

### Rate limiting
```python
from src.ratelimit import limiter

if not limiter.can_act("like"):
    return  # hourly/daily limit hit
limiter.record("like")
```

### Schedule guard
```python
from src.schedule import is_within_hours, should_skip_today

if should_skip_today():     # 12% random skip
    return
if not is_within_hours():   # e.g. 8am-11pm IST
    return
```

### Notifications
```python
from src import notify

notify.notify_error("Title", "Message body")
notify.notify_warning("Title", "Message")
notify.notify_info("Title", "Message")
notify.send_daily_summary("script_name", {"key": "value"})
```

### DB pattern
```python
from src.db import has_messaged, save_messaged, init

init()  # ensures tables exist
if not has_messaged(user_id):
    save_messaged(user_id, username)
```

## Database Schema (SQLite — `data/instagram.db`)

| Table | Columns | Purpose |
|-------|---------|---------|
| `commented_posts` | media_id (PK), username, created_at | Dedup comments |
| `liked_posts` | media_id (PK), username, created_at | Dedup likes |
| `followed_users` | user_id (PK), username, followed_at, check_after, unfollowed, unfollowed_at | Track follows via engagement |
| `messaged_users` | user_id (PK), username, created_at | Dedup DMs |
| `follow_backs` | user_id (PK), username, followed_at, check_after, unfollowed, unfollowed_at | Track follow-backs |
| `followup_attempts` | user_id (PK), username, attempt_count, last_attempt_at | Track follow-up DMs |
| `reposted_posts` | media_id (PK), username, reposted_media_id, created_at | Dedup reposts |

## Configuration (.env)

All config is loaded lazily via `src/config.py` Settings class. Never hardcode secrets. Key settings:

- `IG_USERNAME` / `IG_PASSWORD` — credentials
- `POST_URL` — single post URL for dm_likers
- `COMMENT_COUNT`, `NUM_POSTS_TO_SCAN`, etc. — engagement tuning
- `RATE_*` — per-hour limits for each action type
- `SCHEDULE_*` — timezone, active hours, skip chance
- `NOTIFY_*` — email (SMTP) and/or Telegram alerts

## Running

```bash
source env/bin/activate

# Single run
python -m scripts.auto_engage
python -m scripts.health_check

# Server mode (loops every 4h)
python -m scripts.orchestrate --loop
# or
./deploy.sh loop
```

## Server Deployment

- **systemd**: Edit paths in `instagram-automation.service`, copy to `/etc/systemd/system/`, enable.
- **Orchestrator**: `scripts/orchestrate.py` runs all tasks concurrently via asyncio subprocesses, loops with 4h interval.
- **Cron**: Alternative — schedule individual scripts via cron (examples in README).

## Important Notes

- **Residential IP strongly recommended** — datacenter IPs (AWS, DO, Hetzner) get flagged. If deploying to cloud, pair with a residential proxy.
- **Session persistence**: `data/session.json` is preserved; deleting it forces a fresh login (with potential 2FA challenge).
- **2FA**: Must set `IG_VERIFICATION_CODE` in `.env` for headless/server mode, or the script will prompt at stdin.
- **SQLite**: Uses WAL mode + busy timeout — safe for concurrent access. Orchestrate runs scripts as concurrent subprocesses; `dm_all_posts` runs headlessly via its `--all` flag (it has an interactive mode for manual use).
- **Concurrent rate limiting**: each script is its own process with its own in-memory rate limiter. `auto_engage` is the only script that uses `src.ratelimit`; DM/follow scripts use their own pacing delays. Keep this in mind when tuning per-hour limits.
- **Session file**: login is guarded by a `session.json.lock` file lock so concurrent orchestrator processes can't write the session simultaneously.
- **Action blocks** trigger a multi-hour global pause (configurable via `ACTION_BLOCK_PENALTY_HOURS`).
- **data/ and env/ are gitignored** — `.env` too. Never commit credentials.
- **No tests** — this is a bot, not a library. Manual verification via health_check.py.
