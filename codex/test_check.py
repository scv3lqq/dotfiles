"""Tests for explicit external reviewer validation."""

import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from codex import check

NAME = 'name = "go-code-reviewer"\n'
EFFORT = 'model_reasoning_effort = "high"\n'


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
