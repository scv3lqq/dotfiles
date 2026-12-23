#!/bin/bash
# Claude PostToolUse reminder for an actual skill or command edit.
set -u
path=$(jq -r '.tool_input.file_path // empty') || exit 0
case "$path" in
    */skills/synced/*|*/plugins/*) exit 0 ;;
    */skills/*/SKILL.md) dir=${path%/*}; name=${dir##*/} ;;
    */commands/*.md) name=${path##*/}; name=${name%.md} ;;
    *) exit 0 ;;
esac

[ -r "$HOME/.claude/private/vault" ] || exit 0
vault=$(<"$HOME/.claude/private/vault")
note="$vault/meta/claude-code/Claude Code Skills.md"
[ -n "$vault" ] && [ -f "$note" ] || exit 0
grep -qF -e "\`/$name\`" -e "\`/$name " "$note" && exit 0

jq -n --arg name "$name" '{hookSpecificOutput: {
    hookEventName: "PostToolUse",
    additionalContext: ("Missing /" + $name + " in the Claude Code skills index. Follow its Russian grouping and star convention when updating it.")
}}'
