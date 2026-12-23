"""Validate repository Codex assets without loading personal configuration."""

import argparse
import plistlib
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ROLES = (
    ("implementer", "medium"),
    ("plan-reviewer", "high"),
    ("acceptance-validator", "medium"),
    ("skill-dry-run", "medium"),
)
PALETTE = frozenset({
    "#0B0E14", "#E8E6DD", "#CDA1FA", "#D2A6FF", "#303030", "#E6B450",
    "#11151C", "#EA6C73", "#7FD962", "#F9AF4F", "#53BDFA", "#90E1C6",
    "#C7C7C7", "#686868", "#F07178", "#AAD94C", "#FFB454", "#59C2FF",
    "#95E6CB", "#FFFFFF",
})


def check_agents() -> None:
    for name, effort in ROLES:
        path = ROOT / "agents" / f"{name}.toml"
        agent = tomllib.loads(path.read_text())
        assert agent.get("name") == name, f"{path}: wrong agent name"
        for field in ("description", "developer_instructions"):
            value = agent.get(field)
            assert isinstance(value, str) and value.strip(), f"{path}: missing {field}"
        assert agent.get("model_reasoning_effort") == effort, f"{path}: wrong effort"
        assert "model" not in agent, f"{path}: agent must inherit the session model"
    print("PASS: four native agents inherit the session model with role-specific effort")


def check_reviewer(path: Path) -> None:
    reviewer = tomllib.loads(path.read_text())
    assert reviewer.get("name") == "go-code-reviewer", f"{path}: wrong reviewer name"
    assert "model" not in reviewer, f"{path}: reviewer must inherit the session model"
    assert reviewer.get("model_reasoning_effort") == "high", f"{path}: wrong reviewer effort"
    print("PASS: external Go reviewer inherits the session model with high effort")


def workspace_hygiene(path: Path) -> str:
    section = path.read_text().partition("## Workspace hygiene\n")[2].partition("\n## ")[0]
    assert ".agent-work/plans/" in section, f"{path}: missing local artifact policy"
    return section.strip()


def check_guidance() -> None:
    canonical = ROOT.parent / "AGENTS.md"
    compatibility = ROOT.parent / "CLAUDE.md"
    global_guidance = ROOT / "AGENTS.md"
    assert canonical.is_file() and not canonical.is_symlink(), (
        f"{canonical}: canonical guidance must be a regular file"
    )
    assert compatibility.is_symlink(), f"{compatibility}: compatibility guidance must be a symlink"
    assert compatibility.readlink() == Path("AGENTS.md"), (
        f"{compatibility}: compatibility symlink must have relative target AGENTS.md"
    )
    assert compatibility.read_bytes() == canonical.read_bytes(), (
        f"{compatibility}: root guidance reads must be identical"
    )
    assert global_guidance.is_file() and not global_guidance.is_symlink(), (
        f"{global_guidance}: global guidance must be a regular file"
    )
    for path in (canonical, global_guidance):
        text = path.read_text()
        assert not re.search(r"claude|codex|anthropic|openai|opus|sonnet", text, re.IGNORECASE), (
            f"{path}: guidance must have no product, provider or model-family references"
        )
        assert not re.search(r"\bplanner must\b|\byou are the planner\b", text, re.IGNORECASE), (
            f"{path}: routine work must not require a separate planner"
        )
    assert 10 <= len(global_guidance.read_text().splitlines()) <= 20, (
        f"{global_guidance}: keep personal defaults within 10 to 20 lines"
    )
    other = ROOT.parent / "claude/CLAUDE.md"
    assert workspace_hygiene(global_guidance) == workspace_hygiene(other), (
        f"{other}: keep workspace hygiene in sync with {global_guidance}"
    )
    guard = ROOT.parent / "bin/wait-free-checkout.sh"
    assert guard.is_symlink(), f"{guard}: checkout guard alias must be a symlink"
    assert guard.readlink() == Path("../.claude/bin/wait-free-checkout.sh"), (
        f"{guard}: checkout guard alias must have the existing relative target"
    )
    assert guard.is_file(), f"{guard}: checkout guard alias must resolve to a regular file"
    print("PASS: neutral guidance, canonical file and compatibility links")


def check_project() -> None:
    project = ROOT.parent / ".codex"
    config = project / "config.toml"
    if config.exists():
        overrides = {"model", "model_reasoning_effort", "developer_instructions", "agents"}
        assert not overrides.intersection(tomllib.loads(config.read_text())), (
            f"{config}: inherit personal instructions, roles and model settings"
        )
    for name, _effort in ROLES:
        path = project / "agents" / f"{name}.toml"
        assert not path.exists() and not path.is_symlink(), (
            f"{path}: duplicate standalone role registration"
        )
    skills = ROOT.parent / ".agents/skills"
    for path in skills.iterdir():
        assert not (ROOT / "skills" / path.name / "SKILL.md").exists(), (
            f"{path}: duplicate personal skill"
        )
    for name in ("setup-dotfiles", "docs-sync", "readme-screenshots"):
        path = skills / name
        assert path.is_symlink(), f"{path}: project skill must be a symlink"
        assert path.readlink() == Path(f"../../.claude/skills/{name}"), (
            f"{path}: project skill must have the exact relative source target"
        )
        assert path.is_dir(), f"{path}: project skill source must exist"
    resource = ROOT.parent / ".agents/skills/readme-screenshots/scripts/claude.c"
    assert resource.is_file(), f"{resource}: linked screenshot resource must exist"
    print("PASS: project skills and inherited personal settings")


def check_theme() -> None:
    with (ROOT / "themes/ayu-claude.tmTheme").open("rb") as source:
        theme = plistlib.load(source)
    assert theme["name"] == "Ayu Claude", "wrong theme name"
    assert theme["settings"][0]["settings"] == {
        "background": "#0B0E14", "foreground": "#E8E6DD",
        "caret": "#E6B450", "selection": "#303030",
    }, "wrong base palette"
    colors = set()
    for entry in theme["settings"]:
        for key, value in entry["settings"].items():
            if key != "fontStyle":
                assert value in PALETTE, f"unsupported Ayu color: {value}"
                colors.add(value)
    assert {"#CDA1FA", "#D2A6FF"} <= colors, "missing lilac accents"
    print("PASS: Ayu plist theme and palette")


def check_skills() -> None:
    for name in ("feature", "retro", "engineering-defaults", "work-report"):
        path = ROOT / "skills" / name / "SKILL.md"
        text = path.read_text()
        sections = text.split("---", 2)
        assert text.startswith("---\n") and len(sections) == 3, f"{path}: no frontmatter"
        frontmatter = sections[1]
        assert re.search(rf"^name: {re.escape(name)}$", frontmatter, re.MULTILINE), f"{path}: wrong name"
        assert re.search(r"^description: \S.+$", frontmatter, re.MULTILINE), f"{path}: no description"
        if name in ("feature", "work-report"):
            policy = path.parent / "agents/openai.yaml"
            assert policy.read_text().strip() == "policy:\n  allow_implicit_invocation: false", (
                f"{policy}: this skill needs an explicit request"
            )
        for target in re.findall(r"\]\(([^)]+)\)", sections[2]):
            assert (path.parent / target).resolve().is_file(), f"{path}: missing {target}"
    assert (ROOT.parent / "claude/skills/feature/plan_edits.py").is_file()
    assert (ROOT / "agents/plan-reviewer.toml").is_file()
    print("PASS: skill frontmatter and shared resources")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewer", type=Path, help="explicit path to the Go reviewer TOML")
    args = parser.parse_args()
    if args.reviewer is not None:
        check_reviewer(args.reviewer)
    check_agents()
    check_guidance()
    check_project()
    check_theme()
    check_skills()
