#!/bin/bash
# macOS notification for assistant Stop hooks.
# Stays silent when the originating tmux pane is already on screen.
# Never writes to stdout and always exits 0 so it cannot disturb the session.

set -u

# Linux servers have no desktop to notify; install.sh wires the hook on macOS only.
[ "$(uname -s)" = "Darwin" ] || exit 0

GHOSTTY_BUNDLE_ID="com.mitchellh.ghostty"
SELF="${BASH_SOURCE[0]}"
case "$SELF" in /*) ;; *) SELF="$PWD/$SELF" ;; esac

# Click handler: bring Ghostty forward and jump back to the pane that fired.
if [ "${1:-}" = "--focus" ]; then
    open -b "$GHOSTTY_BUNDLE_ID" >/dev/null 2>&1
    pane="${2:-}"
    if [ -n "$pane" ] && command -v tmux >/dev/null 2>&1; then
        sess=$(tmux display-message -p -t "$pane" '#{session_name}' 2>/dev/null)
        if [ -n "$sess" ]; then
            tmux list-clients -F '#{client_name}' 2>/dev/null | while read -r client; do
                tmux switch-client -c "$client" -t "$sess" >/dev/null 2>&1
            done
        fi
        tmux select-window -t "$pane" >/dev/null 2>&1
        tmux select-pane -t "$pane" >/dev/null 2>&1
    fi
    exit 0
fi

# Keep the invocation path: resolving the shared symlink loses client identity.
agent=claude
case "$SELF" in */.codex/hooks/*) agent=codex ;; esac
if [ "${1:-}" = "--agent" ]; then agent="${2:-}"; fi
case "$agent" in
    codex) title="Codex: готово"; group_prefix=codex ;;
    claude) title="Claude Code: готово"; group_prefix=claude-code ;;
    *) exit 0 ;;
esac

[ "${CLAUDE_NOTIFY_DEBUG:-0}" = "1" ] || exec 2>/dev/null
exec >/dev/null

# Headless runs (claude -p, SDK) inherit TMUX_PANE but nobody is waiting on them.
if [ "$agent" = claude ]; then
    [ "${CLAUDE_CODE_ENTRYPOINT:-cli}" = "cli" ] || exit 0
fi

# Keep payload data out of shell syntax. One parser emits four NUL-delimited
# fields. Bash strings cannot contain NUL, and command substitution used to
# strip trailing newlines. Preserve both conventions, including for jq streams.
read_fields() {
    if command -v jq >/dev/null 2>&1; then
        jq -jn '
            [inputs?] |
            (("hook_event_name", "message", "cwd") as $key |
            (.[] | .[$key]? // empty |
                (if type == "string" then split("\u0000") | join("") else . end), "\n"),
            "\u0000"),
            (if any(.[]; (.background_tasks? // []) | length > 0) then "pending" else "" end), "\u0000"
        '
    else
        python3 -c '
import json, sys
payload = json.load(sys.stdin)
for key in ("hook_event_name", "message", "cwd"):
    print(str(payload.get(key) or "").replace("\0", ""), end="\0")
print("pending" if payload.get("background_tasks") else "", end="\0")
'
    fi
}

fields=()
while IFS= read -r -d '' value; do
    while [[ $value == *$'\n' ]]; do value=${value%$'\n'}; done
    fields+=("$value")
done < <(read_fields 2>/dev/null)
event=${fields[0]:-}
message=${fields[1]:-}
cwd=${fields[2]:-$PWD}

[ "$event" != "Notification" ] || exit 0
# The task registry reflects the current turn even when the transcript lags.
if [ "$agent" = claude ] && [ "$event" = Stop ] && [ -n "${fields[3]:-}" ]; then
    exit 0
fi

# Shared Codex daemons inherit a pane environment that may belong to another client.
pane_is_origin() {
    local shell_pid pid="$PPID" steps=0
    shell_pid=$(tmux display-message -p -t "$pane" '#{pane_pid}' 2>/dev/null) || return 1
    case "$shell_pid" in ''|*[!0-9]*) return 1 ;; esac
    [ "$shell_pid" -gt 1 ] 2>/dev/null || return 1
    while [ "$pid" -gt 1 ] && [ "$steps" -lt 64 ]; do
        [ "$pid" = "$shell_pid" ] && return 0
        pid=$(ps -o ppid= -p "$pid" 2>/dev/null) || return 1
        pid=${pid//[[:space:]]/}
        case "$pid" in ''|*[!0-9]*) return 1 ;; esac
        steps=$((steps + 1))
    done
    return 1
}

project=$(basename "$cwd")
context="$project"
pane="${TMUX_PANE:-}"
in_tmux=0
pane_origin_unverified=0
if [ -n "${TMUX:-}" ] && [ -n "$pane" ]; then
    if [ "$agent" = codex ] && ! pane_is_origin; then
        pane=""
        pane_origin_unverified=1
    elif command -v tmux >/dev/null 2>&1; then
        in_tmux=1
        where=$(tmux display-message -p -t "$pane" '#{session_name}:#{window_index}' 2>/dev/null)
        [ -n "$where" ] && context="$project · $where"
    fi
fi

frontmost_bundle_id() {
    local asn
    asn=$(lsappinfo front 2>/dev/null) || return 1
    [ -n "$asn" ] || return 1
    lsappinfo info -only bundleid "$asn" 2>/dev/null |
        sed -n 's/.*"CFBundleIdentifier"="\([^"]*\)".*/\1/p'
}

# True only when we can positively prove the pane is already in view.
pane_is_visible() {
    [ "$pane_origin_unverified" = "1" ] && return 1
    [ "$(frontmost_bundle_id)" = "$GHOSTTY_BUNDLE_ID" ] || return 1
    [ "$in_tmux" = "1" ] || return 0
    local state
    state=$(tmux display-message -p -t "$pane" \
        '#{pane_active} #{window_active} #{session_attached}' 2>/dev/null) || return 1
    case "$state" in
        "1 1 0"|"") return 1 ;;
        "1 1 "*) return 0 ;;
        *) return 1 ;;
    esac
}

if [ "${CLAUDE_NOTIFY_FORCE:-0}" != "1" ] && pane_is_visible; then
    exit 0
fi

body="${message:-Ответ готов}"
sound="Glass"

if command -v terminal-notifier >/dev/null 2>&1; then
    args=(-title "$title" -subtitle "$context" -message "$body"
          -sound "$sound" -group "${group_prefix}-${pane:-nopane}")
    if [ "$in_tmux" = "1" ]; then
        args+=(-execute "$(printf '%q %q %q' "$SELF" --focus "$pane")")
    else
        args+=(-activate "$GHOSTTY_BUNDLE_ID")
    fi
    # Exit 3 means macOS denied notification permission: fall back to osascript.
    terminal-notifier "${args[@]}" && exit 0
fi

esc() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }
osascript -e "display notification \"$(esc "$body")\" with title \"$(esc "$title")\" subtitle \"$(esc "$context")\" sound name \"$sound\""
exit 0
