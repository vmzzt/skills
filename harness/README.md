# Harness

One optional Claude Code hook, `guard.py`. It stops an obvious slip before it runs:

| Blocks | Example |
|---|---|
| `rm` recursive and forced on the root or the home folder | `rm -rf /`, `rm -fr ~` |
| Force push to `main` or `master` | `git push --force origin main`, `git push -f` on main |
| Reading a real `.env` file, an SSH private key, `~/.aws/credentials`, `~/.netrc` | `cat .env`, Read of `.env.local` |
| Printing every variable or a secret one | `printenv`, `env`, `echo $API_KEY` |
| A test or gate (also behind `npx`, `uv run`, `poetry run`, `pnpm exec`) followed by a push or merge in the same command line (`&&`, `;`, `&`, a new line, a sub-shell, `sh -c`, behind `env`, `timeout`, `nice`); a `;` inside quotes and `git stash push` do not count | `npm test && git push`, `npx vitest run && git push`, `bash tools/verify.sh; gh pr merge 3` |
| A write to `.git/hooks`, `.git/config` or `config.worktree` (Write, Edit, redirect, `tee`, `cp` or `install` to it, `mv`, `sed -i`); reading it passes, and `.gitmodules` passes | `echo x > .git/hooks/pre-commit` |
| `git -c` or `--config-env` that sets `core.hooksPath`; `git config` that stores a key that makes git run a program: `core.hooksPath`, `include.path`, `diff.*.textconv`, `filter.*` always, and `core.pager`, `core.editor`, `sequence.editor`, `core.fsmonitor`, `core.sshCommand` when the value is a shell, a path or a pipe (`vim`, `less` pass), `alias.*` with `!` | `git config core.hooksPath /tmp/evil`, `git config core.editor /tmp/x` |
| The same dangerous verbs anywhere in the raw text of the command (force push to main, `rm -rf` of the root, a write of `core.hooksPath` or into `.git/hooks`, a gate before a push), unless the parser proved the text is a comment or a quoted argument of a command with no shell in the line | `x='rm -rf /'; $x` |
| A script handed to a shell by heredoc or here-string, and a command nested deeper than 32 levels or longer than 100000 characters (blocked, never guessed) | `bash <<'EOF'` with a force push in the body |
| A command hidden in `$(...)` or backticks, also inside double quotes | `echo "$(rm -rf /)"` |
| A hook event it cannot read (fails closed) | truncated JSON, `tool_input` that is not an object |

Template files pass: `.env.example`, `.env.sample`, `.env.template`, `.env.dist`. Loading `.env`
into the shell (`set -a; . ./.env`) passes; printing it does not.

This is a seat belt, not a sandbox. Real protection is in the project: the pre-commit hooks
(`templates/pre-commit-config.yaml`), the CI (`templates/ci/security.yml`), branch protection and
the permission settings of the agent.

## Layers outside the agent

The guard runs inside the agent's process: a determined command avoids it. Put these layers outside
it, one at a time, and prove each one before you trust it.

| Layer | What it does | Proof |
|---|---|---|
| Filesystem jail | The agent sees the project folder as writable and the rest read-only or absent; `HOME` is an empty tmpfs; credentials stay outside; the environment is an allowlist | From inside, `touch ~/x`, `cat ~/.ssh/id_ed25519` and `env` fail or come back empty |
| Snapshot | A copy of the project (or a filesystem snapshot) before a risky session | Restore into a scratch folder and diff it with the original |
| Backup | A copy on another disk or host, kept outside the agent's reach | A restore rehearsed on a schedule, not only a backup that ran |

Jail as an option, with `bubblewrap` (`bwrap`), an external tool you install from your distribution:

```bash
bwrap --ro-bind /usr /usr --ro-bind /etc /etc --symlink usr/bin /bin --symlink usr/lib /lib \
  --proc /proc --dev /dev --tmpfs /tmp --tmpfs "$HOME" \
  --bind "$PWD" "$PWD" --chdir "$PWD" --unshare-all --share-net \
  --clearenv --setenv PATH /usr/bin:/bin --setenv HOME "$HOME" \
  <agent command>
```

Add `--ro-bind` lines for the toolchain the agent needs; drop `--share-net` to cut the network;
`--ro-bind "$PWD/.git/hooks" "$PWD/.git/hooks"` after the project bind keeps the hooks read-only.
A wrapper such as `ai-jail` does the same with less typing. Both are separate programs under their
own licenses (`ai-jail` is GPL-3.0): this repository documents the option, installs and vendors
none of them, and copies none of their code. Flags change between versions: read `bwrap --help` on
your machine first.

## Prompt log (optional, UserPromptSubmit)

`prompt_log.py` writes each prompt of the owner, with common secret shapes removed, to a private file
outside the repository (`$SKILLS_STATE_DIR`, else `$XDG_STATE_HOME/skills-harness`, else
`~/.local/state/skills-harness`, file `prompts-<session id>.md`, mode 600), without the agent's help.
After a context compaction the agent re-reads that file and trusts the original requests over the
summary. It never blocks and prints nothing; a prompt over 4000 characters is cut. It is a convenience,
not an audit log: a pattern list removes common secrets, not every secret.

## Install

```bash
install/install.sh --tool claude-code --hooks --confirm   # links guard.py and prompt_log.py into ~/.claude/hooks
```

Then merge `harness/settings.example.json` into `~/.claude/settings.json` by hand (the installer
never edits settings). A blocked call exits 2 and Claude Code shows the reason to the agent.

## Test

```bash
python3 -I harness/tests/test_guard.py     # every block and pass case; the last line prints the counts
python3 -I harness/tests/test_prompt_log.py
```

Source: https://code.claude.com/docs/en/hooks (PreToolUse, exit code 2), checked 2026-12-09.
