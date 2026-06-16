#!/usr/bin/env python3
"""Main launcher that lets you pick which scripts to run in separate terminals."""

import os
import subprocess
import sys


SCRIPTS = {
    "1": ("Auto Engage", "python3 auto_engage.py"),
    "2": ("DM All Posts", "python3 dm_all_posts.py"),
    "3": ("DM Likers", "python3 dm_likers.py"),
    "4": ("Follow Back", "python3 follow_back.py"),
    "5": ("Follow-up", "python3 followup.py"),
    "6": ("Run ALL scripts", "ALL"),
}

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))


def print_menu():
    print("\n=== Instagram Automation Launcher ===\n")
    for key, (name, _) in SCRIPTS.items():
        print(f"  [{key}] {name}")
    print("  [q] Quit\n")


def open_in_new_terminal(command):
    """Open a new macOS Terminal window running the given command."""
    script = f"""
    tell application "Terminal"
        do script "cd '{PROJECT_DIR}' && source '{PROJECT_DIR}/env/bin/activate' && {command}"
    end tell
    """
    subprocess.run(["osascript", "-e", script], check=False)


def main():
    # Ensure we're in the project dir
    os.chdir(PROJECT_DIR)

    while True:
        print_menu()
        choice = input("Select scripts to run (e.g. 1,2,4): ").strip().lower()

        if choice == "q":
            print("Exiting.")
            sys.exit(0)

        selections = [s.strip() for s in choice.split(",") if s.strip()]

        launched = False
        for s in selections:
            if s not in SCRIPTS:
                print(f"  Invalid selection: {s}")
                continue

            name, cmd = SCRIPTS[s]

            if cmd == "ALL":
                # Launch every script except the ALL entry itself
                for k, (n, c) in SCRIPTS.items():
                    if c == "ALL":
                        continue
                    print(f"  Launching: {n}")
                    open_in_new_terminal(c)
                    launched = True
            else:
                print(f"  Launching: {name}")
                open_in_new_terminal(cmd)
                launched = True

        if launched:
            print("\nAll scripts launched! Press Enter to exit or type 'q' to quit.")
            again = input().strip().lower()
            if again == "q":
                sys.exit(0)


if __name__ == "__main__":
    main()
