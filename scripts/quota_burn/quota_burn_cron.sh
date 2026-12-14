#!/bin/sh
# Run quota_burn.py from cron, which starts with almost nothing on PATH.
#
#   */15 * * * * $HOME/dotfiles/scripts/quota_burn/quota_burn_cron.sh
#
# Errors go to ~/.claude/quota-burn.err.log. Run quota_burn.py itself by hand.

# codex is installed under one Node version. Use the newest version that has it,
# so a Node upgrade needs no change here.
codex=$(ls "$HOME"/.nvm/versions/node/*/bin/codex | sort -V | tail -n 1)

PATH="$HOME/.local/bin:$HOME/.pyenv/shims:${codex%/codex}:/usr/bin:/bin"
export PATH

exec "$HOME/dotfiles/scripts/quota_burn/quota_burn.py" "$@" >/dev/null 2>>"$HOME/.claude/quota-burn.err.log"
