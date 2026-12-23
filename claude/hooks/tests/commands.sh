# Loaded by noninteractive Bash through BASH_ENV. No desktop or tmux binaries
# are on PATH. Only pane-state integration tests provide a private socket.
date() { echo "$NOW"; }
uname() { echo "${SYSTEM:-Darwin}"; }
lsappinfo() {
    if [ "$1" = front ]; then echo fixture-asn
    else printf '"CFBundleIdentifier"="%s"\n' "${FRONT_APP:-other}"; fi
}

# One log per command. Argument counts and NUL separators preserve arbitrary
# strings including tabs, newlines and empty arguments.
record() {
    local file="$HOME/$1.log"
    shift
    printf '%s\0' "$#" "$@" >> "$file"
}
terminal-notifier() { record terminal-notifier "$@"; return "${NOTIFIER_EXIT:-0}"; }
osascript() { record osascript "$@"; }
open() { record open "$@"; }

ps() {
    if [ "$*" = "-A -o pid=,ppid=,comm=" ]; then
        record ps "$@"
        cat "$HOME/procs"
        return
    fi
    [ "$#" = 4 ] && [ "$1 $2 $3" = "-o ppid= -p" ] || return 2
    local pid parent
    while read -r pid parent; do
        if [ "$pid" = "$4" ]; then printf '%8s\n' "$parent"; return; fi
    done <<< "$PARENTS"
    return 1
}

tmux() {
    local format=${!#}
    if [ -n "${SOCKET:-}" ]; then
        case "$format" in
            '#{pane_active}#{window_active}#{?session_attached,1,0}')
                echo "${FRONT:-000}"; return ;;
            '#{pane_pid}'*)
                if [ -n "${PANE_PID+x}" ]; then
                    [ -n "$PANE_PID" ] || return 1
                    echo "$PANE_PID"
                    return
                fi ;;
        esac
        "$REAL_TMUX" -S "$SOCKET" -f /dev/null "$@"
        return
    fi
    record tmux "$@"
    case "$1" in
        list-panes) cat "$HOME/rows" ;;
        list-windows) cat "$HOME/windows" ;;
        list-clients) echo fixture-client ;;
        capture-pane) cat "$HOME/screen" ;;
        display-message)
            case "$format" in
                '#{session_name}') echo fixture ;;
                '#{pane_pid}') echo "$PANE_PID" ;;
                '#{@agent_report}') echo "${REPORT:-}" ;;
                *pane_active*) echo "${VISIBILITY:-1 1 1}" ;;
                *) echo fixture:2 ;;
            esac ;;
    esac
}
if [ -n "${NO_TMUX:-}" ]; then unset -f tmux; fi
