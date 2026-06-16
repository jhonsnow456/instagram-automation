# Instagram Automation

A suite of Python scripts for Instagram growth automation — DMs, engagement, follow-backs, and follow-ups. Built with [instagrapi](https://github.com/subzeroid/instagrapi).

## Features

| Script | What It Does |
|--------|-------------|
| `dm_likers.py` | DM everyone who liked a specific post |
| `dm_all_posts.py` | Pick posts from your account → DM all likers across them |
| `auto_engage.py` | Like, comment, follow, and repost on India/Pune posts found via hashtags + Explore |
| `follow_back.py` | Auto follow-back new followers → unfollow if they leave within 3 days |
| `followup.py` | Send follow-up DMs to users who liked but haven't followed back (after 30 days, max 3 attempts) |
| `health_check.py` | Verify Instagram session is alive (run via cron) |

## Setup

### 1. Virtual Environment

```bash
cd /Users/amanthakur/Projects/automation/instagram
source env/bin/activate
pip install instagrapi python-dotenv
```

### 2. Configure `.env`

```ini
# Account credentials
IG_USERNAME=your_instagram_username
IG_PASSWORD=your_instagram_password
IG_VERIFICATION_CODE=      # Optional: 2FA code (or leave empty to type at runtime)

# Single post DM
POST_URL=https://www.instagram.com/p/XXXXXXXXX/

# Engagement settings
COMMENT_COUNT=8            # How many posts to engage with per run (server-safe default)
NUM_POSTS_TO_SCAN=12       # How many of YOUR posts to scan for hashtags
NUM_POSTS_DM=3             # How many posts to list in dm_all_posts.py
MAX_NICHE_TAGS=5           # Max hashtags to search for engagement
COMMENT_DELAY_MIN=5        # Min minutes between comments
COMMENT_DELAY_MAX=10       # Max minutes between comments

# Follow-back settings
MAX_FOLLOW_BACKS=15        # Max follow-backs per run
FOLLOW_BACK_DELAY_MIN=2    # Min minutes between follow-backs
FOLLOW_BACK_DELAY_MAX=5    # Max minutes between follow-backs
MAX_CHECK_PER_RUN=10       # Max users to check for unfollows per run

# --- Server deployment settings ---

# Notification: Email (SMTP)
NOTIFY_EMAIL_TO=you@example.com
NOTIFY_EMAIL_FROM=alerts@yourdomain.com
NOTIFY_EMAIL_SMTP=smtp.gmail.com
NOTIFY_EMAIL_PORT=587
NOTIFY_EMAIL_USER=alerts@yourdomain.com
NOTIFY_EMAIL_PASS=your-app-password

# Notification: Telegram (alternative or additional)
NOTIFY_TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
NOTIFY_TELEGRAM_CHAT_ID=-1001234567890

# Notification threshold: DEBUG=10, INFO=20, WARNING=30, ERROR=40
NOTIFY_MIN_LEVEL=30

# Scheduling
SCHEDULE_TZ=Asia/Kolkata
SCHEDULE_START_HOUR=8
SCHEDULE_END_HOUR=23
SCHEDULE_SKIP_CHANCE=0.12    # 12% chance to skip any given day
SCHEDULE_SESSION_JITTER=30   # ±30 min random jitter on start

# Rate limits (per hour)
RATE_LIKES_PER_HOUR=15
RATE_COMMENTS_PER_HOUR=4
RATE_FOLLOWS_PER_HOUR=2
RATE_REPOSTS_PER_HOUR=1
RATE_DAILY_TOTAL=80          # total actions per day

# Action block penalty (hours to pause when blocked)
ACTION_BLOCK_PENALTY_HOURS=6
```

### 3. Configure Skip & Protected Lists

**`skip_accounts.txt`** — Accounts that should NEVER be messaged:
```
competitor_account
fake_bot_account
```

**`protected_brands.txt`** — Brand collabs that should NEVER be unfollowed:
```
zomato
swiggy
brand_partner
```

## Usage

### Quick Launcher

```bash
python main.py
```
Interactive menu — pick which scripts to run. Each opens in a new terminal.

### DM Post Likers (Single Post)
```bash
source env/bin/activate
python dm_likers.py
```
- DMs everyone who liked the post in `POST_URL`
- Tracks messaged users (no duplicate DMs)
- 30-90s delay between DMs

### DM Likers Across Multiple Posts
```bash
python dm_all_posts.py
```
- Lists your recent posts with like counts
- Pick which posts to process (e.g. `1,3,5` or `all`)
- DMs likers across selected posts
- Skips already-messaged users and skip-list accounts

### Auto Engagement (Like + Comment + Follow + Repost)
```bash
python auto_engage.py
```
- Scans your posts for niche hashtags
- Finds popular India/Pune posts via hashtags + Explore page
- **70% chance to like**, **30% chance to comment**, **8% chance to follow**, **2% chance to repost**
- Human-like behavior: profile visits, viewing delays, distracted pauses, burst breaks
- Natural Hinglish comments with occasional typos
- Never self-promotional

**Server safeguards (always active):**
- Only runs during configured hours (default 8am–11pm local time)
- 12% random chance to skip any given day entirely (mimics human inconsistency)
- Rate limits enforced per hour and per day
- Action blocks trigger 6+ hour pauses with email/Telegram alerts
- Challenges/2FA requirements send immediate notifications
- Session expiry detected and reported
- Exponential backoff on transient network errors

### Auto Follow-Back
```bash
python follow_back.py
```
- Fetches your followers and finds who you haven't followed back
- Follows them back (up to `MAX_FOLLOW_BACKS` per run)
- Tracks follow-backs in database
- On next runs: checks if they're still following you
- **If they unfollowed → unfollows them back** (3-day window)
- Protected brands are never unfollowed

### Follow-Up Messages
```bash
python followup.py
```
- Checks all messaged users who haven't followed back
- Sends Hinglish follow-up DMs (3 different messages, cycles)
- **Only after 30 days** since last follow-up
- **Max 3 attempts** per user — then stops
- 30-90s delay between follow-ups

## Server Deployment

### Cron Setup

```bash
crontab -e
```

```cron
# Run auto-engage every 4 hours during the day (schedule guard prevents out-of-hours runs)
0 8,12,16,20 * * *  cd /path/to/instagram && /path/to/env/bin/python auto_engage.py >> logs/auto_engage.log 2>&1

# Health check every 6 hours
0 */6 * * *  cd /path/to/instagram && /path/to/env/bin/python health_check.py >> logs/health.log 2>&1

# Follow-back check twice daily
0 10,18 * * *  cd /path/to/instagram && /path/to/env/bin/python follow_back.py >> logs/follow_back.log 2>&1
```

### Recommended Setup

1. **Use a residential proxy** — datacenter IPs (AWS, DigitalOcean, etc.) are heavily flagged
2. **Pin device fingerprint** — use the same session.json forever
3. **Run during waking hours only** — configured via `SCHEDULE_START_HOUR` / `SCHEDULE_END_HOUR`
4. **Monitor notifications** — set up email or Telegram alerts for immediate awareness of issues
5. **Check health check logs** — run `health_check.py` every 6 hours to catch session/API issues early

### What Notifications You'll Receive

| Event | Channel | Severity |
|-------|---------|----------|
| Action block detected | Email + Telegram | ERROR |
| Challenge / 2FA required | Email + Telegram | ERROR |
| Session expired | Email + Telegram | ERROR |
| Rate limit approaching | Email + Telegram | WARNING |
| Daily summary | Email + Telegram | INFO |
| Health check passed | Email + Telegram | INFO |
| Random skip day | Email + Telegram | INFO |

## Database

All tracking uses SQLite (`instagram.db`):

| Table | Purpose |
|-------|---------|
| `commented_posts` | Posts commented on |
| `liked_posts` | Posts liked |
| `messaged_users` | Users who received a DM |
| `followed_users` | Users followed via engagement |
| `follow_backs` | Users followed back + unfollow tracking |
| `followup_attempts` | Follow-up attempt counts per user |
| `reposted_posts` | Posts that were reposted |

## Safety Features

- **Session reuse** — saves login session to avoid repeated logins
- **2FA support** — enter code at runtime or store in `.env`
- **Idempotent** — re-running never duplicates DMs/comments
- **Rate limiting** — configurable delays + hourly/daily caps between all actions
- **India/Pune filter** — 82+ keywords to target relevant posts only
- **Random behavior** — varied delays, random comment selection, occasional typos
- **Protected brands** — collab partners are never unfollowed
- **Error backoff** — exponential retry on network errors, hour-long pauses on action blocks
- **Schedule guard** — only acts during configured hours, random skip days
- **Notifications** — email/Telegram alerts on errors, blocks, and daily summaries
- **Health monitoring** — dedicated health check script with session age tracking

## Project Structure

```
├── .env                     # Configuration (gitignored)
├── .gitignore
├── auto_engage.py           # Like + comment + follow + repost automation
├── backoff.py               # Error classification, exponential backoff, action block handling
├── db.py                    # SQLite database helpers
├── dm_all_posts.py          # DM likers across multiple posts
├── dm_likers.py             # DM likers of a single post
├── follow_back.py           # Auto follow-back + unfollow detection
├── followup.py              # Follow-up DMs to non-followers
├── health_check.py          # Session/API health check (run via cron)
├── main.py                  # Interactive launcher for all scripts
├── notify.py                # Email + Telegram notification system
├── ratelimit.py             # Per-hour and per-day rate limiting
├── schedule.py              # Timezone guard and stochastic scheduling
├── instagram.db             # SQLite database (gitignored)
├── protected_brands.txt     # Brand collabs to protect
├── skip_accounts.txt        # Accounts to never message
├── session.json             # Saved Instagram session (gitignored)
└── env/                     # Python virtual environment
```

## Disclaimer

This tool uses the unofficial Instagram API. Use at your own risk. Instagram may flag automated behavior. Keep delays long and actions limited to reduce detection risk. Even with all safeguards, account suspension is possible — do not use this on your primary account.
