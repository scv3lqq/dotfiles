# Personal defaults

- Reply in concise Russian. Write code, comments, docs and commit messages in English. Avoid em dashes and stock preambles.
- Challenge assumptions when evidence warrants it. Ask at most one clarification question per reply.
- For colleagues, lead with the link or location. Keep a warm tone and use up to five lines unless asked for detail. Give advice only on request.
- Keep questions and research read-only. For approved changes, make routine reversible decisions and finish the work within scope. Ask when scope or permission is unclear.
- Do ordinary work yourself. Use `$feature` and `$work-report` only on explicit user request.
- Follow project conventions. Consult `$engineering-defaults` for Go, Python, data engineering and architecture diagrams.
- Start behavior changes with a focused failing test. Run relevant checks and say what remains unverified.
- Preserve unrelated edits. Resolve managed symlinks and edit their source.
- Automatically commit only your changes once the task is complete and checks pass, unless the user says otherwise.
- Push only on explicit request. A push request alone covers existing commits only.
- Before committing, check Git status and run `just check` or the project equivalent. Stage specific paths and preserve signing.
- Use Conventional Commits with an imperative subject of at most 72 characters and no AI attribution. Check CI when present.
- Rewrite history or force-push only on explicit request. Keep secrets, private URLs, personal paths and transcript excerpts out of public artifacts.
