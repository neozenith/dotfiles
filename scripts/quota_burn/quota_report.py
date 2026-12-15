#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Write a Markdown report of the quota logs, with Plotly charts for richdocs.

Run: ~/dotfiles/scripts/quota_burn/quota_report.py OUT.md

Render OUT.md to HTML with the richdocs skill's md2html.py.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

LOGS = {
    "Claude Code": Path.home() / ".claude" / "quota-burn.jsonl",
    "Codex": Path.home() / ".codex" / "quota-burn.jsonl",
}
WINDOWS = {"five_hour": timedelta(hours=5), "seven_day": timedelta(days=7)}
LEGEND = {"orientation": "v", "xref": "paper", "x": 1.02, "xanchor": "left", "y": 1, "yanchor": "top"}


@dataclass(frozen=True)
class Sample:
    at: datetime
    pct: float
    resets_at: datetime | None  # None when no window is running


def local(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone()


def load(log: Path, window: str) -> list[Sample]:
    samples = []
    for line in log.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        pct, resets = row[f"{window}_pct"], row[f"{window}_resets_at"]
        # At 0% the reset time is only "now plus the window length", so it names no window.
        samples.append(Sample(local(row["ts"]), pct, local(resets) if resets and pct else None))
    return sorted(samples, key=lambda sample: sample.at)


def same_window(a: Sample, b: Sample) -> bool:
    if a.resets_at is None or b.resets_at is None:
        return a.resets_at == b.resets_at
    return abs(a.resets_at - b.resets_at) < timedelta(minutes=10)


def by_window(samples: list[Sample]) -> list[list[Sample]]:
    groups: list[list[Sample]] = []
    for sample in samples:
        if groups and same_window(groups[-1][-1], sample):
            groups[-1].append(sample)
        else:
            groups.append([sample])
    return groups


def stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def usage_trace(name: str, samples: list[Sample]) -> dict[str, Any]:
    """One line per window: a null point breaks the line at each reset."""
    x: list[str | None] = []
    y: list[float | None] = []
    for group in by_window(samples):
        if x:
            x.append(None)
            y.append(None)
        x += [stamp(sample.at) for sample in group]
        y += [sample.pct for sample in group]
    hover = "%{y:.0f}% used<br>%{x|%a %d %b %H:%M}"
    return {"type": "scatter", "mode": "lines+markers", "name": name, "x": x, "y": y, "hovertemplate": hover}


def pace_trace(name: str, samples: list[Sample], length: timedelta) -> dict[str, Any]:
    """The line that uses exactly 100% of each window by its reset."""
    x: list[str | None] = []
    y: list[float | None] = []
    for group in by_window(samples):
        resets_at = group[-1].resets_at
        if resets_at:
            x += [stamp(resets_at - length), stamp(resets_at), None]
            y += [0, 100, None]
    line = {"dash": "dot", "width": 1.5}
    return {"type": "scatter", "mode": "lines", "name": f"{name} even pace", "x": x, "y": y, "line": line}


def finished(samples: list[Sample], now: datetime) -> dict[datetime, float]:
    """The last reading of each window that has reset, by reset time."""
    last = [group[-1] for group in by_window(samples)]
    return {sample.resets_at: sample.pct for sample in last if sample.resets_at and sample.resets_at <= now}


def reset_label(moment: datetime) -> str:
    return moment.strftime("%a %d %b %H:%M")


def chart(data: list[dict[str, Any]], **axes: dict[str, Any]) -> str:
    layout = {"showlegend": True, "legend": LEGEND, "margin": {"r": 190, "t": 30}, **axes}
    return f"```plotly\n{json.dumps({'data': data, 'layout': layout, 'height': 420}, indent=1)}\n```"


def status_row(name: str, label: str, sample: Sample, length: timedelta) -> str:
    if sample.resets_at is None:
        return f"| {name} | {label} | 0% | Not started | Not applicable | Not applicable |"
    elapsed = 100 * (1 - (sample.resets_at - sample.at) / length)
    pace = f"{sample.pct / elapsed:.2f}" if elapsed > 0 else "Not applicable"
    resets = sample.resets_at.strftime("%a %d %b %H:%M")
    return f"| {name} | {label} | {sample.pct:.0f}% | {elapsed:.0f}% | {pace} | {resets} |"


def report(now: datetime) -> str:
    five = {name: load(log, "five_hour") for name, log in LOGS.items()}
    seven = {name: load(log, "seven_day") for name, log in LOGS.items()}
    rows = []
    for name in LOGS:
        rows.append(status_row(name, "5h", five[name][-1], WINDOWS["five_hour"]))
        rows.append(status_row(name, "7d", seven[name][-1], WINDOWS["seven_day"]))
    latest = "\n".join(f"- **{name}:** {len(five[name])} samples, last at {stamp(five[name][-1].at)}" for name in LOGS)

    times = [sample.at for samples in seven.values() for sample in samples]
    pad = max((max(times) - min(times)) * 0.05, timedelta(minutes=30))
    span = {"title": "Local time", "type": "date", "range": [stamp(min(times) - pad), stamp(max(times) + pad)]}
    percent = {"title": "Quota used (%)", "range": [-3, 105]}

    five_chart = chart([usage_trace(n, s) for n, s in five.items()], xaxis=span, yaxis=percent)
    seven_chart = chart(
        [usage_trace(n, s) for n, s in seven.items()]
        + [pace_trace(n, s, WINDOWS["seven_day"]) for n, s in seven.items()],
        xaxis=span,
        yaxis=percent,
    )
    ended = {name: finished(samples, now) for name, samples in five.items()}
    # Without an explicit order, Plotly lists every Claude Code window before any Codex one.
    order = [reset_label(moment) for moment in sorted({moment for windows in ended.values() for moment in windows})]
    finals = chart(
        [
            {"type": "bar", "name": n, "x": [reset_label(m) for m in windows], "y": list(windows.values())}
            for n, windows in ended.items()
        ],
        xaxis={
            "title": "Window reset time (local)",
            "type": "category",
            "categoryorder": "array",
            "categoryarray": order,
        },
        yaxis=percent,
        barmode="group",
    )
    return f"""# 1. Quota burn

Built {stamp(now)} {now.tzname()}, with all times local.

{latest}

## 1.1 Latest reading

| Harness | Window | Used | Time elapsed | Pace | Resets |
|---|---|---|---|---|---|
{chr(10).join(rows)}

Pace is quota used divided by time elapsed.
At 1.00 the quota runs out exactly at the reset.
Below 1.00, some quota expires unused.

## 1.2 Five-hour quota over time

Each line is one window, and a break marks a reset.

{five_chart}

## 1.3 Seven-day quota against an even pace

A usage line below its dotted line is on course to leave quota unused.

{seven_chart}

## 1.4 Quota used in each finished five-hour window

Each bar is the last sample before a reset, so real use may be higher.
Windows with no sample above 0% are not shown.

{finals}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a Markdown report of the quota logs.")
    parser.add_argument("out", type=Path, help="Markdown file to write")
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report(datetime.now().astimezone()), encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
