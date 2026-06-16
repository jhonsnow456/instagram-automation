# Instagram Automation

A suite of Python scripts for Instagram growth automation — DMs, engagement, follow-backs, and follow-ups. Built with [instagrapi](https://github.com/subzeroid/instagrapi).

## Features

| Script | What It Does |
|--------|-------------|
| `dm_likers.py` | DM everyone who liked a specific post |
| `dm_all_posts.py` | Pick posts from your account → DM all likers across them |
| `auto_engage.py` | Like, comment, and follow on India/Pune posts found via your hashtags + Explore |
| `follow_back.py` | Auto follow-back new followers → unfollow if they leave within 3 days |
| `followup.py` | Send follow-up DMs to users who liked but haven't followed back (after 30 days, max 3 attempts) |

## Setup

### 1. Virtual Environment

```bash
cd /Users/amanthakur/Projects/automation/instagram
source env/bin/activate
pip install instagrapi python-dotenv
```

### 2. Configure `.env`

```bash
cp .env.example .env  # or edit .env directly
```

```ini
# Account credentials
IG_USERNAME=your_instagram_username
IG_PASSWORD=your_instagram_password
IG_VERIFICATION_CODE=      # Optional: 2FA code (or leave empty to type at runtime)

# Single post DM
POST_URL=https://www.instagram.com/p/XXXXXXXXX/

# Engagement settings
COMMENT_COUNT=15           # How many posts to engage with per run
NUM_POSTS_TO_SCAN=12       # How many of YOUR posts to scan for hashtags
NUM_POSTS_DM=3             # How many posts to list in dm_all_posts.py
MAX_NICHE_TAGS=5           # Max hashtags to search for engagement
COMMENT_DELAY_MIN=3        # Min minutes between comments
COMMENT_DELAY_MAX=8        # Max minutes between comments

# Follow-back settings
MAX_FOLLOW_BACKS=15        # Max follow-backs per run
FOLLOW_BACK_DELAY_MIN=2    # Min minutes between follow-backs
FOLLOW_BACK_DELAY_MAX=5    # Max minutes between follow-backs
MAX_CHECK_PER_RUN=10       # Max users to check for unfollows per run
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

### Auto Engagement (Like + Comment)
```bash
python auto_engage.py
```
- Scans your posts for niche hashtags
- Finds popular India/Pune posts via hashtags + Explore page
- **70% chance to like**, **30% chance to comment**, **8% chance to follow**
- Human-like behavior: profile visits, viewing delays, distracted pauses, burst breaks
- Natural Hinglish comments with occasional typos
- Never self-promotional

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

## Safety Features

- **Session reuse** — saves login session to avoid repeated logins
- **2FA support** — enter code at runtime or store in `.env`
- **Idempotent** — re-running never duplicates DMs/comments
- **Rate limiting** — configurable delays between all actions
- **India/Pune filter** — 82+ keywords to target relevant posts only
- **Random behavior** — varied delays, random comment selection, occasional typos
- **Protected brands** — collab partners are never unfollowed

## Project Structure

```
├── .env                     # Configuration (gitignored)
├── .gitignore
├── auto_engage.py           # Like + comment + follow automation
├── db.py                    # SQLite database helpers
├── dm_all_posts.py          # DM likers across multiple posts
├── dm_likers.py             # DM likers of a single post
├── follow_back.py           # Auto follow-back + unfollow detection
├── followup.py              # Follow-up DMs to non-followers
├── instagram.db             # SQLite database (gitignored)
├── protected_brands.txt     # Brand collabs to protect
├── skip_accounts.txt        # Accounts to never message
├── session.json             # Saved Instagram session (gitignored)
└── env/                     # Python virtual environment
```

## Disclaimer

This tool uses the unofficial Instagram API. Use at your own risk. Instagram may flag automated behavior. Keep delays long and actions limited to reduce detection risk.
