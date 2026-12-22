# Harness

Optional Claude Code hooks. `guard.py` stops an obvious slip before it runs; the prompt log and the skill
gates are below.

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
| A credential helper written as shell code, anywhere in the command: `credential.helper=!...` and `credential.<url>.helper=!...`, with or without quotes or a host in the key. Why: reading such a helper with a pattern opened a hole in every review round, so none is read. The way out: run `gh auth setup-git` once, or keep the helper in a file, and use a plain `git push`. Only `!gh auth git-credential`, alone inside its quotes, is accepted | `git -c credential.helper='!f(){ ... }; f' push` is refused; `git push` and `git -c credential.helper='!gh auth git-credential' push` pass |
| What the floor misses behind a wrapper or a keyword: the command left after `env`, `timeout`, `nice`, `sudo` options, `if`, `then`, `!`, and the script text of `sh -c` or `eval`, is judged by the floor again | `timeout 60 git push --force origin main`, `sh -c 'rm -rf /'` |

Named exceptions. Each lifts one block of the floor, removes the excepted piece of the command and asks the floor again about the rest, so a dangerous neighbour still blocks:

| Exception | What it lifts |
|---|---|
| 1. Text for a text holder | The quoted arguments of `git commit` and of `gh pr` or `issue` `create`, `edit`, `comment`, `review`, `close`, and the body of a heredoc read by `cat`, `tee`, `git commit` or `gh`. Only when nothing on the line hands text to a shell (a shell, `eval`, `source`, `ssh`, `su`, `sudo -i` or `-s`, `docker` or `kubectl exec`, `xargs`), by pipe or by variable, and the line parses |
| 2. Token encoded for a header | `$(printf ... "$T" \| base64)` that is not printed, the way git is given `http.extraheader` |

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

## Skill gates (optional)

A chain written in a brief is not followed: the real-work benchmark (`evals/REAL-WORK-BENCHMARK.md`)
measured it. The gates act on the first change, when the agent can still do the work in the right order.
No gate reads a transcript.

| Piece | Event | What it does |
|---|---|---|
| `skill_reminder.py` | UserPromptSubmit, SubagentStart | adds one text of at most 400 characters: which skill opens a task; nothing on an automatic notice (background task, message of another agent) |
| `entry_gate.py` | PreToolUse on Skill, UserPromptExpansion | records each skill call of each agent |
| `entry_gate.py` | PreToolUse on Write, Edit, NotebookEdit, Bash | denies the first edit or commit (`git commit`, `merge`, `rebase`, `cherry-pick`, `revert`, `am`) inside a git repository until that agent called `deliver-task`, `fast-lane` or `ship-wave`; after 2 denied rounds it lets go and records `gave_up` |
| `exit_gate.py` | SubagentStop | an author (edited or committed in a repository) that skipped skills of its lane hears the list once, answers it at the end of its whole report, then stops |
| `merge_gate.py` | PreToolUse on Bash | refuses a raw `gh pr merge` or `gh api .../merge` and names `tools/merge-pr.py` |

Who passes:

- a file outside a git repository (notes, memory, scratch files), and a clone in a temp folder
  (`$CLAUDE_CODE_TMPDIR`, `$TMPDIR`, `/tmp`, or `$SKILLS_GATE_TEMP`). A worktree in a temp folder belongs
  to its repository and does not pass;
- a text, a comment or a heredoc that cites a command: commands are read by their words
  (`shell_words.py`), with the `cd` of the same line;
- at the stop: a reviewer, a study, a search and the main session, always.

`review`, `secure-review`, `post-wave-audit` and `study` do not open the edit gate: a reviewer reports, it
does not fix.

**What passes the entry gate without a skill.** The gate is a reminder for an agent that forgot, not a wall:

- a file changed by a Bash command (`sed -i`, Python, a redirect): the gate waits for its commit;
- a commit the command line does not show: inside a script, by a git alias (`git ci`), by `git pull` or `commit-tree`, or with
  the repository named from outside (`--git-dir`, `GIT_DIR`);
- a commit in a folder only the shell knows (`cd "$(mktemp -d)"`), and a command over 400,000 characters;
- the main session keeps its pass while it goes on; after 7 days with no new record it is asked again;
- an agent can call the skill and not follow it: the benchmark and the review measure that.

**What passes the merge gate.** `gh pr merge` inside a script, a Python call or a gh alias; `curl -X PUT
.../merge`; the GraphQL mutation; an API path with a query string; a local merge pushed to the base branch.
Only branch protection on the server stops these.

**House skills and ignored folders.** Names of other workflows stay out of this repository, in a local
file `~/.config/skills-repo/skill-gate.json` (or `$SKILLS_GATE_CONFIG`), by folder. Format:
`harness/skill-gate.example.json`. A house name counts only in its folder and only when the skill is installed
(`skills/<name>/SKILL.md` in the profile or in the `.claude` of the project); its author is not compared with
the core chain at the stop. `"ignore": true` turns the gates off for a folder, everything under it and the
worktrees of its repositories: no denial, no stop check, no merge refusal for a command that runs there, no
reminder for a session that starts there. Use it to install in steps.

**State.** One small append-only file per agent, `<state>/agents/<session>.<agent>.jsonl` (mode 600; same
state folder as the prompt log). It holds skill names, a risk code and the words edit, commit, denied,
gave_up, exit_block; never a path, a command or a text. A file with no new record for 7 days is deleted.

**Off.** `SKILLS_GATE=off` in the environment of the tool turns the gates off for a run. A broken event,
state or configuration lets the agent go on.

**When a gate is not checking.** It lets the call pass and shows `<hook>: not checked (<error>)` in the session.
Usual causes: a typo in `skill-gate.json` (check it with `python3 -m json.tool`), a state folder that cannot be
written, a full disk. A hook file that is not there is different: the command of the example exits 0 and shows
nothing, so a checkout of an older branch in the linked clone never stops the work, and never checks it either.

### Merge: `tools/merge-pr.py`

```bash
tools/merge-pr.py --repo OWNER/REPO --pr N [--subject TEXT] [--body TEXT | --body-file FILE] [--dry-run]
```

It reads the PR by the REST API and merges the checked sha only when:

1. the PR is open, not a draft, and the CI of the head is green;
2. the last review opens with the line `APROVADO`, has `Head: <40 hex>` equal to the current head, and
   nothing against it came later;
3. the reviewer is a local agent with its own transcript that called `review` or `secure-review`, cites
   this PR, whose last verdict on this head is `APROVADO` followed by its `Head:` line in the same text, and that
   is neither the author (no edit of a file of the PR, no commit of the PR) nor the main session that launched
   an author.

`--revisor-externo "<who and link>"` replaces rule 3 for a reviewer in the cloud, in another tool or
machine, or a person. `--ok-dono "<sentence and date>"` replaces rules 2 and 3. Each use is written to
`<state>/merge-exceptions.md` before the merge, for the owner to read. No exit covers a red CI. All agents
on a machine share one account, so this proves process, not identity: an agent that lies in an exit leaves
the lie in the log. Tools without these hooks (Codex and others) call the same command.

### Brief: `tools/brief.py`

`tools/brief.py --lane slow --risk R3 --task-file card.md` prints the brief of a subagent: the three fixed
lines, the author chain of the lane, no self-review, the closing fields. `--check FILE` rejects a brief
that misses one.

## Install

```bash
install/install.sh --tool claude-code --hooks --confirm   # links every hook into ~/.claude/hooks
```

Then merge `harness/settings.example.json` into `~/.claude/settings.json` by hand (the installer
never edits hook entries; with `--confirm` it only adds `skillOverrides["ship-local"]: "off"` when the key is missing). The skill gates find their folder by themselves: the
example uses `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks`, where the installer links them. To see the folder of a
profile, run `echo "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks"` in a shell of that profile. `guard.py` and
`prompt_log.py` keep `$HOME/.claude`: change it by hand for another profile. Leave out the entries you do not want. A blocked call shows its reason to the agent.
The links point into this clone: the branch checked out here is what every session runs.

## Test

```bash
python3 -I harness/tests/test_guard.py     # every block and pass case; the last line prints the counts
python3 -I harness/tests/test_prompt_log.py
for t in entry_gate exit_gate merge_gate skill_reminder shell_words; do python3 -I harness/tests/test_$t.py; done
python3 -I tools/test-merge-pr.py && python3 -I tools/test-brief.py
```

Source: https://code.claude.com/docs/en/hooks (PreToolUse, exit code 2), checked 2026-12-09. Skill gates (agent_id in PreToolUse,
permissionDecision, UserPromptExpansion, SubagentStart, SubagentStop), checked 2026-12-21, CLI 2.1.354.
