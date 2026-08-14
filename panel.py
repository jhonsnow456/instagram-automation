#!/usr/bin/env python3
"""
Terminal control panel for the Instagram automation bot (Textual TUI).

Run:  python panel.py     (or activate venv first)

Tabs:
  - Dashboard : live account/session/schedule + DB stats
  - Run       : launch scripts as subprocesses, stream output, send input,
                stop a running script
  - Database  : browse the SQLite tables
  - Settings  : edit .env, skip_accounts.txt, protected_brands.txt

Scripts run with the venv interpreter via `python -m scripts.<name>`.
Scripts launched with no args (dm_all_posts) may prompt; use the input box.
followers_audit runs headless (CSV exports only, no unfollow) via its CLI flags.
"""

import asyncio
import glob
import os
import signal
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    RichLog,
    Select,
    Static,
    TabbedContent,
    TabPane,
    TextArea,
)

from rich.text import Text

PROJECT_DIR = Path(__file__).resolve().parent
PYTHON = str(PROJECT_DIR / "env" / "bin" / "python")
if not os.path.exists(PYTHON):
    PYTHON = sys.executable

from src.config import settings
from src.db import (
    init,
    count_commented,
    count_follow_backs,
    count_followed,
    count_liked,
    count_messaged,
    count_reposted,
)
from src.utils import BRANDS_FILE, DB_FILE, SKIP_FILE, SESSION_FILE

DB_PATH = Path(DB_FILE)

TABLES = [
    "commented_posts",
    "liked_posts",
    "followed_users",
    "messaged_users",
    "follow_backs",
    "followup_attempts",
    "reposted_posts",
]

EDITABLE_FILES = {
    ".env (credentials)": str(PROJECT_DIR / ".env"),
    "config/skip_accounts.txt": SKIP_FILE,
    "config/protected_brands.txt": BRANDS_FILE,
}

RUN_BUTTONS = [
    ("btn-engage", "Auto Engage", "scripts.auto_engage", ()),
    ("btn-dm-all", "DM All Posts (headless)", "scripts.dm_all_posts", ("--all",)),
    ("btn-dm-likers", "DM Likers", "scripts.dm_likers", ()),
    ("btn-follow-back", "Follow Back", "scripts.follow_back", ()),
    ("btn-followup", "Follow-Up", "scripts.followup", ()),
    ("btn-health", "Health Check", "scripts.health_check", ()),
    ("btn-audit", "Followers Audit (CSVs, no unfollow)", "scripts.followers_audit", ("--fetch", "3", "--unfollow", "n")),
    ("btn-dm-pick", "DM All Posts (choose posts)", "scripts.dm_all_posts", ()),
    ("btn-orchestrate", "Orchestrate (one-shot)", "scripts.orchestrate", ()),
    ("btn-orchestrate-loop", "Orchestrate (loop)", "scripts.orchestrate", ("--loop",)),
]

SCRIPT_BY_ID = {btn_id: (module, args) for btn_id, _, module, args in RUN_BUTTONS}


class GridContainer(Container):
    """A plain container that uses grid layout via CSS."""

    pass


class StatCard(Vertical):
    """A small dashboard card with a label and a big value."""

    DEFAULT_CSS = """
    StatCard {
        background: $surface;
        border: round $secondary;
        height: 5;
        padding: 0 1;
    }
    StatCard .stat-label {
        color: $text-muted;
        text-align: center;
        height: 1;
    }
    StatCard .stat-value {
        content-align: center middle;
        color: $accent;
        text-style: bold;
        height: 1fr;
    }
    """

    def __init__(self, label: str, value: str = "-", id: str | None = None):
        super().__init__(id=id)
        self._label = label
        self._value = value

    def compose(self) -> ComposeResult:
        yield Static(self._label, classes="stat-label")
        yield Static(self._value, id="value", classes="stat-value")

    def set_value(self, value: str):
        self.query_one("#value", Static).update(value)


class InstaPanel(App):
    TITLE = "Instagram Automation Panel"
    SUB_TITLE = "terminal control surface"

    BINDINGS = [
        Binding("ctrl+r", "refresh", "Refresh"),
        Binding("ctrl+x", "stop", "Stop script"),
        Binding("ctrl+q", "quit", "Quit"),
    ]

    CSS = """
    $accent: #e1306c;
    $primary: #e1306c;
    $secondary: #2a3340;
    $background: #0f1218;
    $surface: #151a22;
    $panel: #171c26;
    $foreground: #e6e9ef;
    $text: #e6e9ef;
    $text-muted: #9aa5b5;
    $error: #ff5c5c;
    $warning: #ffcc66;
    $success: #4cc38a;

    Screen {
        background: $background;
    }

    Header {
        background: $panel;
        color: $text;
    }

    TabbedContent {
        height: 1fr;
    }

    .tab-hint {
        color: $text-muted;
        padding: 0 1;
    }

    /* ── Dashboard ── */
    #dash-strip {
        height: auto;
        margin-bottom: 1;
    }
    #dash-strip .info-card {
        width: 1fr;
        height: 6;
        background: $surface;
        border: round $secondary;
        padding: 0 2;
        margin-right: 1;
    }
    .info-label { color: $text-muted; }
    .info-value { color: $text; text-style: bold; }

    #stats-grid {
        layout: grid;
        grid-size: 4;
        grid-gutter: 1;
        height: auto;
        margin-bottom: 1;
    }

    #schedule-card {
        height: auto;
        background: $surface;
        border: round $secondary;
        padding: 1 2;
        margin-bottom: 1;
    }

    /* ── Run ── */
    #run-grid {
        layout: grid;
        grid-size: 3;
        grid-gutter: 1;
        height: auto;
        margin-bottom: 1;
    }
    Button.run-btn {
        background: $surface;
        border: round $secondary;
        color: $text;
        min-height: 3;
    }
    Button.run-btn:hover {
        background: $secondary;
    }
    Button.run-btn:disabled {
        background: $panel;
        color: $text-muted;
        border: round #1c2230;
    }

    #proc-status {
        color: $text-muted;
        height: 1;
        margin: 0 0 1 0;
    }
    #console {
        height: 1fr;
        border: round $secondary;
        background: #0a0d12;
        padding: 1;
    }

    /* ── Database ── */
    #db-toolbar {
        height: auto;
        margin-bottom: 1;
    }
    #db-table {
        height: 1fr;
        border: round $secondary;
    }
    #db-count {
        color: $text-muted;
        content-align: center middle;
    }

    /* ── Settings ── */
    #settings-toolbar {
        height: auto;
        margin-bottom: 1;
    }
    #file-editor {
        height: 1fr;
        border: round $secondary;
    }
    #file-status {
        color: $text-muted;
        margin-top: 1;
    }
    """

    def __init__(self):
        super().__init__()
        self.proc = None
        self.current_label = ""
        self.running = False
        self.log_lines: list[str] = []
        self._run_buttons: list[Button] = []

    # ─────────────────────────── composition ───────────────────────────

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)

        with TabbedContent():
            with TabPane("Dashboard", id="dash-tab"):
                with Horizontal(id="dash-strip"):
                    with Container(classes="info-card"):
                        yield Static("ACCOUNT", classes="info-label")
                        yield Static(id="info-account", classes="info-value")
                        yield Static(id="info-creds", classes="info-label")
                    with Container(classes="info-card"):
                        yield Static("SESSION", classes="info-label")
                        yield Static(id="info-session", classes="info-value")
                        yield Static(id="info-session-detail", classes="info-label")
                    with Container(classes="info-card"):
                        yield Static("WINDOW", classes="info-label")
                        yield Static(id="info-window", classes="info-value")
                        yield Static(id="info-now", classes="info-label")

                with GridContainer(id="stats-grid"):
                    yield StatCard("Commented", id="stat-commented")
                    yield StatCard("Liked", id="stat-liked")
                    yield StatCard("Followed", id="stat-followed")
                    yield StatCard("Messaged", id="stat-messaged")
                    yield StatCard("Follow-backs", id="stat-followbacks")
                    yield StatCard("Reposted", id="stat-reposted")
                    yield StatCard("CSV Exports", id="stat-exports")
                    yield StatCard("Rate: like / hr", id="stat-rate")

                with Container(id="schedule-card"):
                    yield Static(id="schedule-line1", classes="info-value")
                    yield Static(id="schedule-line2", classes="info-label")

                yield Horizontal(
                    Button("Refresh", id="refresh-dash", variant="default"),
                    Static(" Auto-refreshes every 10s", classes="tab-hint"),
                )

            with TabPane("Run", id="run-tab"):
                yield VerticalScroll(
                    Static("Select a script to run. Output streams below.", classes="tab-hint"),
                    Container(*self._run_grid(), id="run-grid"),
                    Static("Idle", id="proc-status"),
                    RichLog(id="console", markup=False, wrap=False, auto_scroll=True),
                    Horizontal(
                        Input(
                            placeholder="Response for interactive scripts (Enter to send)",
                            id="console-input",
                        ),
                        Button("Send", id="send", variant="primary"),
                        Button("Stop", id="stop", variant="error"),
                        Button("Clear", id="clear", variant="default"),
                    ),
                )

            with TabPane("Database", id="db-tab"):
                with Horizontal(id="db-toolbar"):
                    yield Select(
                        [(t, t) for t in TABLES],
                        value=TABLES[0],
                        id="table-select",
                    )
                    yield Button("Refresh", id="refresh-db", variant="default")
                    yield Label("", id="db-count")
                yield DataTable(id="db-table", cursor_type="row")

            with TabPane("Settings", id="settings-tab"):
                with VerticalScroll():
                    with Horizontal(id="settings-toolbar"):
                        yield Select(
                            [(name, path) for name, path in EDITABLE_FILES.items()],
                            value=list(EDITABLE_FILES.values())[0],
                            id="file-select",
                        )
                        yield Button("Save", id="save-file", variant="primary")
                        yield Button("Reload", id="reload-file", variant="default")
                    yield TextArea(language="ini", id="file-editor")
                    yield Static("", id="file-status")
                    yield Static(
                        "Warning: .env contains live credentials. Never commit it or share it.",
                        classes="tab-hint",
                    )

        yield Footer()

    def _run_grid(self) -> list[Button]:
        buttons = []
        for btn_id, label, _, _ in RUN_BUTTONS:
            b = Button(label, id=btn_id, classes="run-btn")
            self._run_buttons.append(b)
            buttons.append(b)
        return buttons

    # ─────────────────────────── lifecycle ───────────────────────────

    def on_mount(self) -> None:
        self._refresh_dashboard()
        self._refresh_db()
        self._load_file(list(EDITABLE_FILES.values())[0])
        self.set_interval(10, self._refresh_dashboard)

    def on_unmount(self) -> None:
        if self.proc is not None:
            try:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGKILL)
            except Exception:
                pass

    # ─────────────────────────── dashboard ───────────────────────────

    def _refresh_dashboard(self) -> None:
        try:
            self._refresh_dashboard_impl()
        except Exception:
            pass

    def _refresh_dashboard_impl(self) -> None:
        try:
            init()
            stats = {
                "commented": count_commented(),
                "liked": count_liked(),
                "followed": count_followed(),
                "messaged": count_messaged(),
                "follow_backs": count_follow_backs(),
                "reposted": count_reposted(),
            }
        except Exception:
            stats = {}

        exports = 0
        try:
            exports = len(glob.glob(os.path.join(PROJECT_DIR, "data", "exports", "*.csv")))
        except Exception:
            pass

        try:
            self.query_one("#stat-commented", StatCard).set_value(str(stats.get("commented", "-")))
        except Exception:
            pass
        self.query_one("#stat-liked", StatCard).set_value(str(stats.get("liked", "-")))
        self.query_one("#stat-followed", StatCard).set_value(str(stats.get("followed", "-")))
        self.query_one("#stat-messaged", StatCard).set_value(str(stats.get("messaged", "-")))
        self.query_one("#stat-followbacks", StatCard).set_value(str(stats.get("follow_backs", "-")))
        self.query_one("#stat-reposted", StatCard).set_value(str(stats.get("reposted", "-")))
        self.query_one("#stat-exports", StatCard).set_value(str(exports))
        self.query_one("#stat-rate", StatCard).set_value(f"{settings.RATE_LIKES_PER_HOUR}/hr")

        account = settings.IG_USERNAME or "(not set)"
        creds = "creds OK" if settings.IG_PASSWORD else "password missing"
        self.query_one("#info-account", Static).update(f"@{account}")
        self.query_one("#info-creds", Static).update(creds)

        session_state = "none"
        if os.path.exists(SESSION_FILE):
            age_h = (time.time() - os.path.getmtime(SESSION_FILE)) / 3600
            session_state = f"exists, {age_h:.0f}h old"
            detail = f"created {datetime.fromtimestamp(os.path.getmtime(SESSION_FILE)):%b %d %H:%M}"
        else:
            detail = "first login will need verification"
        self.query_one("#info-session", Static).update(session_state)
        self.query_one("#info-session-detail", Static).update(detail)

        tz = settings.SCHEDULE_TZ
        win = f"{settings.SCHEDULE_START_HOUR:02d}:00 - {settings.SCHEDULE_END_HOUR:02d}:00 {tz}"
        self.query_one("#info-window", Static).update(win)

        now_txt, within = "unknown", False
        try:
            from src.schedule import get_local_time, is_within_hours

            within = is_within_hours()
            now_txt = get_local_time().strftime("%H:%M:%S")
        except Exception:
            pass
        self.query_one("#info-now", Static).update(
            f"now {now_txt} -> {'within window' if within else 'outside window'}"
        )
        self.query_one("#schedule-line1", Static).update(
            f"Timezone: {tz} | Active window: {settings.SCHEDULE_START_HOUR}:00-{settings.SCHEDULE_END_HOUR}:00"
        )
        self.query_one("#schedule-line2", Static).update(
            f"Random skip chance: {settings.SCHEDULE_SKIP_CHANCE:.0%} | "
            f"Daily total limit: {settings.RATE_DAILY_TOTAL} | "
            f"Action block penalty: {settings.ACTION_BLOCK_PENALTY_HOURS}h"
        )

    # ─────────────────────────── run tab ───────────────────────────

    def _start_script(self, btn_id: str) -> None:
        if btn_id not in SCRIPT_BY_ID:
            return
        if self.running:
            self.notify("A script is already running — stop it first.", severity="warning")
            return
        module, args = SCRIPT_BY_ID[btn_id]
        label = module.split(".")[-1]
        cmd = [PYTHON, "-m", module, *args]
        self._run_cmd(cmd, label)

    @work(exclusive=True, group="scripts", exit_on_error=False)
    async def _run_cmd(self, cmd: list[str], label: str) -> None:
        self._set_running(True, label)
        self.log_view.write("")
        self.log_view.write(Text(f"> {label}: {' '.join(cmd)}", style="bold #e1306c"))
        self.log_view.write("")

        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(PROJECT_DIR),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                start_new_session=True,
            )
        except Exception as e:
            self.write_log(f"Failed to start: {e}", "bold red")
            self._set_running(False)
            return

        self.proc = proc
        self.current_label = label
        self.proc_status.update(f"Running: {label} (pid {proc.pid})")

        code = None
        try:
            async for line in proc.stdout:
                text = line.decode("utf-8", errors="replace").rstrip()
                if text:
                    self.write_log(text)
            code = await proc.wait()
        except asyncio.CancelledError:
            self._kill_group(proc)
            self.write_log("cancelled", "bold yellow")
            raise
        finally:
            self.proc = None
            self.current_label = ""
            self._set_running(False)

        if code == 0:
            self.write_log(f"[{label}] finished (exit 0)", "bold green")
            self.proc_status.update(f"Finished: {label}")
            self.notify(f"{label} finished OK")
        else:
            self.write_log(f"[{label}] exited with code {code}", "bold red")
            self.proc_status.update(f"Failed: {label} (exit {code})")
            self.notify(f"{label} failed (exit {code})", severity="error")

    @property
    def log_view(self) -> RichLog:
        return self.query_one("#console", RichLog)

    @property
    def proc_status(self) -> Static:
        return self.query_one("#proc-status", Static)

    def _set_running(self, running: bool, label: str = "") -> None:
        self.running = running
        for btn in self._run_buttons:
            btn.disabled = running
        self.query_one("#send", Button).disabled = not running
        self.query_one("#stop", Button).disabled = not running
        if running:
            self.proc_status.update(f"Running: {label}")
        else:
            self.proc_status.update("Idle")

    def write_log(self, text: str, style: str | None = None):
        self.log_lines.append(text)
        if len(self.log_lines) > 2000:
            del self.log_lines[:-1000]
        if style:
            self.log_view.write(Text(text, style=style))
        else:
            self.log_view.write(text)

    @staticmethod
    def _kill_group(proc) -> None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass

    async def _stop_current(self) -> None:
        proc = self.proc
        if proc is None or proc.returncode is not None:
            self.notify("Nothing running.", severity="warning")
            return
        self.write_log("sending SIGTERM...", "bold yellow")
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            pass
        await asyncio.sleep(5)
        if self.proc is proc and proc.returncode is None:
            self.write_log("escalating to SIGKILL...", "bold red")
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                pass

    async def _send_input(self, text: str) -> None:
        proc = self.proc
        if proc is None or proc.returncode is not None:
            self.notify("No script is running.", severity="warning")
            return
        try:
            proc.stdin.write((text + "\n").encode())
            await proc.stdin.drain()
            self.query_one("#console-input", Input).value = ""
        except Exception as e:
            self.write_log(f"input failed: {e}", "bold red")

    # ─────────────────────────── database tab ───────────────────────────

    def _refresh_db(self) -> None:
        table = self.query_one("#table-select", Select).value
        if not table:
            return
        try:
            conn = sqlite3.connect(str(DB_PATH))
            conn.row_factory = sqlite3.Row
            cols = [d[0] for d in conn.execute(f"SELECT * FROM {table} LIMIT 0").description]
            total = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM {table} ORDER BY rowid DESC LIMIT 500"
            ).fetchall()
            conn.close()
        except Exception as e:
            self.notify(f"Database error: {e}", severity="error")
            return

        dt = self.query_one("#db-table", DataTable)
        dt.clear(columns=True)
        for c in cols:
            dt.add_column(c)
        for r in rows:
            dt.add_row(*[("" if v is None else str(v)) for v in r])
        self.query_one("#db-count", Label).update(f"{total} rows (showing {len(rows)})")

    # ─────────────────────────── settings tab ───────────────────────────

    def _load_file(self, path: str) -> None:
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except FileNotFoundError:
            text = ""
        self.query_one("#file-editor", TextArea).load_text(text)
        self.query_one("#file-status", Static).update(f"Editing: {path}")

    def _save_file(self) -> None:
        path = self.query_one("#file-select", Select).value
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.query_one("#file-editor", TextArea).text)
        except Exception as e:
            self.notify(f"Save failed: {e}", severity="error")
            return
        self.query_one("#file-status", Static).update(f"Saved: {path}")
        self.notify(f"Saved {os.path.basename(path)}")

    # ─────────────────────────── events / actions ───────────────────────────

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id
        if btn_id == "refresh-dash":
            self._refresh_dashboard()
        elif btn_id == "refresh-db":
            self._refresh_db()
        elif btn_id == "clear":
            self.log_view.clear()
        elif btn_id == "save-file":
            self._save_file()
        elif btn_id == "reload-file":
            self._load_file(self.query_one("#file-select", Select).value)
        elif btn_id == "stop":
            asyncio.create_task(self._stop_current())
        elif btn_id == "send":
            asyncio.create_task(
                self._send_input(self.query_one("#console-input", Input).value)
            )
        elif btn_id in SCRIPT_BY_ID:
            self._start_script(btn_id)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "console-input":
            asyncio.create_task(self._send_input(event.value))

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "table-select":
            self._refresh_db()
        elif event.select.id == "file-select":
            self._load_file(event.value)

    def on_tabbed_content_tab_activated(
        self, event: TabbedContent.TabActivated
    ) -> None:
        pane_id = event.pane.id if event.pane else ""
        if pane_id == "db-tab":
            self._refresh_db()
        elif pane_id == "settings-tab":
            self._load_file(self.query_one("#file-select", Select).value)
        elif pane_id == "dash-tab":
            self._refresh_dashboard()

    def action_refresh(self) -> None:
        self._refresh_dashboard()

    async def action_stop(self) -> None:
        await self._stop_current()


if __name__ == "__main__":
    InstaPanel().run()
