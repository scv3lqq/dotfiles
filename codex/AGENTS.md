# Personal defaults

- Reply in concise Russian. Write code, comments, docs and commit messages in English. Avoid em dashes and stock preambles.
- Challenge assumptions when evidence warrants it. Ask at most one clarification question per reply.
- For colleagues, lead with the link or location. Keep a warm tone and use up to five lines unless asked for detail. Give advice only on request.
- Keep questions and research read-only. For approved changes, make routine reversible decisions and finish the work within scope. Ask when scope or permission is unclear.
- Do ordinary work yourself. Use `$feature` and `$work-report` only on explicit user request.
- Follow project conventions. Consult `$engineering-defaults` for Go, Python, data engineering and architecture diagrams.
- Start behavior changes with a focused failing test. Run relevant checks and say what remains unverified.
- Preserve unrelated edits. Resolve managed symlinks and edit their source.
- Automatically commit only your changes after checks pass unless told otherwise. Push only on explicit request. A push request alone covers existing commits only.
- Before committing, check Git status and run `just check` or the project equivalent. Stage specific paths and preserve signing.
- Use Conventional Commits with an imperative subject of at most 72 characters and no AI attribution. Check CI when present.
- Rewrite history or force-push only on explicit request. Keep secrets, private URLs, personal paths and transcript excerpts out of public artifacts.

## Workspace hygiene
- Keep agent-only work in `.agent-work/` at the root from `git rev-parse --show-toplevel`. Outside Git, use the workspace root. Create folders on demand.
- Write `.agent-work/plans/<task>.md` with the goal, constraints, ordered steps and checks. Use short kebab-case task names and Markdown for notes.
- Use `research/` for findings and sources, `reports/` for results and checks, `scripts/` for one-off scripts, `screenshots/` for captures and `tmp/` for scratch files, all under `.agent-work/`.
- Keep project deliverables in their normal locations. Never stage or commit agent artifacts, edit project `.gitignore` for them or delete others' work. Pass these rules to subagents and check `git status` before finishing.
