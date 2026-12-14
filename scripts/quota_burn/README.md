# quota_burn

Logs how much of the Claude Code and Codex subscription quota is used, to show over time whether the 5h and 7d windows are used well.

| File | Purpose |
|---|---|
| `quota_burn.py` | Reads both quotas and logs them |
| `quota_burn_cron.sh` | Runs `quota_burn.py` from cron |
| `test_quota_burn.py` | Unit tests |

## Run it by hand

Needs `uv`, and `claude` and `codex` logged in.

```sh
~/dotfiles/scripts/quota_burn/quota_burn.py            # log and print
~/dotfiles/scripts/quota_burn/quota_burn.py --dry-run  # print only
```

Neither read sends a model prompt, so a run uses no quota.

## Run it every 15 minutes

Add this line with `crontab -e`:

```cron
*/15 * * * * $HOME/dotfiles/scripts/quota_burn/quota_burn_cron.sh
```

The wrapper sets `PATH`, because cron starts with almost nothing on it.
It expects `claude` in `~/.local/bin`, `uv` from pyenv and `codex` installed under nvm.

Cron skips runs while the Mac is asleep.

To check that it works:

```sh
tail -n 2 ~/.claude/quota-burn.jsonl ~/.codex/quota-burn.jsonl ~/.claude/quota-burn.err.log
```

To stop logging, remove the line from the crontab.

## Logs

| File | Holds |
|---|---|
| `~/.claude/quota-burn.jsonl` | Claude Code records |
| `~/.codex/quota-burn.jsonl` | Codex records |
| `~/.claude/quota-burn.err.log` | Errors from cron runs, for both |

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
