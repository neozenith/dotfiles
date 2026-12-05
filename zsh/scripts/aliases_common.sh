# Navigation
alias ll="ls -laGHh"
alias cdp="cd ~/play"
alias cdj="cd ~/jpai/"
alias cdjp="cd ~/jpai/jpai-platform"
alias cdja="cd ~/jpai/jpai-admin"
alias cdw="cd ~/work"
alias cdv="cd ~/work/v2-platform"
alias cdd="cd ~/dotfiles"
alias cdf="cd ~/foss"

# Keep laptop awake
alias cafe="caffeinate -dimsu -t 36000"

# GH CLI
## Export environment variable for a shell session to act as a specific user. 
## Useful when acting as multiple github users on the same host and keeping them isolated at the shell level
gasme() { local token; token="$(gh auth token --user neozenith)" || return; export GH_TOKEN="$token"; }

alias awswho="aws sts get-caller-identity | jq .Arn"
# alias awssso="aws sso login && eval \"$$(aws configure export-credentials --profile $$AWS_PROFILE --format env)\""

# Python New aka PEW 😉
alias pew="uv init --vcs git --build-backend uv"

# AI-SDLC-ish



## APM
alias apmjpai="apm install jpeakai/skills/plugins/jpai-essentials" #  --target claude,codex
alias apmce="apm install EveryInc/compound-engineering-plugin --target claude" #  --target claude,codex
alias apmceg="apm install -g EveryInc/compound-engineering-plugin --target codex"
alias apmcegu="apm update -g"

# cd into a .claude repo and hardcode the git config to me despite any conditional configs
alias aicc="git -C .claude config --local user.name neozenith && git -C .claude config --local user.email joshpeak05@gmail.com"

### Legacy Skills Library
alias ainz="git clone https://github.com/neozenith/agentic-dotfiles/ .claude"

### New Skills Library
alias aic="git clone https://github.com/jpeakai/skills/ .claude && make -C .claude codex-setup"
alias aicm="make -C .claude codex-setup"

alias aipi="claude plugin marketplace add jpeakai/skills; claude plugin install jpai-essentials@jpeakai; claude plugin install jpai-principles@jpeakai; codex plugin marketplace add jpeakai/skills; codex plugin add jpai-essentials@jpeakai; codex plugin add jpai-principles@jpeakai"
alias aipu="claude plugin marketplace update jpeakai; claude plugin update jpai-essentials@jpeakai; claude plugin update jpai-principles@jpeakai; codex plugin marketplace upgrade jpeakai; codex plugin add jpai-essentials@jpeakai; codex plugin add jpai-principles@jpeakai"

alias aisnz="npx skills@latest add neozenith/agentic-dotfiles/"
alias aisc="npx skills@latest add jpeakai/skills/"
CE_SKILLS_LIST="ce-babysit-pr ce-brainstorm ce-code-review ce-commit ce-commit-push-pr ce-compound ce-compound-refresh ce-doc-review ce-noslop ce-optimize ce-plan ce-simplify-code ce-worktree lfg ce-work"
alias aisce="npx skills@latest add EveryInc/compound-engineering-plugin -s $CE_SKILLS_LIST"
alias aisu="npx skills@latest update"

# Claude
alias ccdsp="claude --dangerously-skip-permissions"
alias ccpma="claude --permission-mode auto"
alias ccn="claude --permission-mode auto --name"

#Codex
alias coa="codex --approve-for-me --model 'gpt-6-luna' -c model_reasoning_effort=xhigh"
alias coas="codex --approve-for-me --model 'gpt-6.1-sol'"
alias coat="codex --approve-for-me --model 'gpt-6.1-terra'"
alias coml="codex mcp login"

# Custom Tools
alias mmdr="~/dotfiles/scripts/render_mermaid.sh"

alias v2ai="npx skills add ~/work/agent-capabilities/ --agent claude-code codex github-copilot"
alias jpai="npx skills add ~/jpai/jpai-ai/jpai-skills/ --agent claude-code codex github-copilot"
alias jpai-init="mkdir -p ~/jpai/; cd ~/jpai/; git clone https://github.com/jpeakai/jpai.git .;"

alias cv2ai="code ~/work/agent-capabilities/"
alias cjpai="code ~/jpai/jpai-ai/jpai-skills/"

# dbt Cloud
alias dbtc="/opt/homebrew/bin/dbt"
# dbt Fusion
alias dbtf="/Users/joshpeak/.local/bin/dbt"


alias tfa="terraform apply -auto-approve"
alias tfd="terraform destroy -auto-approve"
alias tff="terraform fmt && terraform validate && terraform graph | dot -Tsvg > graph.svg"

# Append agent/tooling dirs to this repo's git exclude (skip any already present).
# Extra patterns can be passed as args: git_exclude_ai 'node_modules/'
git_exclude_ai() {
  local exclude pattern
  exclude="$(git rev-parse --git-path info/exclude)" || return 1
  mkdir -p "$(dirname "$exclude")" && touch "$exclude"
  for pattern in '.claude/' '.codex/' '.agents/' 'tmp/' '.*_cache/' '.playwright*/' 'node_modules/' "$@"; do
    grep -qxF -- "$pattern" "$exclude" || printf '%s\n' "$pattern" >> "$exclude"
  done
}
alias aii="git_exclude_ai"

# USAGE: eval "$(xenv 2>&1)"
xenv() {
  curl -fsSL https://raw.githubusercontent.com/neozenith/python-onboarding-guide/refs/heads/main/scripts/exportenv.py | python3
}
