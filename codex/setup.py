"""Link Codex dotfiles and add missing defaults without replacing personal settings."""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import stat
import sys
import tempfile
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ROLES = ("implementer", "plan-reviewer", "acceptance-validator", "skill-dry-run")
THEME = "ayu-claude"
MAIN_DEFAULTS = (("model", "gpt-6.3-astra"), ("model_reasoning_effort", "xhigh"))
DEFAULTS = (
    ("tui", "theme", THEME),
    ("agents", "default_subagent_reasoning_effort", "medium"),
    ("analytics", "enabled", False),
)


class SetupError(ValueError):
    """A setup input cannot be changed safely."""


@dataclass(frozen=True)
class Link:
    source: Path
    destination: Path


def parse_config(original: bytes) -> tuple[str, dict[str, object], str]:
    """Keep the original text and line endings alongside the parsed settings."""
    try:
        text = original.decode("utf-8")
        return text, tomllib.loads(text), "\r\n" if "\r\n" in text else "\n"
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise SetupError("config.toml is not valid UTF-8 TOML") from error


def config_defaults(original: bytes) -> bytes:
    """Insert only missing keys and verify the resulting TOML against the original."""
    text, expected, newline = parse_config(original)
    # Treat a partial model selection as intentional. Another model may not support xhigh.
    if not any(key in expected for key, _ in MAIN_DEFAULTS):
        expected.update(MAIN_DEFAULTS)
        prefix = newline.join(f"{key} = {json.dumps(value)}" for key, value in MAIN_DEFAULTS)
        text = prefix + newline + (newline + text if text else "")

    for table, key, default in DEFAULTS:
        headers = list(re.finditer(
            rf"^[ \t]*\[{table}\][ \t]*(?:#[^\r\n]*)?(?:\r?\n|$)", text, re.MULTILINE
        ))
        fields = expected.get(table, {})
        if len(headers) != int(table in expected) or not isinstance(fields, dict):
            raise SetupError(f"config.toml: expected one literal [{table}] table")
        if not headers:
            expected[table] = fields
            if text and not text.endswith("\n"):
                text += newline
            text += (newline if text else "") + f"[{table}]{newline}"
        offset = headers[0].end() if headers else len(text)
        if table == "agents" and "default_subagent_model" in fields:
            model = fields["default_subagent_model"]
            if not isinstance(model, str) or "\n" in model:
                raise SetupError("config.toml: unsupported value for agents.default_subagent_model")
        if key in fields:
            value = fields[key]
            if not isinstance(value, type(default)) or "\n" in str(value):
                raise SetupError(f"config.toml: unsupported value for {table}.{key}")
            continue
        fields[key] = default
        separator = "" if text[:offset].endswith("\n") else newline
        text = text[:offset] + f"{separator}{key} = {json.dumps(default)}{newline}" + text[offset:]

    try:
        actual = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise SetupError("config.toml: unsupported table layout; no changes made") from error
    if actual != expected:
        raise SetupError("config.toml: defaults would change other settings; no changes made")
    return text.encode("utf-8")


def agent_registry_config(original: bytes, registrations: tuple[tuple[str, str, str], ...]) -> bytes:
    """Append missing managed registrations without changing existing metadata."""
    text, expected, newline = parse_config(original)
    agents = expected.get("agents", {})
    if not isinstance(agents, dict):
        raise SetupError("config.toml: agents must be a table")
    additions = []
    for name, path, description in registrations:
        if name in agents:
            entry = agents[name]
            if not isinstance(entry, dict) or entry.get("config_file") != path:
                raise SetupError(f"config.toml: conflicting registry for {name}")
            continue
        agents[name] = {"description": description, "config_file": path}
        additions.append(f'[agents.{name}]{newline}description = {json.dumps(description, ensure_ascii=False)}{newline}'
                         f'config_file = {json.dumps(path, ensure_ascii=False)}{newline}')
    if not additions:
        return original
    expected["agents"] = agents
    separator = newline if text and not text.endswith("\n") else ""
    candidate = text + separator + "".join(newline + entry for entry in additions)
    try:
        actual = tomllib.loads(candidate)
    except tomllib.TOMLDecodeError as error:
        raise SetupError("config.toml: unsupported registry layout; no changes made") from error
    if actual != expected:
        raise SetupError("config.toml: registry edit would change other settings; no changes made")
    return candidate.encode("utf-8")


def desired_links(home: Path, repo: Path, system: str) -> list[Link]:
    theme = f"themes/{THEME}.tmTheme"
    links = [Link(repo / "codex" / theme, home / ".codex" / theme)]
    for script in ("git-commit-guard.py", "pane-state.sh", "notify.sh"):
        if script != "notify.sh" or system == "Darwin":
            links.append(Link(repo / "claude/hooks" / script, home / ".codex/hooks" / script))
    skills = repo / "claude/skills"
    if not skills.is_dir():
        raise SetupError("The repository has no claude/skills directory")
    native = repo / "codex/skills"
    names = {path.name for path in skills.iterdir() if path.is_dir()}
    names.update(path.parent.name for path in native.glob("*/SKILL.md") if path.is_file())
    for name in sorted(names):
        if system != "Darwin" and name.startswith("mac-"):
            continue
        source = native / name if (native / name).is_dir() else skills / name
        if not (source / "SKILL.md").is_file():
            raise SetupError(f"Missing SKILL.md for {source.name}")
        links.append(Link(source, home / ".agents/skills" / source.name))
    for link in links:
        if not link.source.exists():
            raise SetupError(f"Missing source: {link.source.relative_to(repo)}")
    return links


def is_correct_link(link: Link) -> bool:
    return link.destination.is_symlink() and link.destination.resolve() == link.source.resolve()


def remove_managed_links(links: list[Link]) -> None:
    """Remove exact managed links and restore them on failure."""
    managed = [link for link in links if is_correct_link(link)]
    if not managed:
        return
    snapshots = []
    for link in managed:
        info = link.destination.lstat()
        target = link.destination.readlink()
        if (link.destination.parent / target).resolve() != link.source.resolve():
            raise SetupError(f'link changed during setup: {link.destination}')
        snapshots.append((link, info, target))
    removed: list[tuple[Link, Path]] = []
    try:
        for link, info, target in snapshots:
            current = link.destination.lstat()
            if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino) or link.destination.readlink() != target:
                raise SetupError(f'link changed during setup: {link.destination}')
            link.destination.unlink()
            removed.append((link, target))
    except (OSError, SetupError):
        for link, target in reversed(removed):
            if not link.destination.exists() and not link.destination.is_symlink():
                link.destination.symlink_to(target)
        raise


def write_config(config: Path, path: Path, original: bytes | None, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".codex-config-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
        # A running client may have saved settings while we inspected the links.
        current = path.read_bytes() if path.exists() else None
        if config.resolve() != path or current != original:
            raise SetupError(f"{config.name} changed during setup")
        mode = stat.S_IMODE(path.stat().st_mode) if original is not None else 0o600
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def update_adapter(link: Link, shared: Path) -> None:
    """Upgrade an existing shared link only if it still points at our source."""
    with tempfile.TemporaryDirectory(dir=link.destination.parent) as directory:
        replacement = Path(directory) / "new"
        replacement.symlink_to(link.source, target_is_directory=True)
        if not is_correct_link(Link(shared, link.destination)):
            raise SetupError(f"Skill link changed during setup: {link.destination}")
        os.replace(replacement, link.destination)


def hook_config(original: bytes | None, system: str, retired: list[Link]) -> bytes:
    """Seed new installations. Existing files belong to the user and plugin managers."""
    if original is None:
        pane = {"type": "command", "command": '"$HOME/.codex/hooks/pane-state.sh"', "timeout": 5}
        events = ("SessionStart", "SessionEnd", "UserPromptSubmit", "PermissionRequest",
                  "PreToolUse", "PostToolUse", "Stop")
        hooks: dict[str, list[dict[str, object]]] = {event: [{"hooks": [pane]}] for event in events}
        hooks["PreToolUse"].insert(0, {"matcher": "^Bash$", "hooks": [{
            "type": "command", "command": 'python3 "$HOME/.codex/hooks/git-commit-guard.py"',
            "timeout": 10,
        }]})
        if system == "Darwin":
            hooks["Stop"].append({"hooks": [{
                "type": "command", "command": '"$HOME/.codex/hooks/notify.sh"', "timeout": 10,
            }]})
        document = {"hooks": hooks}
    else:
        commands: set[str] = set()
        for link in retired:
            if is_correct_link(link):
                prefix = "python3 " if link.source.suffix == ".py" else ""
                commands.update(prefix + path for path in (
                    f"'{link.destination}'", f"~/.codex/hooks/{link.destination.name}",
                    f'"$HOME/.codex/hooks/{link.destination.name}"',
                ))
        if not commands:
            return original
        try:
            document = json.loads(original)
        except (ValueError, UnicodeError) as error:
            raise SetupError("Invalid hooks.json") from error
        changed = False
        for event in ("PreToolUse", "PostToolUse"):
            groups = document.get("hooks", {}).get(event, [])
            for group in groups.copy():
                handlers = group["hooks"]
                kept = [h for h in handlers if h.get("command") not in commands]
                if kept != handlers:
                    changed = True
                    if kept:
                        group["hooks"] = kept
                    else:
                        groups.remove(group)
        if not changed:
            return original
    return (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode()


def configure(home: Path, *, apply: bool = False, repo_root: Path | None = None,
              system: str | None = None) -> None:
    home = home.expanduser().resolve()
    repo = (repo_root or REPO_ROOT).resolve()
    config = home / ".codex/config.toml"
    config_target = config.resolve()
    if config_target.exists() and not config_target.is_file():
        raise SetupError("config.toml must be a regular file or a file symlink")
    original = config_target.read_bytes() if config_target.exists() else None
    updated = config_defaults(original or b"")
    system = system or platform.system()
    links = desired_links(home, repo, system)
    hooks = home / ".codex/hooks.json"
    retired = [Link(repo / "claude/hooks" / name, home / ".codex/hooks" / name)
               for name in ("bash-guard.py", "no-em-dash.sh")]
    previous_hooks = None
    inline = tomllib.loads(updated.decode()).get("hooks", {}).keys() - {"state"}
    if hooks.is_symlink() or inline:
        retired = []
        new_hooks = None
    else:
        previous_hooks = hooks.read_bytes() if hooks.exists() else None
        new_hooks = hook_config(previous_hooks, system, retired)
    # Roles are registered in config.toml. Old managed symlinks are removal
    # candidates only and must never enter the installation list.
    role_links = [Link(repo / f"codex/agents/{role}.toml", home / f".codex/agents/{role}.toml")
                  for role in ROLES]
    registrations = []
    for link in role_links:
        if not link.source.exists():
            raise SetupError(f"Missing source: {link.source.relative_to(repo)}")
        if os.path.lexists(link.destination) and not is_correct_link(link):
            continue
        role = link.source.stem
        try:
            role_data = tomllib.loads(link.source.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
            raise SetupError(f"Missing description for {role}") from error
        description = role_data.get("description")
        if not isinstance(description, str) or not description.strip():
            raise SetupError(f"Missing description for {role}")
        registrations.append((role, str(link.source.resolve()), description))
    updated = agent_registry_config(updated, tuple(registrations))
    guidance = Link(repo / "codex/AGENTS.md", home / ".codex/AGENTS.md")
    if not guidance.source.is_file():
        raise SetupError("Missing source: codex/AGENTS.md")
    install_guidance = not is_correct_link(guidance)
    if install_guidance and os.path.lexists(guidance.destination):
        raise SetupError("AGENTS.md already exists and is not managed by this checkout")
    ready = []
    adapters = []
    for link in links:
        if is_correct_link(link):
            continue
        shared = repo / "claude/skills" / link.source.name
        if not os.path.lexists(link.destination):
            ready.append(link)
        elif (link.source.parent == repo / "codex/skills" and shared.is_dir()
              and is_correct_link(Link(shared, link.destination))):
            adapters.append((link, shared))
        elif link.destination.parent == hooks.parent / "hooks" and previous_hooks is None and new_hooks:
            raise SetupError(f"Cannot register unmanaged hook: {link.destination.name}")
        else:
            print(f"Skipping existing destination: {link.destination}")
    change_config = original != updated
    label = "Apply" if apply else "Preview"
    removals = sum(is_correct_link(link) for link in role_links + retired)
    print(f"{label}: {len(ready)} links, {len(adapters)} adapter upgrades, "
          f"{removals} managed links to remove, "
          f"hooks {'update (review /hooks)' if previous_hooks != new_hooks else 'unchanged'}, "
          f"guidance {'update' if install_guidance else 'unchanged'}, "
          f"config {'update' if change_config else 'unchanged'}")
    if not apply:
        return
    if change_config:
        write_config(config, config_target, original, updated)
    if install_guidance:
        guidance.destination.parent.mkdir(parents=True, exist_ok=True)
        guidance.destination.symlink_to(guidance.source)
    for link, shared in adapters:
        update_adapter(link, shared)
    for link in ready:
        link.destination.parent.mkdir(parents=True, exist_ok=True)
        link.destination.symlink_to(link.source, target_is_directory=link.source.is_dir())
    if new_hooks is not None and new_hooks != previous_hooks:
        write_config(hooks, hooks, previous_hooks, new_hooks)
    remove_managed_links(role_links + retired)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home(), help="Destination home directory")
    parser.add_argument("--apply", action="store_true", help="Apply the previewed setup")
    args = parser.parse_args(argv)
    try:
        configure(args.home, apply=args.apply)
    except (SetupError, OSError) as error:
        print(f"Codex setup failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
