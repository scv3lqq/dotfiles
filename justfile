[parallel]
check: check-fast _codex _hooks _tmux

_codex:
    python3 -EB -m unittest discover -q -s codex

_hooks:
    python3 -EB -m unittest discover -q -s claude/hooks/tests

_tmux:
    python3 -EB -m unittest discover -q -s tmux/tests

# Quick feedback only. The full check also runs the integration tests.
check-fast:
    @for file in install.sh bin/ignore-agent-work.sh .githooks/pre-commit claude/bin/*.sh claude/hooks/*.sh claude/hooks/tests/*.sh tmux/*.sh; do /bin/bash -n "$file" || exit 1; done
    @for file in zsh/.zshrc zsh/.zprofile zsh/aliases.zsh; do zsh -fn "$file" || exit 1; done
    python3 -EB codex/check.py
    python3 -EB -m unittest discover -s claude/skills/feature
