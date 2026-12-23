"""Session picker targets, identities and time boundaries."""

import re
import unicodedata

from claude.hooks.tests.shell_fixture import NOW, ROOT, ShellFixture

PICKER = ROOT / "tmux/session-picker.sh"


class PickerTests(ShellFixture):
    @staticmethod
    def row(
        pane: str,
        command: str,
        state: str,
        *,
        since: int = NOW - 30,
        activity: int = NOW,
        title: str = "Fixture task",
        path: str = "/work/demo",
        window: int = 1,
    ) -> str:
        fields = (
            "$1",
            f"@{window}",
            pane,
            "1",
            "fixture",
            "1",
            str(window),
            "0",
            "demo",
            command,
            title,
            path,
            state,
            str(since),
            str(activity),
        )
        return "\t".join(fields) + "\n"

    def render(self, rows: str, *, search: str = "") -> list[list[str]]:
        self.rows.write_text(rows)
        picker_state = self.home / "picker"
        picker_state.mkdir(exist_ok=True)
        (picker_state / "expanded").write_text("$1\n")
        self.env.update(PICKER_STATE=str(picker_state), PICKER_CURRENT="$1", FZF_QUERY=search)
        result = self.run_script(PICKER, "list")
        plain = re.sub(r"\x1b\[[0-9;:]*[A-Za-z]", "", result)
        return [line.split("\t", 3) for line in plain.splitlines()]

    @staticmethod
    def activity_rows(rows: list[list[str]]) -> list[list[str]]:
        return [row for row in rows if row[1].startswith("%")]

    def test_codex_without_hook_state_is_open_at_its_actual_target(self) -> None:
        rows = self.render(self.row("%7", "codex", "", activity=NOW - 600))
        activity = self.activity_rows(rows)
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity[0][:3], ["$1", "%7", ""])
        display = activity[0][3]
        self.assertTrue(display.endswith("Codex · Fixture task"), display)
        self.assertRegex(display, r"\bopen\b")
        self.assertNotRegex(display, r"\b(?:working|waiting|agents|done|[0-9]+[smh])\b")
        self.assertIn("CIRCLE", unicodedata.name(display.split()[0]))
        self.assertEqual(sum(row[3] == "  ── assistants ──" for row in rows), 1)

    def test_shells_and_idle_claude_stay_out_of_assistant_section(self) -> None:
        commands = ("zsh", "bash", "sh", "fish", "claude", "2.1.3")
        rows = self.render("".join(self.row(f"%{i}", cmd, "") for i, cmd in enumerate(commands)))
        self.assertEqual(self.activity_rows(rows), [])
        self.assertFalse(any("──" in row[3] for row in rows))

    def test_open_codex_does_not_revive_stale_or_expired_hook_states(self) -> None:
        rows = self.render(
            self.row("%7", "codex", "")
            + self.row("%8", "codex", "working", activity=NOW - 6)
            + self.row("%9", "codex", "done", since=NOW - 600)
        )
        self.assertEqual([row[1] for row in self.activity_rows(rows)], ["%7"])

    def test_search_retains_open_codex_with_path_fallback_and_no_separator(self) -> None:
        rows = self.render(
            self.row("%7", "codex", "", title="", path=str(self.home / "demo")), search="demo"
        )
        activity = self.activity_rows(rows)
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity[0][:3], ["$1", "%7", ""])
        self.assertTrue(activity[0][3].endswith("Codex · ~/demo"), activity)
        self.assertRegex(activity[0][3], r"\bopen\b")
        self.assertFalse(any("──" in row[3] for row in rows))
        self.assertTrue(any(row[1].startswith("@") for row in rows))

    def test_mixed_working_waiting_and_completed_identities(self) -> None:
        fixtures = (
            ("%7", "codex", "working", "Codex"),
            ("%8", "codex", "waiting", "Codex"),
            ("%9", "codex", "done", "Codex"),
            ("%10", "claude", "working", "Claude Code"),
            ("%11", "2.1.3", "waiting", "Claude Code"),
            ("%12", "claude", "done", "Claude Code"),
        )
        rows = self.render("".join(self.row(pane, cmd, state) for pane, cmd, state, _ in fixtures))
        activity = self.activity_rows(rows)
        self.assertEqual({row[1] for row in activity}, {item[0] for item in fixtures})
        for pane, _, _, identity in fixtures:
            with self.subTest(pane=pane):
                row = next(row for row in activity if row[1] == pane)
                self.assertEqual(row[:3], ["$1", pane, ""])
                self.assertTrue(row[3].endswith(f"{identity} · Fixture task"), row)
        self.assertEqual(sum(row[3] == "  ── assistants ──" for row in rows), 1)

    def test_freshness_retention_and_leftover_shell_guards(self) -> None:
        rows = self.render(
            self.row("%7", "codex", "working", activity=NOW - 6)
            + self.row("%8", "claude", "working", activity=NOW - 6)
            + self.row("%9", "codex", "done", since=NOW - 600)
            + self.row("%10", "claude", "done", since=NOW - 600)
            + self.row("%11", "zsh", "waiting")
            + self.row("%12", "bash", "done")
        )
        self.assertEqual(self.activity_rows(rows), [])
        self.assertFalse(any("──" in row[3] for row in rows))

    def test_five_second_and_599_second_boundaries_are_included(self) -> None:
        rows = self.render(
            self.row("%7", "codex", "working", activity=NOW - 5)
            + self.row("%8", "codex", "done", since=NOW - 599)
        )
        self.assertEqual([row[1] for row in self.activity_rows(rows)], ["%7", "%8"])

    def test_completed_rows_are_newest_first_and_stable_on_ties(self) -> None:
        rows = self.render(
            self.row("%7", "codex", "done", since=NOW - 40)
            + self.row("%8", "claude", "done", since=NOW - 10)
            + self.row("%9", "codex", "done", since=NOW - 10)
        )
        self.assertEqual([row[1] for row in self.activity_rows(rows)], ["%8", "%9", "%7"])

    def test_search_keeps_activity_without_separator_and_uses_path_fallback(self) -> None:
        rows = self.render(
            self.row("%7", "codex", "waiting", title="", path=str(self.home / "demo")),
            search="demo",
        )
        activity = self.activity_rows(rows)
        self.assertEqual(len(activity), 1)
        self.assertTrue(activity[0][3].endswith("Codex · ~/demo"), activity)
        self.assertFalse(any("──" in row[3] for row in rows))
        self.assertTrue(any(row[1].startswith("@") for row in rows))

    def test_codex_window_uses_existing_assistant_glyph(self) -> None:
        rows = self.render(self.row("%7", "codex", "") + self.row("%8", "claude", "", window=2))
        windows = [row[3] for row in rows if row[1].startswith("@")]
        self.assertEqual(len(windows), 2)
        for window in windows:
            self.assertIn("\U000f06a9", window)
