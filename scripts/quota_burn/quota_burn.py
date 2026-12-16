#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Log Claude Code and Codex subscription quota, to see how well it is used.

Each run reads the 5h and 7d quota of both CLIs, appends one record per CLI to
its own log and prints a summary::

    ~/.claude/quota-burn.jsonl
    ~/.codex/quota-burn.jsonl

Run: ~/dotfiles/scripts/quota_burn/quota_burn.py [--dry-run]

Neither read sends a model prompt. If one CLI cannot be read, the other is still
logged, the reason goes to stderr and the exit code is 1.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

DEADLINE_SECONDS = 60

# --safe-mode skips hooks, so this stays safe to call from a session hook.
CLAUDE_COMMAND = ["claude", "-p", "/usage", "--safe-mode", "--no-session-persistence"]
CODEX_COMMAND = ["codex", "app-server"]
CODEX_REQUEST_ID = 2
CODEX_REQUESTS = [
    {
        "id": 1,
        "method": "initialize",
        "params": {"clientInfo": {"name": "quota-burn", "title": "quota burn", "version": "0.1.0"}},
    },
    {"method": "initialized"},
    {"id": CODEX_REQUEST_ID, "method": "account/rateLimits/read"},
]

RESET = re.compile(
    r"(?:(?P<month>[A-Z][a-z]{2}) (?P<day>\d{1,2}) at )?"
    r"(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?(?P<half>am|pm) \((?P<zone>[^)]+)\)"
)


class QuotaError(Exception):
    """A CLI did not give a quota that can be logged."""


@dataclass(frozen=True)
class Window:
    pct: float
    resets_at: str | None  # None only when the CLI itself states no reset time


@dataclass(frozen=True)
class Quota:
    five_hour: Window
    seven_day: Window


def utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_reset(text: str, now: datetime) -> str:
    """Convert "Dec 15 at 2am (Australia/Melbourne)" to UTC.

    The text has no year, and may have no date. Take the candidate closest to now.
    """
    match = RESET.fullmatch(text.strip())
    if not match:
        raise QuotaError(f"unrecognised reset time: {text!r}")
    local = now.astimezone(ZoneInfo(match["zone"]))
    clock = f"{match['hour']}:{match['minute'] or '00'}{match['half']}"
    if match["month"]:
        dates = [f"{year} {match['month']} {match['day']}" for year in (local.year - 1, local.year, local.year + 1)]
    else:
        dates = [(local + timedelta(days=offset)).strftime("%Y %b %d") for offset in (0, 1)]
    candidates = [datetime.strptime(f"{date} {clock}", "%Y %b %d %I:%M%p").replace(tzinfo=local.tzinfo) for date in dates]
    if not match["month"]:
        candidates = [candidate for candidate in candidates if candidate >= local]
    return utc(min(candidates, key=lambda candidate: abs(candidate - local)))


def claude_window(text: str, label: str, now: datetime) -> Window:
    line = re.search(rf"^{re.escape(label)}: (\d+(?:\.\d+)?)% used(.*)$", text, re.MULTILINE)
    if not line:
        raise QuotaError(f"no {label!r} line in /usage output: {text[:300]!r}")
    # The CLI sometimes adds fields, such as "3h 16m of 5h", between these two.
    reset = re.search(r"· resets (.+)$", line[2])
    return Window(float(line[1]), parse_reset(reset[1], now) if reset else None)


def parse_claude(text: str, now: datetime) -> Quota:
    return Quota(
        claude_window(text, "Current session", now),
        claude_window(text, "Current week (all models)", now),
    )


def parse_codex(response: dict[str, Any]) -> Quota:
    if "result" not in response:
        raise QuotaError(f"codex refused the quota read: {response.get('error')}")
    limits = response["result"]["rateLimits"]
    windows = {w["windowDurationMins"]: w for w in (limits.get("primary"), limits.get("secondary")) if w}

    def window(minutes: int) -> Window:
        if minutes not in windows:
            raise QuotaError(f"codex gave no {minutes} minute window, only {sorted(windows)}")
        resets = windows[minutes].get("resetsAt")
        reset_at = utc(datetime.fromtimestamp(resets, timezone.utc)) if resets else None
        return Window(float(windows[minutes]["usedPercent"]), reset_at)

    return Quota(window(5 * 60), window(7 * 24 * 60))


def read_claude(now: datetime) -> Quota:
    done = subprocess.run(
        CLAUDE_COMMAND, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=DEADLINE_SECONDS
    )
    if done.returncode:
        raise QuotaError(f"claude exited {done.returncode}: {(done.stderr or done.stdout).strip()[:300]}")
    return parse_claude(done.stdout, now)


def read_codex(now: datetime) -> Quota:
    with subprocess.Popen(
        CODEX_COMMAND, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
    ) as server:
        assert server.stdin and server.stdout
        deadline = threading.Timer(DEADLINE_SECONDS, server.kill)
        deadline.start()
        try:
            server.stdin.write("".join(json.dumps(request) + "\n" for request in CODEX_REQUESTS))
            server.stdin.flush()
            for line in server.stdout:
                message = json.loads(line)
                if message.get("id") == CODEX_REQUEST_ID:
                    return parse_codex(message)
        finally:
            deadline.cancel()
            server.terminate()
    raise QuotaError("codex app-server closed without answering the quota read")


WINDOW_LENGTHS = {"five_hour": timedelta(hours=5), "seven_day": timedelta(days=7)}
PLACEHOLDER_SLACK = timedelta(minutes=2)


def estimate_reset(name: str, window: Window, previous: str | None, now: datetime) -> str | None:
    """When the running window is expected to reset, or None when no window is running.

    A stated time is kept, except at 0% when it is only "now plus the window length"
    (Codex states that while no window runs). Without a usable stated time, the last
    estimate stands while it is still ahead. A window that is not running starts at the
    next use, so its reset cannot be known yet.
    """
    if window.resets_at:
        stated = datetime.fromisoformat(window.resets_at)
        placeholder = abs(stated - (now + WINDOW_LENGTHS[name])) <= PLACEHOLDER_SLACK
        if window.pct or not placeholder:
            return window.resets_at
    if previous and datetime.fromisoformat(previous) > now:
        return previous
    return None


def record(harness: str, quota: Quota, now: datetime, previous: dict[str, Any] | None = None) -> dict[str, Any]:
    entry: dict[str, Any] = {"ts": utc(now), "harness": harness}
    for name in WINDOW_LENGTHS:
        window: Window = getattr(quota, name)
        entry |= {f"{name}_{key}": value for key, value in asdict(window).items()}
        last = (previous or {}).get(f"{name}_reset_est")
        entry[f"{name}_reset_est"] = estimate_reset(name, window, last, now)
    return entry


def last_record(log: Path) -> dict[str, Any] | None:
    if not log.exists():
        return None
    lines = log.read_text(encoding="utf-8").splitlines()
    return json.loads(lines[-1]) if lines else None


def append(log: Path, entry: dict[str, Any]) -> None:
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")


READERS: dict[str, tuple[Callable[[datetime], Quota], Path]] = {
    "claude": (read_claude, Path.home() / ".claude" / "quota-burn.jsonl"),
    "codex": (read_codex, Path.home() / ".codex" / "quota-burn.jsonl"),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Log Claude Code and Codex subscription quota.")
    parser.add_argument("--dry-run", action="store_true", help="print the quota without writing to the logs")
    args = parser.parse_args()

    failed = False
    for harness, (read, log) in READERS.items():
        now = datetime.now(timezone.utc)
        try:
            quota = read(now)
            if not args.dry_run:
                append(log, record(harness, quota, now, last_record(log)))
        except (QuotaError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
            print(f"{harness}: not logged: {type(error).__name__}: {error}", file=sys.stderr)
            failed = True
            continue
        target = "dry run" if args.dry_run else log
        print(f"{harness:6}  5h {quota.five_hour.pct:3.0f}%  7d {quota.seven_day.pct:3.0f}%  -> {target}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
