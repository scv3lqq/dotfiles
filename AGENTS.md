# Working on dotfiles

- Many configs are live through symlinks. Edit their sources here. Running apps can update tracked settings.
- The installer assumes `$HOME/dotfiles`. Keep provisioning and linking in `install.sh` and tool behavior in the corresponding config directory. Preserve the macOS and Linux branches.
- Stow maps the nested directories in macOS packages into `~/.config`. Keep their extra level. The `nvim`, `yazi` and `zsh` packages are flat.
- Leave `nvim/lazy-lock.json` and Karabiner's `automatic_backups/` to their generators. Keep private details outside the repository. The pre-commit hook checks staged additions against a local denylist.
- Run the installer, change the login shell, install packages, deploy links or delete user data only when explicitly authorized. Test setup changes in a temporary home.
- In a shared tmux checkout, wait for `bin/wait-free-checkout.sh` to succeed before branching from main.
- This repository overrides the global push rule. Always push the current branch to its upstream after committing verified changes unless the user says otherwise.

## Verification

- Use `just check-fast` during iteration and `just check` before committing. The latter covers shell syntax, setup, plugins, hooks and agent assets.
- Login PATH comes from `zsh/.zprofile` because `ZDOTDIR` points into `~/.config/zsh`. Check with `env -i HOME="$HOME" /bin/zsh -lc 'print -r -- "$PATH"'` to avoid inheriting your current PATH.
- For Neovim, run `find nvim -name '*.lua' -print0 | xargs -0 -n1 luac -p`. Validate JSON in the affected directories with `jq empty`.
- Test tmux UI changes on an isolated server with a unique socket name and `-f /dev/null`. Use `send-keys` and `capture-pane -ep` there. Keep the live server untouched.
- Run `ghostty +validate-config` on its own. Validate AeroSpace with `aerospace reload-config --dry-run`.
