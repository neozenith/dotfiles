# quota_burn

Logs how much of the Claude Code and Codex subscription quota is used, to show over time whether the 5h and 7d windows are used well.

| File | Purpose |
|---|---|
| `quota_burn.py` | Reads both quotas and logs them |
| `quota_burn_job.sh` | Runs `quota_burn.py` from the scheduled job |
| `ai.jpeak.quota-burn.plist` | The `launchd` job that runs it every 15 minutes |
| `quota_report.py` | Charts the logs as Plotly line charts in one HTML page |
| `test_quota_burn.py` | Unit tests for `quota_burn.py` |

## Run it by hand

Needs `uv`, and `claude` and `codex` logged in.

```sh
~/dotfiles/scripts/quota_burn/quota_burn.py            # log and print
~/dotfiles/scripts/quota_burn/quota_burn.py --dry-run  # print only
```

Neither read sends a model prompt, so a run uses no quota.

## Run it every 15 minutes

Install the `launchd` job, which runs once at login and then every 15 minutes:

```sh
cp ~/dotfiles/scripts/quota_burn/ai.jpeak.quota-burn.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/ai.jpeak.quota-burn.plist
```

It starts again by itself at every login.
It does not run while you are logged out, and after sleep it runs once rather than catching up.

To check that it works:

```sh
launchctl print gui/$(id -u)/ai.jpeak.quota-burn | grep -E 'state|last exit code'
tail -n 2 ~/.claude/quota-burn.jsonl ~/.codex/quota-burn.jsonl ~/.claude/quota-burn.err.log
```

To stop logging:

```sh
launchctl bootout gui/$(id -u)/ai.jpeak.quota-burn
rm ~/Library/LaunchAgents/ai.jpeak.quota-burn.plist
```

After editing the plist, copy it again, then run `bootout` and `bootstrap`.

The wrapper sets `PATH`, because the job starts with almost nothing on it.
It expects `claude` in `~/.local/bin`, `uv` from pyenv and `codex` installed under nvm.

### Why not cron

Cron runs outside the desktop login session, so it cannot read the macOS login Keychain.
Claude Code keeps its login there, so from cron `claude -p "/usage"` acts logged out and prints only a cost line.
Codex keeps its login in `~/.codex/auth.json`, so it works from either.
A LaunchAgent in `gui/<uid>` runs inside the desktop session and reads the Keychain like Terminal does.

## Logs

| File | Holds |
|---|---|
| `~/.claude/quota-burn.jsonl` | Claude Code records |
| `~/.codex/quota-burn.jsonl` | Codex records |
| `~/.claude/quota-burn.err.log` | Errors from scheduled runs, for both |

Each record is one line, with times in UTC:

```json
{"ts": "2026-01-14T12:09:31Z", "harness": "claude", "five_hour_pct": 40.0, "five_hour_resets_at": "2026-01-14T15:00:00Z", "seven_day_pct": 55.0, "seven_day_resets_at": "2026-01-18T07:00:00Z", "five_hour_reset_est": "2026-01-14T15:00:00Z", "seven_day_reset_est": "2026-01-18T07:00:00Z"}
```

A `resets_at` time is what the CLI stated, and is `null` when it states none.
A `reset_est` time is when the running window is expected to reset:

- **The stated time is kept**, except at 0% when it is only "now plus the window length" (Codex does this while no window runs).
- **Otherwise the last estimate stands**, while it is still in the future.
- **Otherwise it is `null`.** No window is running, and the next one starts at the next use.

`quota_report.py` works out the same estimate for rows logged before this field existed.
If one CLI cannot be read, nothing is logged for it, the other is still logged and the exit code is 1.

## Reading the data

- **Percentages cover the whole account**, including use on the web and other machines.
- **At 0%, the Codex 5h reset time is only "now plus 5 hours".** It moves with every sample, so leave those rows out when grouping by window.
- **The last sample before a reset shows how much of that window was used.**

## Plot the data

`quota_report.py` charts both logs as Plotly line charts, one for the 5h quota and one for the 7d quota.
Dotted vertical lines mark each reset that was due, and a dashed, labelled line marks the next one.
The page loads Plotly from a CDN.

```sh
~/dotfiles/scripts/quota_burn/quota_report.py            # writes ~/dotfiles/tmp/quota-burn.html
~/dotfiles/scripts/quota_burn/quota_report.py --serve    # opens a free localhost port, rebuilt on every refresh
```

A written file is a snapshot. The served page always shows the latest samples.

## Where the numbers come from

| CLI | Source |
|---|---|
| Claude Code | The text of `claude -p "/usage"`. `--safe-mode` skips hooks, so a hook could call this script without looping |
| Codex | `account/rateLimits/read` on `codex app-server`, which is marked experimental |

Neither is a stable contract, so a CLI update can break a reader.
When it does, the error log says what could not be read.

## Tests

```sh
uv run ~/dotfiles/scripts/quota_burn/test_quota_burn.py
```
