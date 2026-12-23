"""Desktop alerts with isolated commands and synthetic transcripts."""

import json
import os
import shlex
from pathlib import Path

from claude.hooks.tests.shell_fixture import ROOT, ShellFixture

NOTIFY = ROOT / "claude/hooks/notify.sh"


class NotificationTests(ShellFixture):
    def setUp(self) -> None:
        super().setUp()
        pid = os.getpid()
        self.env.update(
            TMUX="fixture,1,0", TMUX_PANE="%7", PANE_PID=str(pid + 1), PARENTS=f"{pid} {pid + 1}"
        )
        for client in ("codex", "claude"):
            link = self.home / f".{client}/hooks/notify.sh"
            link.parent.mkdir(parents=True)
            link.symlink_to(NOTIFY)

    def notify(
        self, *args: str, script: Path = NOTIFY, event: str = "Stop", transcript: Path | None = None
    ) -> None:
        payload: dict[str, object] = {
            "hook_event_name": event,
            "cwd": "/work/demo",
            "message": "Fixture answer",
        }
        if transcript:
            payload["transcript_path"] = str(transcript)
        result = self.run_script(script, *args, payload=payload)
        self.assertEqual(result, "")

    def assert_notification(self, title: str, group: str) -> None:
        calls = self.calls("terminal-notifier")
        self.assertEqual(len(calls), 1, calls)
        args = calls[0]
        self.assertEqual(args[args.index("-title") + 1], title)
        self.assertEqual(args[args.index("-group") + 1], group)
        self.assertEqual(args[args.index("-message") + 1], "Fixture answer")
        self.assertEqual(args[args.index("-subtitle") + 1], "demo · fixture:2")

    def assert_unbound_codex_notification(self) -> None:
        calls = self.calls("terminal-notifier")
        self.assertEqual(len(calls), 1, calls)
        args = calls[0]
        self.assertEqual(args[args.index("-title") + 1], "Codex: готово")
        self.assertEqual(args[args.index("-message") + 1], "Fixture answer")
        self.assertEqual(args[args.index("-subtitle") + 1], "demo")
        self.assertEqual(args[args.index("-group") + 1], "codex-nopane")
        self.assertEqual(args[args.index("-activate") + 1], "com.mitchellh.ghostty")
        self.assertNotIn("-execute", args)

    def test_payload_fields(self) -> None:
        self.env["CLAUDE_NOTIFY_FORCE"] = "1"
        self.env.pop("TMUX")
        self.env.pop("TMUX_PANE")
        script = self.home / ".codex/hooks/notify.sh"
        for parser in ("jq", "python"):
            if parser == "python":
                (self.bin / "jq").unlink()
            cases = (
                ("line one\nпривет\n\n", "line one\nпривет"),
                ("$(touch injected) 'quote'", "$(touch injected) 'quote'"),
                ("a\0b", "ab"),
                (r"a\0b", r"a\0b"),
                (False, "Ответ готов"),
                (None, "Ответ готов"),
                (
                    {"value": 'quoted "value"'},
                    '{\n  "value": "quoted \\"value\\""\n}'
                    if parser == "jq"
                    else """{'value': 'quoted "value"'}""",
                ),
            )
            for message, expected in cases:
                with self.subTest(parser=parser, message=message):
                    self.reset_calls()
                    self.assertEqual(self.run_script(script, payload={"message": message}), "")
                    (args,) = self.calls("terminal-notifier")
                    self.assertEqual(args[args.index("-message") + 1], expected)
            self.assertFalse((self.home / "injected").exists())
            self.reset_calls()
            self.assertEqual(self.run_script(script, payload="{bad json"), "")
            (args,) = self.calls("terminal-notifier")
            self.assertEqual(args[args.index("-message") + 1], "Ответ готов")
            self.reset_calls()
            self.assertEqual(
                self.run_script(script, payload={"hook_event_name": "Notification\0"}), ""
            )
            self.assertEqual(self.calls("terminal-notifier"), [])
            self.assertEqual(self.calls("osascript"), [])

    def test_jq_joins_messages_in_a_stream_without_shifting_fields(self) -> None:
        payload = '{"message":"one"}\n{"message":"two","cwd":"/work/demo"}'
        self.assertEqual(self.run_script(NOTIFY, payload=payload), "")
        (args,) = self.calls("terminal-notifier")
        self.assertEqual(args[args.index("-message") + 1], "one\ntwo")
        self.assertEqual(args[args.index("-subtitle") + 1], "demo · fixture:2")

    def test_no_json_tools_still_falls_back_to_applescript(self) -> None:
        for tool in ("jq", "python3"):
            (self.bin / tool).unlink()
        self.env.update(NOTIFIER_EXIT="3", CLAUDE_NOTIFY_DEBUG="1")
        self.env.pop("TMUX")
        self.env.pop("TMUX_PANE")
        self.assertEqual(self.run_script(self.home / ".codex/hooks/notify.sh", payload="{}"), "")
        (args,) = self.calls("osascript")
        self.assertIn('display notification "Ответ готов" with title "Codex: готово"', args[1])

    def test_unverified_origin_cannot_suppress_or_bind_codex_alert(self) -> None:
        self.env["FRONT_APP"] = "com.mitchellh.ghostty"
        for reason in ("daemon", "ps failed", "missing tmux"):
            with self.subTest(reason=reason):
                self.reset_calls()
                if reason == "daemon":
                    self.env["PARENTS"] = f"{os.getpid()} 1"
                elif reason == "ps failed":
                    self.env["PARENTS"] = ""
                else:
                    self.env["NO_TMUX"] = "1"
                    self.env["PARENTS"] = f"{os.getpid()} {self.env['PANE_PID']}"
                self.notify("--agent", "codex")
                self.assert_unbound_codex_notification()

    def test_explicit_agent_identity_and_groups(self) -> None:
        for agent, title, group in (
            ("codex", "Codex: готово", "codex-%7"),
            ("claude", "Claude Code: готово", "claude-code-%7"),
        ):
            with self.subTest(agent=agent):
                self.reset_calls()
                self.notify("--agent", agent)
                self.assert_notification(title, group)

    def test_symlink_invocation_identity_before_resolution(self) -> None:
        for agent, title, group in (
            ("codex", "Codex: готово", "codex-%7"),
            ("claude", "Claude Code: готово", "claude-code-%7"),
        ):
            with self.subTest(agent=agent):
                self.reset_calls()
                self.notify(script=self.home / f".{agent}/hooks/notify.sh")
                self.assert_notification(title, group)

    def test_default_identity_preserves_claude(self) -> None:
        self.notify()
        self.assert_notification("Claude Code: готово", "claude-code-%7")

    def test_unknown_agent_is_silent_success(self) -> None:
        self.notify("--agent", "unknown")
        self.assertEqual(self.calls("terminal-notifier"), [])
        self.assertEqual(self.calls("osascript"), [])

    def test_visible_pane_is_suppressed_for_both_agents(self) -> None:
        self.env["FRONT_APP"] = "com.mitchellh.ghostty"
        for agent in ("codex", "claude"):
            with self.subTest(agent=agent):
                self.notify("--agent", agent)
        self.assertEqual(self.calls("terminal-notifier"), [])
        self.assertEqual(self.calls("osascript"), [])

    def test_inactive_or_detached_pane_is_not_suppressed(self) -> None:
        self.env["FRONT_APP"] = "com.mitchellh.ghostty"
        for visibility in ("0 1 1", "1 0 1", "1 1 0"):
            with self.subTest(visibility=visibility):
                self.reset_calls()
                self.env["VISIBILITY"] = visibility
                self.notify("--agent", "codex")
                self.assert_notification("Codex: готово", "codex-%7")

    def test_force_overrides_visibility(self) -> None:
        self.env.update(FRONT_APP="com.mitchellh.ghostty", CLAUDE_NOTIFY_FORCE="1")
        self.notify("--agent", "codex")
        self.assert_notification("Codex: готово", "codex-%7")

    def test_linux_and_notification_events_are_silent(self) -> None:
        for agent in ("codex", "claude"):
            with self.subTest(agent=agent):
                self.notify("--agent", agent, event="Notification")
                self.env["SYSTEM"] = "Linux"
                self.notify("--agent", agent)
                self.env.pop("SYSTEM")
        self.assertEqual(self.calls("terminal-notifier"), [])
        self.assertEqual(self.calls("osascript"), [])

    def test_osascript_fallback_retains_agent_title(self) -> None:
        self.env["NOTIFIER_EXIT"] = "3"
        for agent, title in (("codex", "Codex: готово"), ("claude", "Claude Code: готово")):
            with self.subTest(agent=agent):
                self.reset_calls()
                self.notify("--agent", agent)
                calls = self.calls("osascript")
                self.assertEqual(len(calls), 1)
                self.assertIn(f'with title "{title}"', calls[0][1])
                self.assertIn('display notification "Fixture answer"', calls[0][1])

    def test_headless_guard_only_applies_to_claude(self) -> None:
        self.env["CLAUDE_CODE_ENTRYPOINT"] = "sdk"
        self.notify("--agent", "claude")
        self.assertEqual(self.calls("terminal-notifier"), [])
        self.notify("--agent", "codex")
        self.assert_notification("Codex: готово", "codex-%7")

    def test_inherited_claude_desktop_env_skips_only_claude_links(self) -> None:
        self.env["CLAUDE_CODE_ENTRYPOINT"] = "claude-desktop"
        self.notify(script=self.home / ".claude/hooks/notify.sh")
        self.assertEqual(self.calls("terminal-notifier"), [])
        self.notify(script=self.home / ".codex/hooks/notify.sh")
        self.assert_notification("Codex: готово", "codex-%7")

    def test_pending_task_guard_only_applies_to_claude(self) -> None:
        transcript = self.home / "transcript.jsonl"
        transcript.write_text(
            json.dumps(
                {
                    "type": "user",
                    "message": {
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": "fixture-task",
                                "content": "Async agent launched",
                            }
                        ]
                    },
                }
            )
            + "\n"
        )
        self.notify("--agent", "claude", transcript=transcript)
        self.assertEqual(self.calls("terminal-notifier"), [])
        self.notify("--agent", "codex", transcript=transcript)
        self.assert_notification("Codex: готово", "codex-%7")

    def test_no_pane_uses_agent_group_and_activation(self) -> None:
        self.env.pop("TMUX")
        self.env.pop("TMUX_PANE")
        self.notify("--agent", "codex")
        args = self.calls("terminal-notifier")[0]
        self.assertEqual(args[args.index("-group") + 1], "codex-nopane")
        self.assertEqual(args[args.index("-activate") + 1], "com.mitchellh.ghostty")
        self.assertNotIn("-execute", args)

    def test_notification_click_focuses_origin_without_agent_argument(self) -> None:
        script = self.home / ".codex/hooks/notify.sh"
        self.notify(script=script)
        args = self.calls("terminal-notifier")[0]
        execute = shlex.split(args[args.index("-execute") + 1])
        self.assertEqual(execute, [str(script), "--focus", "%7"])
        self.reset_calls()
        result = self.run_script(Path(execute[0]), *execute[1:])
        self.assertEqual(result, "")
        self.assertEqual(self.calls("open"), [["-b", "com.mitchellh.ghostty"]])
        calls = self.calls("tmux")
        self.assertIn(["switch-client", "-c", "fixture-client", "-t", "fixture"], calls)
        self.assertIn(["select-window", "-t", "%7"], calls)
        self.assertIn(["select-pane", "-t", "%7"], calls)
