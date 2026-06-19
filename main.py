#!/usr/bin/env python3
"""
Instagram Automation Launcher.

Two modes:
  - Server mode (default): runs scripts in this terminal, loops back to menu
  - Terminal mode (-t flag): opens scripts in new macOS Terminal windows

Usage:
    python main.py              # server mode (inline)
    python main.py -t           # terminal mode (new windows)
"""

import os
import subprocess
import sys
import time

# Map of script number -> (name, module)
SCRIPTS = {
    "1": ("Auto Engage", "scripts.auto_engage"),
    "2": ("DM All Posts", "scripts.dm_all_posts"),
    "3": ("DM Likers", "scripts.dm_likers"),
    "4": ("Follow Back", "scripts.follow_back"),
    "5": ("Follow-up", "scripts.followup"),
    "6": ("Health Check", "scripts.health_check"),
    "7": ("Followers Audit", "scripts.followers_audit"),
}

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))


def print_menu():
    print("\n" + "=" * 50)
    print("  Instagram Automation Launcher")
    print("=" * 50)
    for key, (name, _) in SCRIPTS.items():
        print(f"  [{key}] {name}")
    print("  [a] Run ALL scripts")
    print("  [q] Quit\n")


def run_inline(module: str):
    """Run a script in the current terminal (server mode)."""
    cmd = [sys.executable, "-m", module]
    result = subprocess.run(cmd, cwd=PROJECT_DIR)
    return result.returncode == 0


def open_in_new_terminal(module: str):
    """Open a script in a new macOS Terminal window."""
    script = f"""
    tell application "Terminal"
        do script "cd '{PROJECT_DIR}' && source '{PROJECT_DIR}/env/bin/activate' && python3 -m {module}"
    end tell
    """
    subprocess.run(["osascript", "-e", script], check=False)
    time.sleep(0.5)


def main():
    os.chdir(PROJECT_DIR)

    # Check for terminal mode flag
    terminal_mode = "-t" in sys.argv

    if terminal_mode:
        print("🖥️  Terminal mode: opening scripts in new windows\n")
    else:
        print("📡 Server mode: running scripts in this terminal\n")

    while True:
        print_menu()
        choice = input("Select (e.g. 1,2,4 or 'a' for all): ").strip().lower()

        if choice in ("q", "quit", "exit"):
            print("👋 Goodbye!")
            return

        if not choice:
            continue

        selections = [s.strip() for s in choice.split(",") if s.strip()]

        opened = []

        if "a" in selections:
            for key in sorted(SCRIPTS.keys()):
                name, module = SCRIPTS[key]
                if terminal_mode:
                    print(f"  Opening: {name}")
                    open_in_new_terminal(module)
                    opened.append(name)
                else:
                    print(f"\n▶️  Running: {name}")
                    print("-" * 40)
                    run_inline(module)
                    print("-" * 40)
        else:
            for s in selections:
                if s not in SCRIPTS:
                    print(f"  Invalid selection: {s}")
                    continue

                name, module = SCRIPTS[s]

                if terminal_mode:
                    print(f"  Opening: {name}")
                    open_in_new_terminal(module)
                    opened.append(name)
                else:
                    print(f"\n▶️  Running: {name}")
                    print("-" * 40)
                    run_inline(module)
                    print("-" * 40)
                    print(f"✅ {name} finished.")

        if terminal_mode and opened:
            print(f"\n✅ Opened {len(opened)} terminal(s): {', '.join(opened)}")

        if not terminal_mode:
            print()
            again = input("Press Enter for menu, or 'q' to quit: ").strip().lower()
            if again in ("q", "quit"):
                print("👋 Goodbye!")
                return
        else:
            time.sleep(1)


if __name__ == "__main__":
    main()
