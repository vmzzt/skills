# Harness

One optional Claude Code hook, `guard.py`. It stops an obvious slip before it runs.

How it decides. `guard_floor.py` is the decision of the guard as it was on main (367694c), kept as it was. It is the floor: the guard blocks when a new rule blocks, or when the floor blocks and the command does not fall in a named exception. So nothing the old guard blocked can pass outside those exceptions. A false positive of the floor that is not in the list below stays, as in the old guard; a case enters the list only when the replay of real commands shows it.

| Blocks (the floor) | Example |
|---|---|
| `rm` recursive and forced on the root or the home folder | `rm -rf /`, `rm -fr ~` |
| Force push to `main` or `master` | `git push --force origin main`, `git push -f` on main |
| Reading a real `.env` file, an SSH private key, `~/.aws/credentials`, `~/.netrc` | `cat .env`, `cat < .env`, Read of `.env.local` |
| Printing every variable or a secret one | `printenv`, `env`, `echo $API_KEY` |
| A write to `.git/hooks`, `.git/config`, `config.worktree` or `.gitmodules`, by Write, Edit or a shell command; every command that names those paths is read as a write | `echo x > .git/hooks/pre-commit`, `cp hooks/x .git/hooks/x 2>&1` |
| A gate chained to a push or merge, next to each other | `npm test && git push` |
| Every line of a heredoc body, whatever reads it: a body is a script, except in exception 2 | `bash <<'EOF'` or `ssh host <<'EOF'` with `rm -rf /` in the body |
| A hook event it cannot read (fails closed) | truncated JSON, `tool_input` that is not an object |

| Blocks (new rules, no exception) | Example |
|---|---|
| A test or gate (also behind `npx`, `uvx`, `uv run`, `poetry run`, `pnpm exec`, `pnpm vitest`) followed by a push or merge at any distance in the same command line (`&&`, `;`, `&`, a new line, a sub-shell, `sh -c`, behind `env`, `timeout`, `nice`); a push or merge before the gate is not chained | `npx vitest run && git push`, `make test && cd .. && git push` |
| `git -c` or `--config-env` that sets `core.hooksPath`; `git config` that stores a key that makes git run a program: `core.hooksPath`, `include.path`, `diff.*.textconv`, `filter.*` always, and `core.pager`, `core.editor`, `sequence.editor`, `core.fsmonitor`, `core.sshCommand` when the value is not a plain known program, `alias.*` with `!` | `git config core.hooksPath /tmp/evil` |
| What the floor misses behind a wrapper or a keyword: the command left after `env`, `timeout`, `nice`, `sudo` options, `if`, `then`, `!`, and the script text of `sh -c` or `eval`, is judged by the floor again | `timeout 60 git push --force origin main`, `sh -c 'rm -rf /'` |

Named exceptions. Each lifts one block of the floor, removes the excepted piece of the command and asks the floor again about the rest, so a dangerous neighbour still blocks:

| Exception | What it lifts |
|---|---|
| 1. Credential helper of git | `git -c credential.<url>.helper='!f(){ ... }; f' ...`: the helper prints a token to git on purpose |
| 2. Text for a text holder | The quoted arguments of `git commit` and of `gh pr` or `issue` `create`, `edit`, `comment`, `review`, `close`, and the body of a heredoc read by `cat`, `tee`, `git commit` or `gh`. Only when nothing on the line hands text to a shell (a shell, `eval`, `source`, `ssh`, `su`, `sudo -i` or `-s`, `docker` or `kubectl exec`, `xargs`), by pipe or by variable, and the line parses |
| 3. Token encoded for a header | `$(printf ... "$T" \| base64)` that is not printed, the way git is given `http.extraheader` |

A command nested deeper than 32 levels or longer than 100000 characters is left to the floor. The guard has an alarm of 3 s: a guard that runs out of time or crashes answers exit 2, never a pass.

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
