#!/usr/bin/env python3
"""
Audit followers — fetch followers/following for any account,
compare who doesn't follow back, export as CSV, and unfollow.

If a non-followers CSV already exists for the account, it loads from that
instead of re-fetching from Instagram (interactive mode only).

Interactive mode: loops back to main menu after each task.
Headless mode (no prompts — for the TUI panel / cron / server):

    python -m scripts.followers_audit --fetch 3 --unfollow n   # audit own account, CSVs only
    python -m scripts.followers_audit --unfollow a             # audit own account + unfollow ALL non-followers
    python -m scripts.followers_audit --target someone --fetch 2 --unfollow n  # audit another account

Flags:
    --target <username>   account to audit (default: own account)
    --fetch 1|2|3         followers only / following only / both (default 3)
    --unfollow a|n|y      a = unfollow all non-followers, n = none (default n), y = a in headless
    --start N             skip the first N non-followers when unfollowing

Usage:
    python -m scripts.followers_audit              # interactive menu
"""

import argparse
import csv
import glob
import logging
import os
from datetime import datetime

from src.config import settings
from src.login import login
from src.utils import fetch_followers_set, fetch_following_set, load_protected_brands, setup_logging
from src.backoff import InstaError, handle_action_block

setup_logging()
logger = logging.getLogger(__name__)

EXPORT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "exports")


def find_latest_export(target: str, kind: str) -> str:
    """Find the most recent CSV for a given account and type. Returns path or empty string."""
    safe = target.replace(".", "_")
    pattern = os.path.join(EXPORT_DIR, f"{safe}_{kind}_*.csv")
    files = sorted(glob.glob(pattern), key=os.path.getmtime, reverse=True)
    return files[0] if files else ""


def list_existing_exports(target: str) -> list:
    """List all CSV exports for a target account."""
    safe = target.replace(".", "_")
    pattern = os.path.join(EXPORT_DIR, f"{safe}_*.csv")
    return sorted(glob.glob(pattern), key=os.path.getmtime, reverse=True)


def load_non_followers_from_csv(path: str) -> dict:
    """Load non-followers from an existing CSV. Returns {user_id: username}."""
    result = {}
    with open(path, newline="") as f:
        reader = csv.reader(f)
        next(reader)  # skip header
        for row in reader:
            if len(row) >= 2:
                result[row[0]] = row[1]
    return result


def export_csv(filename: str, rows: list, headers: list):
    """Export data to CSV in data/exports/."""
    os.makedirs(EXPORT_DIR, exist_ok=True)
    path = os.path.join(EXPORT_DIR, filename)
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
    logger.info(f"📁 Exported: {path} ({len(rows)} rows)")
    return path


def do_unfollow(cl, non_followers_filtered: dict, protected: set, choice=None, non_interactive=False, skip_n: int = 0):
    """Unfollow non-followers.

    Args:
        choice: "a" (all), "n" (none), or None to prompt interactively.
        non_interactive: Never call input() — safe for headless/TUI runs.
            In this mode "y" behaves like "a".
        skip_n: Skip the first N accounts before starting.

    Returns:
        (unfollowed, skipped, failed)
    """
    who = "you"
    logger.info(f"\n📋 First 20 accounts {who} follow but don't follow back:")
    for i, (uid, uname) in enumerate(list(non_followers_filtered.items())[:20], 1):
        logger.info(f"   {i:3d}. @{uname}")
    if len(non_followers_filtered) > 20:
        logger.info(f"   ... and {len(non_followers_filtered) - 20} more")

    logger.info("")
    if choice is None:
        logger.info("Unfollow options:")
        logger.info("  [y] One by one (review each)")
        logger.info("  [a] Unfollow ALL at once (no prompts)")
        logger.info("  [n] Don't unfollow")
        choice = input("Choice (y/a/n): ").strip().lower()

    if choice == "n":
        logger.info("No accounts unfollowed.")
        return 0, 0, 0

    if non_interactive and choice == "y":
        logger.info("One-by-one review isn't available headless — unfollowing ALL.")
        choice = "a"

    unfollow_all = choice == "a"
    if not unfollow_all and choice.isdigit():
        skip_n = int(choice)

    items = list(non_followers_filtered.items())[skip_n:]
    logger.info(f"\n🔄 Starting unfollow from account #{skip_n + 1}...")
    if unfollow_all:
        logger.info("   ⚡ Unfollowing ALL without prompts\n")

    unfollowed = 0
    skipped = 0
    failed = 0

    for i, (uid, uname) in enumerate(items, 1):
        if unfollow_all:
            try:
                print(f"  [{i}/{len(items)}] Unfollowing @{uname}... ", end="", flush=True)
                ok = cl.user_unfollow(uid)
                if ok:
                    print("✅")
                    unfollowed += 1
                else:
                    print("⚠️ API returned false")
                    failed += 1
            except Exception as e:
                classified = InstaError(e)
                if classified.type == "action_block":
                    handle_action_block(e, "unfollow")
                    logger.info("  ⏸️  Action block — stopping.")
                    break
                print(f"❌ ({e})")
                failed += 1
        elif non_interactive:
            logger.info(f"  ⏭️  Skipped @{uname}")
            skipped += 1
        else:
            logger.info(f"[{i}/{len(items)}] @{uname}")
            action = input("  Unfollow? (y/n/skip_rest/quit): ").strip().lower()

            if action in ("quit", "q"):
                logger.info("Exiting unfollow loop.")
                break

            if action in ("skip_rest", "sr"):
                logger.info(f"Skipping remaining {len(items) - i} accounts.")
                skipped += len(items) - i
                break

            if action == "n":
                logger.info(f"  ⏭️  Skipped @{uname}")
                skipped += 1
                continue

            if action in ("y", ""):
                try:
                    print(f"  Unfollowing @{uname}... ", end="", flush=True)
                    ok = cl.user_unfollow(uid)
                    if ok:
                        print("✅ done")
                        unfollowed += 1
                    else:
                        print("⚠️ API returned false")
                        failed += 1
                except Exception as e:
                    classified = InstaError(e)
                    if classified.type == "action_block":
                        handle_action_block(e, "unfollow")
                        logger.info("  ⏸️  Action block — stopping.")
                        break
                    logger.error(f"❌ ({e})")
                    failed += 1
            else:
                logger.info(f"  ⏭️  Skipped @{uname}")
                skipped += 1

    return unfollowed, skipped, failed


def do_audit(cl, target: str, is_own_account: bool, protected: set, mode: str = None, use_cached: bool = None, unfollow_choice: str = None, start_n: int = 0, non_interactive: bool = False):
    """Run a single audit task. Returns True if non-followers data was produced.

    mode: "1"/"2"/"3" to skip the fetch prompt, else None to prompt.
    use_cached: True/False to skip the cache prompt, else None to prompt.
    unfollow_choice: "a"/"y"/"n" to skip the unfollow prompt, else None to prompt.
    start_n: skip the first N non-followers when unfollowing.
    non_interactive: never call input() — safe for headless/TUI runs.
    """
    # Check if non-followers CSV already exists
    existing_csv = find_latest_export(target, "non_followers")
    non_followers_filtered = {}
    used_cached = False

    if existing_csv:
        age_mins = (datetime.now().timestamp() - os.path.getmtime(existing_csv)) / 60
        logger.info(f"📄 Found existing non-followers CSV: {os.path.basename(existing_csv)}")
        logger.info(f"   Generated {age_mins:.0f} min ago ({os.path.getsize(existing_csv) / 1024:.1f} KB)")

        if is_own_account:
            if use_cached is None:
                use_cached = input("Use cached data? (y = skip fetch / n = re-fetch): ").strip().lower() in ("y", "")
            if use_cached:
                non_followers_filtered = load_non_followers_from_csv(existing_csv)
                non_followers_filtered = {
                    uid: uname for uid, uname in non_followers_filtered.items()
                    if uname.lower() not in protected
                }
                used_cached = True
                logger.info(f"✅ Loaded {len(non_followers_filtered)} non-followers from cache")
        else:
            logger.info(f"   Re-fetching (CSV export for other accounts)")

    if not used_cached:
        if is_own_account:
            logger.info("\nWhat to fetch:")
            logger.info("  [1] Followers only (CSV export)")
            logger.info("  [2] Following only (CSV export)")
            logger.info("  [3] Both (compare + CSV + unfollow non-followers)")
        else:
            logger.info(f"\n📌 Auditing @{target} (not your account — CSV export only)")
            logger.info("\nWhat to fetch:")
            logger.info("  [1] Followers only")
            logger.info("  [2] Following only")
            logger.info("  [3] Both (compare + full CSV export)")
        if mode is None:
            mode = input("Choice (1/2/3): ").strip()
        else:
            logger.info(f"  → Mode {mode}")

        followers = {}
        following = {}

        try:
            if mode in ("1", "3"):
                followers = fetch_followers_set(cl, target)
            if mode in ("2", "3"):
                following = fetch_following_set(cl, target)
        except Exception as e:
            logger.error(f"❌ Failed to fetch data: {e}")
            return False

        logger.info(f"\n📊 @{target} stats:")
        if followers:
            logger.info(f"   Followers: {len(followers)}")
        if following:
            logger.info(f"   Following: {len(following)}")

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_target = target.replace(".", "_")

        if followers:
            rows = [[uid, uname] for uid, uname in followers.items()]
            export_csv(f"{safe_target}_followers_{ts}.csv", rows, ["user_id", "username"])

        if following:
            rows = [[uid, uname] for uid, uname in following.items()]
            export_csv(f"{safe_target}_following_{ts}.csv", rows, ["user_id", "username"])

        if followers and following:
            non_followers = {
                uid: uname for uid, uname in following.items()
                if uid not in followers
            }
            non_followers_filtered = {
                uid: uname for uid, uname in non_followers.items()
                if uname.lower() not in protected
            }
            protected_skipped = len(non_followers) - len(non_followers_filtered)

            logger.info(f"\n🔻 Not following back: {len(non_followers)} accounts")
            if protected_skipped:
                logger.info(f"   (minus {protected_skipped} protected = {len(non_followers_filtered)} actionable)")

            rows = [[uid, uname] for uid, uname in non_followers_filtered.items()]
            export_csv(f"{safe_target}_non_followers_{ts}.csv", rows, ["user_id", "username"])

            mutual = {uid: uname for uid, uname in following.items() if uid in followers}
            rows = [[uid, uname] for uid, uname in mutual.items()]
            export_csv(f"{safe_target}_mutual_{ts}.csv", rows, ["user_id", "username"])

            not_following_back = {
                uid: uname for uid, uname in followers.items()
                if uid not in following
            }
            rows = [[uid, uname] for uid, uname in not_following_back.items()]
            export_csv(f"{safe_target}_fans_{ts}.csv", rows, ["user_id", "username"])

        if not non_followers_filtered and not used_cached:
            return False

    if not non_followers_filtered:
        if is_own_account:
            logger.info("✅ Everyone you follow also follows you back (or is protected).")
        else:
            logger.info(f"✅ Everyone @{target} follows also follows them back.")
        return False

    # Show non-followers
    who = "you" if is_own_account else f"@{target}"
    logger.info(f"\n📋 First 20 accounts {who} follow but don't follow back:")
    for i, (uid, uname) in enumerate(list(non_followers_filtered.items())[:20], 1):
        logger.info(f"   {i:3d}. @{uname}")
    if len(non_followers_filtered) > 20:
        logger.info(f"   ... and {len(non_followers_filtered) - 20} more")

    # Unfollow only for own account
    if not is_own_account:
        logger.info(f"\nℹ️  Unfollow is only available for your own account.")
        logger.info("CSV exports are complete.")
        return True

    unfollowed, skipped, failed = do_unfollow(cl, non_followers_filtered, protected, choice=unfollow_choice, non_interactive=non_interactive, skip_n=start_n)

    logger.info("\n" + "=" * 50)
    logger.info("🏁 Audit complete!")
    logger.info(f"   🔻 Unfollowed:    {unfollowed}")
    logger.info(f"   ⏭️  Skipped:       {skipped}")
    logger.info(f"   ❌ Failed:        {failed}")
    logger.info(f"   📁 Exports:       {EXPORT_DIR}")
    logger.info("=" * 50)
    return True


def print_menu():
    print("\n" + "=" * 50)
    print("  Followers Audit — Main Menu")
    print("=" * 50)
    print("  [1] Audit your own account (@{})".format(settings.IG_USERNAME))
    print("  [2] Audit another account (CSV only)")
    print("  [3] View existing CSV exports")
    print("  [q] Quit")
    print()


def main():
    parser = argparse.ArgumentParser(description="Followers audit for Instagram")
    parser.add_argument("--target", type=str, default=None, help="Account to audit (default: own account)")
    parser.add_argument("--fetch", type=str, choices=["1", "2", "3"], default=None, help="1=followers, 2=following, 3=both")
    parser.add_argument("--unfollow", type=str, choices=["a", "n", "y"], default=None, help="a=all, n=none, y=all in headless mode")
    parser.add_argument("--start", type=int, default=0, help="Skip first N non-followers when unfollowing")
    args = parser.parse_args()

    headless = args.target is not None or args.fetch is not None or args.unfollow is not None

    if not all([settings.IG_USERNAME, settings.IG_PASSWORD]):
        logger.error("❌ Missing config — check IG_USERNAME, IG_PASSWORD in .env")
        return

    try:
        cl = login()
    except Exception:
        return

    protected = load_protected_brands()
    if protected:
        logger.info(f"🛡️  Protected accounts (never unfollow): {', '.join(sorted(protected))}")

    if headless:
        target = args.target or settings.IG_USERNAME
        mode = args.fetch or "3"
        do_audit(
            cl,
            target,
            is_own_account=(target == settings.IG_USERNAME),
            protected=protected,
            mode=mode,
            use_cached=False,
            unfollow_choice=args.unfollow or "n",
            start_n=args.start,
            non_interactive=True,
        )
        return

    while True:
        print_menu()
        choice = input("Select: ").strip().lower()

        if choice in ("q", "quit", "exit"):
            logger.info("👋 Goodbye!")
            return

        if choice == "1":
            do_audit(cl, settings.IG_USERNAME, is_own_account=True, protected=protected)

        elif choice == "2":
            target = input("\nAccount username (no @): ").strip().lstrip("@")
            if not target:
                logger.info("No username entered.")
                continue
            do_audit(cl, target, is_own_account=False, protected=protected)

        elif choice == "3":
            if not os.path.exists(EXPORT_DIR) or not os.listdir(EXPORT_DIR):
                logger.info("📁 No exports found in data/exports/")
                continue
            files = glob.glob(os.path.join(EXPORT_DIR, "*.csv"))
            files.sort(key=os.path.getmtime, reverse=True)
            logger.info(f"📁 Existing exports ({len(files)} files):")
            for f in files[:30]:
                name = os.path.basename(f)
                size = os.path.getsize(f) / 1024
                age_mins = (datetime.now().timestamp() - os.path.getmtime(f)) / 60
                if age_mins < 60:
                    ago = f"{age_mins:.0f}m ago"
                elif age_mins < 1440:
                    ago = f"{age_mins / 60:.1f}h ago"
                else:
                    ago = f"{age_mins / 1440:.1f}d ago"
                logger.info(f"   {name} ({size:.1f} KB, {ago})")
            if len(files) > 30:
                logger.info(f"   ... and {len(files) - 30} more")

        else:
            logger.info("Invalid choice.")

        logger.info("")
        again = input("Press Enter to continue, or 'q' to quit: ").strip().lower()
        if again in ("q", "quit"):
            logger.info("👋 Goodbye!")
            return


if __name__ == "__main__":
    main()
