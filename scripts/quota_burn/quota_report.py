#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Chart the quota logs as Plotly line charts in one HTML page.

Run:
    ~/dotfiles/scripts/quota_burn/quota_report.py [OUT.html]   # write once
    ~/dotfiles/scripts/quota_burn/quota_report.py --serve      # rebuild on every refresh

The page loads Plotly from a CDN, so it needs network access to draw.
"""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quota_burn as qb  # the reset estimate is shared with the logger

SAME_RESET = timedelta(minutes=5)
COLOURS = {"Claude Code": "#d97757", "Codex": "#4c78a8"}
LOGS = {
    "Claude Code": Path.home() / ".claude" / "quota-burn.jsonl",
    "Codex": Path.home() / ".codex" / "quota-burn.jsonl",
}
WINDOWS = {"five_hour": "5-hour quota", "seven_day": "7-day quota"}
PLOTLY = "https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js"
DEFAULT_OUT = Path.home() / "dotfiles" / "tmp" / "quota-burn.html"


def local(ts: str) -> str:
    return datetime.fromisoformat(ts).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def load(log: Path) -> list[dict]:
    """Log rows, each with a reset estimate; rows logged before the estimate existed get one here."""
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    previous: dict | None = None
    for row in rows:
        for window in WINDOWS:
            if f"{window}_reset_est" not in row:
                last = (previous or {}).get(f"{window}_reset_est")
                stated = qb.Window(row[f"{window}_pct"], row[f"{window}_resets_at"])
                row[f"{window}_reset_est"] = qb.estimate_reset(window, stated, last, datetime.fromisoformat(row["ts"]))
        previous = row
    return rows


def reset_lines(name: str, rows: list[dict], window: str, now: datetime) -> tuple[list[dict], list[dict]]:
    """A dotted line at each reset that was due, and a dashed, labelled one at the next."""
    shapes, labels = [], []
    resets: list[str] = []
    for reset in sorted({row[f"{window}_reset_est"] for row in rows} - {None}):
        # Codex restates the same reset a second or so apart, so close times are one reset.
        if not resets or datetime.fromisoformat(reset) - datetime.fromisoformat(resets[-1]) > SAME_RESET:
            resets.append(reset)
    for reset in resets:
        upcoming = datetime.fromisoformat(reset) > now
        x = local(reset)
        line = {"color": COLOURS[name], "width": 1.5, "dash": "dash" if upcoming else "dot"}
        shapes.append({"type": "line", "xref": "x", "yref": "paper", "x0": x, "x1": x, "y0": 0, "y1": 1, "line": line})
        if upcoming:
            text = f"{name} next reset<br>{datetime.fromisoformat(reset).astimezone():%a %H:%M}"
            labels.append({"x": x, "xref": "x", "y": 1, "yref": "paper", "yanchor": "bottom", "text": text,
                           "showarrow": False, "font": {"color": COLOURS[name], "size": 11}})
    return shapes, labels


def figures() -> list[dict]:
    now = datetime.now().astimezone()
    rows = {name: load(log) for name, log in LOGS.items()}
    figs = []
    for window, title in WINDOWS.items():
        shapes, labels = [], []
        for name, records in rows.items():
            s, a = reset_lines(name, records, window, now)
            shapes += s
            labels += a
        figs.append({
            "data": [
                {
                    "type": "scatter",
                    "mode": "lines+markers",
                    "name": name,
                    "line": {"color": COLOURS[name]},
                    "x": [local(row["ts"]) for row in records],
                    "y": [row[f"{window}_pct"] for row in records],
                }
                for name, records in rows.items()
            ],
            "layout": {
                "title": title,
                "xaxis": {"title": "Local time", "type": "date"},
                "yaxis": {"title": "Quota used (%)", "range": [0, 100]},
                "legend": {"x": 1.02, "xanchor": "left", "y": 1},
                "margin": {"t": 80},
                "shapes": shapes,
                "annotations": labels,
            },
        })
    return figs


def page() -> str:
    built = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    divs = "\n".join(f'<div id="c{i}" style="height:420px"></div>' for i in range(len(WINDOWS)))
    figs = json.dumps(figures()).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Quota burn</title>
<script src="{PLOTLY}"></script></head>
<body style="font-family:system-ui;margin:2rem">
<h1>Quota burn</h1><p>Built {built}</p>
{divs}
<script>{figs}.forEach((f, i) => Plotly.newPlot("c" + i, f.data, f.layout, {{responsive: true}}));</script>
</body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = page().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> int:
    parser = argparse.ArgumentParser(description="Chart the quota logs as HTML.")
    parser.add_argument("out", type=Path, nargs="?", default=DEFAULT_OUT, help="HTML file to write")
    parser.add_argument("--serve", type=int, nargs="?", const=0, metavar="PORT", help="serve and open, rebuilt per request (default: a free port)")
    args = parser.parse_args()
    if args.serve is not None:
        server = ThreadingHTTPServer(("127.0.0.1", args.serve), Handler)
        url = f"http://127.0.0.1:{server.server_address[1]}/"
        print(url, flush=True)
        webbrowser.open(url)
        server.serve_forever()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(page(), encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
