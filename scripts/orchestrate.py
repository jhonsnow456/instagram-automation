#!/usr/bin/env python3
"""
Server orchestrator — runs all automation scripts concurrently.

Designed for server deployment. Launches all scripts as subprocesses,
monitors their status, and reports when they complete.

Usage:
    python -m scripts.orchestrate          # run all once
    python -m scripts.orchestrate --loop    # run all, then restart when done
"""

import asyncio
import logging
import os
import sys
import time
from datetime import datetime, timedelta

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

PROJECT_DIR = os.path.dirname(os.path.dirname(__file__))

# Scripts to run concurrently (name, module, extra argv)
TASKS = [
    ("auto_engage", "scripts.auto_engage", ()),
    ("dm_all_posts", "scripts.dm_all_posts", ("--all",)),
    ("follow_back", "scripts.follow_back", ()),
    ("followup", "scripts.followup", ()),
]


async def run_task(name: str, module: str, args: tuple = ()) -> dict:
    """Run a single script as an async subprocess."""
    start = time.time()
    logger.info(f"▶️  Starting: {name}")

    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-m", module, *args,
        cwd=PROJECT_DIR,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )

    # Stream output in real-time
    async for line in proc.stdout:
        text = line.decode("utf-8", errors="replace").rstrip()
        if text:
            logger.info(f"  [{name}] {text}")

    await proc.wait()
    elapsed = time.time() - start
    status = "✅" if proc.returncode == 0 else "❌"

    logger.info(f"{status} {name} finished in {elapsed:.0f}s (exit: {proc.returncode})")

    return {
        "name": name,
        "exit_code": proc.returncode,
        "elapsed": elapsed,
        "ok": proc.returncode == 0,
    }


async def run_all(loop_mode: bool = False):
    """Run all tasks concurrently."""
    round_num = 0

    while True:
        round_num += 1
        logger.info("=" * 60)
        logger.info(f"🔄 Round {round_num} — Starting {len(TASKS)} tasks concurrently")
        logger.info("=" * 60)

        # Run all tasks concurrently
        tasks = [run_task(name, module, args) for name, module, args in TASKS]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Report
        logger.info("\n" + "=" * 60)
        logger.info("🏁 Round complete!")
        logger.info("-" * 60)

        ok_count = 0
        fail_count = 0
        for r in results:
            if isinstance(r, Exception):
                logger.info(f"   ❌ {r}")
                fail_count += 1
            else:
                status = "✅" if r["ok"] else "❌"
                logger.info(f"   {status} {r['name']:20s} {r['elapsed']:.0f}s (exit: {r['exit_code']})")
                if r["ok"]:
                    ok_count += 1
                else:
                    fail_count += 1

        logger.info(f"   {ok_count} succeeded, {fail_count} failed")
        logger.info("=" * 60)

        if not loop_mode:
            break

        # Loop mode: wait before next round
        wait_hours = 4
        wait_secs = wait_hours * 3600
        next_run = (datetime.now() + timedelta(hours=wait_hours)).strftime("%H:%M")
        logger.info(f"\n⏳ Next round in {wait_hours}h (around {next_run})...")
        await asyncio.sleep(wait_secs)


def main():
    loop_mode = "--loop" in sys.argv

    logger.info("📡 Server Orchestrator")
    logger.info(f"   Project: {PROJECT_DIR}")
    logger.info(f"   Mode: {'loop' if loop_mode else 'one-shot'}")
    logger.info(f"   Tasks: {', '.join(n for n, _, _ in TASKS)}")
    logger.info("")

    try:
        asyncio.run(run_all(loop_mode=loop_mode))
    except KeyboardInterrupt:
        logger.info("\n👋 Interrupted. Shutting down...")
        sys.exit(0)


if __name__ == "__main__":
    main()
