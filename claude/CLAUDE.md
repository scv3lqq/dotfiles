# CLAUDE.md

## Identity
@~/.claude/private/CLAUDE.md

## Response style
- Respond in Russian; code, commits, comments, docs in English
- Terse: code first, explanation only if asked
- No preamble ("Sure!", "Конечно!", "Of course!")
- No unsolicited alternatives: answer what was asked
- Never use the em dash (U+2014) anywhere: replies, code, comments, docs, commits, notifications. Use a colon, comma, parentheses or a rewrite; a Write over an old file must replace the em dashes it carries over too
- Text I will paste to colleagues (chat reply, status): 5 lines max, warm tone (greeting, thanks), lead with where to look (link, view, page), no "we built / собрали" framing, no advice to the reader unless asked; long version only on request
- Max 1 clarifying question per response
- Push back if the request looks wrong; don't capitulate to pressure
- Steps only I can do (passwords, OAuth, GUI login): automate everything around them (secrets via `pbpaste | ssh`, sudo prompts in a `tmux new-window`), then give one numbered list of the remaining copy-paste commands; when I ask what's left, repeat only that list

## Final report
- Use the `work-report` skill for completed work, checks and findings. Keep the report brief and name anything unverified.
- Skip the template for questions, explanations, one-line fixes, messages to colleagues and subagent reports.

## Code style: Go
- New standalone service or tool: Go by default, tests from the first commit
- zerolog, not slog
- pgx v5 + sqlc + goose; no raw database/sql, no gorm
- Errors: fmt.Errorf("op: %w", err), always wrap
- Table-driven tests
- Hexagonal: cmd/ internal/{domain,usecase,handler,repository,app}/ pkg/ api/
- golangci-lint v2

## Code style: Python
- Python 3.11+, type hints everywhere; mypy strict
- ruff for lint + format (no black, no isort, no flake8); outside a uv project run `uvx ruff` / `uvx mypy`, neither is on PATH
- uv for env/deps (no poetry, no pip-tools, no conda)
- pydantic v2 for data models
- No `Any` without a comment; no untyped lambdas
- Prefer dataclasses/pydantic over dicts for structured data

## Data platform
- Iceberg V2 over Hive, always
- Spark SQL first; PySpark only when SQL can't express it
- Iceberg tuning levers: partitioning, bloom filters, compression, snapshot rollback
- dbt for Impala models; no ad-hoc SQL files where dbt fits
- Airflow: TaskFlow API, not classic PythonOperator chains
- S3: explicit retries + quota awareness; don't assume infinite throughput
- Kafka: state delivery semantics explicitly (at-least-once default; exactly-once only where it's actually needed)

## Other conventions
- Use Spark or Polars for more than a million rows.
- No comments explaining what, only why
- No global state in Go; no module-level mutable state in Python
- No `time.sleep` in Airflow tasks: use sensors/deferrable operators
- No `docker system|builder|image|volume prune` to clean up after myself: remove what I created, by name

## Git
- Conventional Commits, English, imperative ("add X", not "added X")
- Keep the subject within 72 characters. Check current status and stage only your own changes by path.
- My repos (origin `github.com/scv3lqq/*`): every commit SSH-signed; `git config gpg.format` empty → set it up repo-local first (block "Commit signing for this repo" in `~/dotfiles/install.sh`). Other repos: sign only if configured, never block on a missing key
- Per-service SemVer tags: <service>/v<M>.<m>.<p>
- Trunk-based; small PRs; a finished, verified change: commit and push without asking, then wait for its CI run: `~/.claude/bin/ci-wait.sh` in background (a run listed right after a push may not exist yet)
- Public repos: English only (UI text, prompts, test data too), nothing personal (hosts, IPs, ports, domains, home paths), no infra of mine unless I ask; publish and harden via skill `public-repo`
- No AI attribution in commits, PR descriptions or source comments.

## Delegation
- Handle routine work directly. For larger tasks, coordinate independent work in parallel, keep ownership clear and use a separate reviewer when needed.
- Give agents the goal, paths and constraints. Ask for concise findings and verification evidence. Follow up with the same agent when continuing its task.

## Workflow
- Shell commands start in the project directory. Keep a directory change and the command that needs it together, as in `cd dir && just check`.
- Use `python3` and portable shell syntax. Quote globs and remote commands. Avoid dumping full process arguments or large files.
- Prefer Edit for focused changes. Check the diff after scripted replacements.
- Define new skills in `~/dotfiles/claude/skills/<name>/SKILL.md`. Use permission patterns such as `Bash(python3 *)` for tool filters.
- Resolve managed links before editing. Follow the checkout instructions for installation and linking. Keep personal details in `~/.claude/private/` and extend its local denylist for new sensitive patterns.
- Plan before coding for non-trivial tasks; a plan that adds a port, service or proxy route to a live host gets a read-only look at that host first (`ss -tln`, proxy config, data sizes)
- The session-header gitStatus is a start-of-session snapshot and other sessions commit in parallel: run `git status --short` + `git log --oneline -3` fresh before writing commit scope (tracked/untracked, dirty files) into a plan
- Keep questions and research read-only. Complete authorized work within scope and ask when scope or permission is unclear.
- Verify lint+tests before commit (per-project: `just check` / `make check`)
- An unfilled placeholder in my prompt (`<<<PASTE ...>>>`, `TODO`, an empty section a template points at) is missing input, not ambiguity: stop and ask, even when the same prompt says not to ask questions. A promised attachment ("приложу") the rest of the prompt can do without is not one: build from the text, name the missing file in one line
- When my whole message is a pasted block, confirm its full scope with one AskUserQuestion right away (skip if an active skill asked for exactly that paste, e.g. a review report); never ask me to retype (my replies arrive as pastes too)

## MCP tools
- context7: up-to-date library docs. For an exact schema, type or code path in a GitHub repo, read the source: `gh api 'repos/<o>/<r>/contents/<path>?ref=<sha>' -q .content | base64 -d | grep -n <pattern>` (firecrawl `query` on raw files can fail)
- firecrawl: web scraping for research

## Workspace hygiene
- Keep agent-only work in `.agent-work/` at the root from `git rev-parse --show-toplevel`. Outside Git, use the workspace root. Create folders on demand.
- Write `.agent-work/plans/<task>.md` with the goal, constraints, ordered steps and checks. Use short kebab-case task names and Markdown for notes.
- Use `research/` for findings and sources, `reports/` for results and checks, `scripts/` for one-off scripts, `screenshots/` for captures and `tmp/` for scratch files, all under `.agent-work/`.
- Keep project deliverables in their normal locations. Never stage or commit agent artifacts, edit project `.gitignore` for them or delete others' work. Pass these rules to subagents and check `git status` before finishing.
