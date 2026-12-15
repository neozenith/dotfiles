# quota_burn

Logs how much of the Claude Code and Codex subscription quota is used, to show over time whether the 5h and 7d windows are used well.

| File | Purpose |
|---|---|
| `quota_burn.py` | Reads both quotas and logs them |
| `quota_burn_job.sh` | Runs `quota_burn.py` from the scheduled job |
| `ai.jpeak.quota-burn.plist` | The `launchd` job that runs it every 15 minutes |
| `quota_report.py` | Writes a Markdown report of the logs, with Plotly charts |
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
{"ts": "2026-01-14T12:09:31Z", "harness": "claude", "five_hour_pct": 40.0, "five_hour_resets_at": "2026-01-14T15:00:00Z", "seven_day_pct": 55.0, "seven_day_resets_at": "2026-01-18T07:00:00Z"}
```

A reset time is `null` when the CLI does not state one.
If one CLI cannot be read, nothing is logged for it, the other is still logged and the exit code is 1.

## Reading the data

- **Percentages cover the whole account**, including use on the web and other machines.
- **At 0%, the Codex 5h reset time is only "now plus 5 hours".** It moves with every sample, so leave those rows out when grouping by window.
- **The last sample before a reset shows how much of that window was used.**

## Plot the data

`quota_report.py` writes the report, and the `richdocs` skill from `jpai-essentials` turns it into one HTML file.
Set `RICHDOCS` to the folder of that installed skill.

```sh
~/dotfiles/scripts/quota_burn/quota_report.py ~/dotfiles/tmp/richdocs/src/quota-burn.md
uv run --no-project "$RICHDOCS/scripts/md2html.py" ~/dotfiles/tmp/richdocs/src/quota-burn.md --inline --out ~/dotfiles/tmp/richdocs
open ~/dotfiles/tmp/richdocs/quota-burn.html
```

The page is a snapshot, so run these again to include newer samples.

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
