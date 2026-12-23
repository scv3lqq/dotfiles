"""Tests for agent configuration and external reviewer validation."""

import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from codex import check

NAME = 'name = "go-code-reviewer"\n'
EFFORT = 'model_reasoning_effort = "high"\n'


class WorkspaceIgnoreTests(unittest.TestCase):
    def test_setup_preserves_global_rules_and_ignores_only_root_artifacts(self) -> None:
        script = check.ROOT.parent / "bin/ignore-agent-work.sh"
        for mode in ("default", "xdg", "configured"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                home = Path(directory)
                env = {"HOME": directory, "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1"}
                if mode == "xdg":
                    env["XDG_CONFIG_HOME"] = str(home / "custom config")
                if mode == "configured":
                    (home / ".gitconfig").write_text("[core]\nexcludesFile = ~/my ignore\n")
                    (home / "my ignore").write_text("existing-rule")
                for _ in range(2):
                    subprocess.run(["/bin/bash", script], cwd=home, env=env, check=True)
                if mode == "configured":
                    self.assertEqual((home / "my ignore").read_text(), "existing-rule\n/.agent-work/\n")
                subprocess.run(["git", "init", "-q"], cwd=home, env=env, check=True)
                ignored = subprocess.check_output(
                    ["git", "check-ignore", ".agent-work/test.md", "src/.agent-work/test.md", "AGENTS.md"],
                    cwd=home, env=env, text=True,
                )
                self.assertEqual(ignored, ".agent-work/test.md\n")


class ReviewerCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "reviewer.toml"

    def test_cli_enforces_model_inheritance(self) -> None:
        for extra in ("", 'model = "custom"\n'):
            with self.subTest(extra=extra):
                self.path.write_text(NAME + EFFORT + extra)
                result = subprocess.run(
                    [sys.executable, "-EB", check.__file__, "--reviewer", str(self.path)],
                    capture_output=True,
                    check=False,
                    text=True,
                )
                if extra:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("reviewer must inherit", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("external Go reviewer", result.stdout)

    def test_invalid_reviewer(self) -> None:
        for content in (
            NAME,
            EFFORT,
            NAME + 'model_reasoning_effort = "low"',
            'name = "wrong"\n' + EFFORT,
        ):
            with self.subTest(content=content), self.assertRaises(AssertionError):
                self.path.write_text(content)
                check.check_reviewer(self.path)

    def test_missing_and_malformed_reviewer(self) -> None:
        with self.assertRaises(FileNotFoundError):
            check.check_reviewer(self.path)
        self.path.write_text("invalid = [")
        with self.assertRaises(tomllib.TOMLDecodeError):
            check.check_reviewer(self.path)
