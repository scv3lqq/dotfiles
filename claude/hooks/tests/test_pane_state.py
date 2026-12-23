"""Pane state and report lifecycle on an isolated tmux server."""

import os
import shlex
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from claude.hooks.tests.shell_fixture import NOW, ROOT, ShellFixture

HOOK = ROOT / "claude/hooks/pane-state.sh"


class HookTests(ShellFixture):
    """Use one private tmux server and a fresh session per test."""

    socket: str
    server: list[str]
    server_env: dict[str, str]

    @classmethod
    def setUpClass(cls) -> None:
        temp = tempfile.TemporaryDirectory(dir="/tmp")
        cls.addClassCleanup(temp.cleanup)
        binary = shutil.which("tmux")
        assert binary, "tmux is required"
        cls.socket = str(Path(temp.name) / "tmux")
        cls.server = [binary, "-S", cls.socket, "-f", "/dev/null"]
        cls.server_env = {
            "HOME": temp.name,
            "ZDOTDIR": temp.name,
            "SHELL": "/bin/sh",
            "PATH": "/usr/bin:/bin",
        }
        cls.addClassCleanup(
            subprocess.run,
            [*cls.server, "kill-server"],
            env=cls.server_env,
            capture_output=True,
            timeout=5,
        )

    def tmux(self, *args: str) -> str:
        return subprocess.run(
            [*self.server, *args],
            env=self.server_env,
            text=True,
            capture_output=True,
            timeout=5,
            check=True,
        ).stdout.strip()

    def setUp(self) -> None:
        super().setUp()
        # Bound the server lifetime even if the test process is killed.
        self.pane, self.origin = self.tmux(
            "new-session", "-dP", "-F", "#{pane_id} #{pane_pid}", "/bin/sleep 60"
        ).split()
        self.env.update(
            SOCKET=self.socket,
            REAL_TMUX=self.server[0],
            TMUX_PANE=self.pane,
            XDG_STATE_HOME=str(self.home / "state"),
        )
        self.reports = self.home / "state/agent-inbox"
        self.parents(self.origin)

    def parents(self, *chain: str) -> None:
        self.env["PARENTS"] = "\n".join(
            f"{pid} {parent}" for pid, parent in zip([str(os.getpid()), *chain], chain)
        )

    def options(self) -> dict[str, str]:
        lines = self.tmux("show-options", "-p", "-t", self.pane).splitlines()
        return dict(shlex.split(line) for line in lines if line.startswith("@"))

    def stored(self) -> list[Path]:
        return sorted(self.reports.glob("*"))

    def link(self, client: str) -> Path:
        path = self.home / f".{client}/hooks/pane-state.sh"
        path.parent.mkdir(parents=True)
        path.symlink_to(HOOK)
        return path

    def hook(self, event: str, script: Path = HOOK, **fields: object) -> None:
        payload = {"hook_event_name": event, **fields}
        self.assertEqual(self.run_script(script, payload=payload), "")

    def test_codex_lifecycle_and_private_reports(self) -> None:
        self.env["CLAUDE_CODE_ENTRYPOINT"] = "claude-desktop"
        codex = self.link("codex")
        hop = max(os.getpid(), int(self.origin)) + 1
        self.parents(str(hop), str(hop + 1), self.origin)
        for event, expected in (
            ("UserPromptSubmit", "working"),
            ("PermissionRequest", "waiting"),
            ("Stop", "done"),
        ):
            with self.subTest(event=event):
                self.hook(event, codex, last_assistant_message="final text")
                options = self.options()
                self.assertEqual(options["@claude_state"], expected)
                self.assertEqual(options["@claude_since"], str(NOW))
        self.assertEqual(options["@agent_unseen"], "1")
        self.assertNotIn("@agent_failed", options)
        report = self.reports / f"{self.pane[1:]}-{NOW}.txt"
        self.assertEqual(options["@agent_report"], str(report))
        self.assertEqual(self.stored(), [report])
        self.assertEqual(report.read_text(), "final text")
        self.assertEqual(stat.S_IMODE(report.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.reports.stat().st_mode), 0o700)

        self.env.update(NOW=str(NOW + 1), FRONT="111")
        self.hook("Stop", codex, last_assistant_message="second text")
        options = self.options()
        self.assertNotIn("@agent_unseen", options)
        new = self.reports / f"{self.pane[1:]}-{NOW + 1}.txt"
        self.assertEqual(options["@agent_report"], str(new))
        self.assertEqual(self.stored(), [new])
        self.assertEqual(new.read_text(), "second text")

        self.hook("SessionEnd", codex, reason="other")
        self.assertNotIn("@agent_report", self.options())
        self.assertEqual(self.stored(), [])

    def test_failure_then_prompt_and_empty_result(self) -> None:
        self.hook("StopFailure", error="rate_limit")
        options = self.options()
        self.assertEqual(options["@agent_failed"], "1")
        self.assertEqual(options["@agent_unseen"], "1")
        self.assertEqual(Path(options["@agent_report"]).read_text(), "rate_limit")
        self.hook("UserPromptSubmit")
        options = self.options()
        self.assertNotIn("@agent_unseen", options)
        self.assertNotIn("@agent_failed", options)
        self.assertEqual(options["@claude_state"], "working")

        self.hook("Stop", last_assistant_message="final text")
        self.assertEqual(len(self.stored()), 1)
        self.env["NOW"] = str(NOW + 1)
        self.hook("Stop")
        options = self.options()
        self.assertEqual(options["@agent_unseen"], "1")
        self.assertNotIn("@agent_report", options)
        self.assertEqual(self.stored(), [])

    def test_questions_and_ordinary_tools(self) -> None:
        for tool in ("AskUserQuestion", "request_user_input"):
            self.hook("UserPromptSubmit")
            self.hook("PreToolUse", tool_name=tool)
            self.assertEqual(self.options()["@claude_state"], "waiting")
            self.hook("PostToolUse", tool_name=tool)
            self.assertEqual(self.options()["@claude_state"], "working")
        before = self.options()
        self.env["NOW"] = str(NOW + 1)
        self.hook("PreToolUse", tool_name="Bash")
        self.hook("PostToolUse", tool_name="Bash")
        self.assertEqual(self.options(), before)

    def test_subagent_and_pending_work_do_not_publish_results(self) -> None:
        self.hook("UserPromptSubmit")
        self.hook("Stop", agent_id="agent-1", last_assistant_message="ignored")
        self.assertEqual(self.options()["@claude_state"], "working")
        self.assertNotIn("@agent_unseen", self.options())
        self.assertEqual(self.stored(), [])
        self.hook("Stop", background_tasks=[{"type": "subagent"}], last_assistant_message="ignored")
        options = self.options()
        self.assertEqual(options["@claude_state"], "agents")
        self.assertNotIn("@agent_unseen", options)
        self.assertEqual(self.stored(), [])

    def test_unverified_origin_cannot_record_a_result(self) -> None:
        for cause, parents, pane_pid in (
            ("daemon", ("1",), None),
            ("ps failed", (), None),
            ("invalid parent", ("abc",), None),
            ("missing pane", (self.origin,), ""),
            ("invalid pane", ("0",), "0"),
        ):
            with self.subTest(cause=cause):
                self.parents(*parents)
                if pane_pid is not None:
                    self.env["PANE_PID"] = pane_pid
                self.hook("Stop", last_assistant_message="ignored")
                self.assertEqual(self.options(), {})
                self.assertEqual(self.stored(), [])

    def test_only_interactive_claude_can_update_the_pane(self) -> None:
        claude = self.link("claude")
        self.env["CLAUDE_CODE_ENTRYPOINT"] = "claude-desktop"
        for script in (claude, HOOK):
            self.hook("UserPromptSubmit", script)
            self.assertEqual(self.options(), {})
            self.hook("Stop", script, last_assistant_message="ignored")
            self.assertEqual(self.options(), {})
            self.assertEqual(self.stored(), [])
        self.env["CLAUDE_CODE_ENTRYPOINT"] = "cli"
        self.hook("Stop", claude, last_assistant_message="final text")
        options = self.options()
        self.assertEqual(options["@agent_unseen"], "1")
        self.assertEqual(options["@claude_state"], "done")
        stored = self.stored()
        self.assertEqual(len(stored), 1)
        self.parents("1")
        self.hook("UserPromptSubmit")
        self.assertEqual(self.options(), options)
        self.assertEqual(self.stored(), stored)
