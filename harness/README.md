# Harness

Optional Claude Code hooks. `guard.py` stops an obvious slip before it runs; the prompt log and the skill
gates are below.

| Blocks | Example |
|---|---|
| `rm` recursive and forced on the root or the home folder | `rm -rf /`, `rm -fr ~` |
| Force push to `main` or `master` | `git push --force origin main`, `git push -f` on main |
| Reading a real `.env` file, an SSH private key, `~/.aws/credentials`, `~/.netrc` | `cat .env`, Read of `.env.local` |
| Printing every variable or a secret one | `printenv`, `env`, `echo $API_KEY` |
| A test or gate chained with a push or merge by `&&` or `;` | `npm test && git push`, `bash tools/verify.sh; gh pr merge 3` |
| A write to `.git/hooks`, `.git/config`, `config.worktree` or `.gitmodules` (Write, Edit, redirect, `tee`, `cp`, `sed -i`) | `echo x > .git/hooks/pre-commit` |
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

## Skill gates (optional)

A chain written in a brief is not followed: the real-work benchmark (`evals/REAL-WORK-BENCHMARK.md`)
measured it. The gates act on the first change, when the agent can still do the work in the right order.
No gate reads a transcript.

| Piece | Event | What it does |
|---|---|---|
| `skill_reminder.py` | UserPromptSubmit, SubagentStart | adds one text of at most 400 characters: which skill opens a task |
| `entry_gate.py` | PreToolUse on Skill, UserPromptExpansion | records each skill call of each agent |
| `entry_gate.py` | PreToolUse on Write, Edit, NotebookEdit, Bash | denies the first edit or commit (`git commit`, `merge`, `rebase`, `cherry-pick`, `revert`, `am`) inside a git repository until that agent called `deliver-task`, `fast-lane` or `ship-wave`; after 2 denied rounds it lets go and records `gave_up` |
| `exit_gate.py` | SubagentStop | an author (edited or committed in a repository) that skipped skills of its lane hears the list once, then stops |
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
never edits settings). The skill gates find their folder by themselves: the
example uses `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks`, where the installer links them. To see the folder of a
profile, run `echo "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/hooks"` in a shell of that profile. `guard.py` and
`prompt_log.py` keep `$HOME/.claude`: change it by hand for another profile. Leave out the entries you do not want. A blocked call shows its reason to the agent.
The links point into this clone: the branch checked out here is what every session runs.

## Test

```bash
python3 -I harness/tests/test_guard.py     # 41 block cases, 23 pass cases
python3 -I harness/tests/test_prompt_log.py
for t in entry_gate exit_gate merge_gate skill_reminder shell_words; do python3 -I harness/tests/test_$t.py; done
python3 -I tools/test-merge-pr.py && python3 -I tools/test-brief.py
```

Source: https://code.claude.com/docs/en/hooks (PreToolUse, exit code 2), checked 2026-12-09. Skill gates (agent_id in PreToolUse,
permissionDecision, UserPromptExpansion, SubagentStart, SubagentStop), checked 2026-12-21, CLI 2.1.354.
