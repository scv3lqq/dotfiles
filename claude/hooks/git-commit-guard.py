#!/usr/bin/env python3
"""Check literal Git commit subjects and local identities before a Bash call."""

import json
import sys

PLACEHOLDER_EMAILS = {
    "your@email.com",
    "you@example.com",
    "your.email@example.com",
    "youremail@example.com",
    "user@example.com",
    "email@example.com",
    "name@example.com",
    "changeme@example.com",
}
PLACEHOLDER_NAMES = {"your name", "yourname", "firstname lastname", "changeme"}


def identity_problem(cwd: str) -> str | None:
    import subprocess

    try:
        result = subprocess.run(
            ["git", "-C", cwd, "config", "--null", "--get-regexp", r"^user\.(name|email)$"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return None
    # Git emits all matching values in precedence order.
    values = {}
    for item in result.stdout.split("\0"):
        key, _, value = item.partition("\n")
        values[key] = value.strip().lower()
    email = values.get("user.email", "")
    if email in PLACEHOLDER_EMAILS or (email and "@" not in email):
        return "Check git config user.email in the target repository. It looks like a placeholder."
    if values.get("user.name") in PLACEHOLDER_NAMES:
        return "Check git config user.name in the target repository. It looks like a placeholder."
    return None


def subject(args: list[str]) -> str:
    for index, arg in enumerate(args):
        if arg in ("--", "&&", "||", ";", "|", "\n"):
            break
        if arg.startswith("--message="):
            return arg.partition("=")[2]
        if arg in ("-m", "-am", "--message") and index + 1 < len(args):
            return args[index + 1]
    return ""


def problem(command: str, cwd: str) -> str | None:
    # Keep ordinary commands cheap. Only inspect literal arguments, never evaluate shell input.
    if "git" not in command or "commit" not in command:
        return None
    import os
    import shlex

    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    try:
        words = list(lexer)
    except ValueError:
        # A heredoc may contain unmatched quotes. Still check the repository identity.
        return identity_problem(cwd) if "git commit" in command else None

    for i, word in enumerate(words):
        if (
            word == "cd"
            and i + 1 < len(words)
            and (i == 0 or words[i - 1] in ("(", "&&", ";", "\n"))
        ):
            cwd = os.path.join(cwd, os.path.expanduser(words[i + 1]))
        if word != "git":
            continue
        target = cwd
        j = i + 1
        while j + 1 < len(words) and words[j] == "-C":
            target = os.path.join(target, os.path.expanduser(words[j + 1]))
            j += 2
        if j >= len(words) or words[j] != "commit":
            continue
        first = subject(words[j + 1 :]).partition("\n")[0]
        if len(first) > 72:
            return f"Commit subject is {len(first)} characters. Shorten it to 72 or fewer."
        issue = identity_problem(target)
        if issue:
            return issue
    return None


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin)
    except ValueError:
        sys.exit(0)
    command = (data.get("tool_input") or {}).get("command") or ""
    reason = problem(command, data.get("cwd") or ".")
    if reason:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": reason,
                    }
                }
            )
        )
