"""Behavior checks for setup using synthetic sources and isolated homes."""

from __future__ import annotations

import contextlib
import io
import json
import stat
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from codex import setup as codex_setup
from codex.fixtures.files import snapshot, write

SKILLS = (
    "anki", "anki-addon", "anki-grammar", "cc-settings", "feature",
    "git-history-rewrite", "mac-audit", "mac-space", "obsidian-sr-flashcards",
    "obsidian-theme", "page-shot", "public-repo", "refactor-proof",
    "repo-knowledge-base", "retro", "session-handoff", "system-design-diagram",
    "tech-note-review", "telegram-theme", "tmux-cleanup", "vpn-xray", "zen-browser",
)
ROLES = ("implementer", "plan-reviewer", "acceptance-validator", "skill-dry-run")
DEFAULTS = (("default_subagent_reasoning_effort", "medium"),)
MAIN = 'model = "gpt-6.3-astra"\nmodel_reasoning_effort = "xhigh"\n\n'
ANALYTICS = '\n[analytics]\nenabled = false\n'
AGENTS = '\n[agents]\ndefault_subagent_reasoning_effort = "medium"\n'


class SetupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.repo = self.root / "source"
        self.home = self.root / "home"
        self.config = self.home / ".codex/config.toml"
        write(self.repo / "codex/AGENTS.md", "Fixture guidance\n")
        write(self.repo / "codex/themes/ayu-claude.tmTheme", "Fixture theme\n")
        for hook in ("git-commit-guard.py", "pane-state.sh", "notify.sh"):
            write(self.repo / "claude/hooks" / hook, "fixture\n")
        for role in ROLES:
            write(self.repo / f"codex/agents/{role}.toml", f'name = "{role}"\ndescription = "Fixture {role}"\n')
        for skill in SKILLS:
            write(self.repo / f"claude/skills/{skill}/SKILL.md", f"Source {skill}\n")
        for skill in ("feature", "retro"):
            write(self.repo / f"codex/skills/{skill}/SKILL.md", f"Adapter {skill}\n")

    def configure(self, *, apply: bool = True, system: str = "Darwin") -> str:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            codex_setup.configure(self.home, apply=apply, repo_root=self.repo, system=system)
        return output.getvalue()

    def backups(self) -> list[Path]:
        return sorted((self.home / ".claude/backups").glob("codex-*"))

    def registry(self, newline: str = "\n") -> str:
        return "".join(
            f'\n[agents.{role}]\ndescription = "Fixture {role}"\n'
            f'config_file = "{self.repo / "codex/agents" / (role + ".toml")}"\n'
            for role in ROLES
        ).replace("\n", newline)

    def test_setup_leaves_generated_plugin_catalogs_alone(self) -> None:
        paths = (self.home / ".codex/.tmp/marketplaces/claude-plugins-official/.claude-plugin/marketplace.json",
                 self.home / ".codex/.tmp/plugins/plugins/ngs-analysis/.codex-plugin/plugin.json")
        for path in paths:
            write(path, "{}")
        with mock.patch("subprocess.run") as run:
            self.configure(apply=False)
            self.configure()
            run.assert_not_called()
        for path in paths:
            self.assertEqual(path.read_text(), "{}")

    def test_analytics_opt_out_preserves_config_and_is_idempotent(self) -> None:
        for before in (b'model = "fixture"\n',
                       b'[analytics] # retained\r\nenabled = true # old\r\nother = "keep"\r\n'):
            with self.subTest(before=before):
                result = codex_setup.config_defaults(before)
                expected = tomllib.loads(before.decode())
                if "model" not in expected:
                    expected.update(tomllib.loads(MAIN))
                expected.setdefault("analytics", {}).setdefault("enabled", False)
                expected["tui"] = {"theme": "ayu-claude"}
                expected["agents"] = dict(DEFAULTS)
                self.assertEqual(tomllib.loads(result.decode()), expected)
                self.assertEqual(codex_setup.config_defaults(result), result)

    def test_analytics_rejects_unsupported_inline_table(self) -> None:
        with self.assertRaises(codex_setup.SetupError):
            codex_setup.config_defaults(b'analytics = { enabled = true }\n')

    def test_configure_disables_analytics(self) -> None:
        write(self.config, 'model = "fixture-model"\n')
        self.configure()
        self.assertIs(tomllib.loads(self.config.read_text())["analytics"]["enabled"], False)

    def test_registry_preserves_existing_declaration_and_crlf(self) -> None:
        before = (b'model_reasoning_effort = "high"\r\n[agents] # keep\r\n'
                  b'max_threads = 2\r\n[agents.custom]\r\nname = "keep"\r\n'
                  b'[agents.implementer] # retained\r\n'
                  b'config_file = "/canonical/role.toml"\r\n'
                  b'description = "user text"\r\nextra = true\r\n')
        registrations = (("implementer", "/canonical/role.toml", "new text"),
                         ("worker", "/canonical/worker.toml", 'A "quoted" role'))
        expected = (before + b'\r\n[agents.worker]\r\n'
                    b'description = "A \\"quoted\\" role"\r\n'
                    b'config_file = "/canonical/worker.toml"\r\n')
        result = codex_setup.agent_registry_config(before, registrations)
        self.assertEqual(result, expected)
        self.assertEqual(codex_setup.agent_registry_config(result, registrations), result)

    def test_registry_supports_non_bmp_unicode(self) -> None:
        registrations = (("implementer", "/canonical/🚀/role.toml", "Role with 🚀"),)
        result = codex_setup.agent_registry_config(b"[agents]\n", registrations)
        self.assertEqual(tomllib.loads(result.decode())["agents"]["implementer"],
                         {"description": "Role with 🚀", "config_file": "/canonical/🚀/role.toml"})
        self.assertEqual(codex_setup.agent_registry_config(result, registrations), result)

    def test_registry_conflicts_fail_before_writes(self) -> None:
        path = str(self.repo / "codex/agents/implementer.toml")
        for declaration in ('implementer = 3', '[agents.implementer]\ndescription = "x"',
                            '[agents.implementer]\nconfig_file = "relative.toml"',
                            f'[agents.implementer]\nconfig_file = "{path}/../implementer.toml"',
                            '[agents.implementer]\nconfig_file = "/other.toml"'):
            with self.subTest(declaration=declaration):
                write(self.config, '[agents]\n' + declaration + '\n')
                before = snapshot(self.home)
                with self.assertRaisesRegex(codex_setup.SetupError, 'conflicting registry for implementer'):
                    self.configure()
                self.assertEqual(snapshot(self.home), before)
                self.assertEqual(self.backups(), [])

    def test_invalid_role_description_fails_before_writes(self) -> None:
        role = self.repo / "codex/agents/implementer.toml"
        for content in ('name = "implementer"\n', 'description = 2\n', 'description = ""\n'):
            with self.subTest(content=content):
                write(role, content)
                write(self.config, 'model = "keep"\n')
                before = snapshot(self.home)
                with self.assertRaisesRegex(codex_setup.SetupError, 'Missing description for implementer'):
                    self.configure()
                self.assertEqual(snapshot(self.home), before)
                self.assertEqual(self.backups(), [])

    def test_preview_does_not_create_home(self) -> None:
        output = self.configure(apply=False)
        self.assertFalse(self.home.exists())
        self.assertIn("Preview", output)

    def test_fresh_hooks_use_only_shared_handlers(self) -> None:
        self.configure()
        root = self.home / ".codex"
        hooks = json.loads((root / "hooks.json").read_bytes())["hooks"]
        for event in ("PreToolUse", "PostToolUse", "PermissionRequest", "UserPromptSubmit",
                      "SessionStart", "SessionEnd", "Stop"):
            self.assertIn("pane-state.sh", str(hooks[event]))
        self.assertIn("notify.sh", str(hooks["Stop"]))
        self.assertIn("git-commit-guard.py", str(hooks["PreToolUse"]))
        self.assertNotIn("bash-guard", str(hooks))
        for script in (self.repo / "claude/hooks").iterdir():
            self.assertEqual((root / "hooks" / script.name).resolve(), script)
        self.assertNotIn("trusted_hash", self.config.read_text())

    def test_migrate_only_retired_dotfiles_hooks(self) -> None:
        root = self.home / ".codex"
        scripts = root / "hooks"
        scripts.mkdir(parents=True)
        for name in ("bash-guard.py", "no-em-dash.sh"):
            (scripts / name).symlink_to(self.repo / "claude/hooks" / name)
        local = {"type": "command", "command": "python3 /local/bash-guard.py"}
        old = {"type": "command", "command": f"python3 '{scripts}/bash-guard.py'"}
        document = {"hooks": {
            "PreToolUse": [{"matcher": "Bash", "hooks": [old, local]}],
            "PostToolUse": [{"hooks": [{"type": "command", "command": f"'{scripts}/no-em-dash.sh'"}]}],
            "Stop": [{"hooks": [local]}],
        }}
        write(root / "hooks.json", json.dumps(document))
        before = snapshot(self.home)
        self.configure(apply=False)
        self.assertEqual(before, snapshot(self.home))
        self.configure()
        document["hooks"]["PreToolUse"][0]["hooks"] = [local]
        document["hooks"]["PostToolUse"] = []
        self.assertEqual(json.loads((root / "hooks.json").read_bytes()), document)
        self.assertFalse((scripts / "bash-guard.py").is_symlink())
        before = snapshot(self.home)
        self.configure()
        self.assertEqual(before, snapshot(self.home))

    def test_preserve_local_hook_sources(self) -> None:
        write(self.config, '[[hooks.Stop]]\nhooks = []\n')
        self.configure()
        hooks = self.home / ".codex/hooks.json"
        self.assertFalse(hooks.exists())
        external = self.home / "other.json"
        write(external, '{"hooks": {}}\n')
        hooks.symlink_to(external)
        self.configure()
        self.assertEqual(hooks.readlink(), external)
        self.assertEqual(external.read_text(), '{"hooks": {}}\n')

    def test_setup_does_not_register_an_unmanaged_script(self) -> None:
        write(self.home / ".codex/hooks/git-commit-guard.py", "local script")
        before = snapshot(self.home)
        with self.assertRaisesRegex(codex_setup.SetupError, "git-commit-guard"):
            self.configure()
        self.assertEqual(snapshot(self.home), before)

    def test_managed_roles_use_only_registry_after_repeated_setup(self) -> None:
        self.configure()
        self.configure()
        agents = tomllib.loads(self.config.read_text())["agents"]
        for role in ROLES:
            self.assertIn("config_file", agents[role])
            self.assertFalse((self.home / f".codex/agents/{role}.toml").exists())

    def test_migration_restores_links_on_failure(self) -> None:
        links = [codex_setup.Link(self.repo / f"codex/agents/{role}.toml",
                                  self.home / f".codex/agents/{role}.toml") for role in ROLES[:2]]
        links[0].destination.parent.mkdir(parents=True)
        for link in links:
            link.destination.symlink_to(link.source)
        unlink = Path.unlink

        def fail_second(path: Path, missing_ok: bool = False) -> None:
            if path == links[1].destination:
                raise OSError("fixture unlink failure")
            unlink(path, missing_ok=missing_ok)

        with (
            mock.patch.object(Path, "unlink", fail_second),
            self.assertRaisesRegex(OSError, "fixture unlink failure"),
        ):
            codex_setup.remove_managed_links(links)
        self.assertTrue(all(codex_setup.is_correct_link(link) for link in links))
        self.assertEqual(self.backups(), [])

    def test_migration_preserves_link_replaced_before_snapshot(self) -> None:
        source = self.repo / 'codex/agents/implementer.toml'
        destination = self.home / '.codex/agents/implementer.toml'
        destination.parent.mkdir(parents=True)
        destination.symlink_to(source)
        unrelated = self.home / 'unrelated.toml'
        write(unrelated, 'user data')
        correct = codex_setup.is_correct_link

        def replace_after_check(link: codex_setup.Link) -> bool:
            result = correct(link)
            destination.unlink()
            destination.symlink_to(unrelated)
            return result

        with (
            mock.patch.object(codex_setup, 'is_correct_link', side_effect=replace_after_check),
            self.assertRaises(codex_setup.SetupError),
        ):
            codex_setup.remove_managed_links([codex_setup.Link(source, destination)])
        self.assertEqual(destination.readlink(), unrelated)
        self.assertEqual(unrelated.read_text(), 'user data')

    def test_setup_migrates_existing_managed_link_once(self) -> None:
        link = self.home / '.codex/agents/implementer.toml'
        link.parent.mkdir(parents=True)
        target = self.repo / 'codex/agents/implementer.toml'
        link.symlink_to(target)
        self.configure()
        self.assertFalse(link.is_symlink())
        before = snapshot(self.home)
        self.configure()
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(self.backups(), [])

    def test_preview_preserves_existing_state_and_does_not_print_config(self) -> None:
        write(self.config, 'model = "fixture-model"\nopaque = "fixture-private-value"\n')
        before = snapshot(self.home)
        output = self.configure(apply=False)
        self.assertEqual(snapshot(self.home), before)
        self.assertNotIn("fixture-private-value", output)

    def test_preview_reports_only_managed_role_links_to_remove(self) -> None:
        for role in ROLES[:2]:
            link = self.home / f'.codex/agents/{role}.toml'
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(self.repo / f'codex/agents/{role}.toml')
        write(self.home / '.codex/agents/skill-dry-run.toml', 'foreign')
        before = snapshot(self.home)
        output = self.configure(apply=False)
        self.assertIn('2 managed links to remove', output)
        self.assertEqual(before, snapshot(self.home))

    def test_first_run_installs_exact_sources_and_private_config(self) -> None:
        self.configure()
        config = tomllib.loads(self.config.read_text())
        self.assertEqual(config, {
            "model": "gpt-6.3-astra",
            "model_reasoning_effort": "xhigh",
            "tui": {"theme": "ayu-claude"},
            "analytics": {"enabled": False},
            "agents": {**dict(DEFAULTS), **tomllib.loads(self.registry())["agents"]},
        })
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o600)
        self.assertEqual((self.home / ".codex/AGENTS.md").resolve(), self.repo / "codex/AGENTS.md")
        for role in ROLES:
            self.assertFalse((self.home / f".codex/agents/{role}.toml").exists())
        self.assertEqual((self.home / ".codex/themes/ayu-claude.tmTheme").resolve(),
                         self.repo / "codex/themes/ayu-claude.tmTheme")
        skills = self.home / ".agents/skills"
        self.assertEqual({path.name for path in skills.iterdir()}, set(SKILLS))
        for name in SKILLS:
            owner = "codex" if name in ("feature", "retro") else "claude"
            self.assertEqual((skills / name).resolve(), self.repo / owner / "skills" / name)
        self.assertEqual(self.backups(), [])

    def test_existing_theme_and_user_config_are_preserved_byte_for_byte(self) -> None:
        before = ('# User comment\r\nmodel = "fixture-model"\r\n'
                  'approval_policy = "on-request"\r\n\r\n[tui] # Appearance\r\n'
                  'theme = "old" # Keep this comment\r\nanimations = false\r\n'
                  '[tui.model_availability_nux]\r\nfixture = 4\r\n'
                  '[other]\r\ntheme = "keep"\r\n')
        write(self.config, before)
        self.config.chmod(0o640)
        self.configure()
        self.assertEqual(self.config.read_bytes(), before.encode() + (AGENTS + ANALYTICS + self.registry()).replace('\n', '\r\n').encode())
        expected = tomllib.loads(before)
        expected["analytics"] = {"enabled": False}
        expected["agents"] = {**dict(DEFAULTS), **{role: {"description": f"Fixture {role}", "config_file": str(self.repo / "codex/agents" / (role + ".toml"))} for role in ROLES}}
        self.assertEqual(tomllib.loads(self.config.read_text()), expected)
        self.assertEqual(stat.S_IMODE(self.config.stat().st_mode), 0o640)
        self.assertEqual(self.backups(), [])

    def test_adds_theme_to_existing_table_without_changing_other_lines(self) -> None:
        before = 'model = "fixture-model"\n[tui]\nanimations = false\n[other]\nx = 1\n'
        write(self.config, before)
        self.configure()
        self.assertEqual(self.config.read_text(), before.replace('[tui]\n',
                                                                 '[tui]\ntheme = "ayu-claude"\n') + AGENTS + ANALYTICS + self.registry())

    def test_adds_missing_table_and_preserves_original_without_final_newline(self) -> None:
        before = 'model = "fixture-model"\napproval_policy = "on-request"'
        write(self.config, before)
        self.configure()
        self.assertEqual(self.config.read_text(), before + '\n\n[tui]\ntheme = "ayu-claude"\n' + AGENTS + ANALYTICS + self.registry())

    def test_quoted_theme_key_is_supported(self) -> None:
        before = "[tui]\n  'theme' = 'old' # keep\n"
        write(self.config, before)
        self.configure()
        self.assertEqual(self.config.read_text(), MAIN + before + AGENTS + ANALYTICS + self.registry())

    def test_existing_model_choices_survive_reinstall_without_pinning_children(self) -> None:
        for choice in ('model = "custom"', 'model_reasoning_effort = "high"'):
            with self.subTest(choice=choice):
                before = choice + '\n[tui]\ntheme = "local"\n'
                result = codex_setup.config_defaults(before.encode())
                parsed = tomllib.loads(result.decode())
                self.assertEqual({k: v for k, v in parsed.items() if k.startswith("model")},
                                 tomllib.loads(choice))
                self.assertNotIn("default_subagent_model", parsed["agents"])
                self.assertEqual(codex_setup.config_defaults(result), result)

    def test_subagent_defaults_preserve_existing_table_and_main_effort(self) -> None:
        before = ("model_reasoning_effort = 'high'\r\n[agents] # keep\r\n"
                  "'default_subagent_model' = 'old' # model comment\r\n"
                  '"default_subagent_reasoning_effort" = "high" # effort comment\r\n'
                  "max_threads = 3\r\n[agents.custom]\r\nname = 'keep'\r\n")
        result = codex_setup.config_defaults(before.encode())
        self.assertTrue(result.startswith(before.encode()))
        self.assertEqual(codex_setup.config_defaults(result), result)
        parsed = tomllib.loads(result.decode())
        self.assertEqual(parsed["model_reasoning_effort"], "high")
        self.assertEqual(parsed["agents"]["custom"], {"name": "keep"})
        self.assertEqual(parsed["agents"]["max_threads"], 3)

    def test_subagent_defaults_added_to_existing_table(self) -> None:
        before = b"[agents] # keep\nmax_threads = 2\n[agents.role]\nname = 'keep'\n"
        result = codex_setup.config_defaults(before)
        parsed = tomllib.loads(result.decode())
        self.assertEqual({key: parsed["agents"][key] for key, _ in DEFAULTS}, dict(DEFAULTS))
        self.assertEqual(parsed["agents"]["role"], {"name": "keep"})
        self.assertIn(b"max_threads = 2\n", result)

    def test_preview_reports_config_update(self) -> None:
        write(self.config, '[tui]\ntheme = "ayu-claude"\n')
        output = self.configure(apply=False)
        self.assertIn("config update", output)
        self.assertNotIn("CLI theme update", output)

    def test_repeat_apply_is_byte_and_metadata_identical(self) -> None:
        write(self.config, 'model = "fixture-model"\nmodel_reasoning_effort = "high"\n'
                                'developer_instructions = "custom"\n[mcp_servers.test]\ncommand = "tool"\n')
        original = tomllib.loads(self.config.read_text())
        self.configure()
        installed = tomllib.loads(self.config.read_text())
        for key, value in original.items():
            self.assertEqual(installed[key], value)
        before = snapshot(self.home)
        self.configure()
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(self.backups(), [])

    def test_unmanaged_guidance_stops_setup_before_writes(self) -> None:
        write(self.config, 'model = "fixture-model"\n')
        write(self.home / ".codex/AGENTS.md", "Prior guidance\n")
        before = snapshot(self.home)
        with self.assertRaisesRegex(codex_setup.SetupError, "AGENTS.md"):
            self.configure()
        self.assertEqual(snapshot(self.home), before)

    def test_setup_preserves_a_concurrent_config_edit(self) -> None:
        write(self.config, 'model = "initial"\n')
        desired_links = codex_setup.desired_links

        def edit_config(home: Path, repo: Path, system: str) -> list[codex_setup.Link]:
            write(self.config, 'model = "updated"\n')
            return desired_links(home, repo, system)

        with (
            mock.patch.object(codex_setup, "desired_links", side_effect=edit_config),
            self.assertRaisesRegex(codex_setup.SetupError, "config.toml changed"),
        ):
            self.configure()
        self.assertEqual(self.config.read_text(), 'model = "updated"\n')
        self.assertFalse((self.home / ".codex/AGENTS.md").exists())

    def test_upgrade_relinks_only_the_managed_shared_skill(self) -> None:
        shared = self.repo / "claude/skills/work-report"
        native = self.repo / "codex/skills/work-report"
        write(shared / "SKILL.md", "Shared template\n")
        self.configure()
        link = self.home / ".agents/skills/work-report"
        self.assertEqual(link.readlink(), shared)
        write(native / "SKILL.md", "Explicit reports only\n")
        self.configure(apply=False)
        self.assertEqual(link.readlink(), shared)
        self.configure()
        self.assertEqual(link.readlink(), native)
        before = snapshot(self.home)
        self.configure()
        self.assertEqual(snapshot(self.home), before)
        self.assertEqual(self.backups(), [])

        other = self.home / "other/work-report"
        write(other / "SKILL.md", "External skill\n")
        link.unlink()
        link.symlink_to(other)
        self.configure()
        self.assertEqual(link.readlink(), other)

    def test_conflicting_destinations_and_unrelated_entries_are_preserved(self) -> None:
        skill = self.home / ".agents/skills/feature/SKILL.md"
        agent = self.home / ".codex/agents/implementer.toml"
        unrelated = self.home / ".codex/agents/go-code-reviewer.toml"
        write(skill, "user-owned")
        write(agent, "user-agent")
        write(unrelated, "existing-reviewer")
        other_theme = self.home / "other.tmTheme"
        write(other_theme, "user-theme")
        theme = self.home / ".codex/themes/ayu-claude.tmTheme"
        theme.parent.mkdir(parents=True)
        theme.symlink_to(other_theme)
        output = self.configure()
        self.assertEqual(skill.read_text(), "user-owned")
        self.assertFalse(skill.parent.is_symlink())
        self.assertEqual(agent.read_text(), "user-agent")
        self.assertFalse(agent.is_symlink())
        self.assertEqual(unrelated.read_text(), "existing-reviewer")
        self.assertEqual(theme.readlink(), other_theme)
        self.assertEqual(other_theme.read_text(), "user-theme")
        self.assertIn("Skipping", output)
        self.assertNotIn("implementer", tomllib.loads(self.config.read_text())["agents"])

    def test_existing_config_symlink_is_preserved(self) -> None:
        target = self.home / "config-source/live.toml"
        write(target, 'model = "fixture-model"\n')
        target.chmod(0o640)
        self.config.parent.mkdir(parents=True)
        self.config.symlink_to(target)
        self.configure()
        self.assertTrue(self.config.is_symlink())
        self.assertEqual(self.config.readlink(), target)
        self.assertEqual(tomllib.loads(target.read_text())["tui"]["theme"], "ayu-claude")
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)
        self.assertEqual(self.backups(), [])

    def test_foreign_guidance_symlink_is_preserved(self) -> None:
        target = self.home / "prior-guidance.md"
        write(target, "Prior linked guidance\n")
        guidance = self.home / ".codex/AGENTS.md"
        guidance.parent.mkdir(parents=True)
        guidance.symlink_to(target)
        before = snapshot(self.home)
        with self.assertRaisesRegex(codex_setup.SetupError, "AGENTS.md"):
            self.configure()
        self.assertEqual(snapshot(self.home), before)

    def test_invalid_and_unsupported_config_fail_before_any_writes(self) -> None:
        for config in ('model = [', 'model = "a"\nmodel = "b"\n',
                       'tui = {theme = "old"}\n', 'tui.theme = "old"\n',
                       'agents = {max_threads = 2}\n', 'agents.max_threads = 2\n',
                       '[agents]\ndefault_subagent_model = """old\nvalue"""\n',
                       '[agents]\ndefault_subagent_model = 42\n',
                       '[agents]\ndefault_subagent_reasoning_effort = false\n',
                       'description = """text\n[agents]\ntext"""\n',
                       '[tui]\ntheme = """old\ntheme"""\n'):
            with self.subTest(config=config):
                write(self.config, config)
                before = snapshot(self.home)
                with self.assertRaises(codex_setup.SetupError):
                    self.configure()
                self.assertEqual(snapshot(self.home), before)
                self.assertEqual(self.backups(), [])

    def test_invalid_config_cli_returns_nonzero_without_writes(self) -> None:
        write(self.config, "model = [")
        before = snapshot(self.home)
        with mock.patch.object(codex_setup, "REPO_ROOT", self.repo), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            result = codex_setup.main(["--home", str(self.home), "--apply"])
        self.assertNotEqual(result, 0)
        self.assertIn("config.toml", errors.getvalue())
        self.assertEqual(snapshot(self.home), before)

    def test_native_skills_are_discovered_once_and_respect_platform(self) -> None:
        native = self.repo / "codex/skills"
        write(native / "engineering-defaults/SKILL.md", "Native defaults\n")
        write(native / "mac-native/SKILL.md", "Native macOS tool\n")
        write(native / "resources/README.md", "Supporting files only\n")
        for system in ("Darwin", "Linux"):
            with self.subTest(system=system):
                links = codex_setup.desired_links(self.home, self.repo, system)
                skills = [link for link in links if link.destination.parent == self.home / ".agents/skills"]
                expected = {*SKILLS, "engineering-defaults", "mac-native"}
                if system == "Linux":
                    expected = {name for name in expected if not name.startswith("mac-")}
                self.assertCountEqual([link.destination.name for link in skills], expected)
        self.configure()
        installed = self.home / ".agents/skills/engineering-defaults"
        self.assertEqual(installed.readlink(), native / "engineering-defaults")
        before = snapshot(self.home)
        self.configure()
        self.assertEqual(before, snapshot(self.home))

    def test_linux_excludes_only_mac_skills(self) -> None:
        self.configure(system="Linux")
        self.assertNotIn("notify.sh", (self.home / ".codex/hooks.json").read_text())
        self.assertFalse((self.home / ".codex/hooks/notify.sh").is_symlink())
        names = {path.name for path in (self.home / ".agents/skills").iterdir()}
        self.assertEqual(len(names), 20)
        self.assertEqual(names, set(SKILLS) - {"mac-audit", "mac-space"})


if __name__ == "__main__":
    unittest.main()
