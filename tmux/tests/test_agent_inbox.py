"""Inbox rendering, process detection and status updates."""

import re
from dataclasses import dataclass

from claude.hooks.tests.shell_fixture import NOW, ROOT, ShellFixture

INBOX = ROOT / "tmux/agent-inbox.sh"
# The columns of `tmux list-panes -a -F`, in the order of the stub rows
COLUMNS = (
    "#{session_id}",
    "#{window_id}",
    "#{pane_id}",
    "#{pane_active}",
    "#{window_active}",
    "#{session_attached}",
    "#{pane_current_command}",
    "#{?#{==:#{pane_title},#{host}},,#{pane_title}}",
    "#{pane_current_path}",
    "#{@claude_state}",
    "#{@claude_since}",
    "#{window_activity}",
    "#{@agent_unseen}",
    "#{@agent_failed}",
    "#{@claude_agents}",
    "#{pane_pid}",
)
# Window marks
ALERT = " #[fg=#F07178]!"
ACCENT = " #[fg=#E6B450]●"


def strip(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;:]*[A-Za-z]", "", text)


@dataclass(frozen=True)
class Pane:
    """One `tmux list-panes -a` row.

    `front` holds pane_active, window_active and session_attached as three digits;
    111 is the pane in front of an attached client. `since` None leaves @claude_since
    empty, as on a pane without hook state; `pid` is pane_pid (0 is in no process table).
    """

    pane_id: str
    command: str = "codex"
    state: str = ""
    since: int | None = NOW - 30
    activity: int = NOW - 600
    unseen: str = ""
    failed: str = ""
    title: str = ""
    path: str = "/work/demo"
    window: str = "@1"
    front: str = "000"
    pid: int = 0

    def line(self) -> str:
        since = "" if self.since is None else str(self.since)
        fields = (
            "$1",
            self.window,
            self.pane_id,
            *self.front,
            self.command,
            self.title,
            self.path,
            self.state,
            since,
            str(self.activity),
            self.unseen,
            self.failed,
            "",
            str(self.pid),
        )
        return "\t".join(fields)


def mixed() -> tuple[Pane, ...]:
    """Every class and every ignored kind, worst first: only the sort can order them."""
    return (
        Pane("%8", command="zsh", state="waiting"),
        Pane("%7", state=""),
        Pane("%6", state="done"),
        Pane("%5", state="working", activity=NOW - 6),
        Pane("%4", state="working", activity=NOW),
        Pane("%3", state="done", unseen="1"),
        Pane("%2", command="2.1.0", state="done", unseen="1", failed="1"),
        Pane("%1", command="claude", state="waiting"),
    )


class InboxTests(ShellFixture):
    def setUp(self) -> None:
        super().setUp()
        self.windows = self.home / "windows"
        self.rows.write_text("")
        self.windows.write_text("")
        self.procs()

    def panes(self, *panes: Pane) -> None:
        self.rows.write_text("".join(pane.line() + "\n" for pane in panes))

    def procs(self, *rows: tuple[int, int, str] | None) -> None:
        """The process table `ps` prints, as (pid, ppid, comm) rows padded like BSD ps;
        a None makes ps fail."""
        path = self.home / "procs"
        table = [row for row in rows if row is not None]
        if len(table) < len(rows):
            path.unlink(missing_ok=True)
        else:
            path.write_text("".join(f"{pid:>5} {ppid:>5} {comm}\n" for pid, ppid, comm in table))

    def set_windows(self, marks: dict[str, str]) -> None:
        self.windows.write_text("".join(f"{window}\t{mark}\n" for window, mark in marks.items()))

    def commands(self) -> list[list[str]]:
        """Recorded tmux commands in order: one call can chain several with `;`."""
        commands: list[list[str]] = []
        for call in self.calls():
            command: list[str] = []
            for word in call:
                if word == ";":
                    commands.append(command)
                    command = []
                else:
                    command.append(word)
            commands.append(command)
        return commands

    def mark_calls(self) -> list[list[str]]:
        return [
            command for command in self.commands() if command[:2] in (["set", "-w"], ["set", "-wu"])
        ]

    def render(self) -> list[list[str]]:
        """Rows of `render` as session, pane, class (up:down for a header), display; colors stripped."""
        output = strip(self.run_script(INBOX, "render"))
        return [line.split("\t", 3) for line in output.splitlines()]

    def agents(self) -> list[list[str]]:
        """The agent rows of `render`: session, pane, class, display."""
        return [row for row in self.render() if row[1]]

    def status(self) -> str:
        return self.run_script(INBOX, "status")

    def test_r1_order(self) -> None:
        self.panes(*mixed())
        rows = self.render()
        agents = [row for row in rows if row[1]]
        self.assertEqual([row[1] for row in agents], ["%1", "%2", "%3", "%4"])
        self.assertEqual([row[2] for row in agents], ["blocked", "failed", "ready", "working"])
        self.assertEqual(rows[0][3], "needs you 3")
        self.assertEqual(rows[4][2:], ["4:6", "working 1"])
        # The last line starts with two tabs: no session, no pane
        self.assertEqual(rows[-1][:2], ["", ""])
        self.assertEqual(rows[-1][3], "show seen 1")
        # The stub and script must agree on column order
        asked = [call for call in self.calls() if call[:1] == ["list-panes"]]
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0][:3], ["list-panes", "-a", "-F"])
        self.assertEqual(asked[0][3].rstrip("\t").split("\t"), list(COLUMNS))

    def test_r2_seen_shown(self) -> None:
        self.env["AGENT_INBOX_STATE"] = str(self.home)
        self.panes(*mixed())
        self.assertIn("reload-sync", self.run_script(INBOX, "tick"))
        self.assertEqual(self.run_script(INBOX, "tick"), "")
        self.run_script(INBOX, "toggle-seen")
        self.assertIn("reload-sync", self.run_script(INBOX, "tick"))
        rows = self.render()
        self.assertEqual(rows[-1][1:3], ["%6", "seen"])
        self.assertEqual(rows[-2][3], "hide seen 1")
        self.run_script(INBOX, "toggle-seen")
        self.assertNotIn("%6", [row[1] for row in self.agents()])

    def test_header_navigation_without_selectable_rows(self) -> None:
        rows = self.render()
        self.assertEqual([row[2] for row in rows], ["1:1", "2:2", "3:3"])
        for action, expected in (("up", "pos(4)"), ("down", "pos(6)"), ("click", "pos(4)")):
            with self.subTest(action=action):
                self.env.update(FZF_ACTION=action, FZF_POS="5")
                self.assertEqual(self.run_script(INBOX, "skip", "", "4:6").strip(), expected)

    def test_preview_reads_only_inbox_reports_and_trims_screen_tail(self) -> None:
        reports = self.home / ".local/state/agent-inbox"
        reports.mkdir(parents=True)
        report = reports / "result.txt"
        report.write_text("finished")
        self.env["REPORT"] = str(report)
        self.assertTrue(self.run_script(INBOX, "preview", "%3", "ready").endswith("finished"))
        (reports.parent / "outside").write_text("private")
        (self.home / "screen").write_text("last line\n" + "\n" * 50)
        for path in (reports.parent / "outside", reports / "../outside", reports / "missing"):
            with self.subTest(path=path):
                self.env["REPORT"] = str(path)
                preview = self.run_script(INBOX, "preview", "%3", "failed")
                self.assertNotIn("private", preview)
                self.assertTrue(preview.endswith("\n\nlast line\n"), preview)

    def test_r3_empty_needs(self) -> None:
        self.panes(Pane("%1", state="working", activity=NOW))
        rows = self.render()
        self.assertEqual(rows[1][3], "nothing to open")
        self.assertEqual(rows[0][2], "4:4")

    def test_r4_display(self) -> None:
        self.panes(
            Pane(
                "%1",
                command="2.1.0",
                state="done",
                unseen="1",
                since=NOW - 120,
                title="Fix bar",
                path="/x/dotfiles",
            )
        )
        agents = [row for row in self.render() if row[1] == "%1"]
        self.assertEqual(len(agents), 1)
        self.assertEqual(agents[0][3], "●  2m cc dotfiles       Fix bar")

    def test_r5_tie(self) -> None:
        self.panes(
            Pane("%1", state="done", unseen="1", since=NOW - 20),
            Pane("%2", state="done", unseen="1", since=NOW - 10),
        )
        self.assertEqual([row[1] for row in self.render() if row[1]], ["%2", "%1"])

    def test_r6_agents(self) -> None:
        self.panes(Pane("%1", state="agents", activity=NOW))
        self.assertEqual([row[1:3] for row in self.render() if row[1]], [["%1", "working"]])

    def test_s1_segment(self) -> None:
        self.panes(
            Pane("%1", state="waiting", window="@1"),
            Pane("%2", state="done", unseen="1", failed="1", window="@2"),
            Pane("%3", state="done", unseen="1", window="@3"),
            Pane("%4", state="working", activity=NOW, window="@4"),
        )
        self.assertEqual(
            self.status().splitlines(),
            ["#[fg=#F07178,bold]! 2#[nobold]  #[fg=#E6B450,bold]● 1#[nobold]  #[fg=#7A8290]◌ 1"],
        )

    def test_s2_zero(self) -> None:
        cases = (
            ("no panes", ()),
            (
                "only seen, idle and foreign",
                (
                    Pane("%1", state="done"),
                    Pane("%2", state=""),
                    Pane("%3", command="zsh", state="waiting"),
                ),
            ),
        )
        for name, panes in cases:
            with self.subTest(panes=name):
                self.panes(*panes)
                self.assertEqual(self.status(), "")

    def test_status_clears_only_visible_results_including_idle_panes(self) -> None:
        self.panes(
            Pane("%1", state="done", unseen="1", front="111"),
            Pane("%2", state="done", unseen="1", failed="1", front="111"),
            Pane("%3", state="working", unseen="1", activity=NOW - 100, front="111"),
        )
        self.assertEqual(self.status(), "")
        cleared = [cmd for cmd in self.commands() if cmd[:2] == ["set", "-pu"]]
        self.assertCountEqual(
            cleared,
            [
                ["set", "-pu", "-t", pane, flag]
                for pane in ("%1", "%2", "%3")
                for flag in ("@agent_unseen", "@agent_failed")
            ],
        )

    def test_status_prefers_alerts_over_ready_marks(self) -> None:
        self.panes(
            Pane("%1", state="done", unseen="1"),
            Pane("%2", state="waiting"),
            Pane("%3", state="done", unseen="1", failed="1", window="@2"),
        )
        self.set_windows({"@1": "", "@2": ""})
        self.status()
        self.assertCountEqual(
            self.mark_calls(), [["set", "-w", "-t", w, "@agent_mark", ALERT] for w in ("@1", "@2")]
        )

    def test_s5_mark_same(self) -> None:
        self.panes(Pane("%1", state="done", unseen="1"))
        self.set_windows({"@1": ACCENT})
        # The segment shows the pane was seen as ready: no call is not a crash
        self.assertEqual(self.status().splitlines(), ["#[fg=#E6B450,bold]● 1#[nobold]"])
        self.assertEqual(self.mark_calls(), [])

    def test_s6_mark_clear(self) -> None:
        self.set_windows({"@1": ACCENT})
        self.assertEqual(self.status(), "")
        self.assertEqual(self.mark_calls(), [["set", "-wu", "-t", "@1", "@agent_mark"]])

    def test_s7_front_partial(self) -> None:
        for zero, front in (
            ("pane_active", "011"),
            ("window_active", "101"),
            ("session_attached", "110"),
        ):
            with self.subTest(zero=zero):
                self.reset_calls()
                self.panes(Pane("%3", state="done", unseen="1", front=front))
                self.assertEqual(self.status().splitlines(), ["#[fg=#E6B450,bold]● 1#[nobold]"])
                self.assertEqual(
                    [command for command in self.commands() if command[:2] == ["set", "-pu"]], []
                )

    def test_open_marks_seen_before_jumping(self) -> None:
        self.run_script(INBOX, "open", "$1", "%3")
        commands = self.commands()
        self.assertLess(
            commands.index(["set", "-pu", "-t", "%3", "@agent_unseen"]),
            commands.index(["select-window", "-t", "%3"]),
        )
        self.assertIn(["select-pane", "-t", "%3"], commands)
        self.assertIn(["switch-client", "-t", "$1"], commands)

    def test_seen_ignores_invalid_pane(self) -> None:
        self.run_script(INBOX, "seen", "abc")
        self.assertEqual(self.calls(), [])

    def test_v1_wrapped_codex_with_state_listed(self) -> None:
        cases = (
            ("full path", "/opt/homebrew/bin/codex", "cx"),
            ("blanks in the path", "/Users/x/Library/Application Support/Claude/claude", "cc"),
        )
        for name, comm, tag in cases:
            with self.subTest(case=name):
                self.panes(Pane("%1", command="bash", state="done", unseen="1", pid=500))
                self.procs((500, 1, "sh"), (501, 500, comm))
                agents = self.agents()
                self.assertEqual([row[1:3] for row in agents], [["%1", "ready"]])
                self.assertIn(f" {tag} ", agents[0][3])

    def test_v2_stateless_active_is_working(self) -> None:
        for name, activity in (("active", NOW), ("edge", NOW - 5)):
            with self.subTest(case=name):
                self.panes(Pane("%1", state="", since=None, activity=activity))
                agents = self.agents()
                self.assertEqual([row[1:3] for row in agents], [["%1", "working"]])
                self.assertTrue(agents[0][3].startswith("◌   - cx"), agents[0][3])

    def test_stateless_quiet_and_non_codex_panes_are_hidden(self) -> None:
        self.panes(
            Pane("%1", since=None, activity=NOW - 6),
            Pane("%2", command="claude", since=None, activity=NOW),
            Pane("%3", command="bash", since=None, activity=NOW - 6, pid=500),
        )
        self.procs((500, 1, "sh"), (501, 500, "codex"))
        self.assertEqual(self.agents(), [])
        self.assertEqual(self.status(), "")

    def test_v4_shell_without_agent_not_listed(self) -> None:
        self.panes(
            Pane("%1", command="zsh", state="waiting", activity=NOW, pid=500),
            Pane("%2", state="working", activity=NOW, pid=600),
        )
        self.procs(
            (500, 1, "-zsh"),
            (501, 500, "nvim"),
            (502, 500, "/x/bin/codex-code-mode-host"),
            (600, 1, "codex"),
        )
        self.assertEqual([row[1] for row in self.agents()], ["%2"])
        # An agent counts up to 4 hops below the pane process, a 5th hop hides it
        for hops, listed in ((5, []), (4, ["%1"])):
            with self.subTest(hops=hops):
                shells = [(500 + step, 499 + step if step else 1, "sh") for step in range(hops)]
                self.panes(Pane("%1", command="zsh", state="waiting", pid=500))
                self.procs(*shells, (500 + hops, 499 + hops, "codex"))
                self.assertEqual([row[1] for row in self.agents()], listed)

    def test_v5_status_counts_fallback(self) -> None:
        self.panes(
            Pane("%1", state="", since=None, activity=NOW),
            Pane("%2", command="bash", state="", since=None, activity=NOW, pid=500),
            Pane("%3", state="working", activity=NOW),
        )
        self.procs((500, 1, "sh"), (501, 500, "codex"))
        self.assertEqual(self.status().splitlines(), ["#[fg=#7A8290]◌ 3"])
        self.assertEqual(self.mark_calls(), [])
        # One snapshot per status call, not one per pane
        self.assertEqual(self.calls("ps"), [["-A", "-o", "pid=,ppid=,comm="]])

    def test_v6_ps_failure_falls_back(self) -> None:
        for name, rows in (("ps fails", (None,)), ("empty snapshot", ())):
            with self.subTest(case=name):
                self.panes(
                    Pane("%1", state="working", activity=NOW),
                    Pane("%2", command="bash", state="done", unseen="1", pid=500),
                )
                self.procs(*rows)
                self.assertEqual([row[1:3] for row in self.agents()], [["%1", "working"]])
