#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pytest>=8.0"]
# ///
"""Unit tests for quota_burn.py.

Run: uv run ~/dotfiles/scripts/quota_burn/test_quota_burn.py

The /usage lines and the Codex response shape are copied from real CLI output.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import quota_burn as qb

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
MELBOURNE = "(Australia/Melbourne)"
PLAIN = f"""You are currently using your subscription to power your Claude Code usage

Current session: 32% used · resets Dec 15 at 2am {MELBOURNE}
Current week (all models): 41% used · resets Dec 15 at 6pm {MELBOURNE}
Current week (Fable): 0% used · resets Dec 15 at 6pm {MELBOURNE}
"""
EXTRA_FIELDS = PLAIN.replace("32% used ·", "32% used · 3h 16m of 5h ·").replace("41% used ·", "41% used · day 7 of 7 ·")


def codex(*windows: tuple[int, float, int | None]) -> dict:
    keys = ("windowDurationMins", "usedPercent", "resetsAt")
    limits = dict(zip(("primary", "secondary"), (dict(zip(keys, window)) for window in windows)))
    return {"id": 2, "result": {"rateLimits": limits}}


@pytest.mark.parametrize("text", [PLAIN, EXTRA_FIELDS])
def test_claude_reads_both_windows(text: str) -> None:
    assert qb.parse_claude(text, NOW) == qb.Quota(
        qb.Window(32, "2026-12-14T15:00:00Z"), qb.Window(41, "2026-12-15T07:00:00Z")
    )


def test_claude_without_a_stated_reset_keeps_the_percentage() -> None:
    text = PLAIN.replace(f"32% used · resets Dec 15 at 2am {MELBOURNE}", "0% used")
    assert qb.parse_claude(text, NOW).five_hour == qb.Window(0, None)


@pytest.mark.parametrize("text", ["", "Please log in", PLAIN.replace("Current week (all models)", "Weekly")])
def test_claude_text_without_the_lines_is_refused(text: str) -> None:
    with pytest.raises(qb.QuotaError):
        qb.parse_claude(text, NOW)


@pytest.mark.parametrize(
    ("text", "now", "expected"),
    [
        (f"Dec 15 at 2:30am {MELBOURNE}", NOW, "2026-12-14T15:30:00Z"),
        (f"11pm {MELBOURNE}", NOW, "2026-12-15T12:00:00Z"),
        (f"11:30pm {MELBOURNE}", NOW, "2026-12-14T12:30:00Z"),
        ("Jan 2 at 1am (UTC)", datetime(2026, 12, 30, tzinfo=timezone.utc), "2027-01-02T01:00:00Z"),
        ("Dec 31 at 11pm (UTC)", datetime(2027, 1, 1, tzinfo=timezone.utc), "2026-12-31T23:00:00Z"),
    ],
)
def test_reset_times(text: str, now: datetime, expected: str) -> None:
    if text.startswith("11pm"):
        now = datetime(2026, 12, 14, 12, 30, tzinfo=timezone.utc)  # 11:30pm local, so 11pm is tomorrow
    assert qb.parse_reset(text, now) == expected


def test_unknown_reset_text_is_refused() -> None:
    with pytest.raises(qb.QuotaError):
        qb.parse_reset("in a while", NOW)


def test_codex_windows_are_chosen_by_length_not_position() -> None:
    quota = qb.parse_codex(codex((10080, 13, 1768719600), (300, 76, 1768402800)))
    assert quota == qb.Quota(qb.Window(76, "2026-01-14T15:00:00Z"), qb.Window(13, "2026-01-18T07:00:00Z"))


def test_codex_missing_window_or_error_is_refused() -> None:
    with pytest.raises(qb.QuotaError):
        qb.parse_codex(codex((300, 76, 1768402800)))
    with pytest.raises(qb.QuotaError):
        qb.parse_codex({"id": 2, "error": {"message": "not logged in"}})


def test_append_adds_one_json_line_per_record(tmp_path: Path) -> None:
    log = tmp_path / "quota-burn.jsonl"
    entry = qb.record("claude", qb.parse_claude(PLAIN, NOW), NOW)
    qb.append(log, entry)
    qb.append(log, entry)
    assert [json.loads(line) for line in log.read_text().splitlines()] == [entry, entry]
    assert entry == {
        "ts": "2026-12-14T12:00:00Z",
        "harness": "claude",
        "five_hour_pct": 32,
        "five_hour_resets_at": "2026-12-14T15:00:00Z",
        "seven_day_pct": 41,
        "seven_day_resets_at": "2026-12-15T07:00:00Z",
        "five_hour_reset_est": "2026-12-14T15:00:00Z",
        "seven_day_reset_est": "2026-12-15T07:00:00Z",
    }


@pytest.mark.parametrize(
    ("window", "previous", "expected"),
    [
        (qb.Window(32, "2026-12-14T15:00:00Z"), None, "2026-12-14T15:00:00Z"),  # stated in use
        (qb.Window(0, "2026-12-14T17:00:30Z"), None, None),  # Codex "now plus 5h" placeholder
        (qb.Window(0, None), None, None),  # Claude states nothing while idle
        (qb.Window(0, None), "2026-12-14T14:00:00Z", "2026-12-14T14:00:00Z"),  # last estimate still ahead
        (qb.Window(0, None), "2026-12-14T11:00:00Z", None),  # last estimate has passed
        (qb.Window(1, "2026-12-14T17:00:30Z"), None, "2026-12-14T17:00:30Z"),  # just started, not a placeholder
    ],
)
def test_estimate_reset(window: qb.Window, previous: str | None, expected: str | None) -> None:
    assert qb.estimate_reset("five_hour", window, previous, NOW) == expected


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))
