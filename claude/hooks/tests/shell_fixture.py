"""Run the real Bash entry points with a private home and a closed PATH."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
NOW = 2_000_000_000


class ShellFixture(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.bin = self.home / "bin"
        self.bin.mkdir()
        commands = (
            "awk",
            "basename",
            "cat",
            "cmp",
            "head",
            "jq",
            "mkdir",
            "mv",
            "rm",
            "sed",
            "tail",
            "touch",
            "tr",
        )
        for name in commands:
            command = shutil.which(name)
            assert command, f"{name} is required"
            (self.bin / name).symlink_to(command)
        (self.bin / "python3").symlink_to(sys.executable)
        self.rows = self.home / "rows"
        self.env = {
            "HOME": str(self.home),
            "PATH": str(self.bin),
            "BASH_ENV": str(Path(__file__).with_name("commands.sh").resolve()),
            "NOW": str(NOW),
            "LC_ALL": "en_US.UTF-8",
        }

    def run_script(self, script: Path, *args: str, payload: dict[str, object] | str = "") -> str:
        result = subprocess.run(
            ["/bin/bash", str(script), *args],
            input=payload if isinstance(payload, str) else json.dumps(payload),
            text=True,
            capture_output=True,
            check=False,
            env=self.env,
            cwd=self.home,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def calls(self, name: str = "tmux") -> list[list[str]]:
        log = self.home / f"{name}.log"
        if not log.exists():
            return []
        words = iter(log.read_text().split("\0")[:-1])
        return [[next(words) for _ in range(int(count))] for count in words]

    def reset_calls(self) -> None:
        for path in self.home.glob("*.log"):
            path.unlink()
