#!/bin/bash
set -eu

ignore=$(git config --global --path --get core.excludesFile) || test "$?" -eq 1
ignore=${ignore:-${XDG_CONFIG_HOME:-$HOME/.config}/git/ignore}
if [[ "$ignore" != /* ]]; then
    echo "Cannot update a relative Git excludes path across repositories." >&2
    exit 1
fi

rule='/.agent-work/'
mkdir -p "$(dirname "$ignore")"
if [[ -f "$ignore" ]] && grep -Fqx "$rule" "$ignore"; then
    exit 0
fi
if [[ -s "$ignore" && -n "$(tail -c 1 "$ignore")" ]]; then
    printf '\n' >> "$ignore"
fi
printf '%s\n' "$rule" >> "$ignore"
