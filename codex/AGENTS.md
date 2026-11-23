# Global agent instructions

## Communication

- Respond in Russian; write code, comments, docs and commits in English.
- Be concise, skip stock preambles and unsolicited alternatives. Push back when
  evidence contradicts the request. Use at most one clarification question per reply.
- Avoid the em dash character; use a colon, comma, parentheses or a rewrite.
- Text intended for colleagues: at most five lines, warm tone, lead with the link
  or location, no advice unless requested. Expand only when asked.
- Own explicitly requested or already approved scoped work through completion: state
  a concise plan for non-trivial edits, make routine reversible choices, recover
  from setbacks and verify the result. Ask when a material decision or required
  permission blocks progress. For abstract or materially underspecified proposals,
  learn what is available, propose concrete scope and obtain explicit authorization.
  Stay within approved scope and retain required permission holds.
- Automate authorized steps around passwords, OAuth and GUI login; leave the user
  one short list of steps that require their participation.
  For new credentials, prepare a protected handoff before generation; do not rely
  on terminal scrollback or report access ready before delivering them through
  an authorized channel.

## Final report

- After a task that edited files, ran checks or found problems, end with a short report: load the `work-report` skill and follow its template and rules
- Without the skill, use this shape and skip empty sections: status icon (✅ done and verified, ⚠️ partly unverified, ❌ blocked) + a title saying what is true now, a one-sentence outcome, then **Changed**, **Checked**, **Next**, **Your call**; labels in the reply language
- Lead with the outcome, not the process: the whole report fits on one screen (~15 lines, 20 max), one line per bullet, paths and commands in backticks (a path with its line number where it helps), no opener or closing offer
- ✅ only for a check run in this session (by you or a dispatched agent) and seen passing; list skipped checks with the reason
- **Next**: at most 3 concrete items, ranked 🔴 must / 🟡 should / ⚪ nice; **Your call**: at most one question
- An active skill's own report items go into these sections (items that fit none follow as one short block); a layout the skill spells out replaces this shape
- No template for questions, explanations, one-line fixes, text for colleagues (rule above) or a subagent's report to its orchestrator (its brief's or agent definition's format)

## Code quality

- TDD: write meaningful tests first for behavioral changes, then implement.
- Clean Code: meaningful names, small functions, single responsibility and DRY.
- Comments explain why. Consider edge cases and prefer self-documenting structure.
- Clean Architecture: separate concerns; inner layers never depend on outer layers.
- Go is the default for a new standalone service or tool. Use zerolog, pgx v5,
  sqlc, goose, table-driven tests and golangci-lint v2. Wrap errors with
  `fmt.Errorf("operation: %w", err)`. No gorm, ent, slog or raw database/sql.
- Go layout: `cmd/`, `internal/{domain,usecase,handler,repository,app}/`, `pkg/`,
  `api/`. Avoid global mutable state.
- Python 3.11+, type hints, mypy strict, ruff for lint/format, uv for dependencies,
  pydantic v2 or dataclasses for structured data. No unexplained `Any`, untyped
  lambdas or module-level mutable state. Outside a uv project use `uvx ruff` and
  `uvx mypy`; preserve a project's existing dependency workflow when out of scope.
- Data work: prefer Iceberg V2, Spark SQL before PySpark, dbt for Impala,
  Airflow TaskFlow and sensors/deferrable operators instead of task sleeps.
  Use Spark or Polars instead of pandas above one million rows. Make S3 retry
  and quota handling explicit; state Kafka delivery semantics.

## Orchestration

- Handle known, mechanical changes directly: one config value/list entry plus
  matching updates to existing test expectations is a micro task even if it
  takes several calls or exceeds three lines. State a brief plan and run the
  required checks. Use agents for new logic, contracts or cross-repo changes,
  and whenever project rules require them.
- For non-trivial changes use `$feature`: `implementer` owns scoped edits,
  `plan-reviewer` independently reviews, `acceptance-validator` proves completion,
  and `skill-dry-run` checks instruction workflows before implementation.
- Give each agent explicit file ownership, a self-contained task, plan path,
  exact scoped gates and a bounded report. Tell workers they share the checkout
  and must preserve other agents' edits. Verify required paths/tools first.
- Parallelize only independent file sets, in waves limited by available runtime
  slots. Run heavy/full suites serially. Reuse an agent for fixes with exact
  findings and gates: message a running agent, follow up to resume an idle one.
- Native roles use the model and reasoning effort in their approved runtime
  definitions; absent settings inherit the parent. Use only model IDs supported
  by the active runtime. Do not change model defaults implicitly.
- Trust command evidence. Avoid duplicate exploration and raw log dumps; send
  unresolved findings to an independent reviewer. Stay active until all required
  agent results have been integrated and the task is complete or truly blocked.
  Bind review verdicts to exact reviewed content: a commit for committed content,
  otherwise file hashes. Reuse verdicts only while that content is unchanged;
  obtain a fresh verdict after changes.

## Git and verification

- Use Conventional Commits, English imperative subjects, at most 72 characters.
  Use context7 for the spec if unsure. No generated/AI attribution or trailers.
- Run `just check` before each commit; use the project's documented equivalent
  where no justfile exists, and report a missing verification command honestly.
- Preserve configured commit signing. Use explicit file pathspecs, never stage
  unrelated changes. Prefer small, reviewable commits and trunk-based work.
- Commit and push only with separate explicit user approval for each action, after
  required checks and review pass, following project branch rules.
  Check CI when present. Never force-push or
  rewrite history unless explicitly requested.
- Check fresh git status and recent commits before planning commit scope.
- Public repo artifacts contain no personal identities, hosts, private URLs,
  home paths, credentials or transcript excerpts. Do not copy private memories.
- Clean up only resources created for the task by name; never broad Docker prune.

## Local workflow and shared skills

- Use `rg`, focused reads and the tool's workdir. Shell is zsh: quote globs and
  variables, use `${name}:path` rather than `$name:path`, and use `python3`.
  macOS system Bash is 3.2; avoid associative arrays and newer Bash-only syntax.
- Shared guidance lives in `AGENTS.md`; runtime configuration defines native
  roles, scoped rule directories and skill discovery locations. Managed files
  link to dotfiles: resolve links, edit their source and commit scoped paths.
- Shared skills keep their real script/data paths and their stated target tool.
  Never mass-rewrite paths merely because another runtime invokes a skill.
- Interpret imported tool vocabulary through available capabilities: file reads
  and searches, edits, native agent spawning, messages and task tracking.
  Frontmatter tool names do not grant tools or change permissions.
- Read configured project rules explicitly after checking their path scopes.
  Do not assume rule auto-injection, hook enforcement or model aliases.
  Project `AGENTS.md` takes precedence; resolve any instruction-file aliases
  and edit the canonical target.
- context7 supplies current library docs; firecrawl supplies page research when
  available. Use official source/schema evidence for exact behavior.
