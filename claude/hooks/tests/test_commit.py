"""Run the shared PreToolUse policy in a private Git environment."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "git-commit-guard.py"


class CommitTests(unittest.TestCase):
    def test_claude_resets_the_directory_and_filters_git_before_launch(self) -> None:
        settings = json.loads((GUARD.parents[1] / "settings.json").read_bytes())
        self.assertEqual(settings["env"]["CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR"], "1")
        handlers = [
            hook
            for group in settings["hooks"]["PreToolUse"]
            for hook in group["hooks"]
            if hook["command"].startswith("python3 ")
        ]
        self.assertEqual([h.get("if") for h in handlers], ["Bash(*git*commit*)"])

    def test_commit_subject_and_target_identity(self) -> None:
        with tempfile.TemporaryDirectory() as home:
            env = {"HOME": home, "GIT_CONFIG_NOSYSTEM": "1", "PATH": os.environ["PATH"]}
            (Path(home) / ".gitconfig").write_text(
                "[user]\nname = Fixture\nemail = test@example.org\n"
            )
            repo = Path(home) / "other repo"
            subprocess.run(["git", "init", "-q", repo], env=env, check=True)
            subprocess.run(
                ["git", "-C", repo, "config", "user.email", "you@example.com"], env=env, check=True
            )
            long = "x" * 73
            for command, deny in (
                ("cd 'other repo' && git commit -m ok", True),
                ("git -C 'other repo' commit -m ok", True),
                (f"git add . && git commit -am {long}", True),
                (f"git commit --message ok -m {long}", False),
                (f"git commit -m ok; git commit --message={long}", True),
                ("cd 'other repo' && git status", False),
            ):
                with self.subTest(command=command):
                    result = subprocess.run(
                        [sys.executable, GUARD],
                        env=env,
                        cwd=home,
                        check=True,
                        input=json.dumps({"tool_input": {"command": command}, "cwd": home}),
                        text=True,
                        capture_output=True,
                    )
                    if deny:
                        decision = json.loads(result.stdout or "{}").get("hookSpecificOutput", {})
                        self.assertEqual(decision.get("permissionDecision"), "deny")
                    else:
                        self.assertEqual(result.stdout, "")
