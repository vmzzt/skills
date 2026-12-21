# Harness

Optional Claude Code hooks. `guard.py` stops an obvious slip before it runs (the other hooks: prompt
log and skill adherence, below):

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

## Skill adherence (optional): entry, exit and merge

Skills only help when agents run them. The real-work benchmark (`evals/REAL-WORK-BENCHMARK.md`) found the
slow-lane chain run in about one task of ten, and a chain listed in the brief did not change that. These
hooks enforce the chain instead of describing it. The chain comes from `chain_for` of
`tools/skill-adherence.py`, the one source of truth; the hooks find it through their real path, so they
work when linked into `~/.claude/hooks`.

| Piece | Event | What it does | Example |
|---|---|---|---|
| `entry_hook.py` | UserPromptSubmit, SubagentStart | Adds one line (under 400 characters): the first action of a new task is its entry skill (deliver-task, fast-lane when small, study when read-only) by the Skill tool; and the seat id of the transcript | prompt "fix the login bug": the agent reads "Skills: first action of a new task: invoke its entry skill ..." and `seat: 4feb06dcaa91` |
| `exit_hook.py` | Stop, SubagentStop | Scores the closing transcript from its entry skill on; blocks the stop (`{"decision": "block", "reason": ...}`) with the exact list of missing author skills and gates | a subagent that ran deliver-task, wrote code and stops: "Missing: task-intake, finish-line, impact-map, ..., red test first ... Block 1 of 2" |
| `guard.py` (merge section) | PreToolUse (Bash) | Refuses `gh pr merge` without an approved GitHub review or an `APROVADO` comment whose `seat:` line resolves to a reviewer transcript that invoked review and did not open the PR | `gh pr merge 12 --squash` on a PR with no review: exit 2, "merge without an independent review of PR #12" |
| `tools/brief.py` | by hand | Prints the subagent brief: the 3 fixed lines, `Lane:`, `Chain:` (author part), "Do not review your own work", the closing fields with `Skills used:`; `--check FILE` rejects a brief that misses one | `tools/brief.py --lane slow --risk R3 --task-file card.md` |
| `tools/pre-merge-adherence.sh` | by hand (Codex and other tools without these hooks) | The merge seat check plus the PR body claim (`Lane:` and a `Skills used:` line covering the author chain) | `tools/pre-merge-adherence.sh 12` before every merge |

What the exit hook asks of the author, by lane (lane from the entry skill invoked last: deliver-task slow,
fast-lane fast, ship-wave wave, study study; review or secure-review alone is a reviewer):

- every skill of the chain except the review seats: `review` and `secure-review` are another agent's,
  enforced at merge, never at the author's stop;
- `ship` only when the transcript opened a PR; the red and verify gates only when files were written
  (the agent's memory, temp and scratch folders do not count); proof (`finish-line`) always;
- slow lane: the risk, read from the last `Risk: Rn` (or `risk Rn`) of the agent or of its brief; none is
  a missing item;
- a subagent: a final report with `Skills used:` that names no skill it never invoked;
- files written with no entry skill, or in a study, miss the entry skill of a change.

A main session is checked when a turn closes the task (its last message has `Skills used:`, or a PR was
opened) or when it writes files with no entry skill. A turn that asks the owner a question passes.

Limits that keep it from trapping an agent:

- after 2 blocks on the same item the item stops blocking and the stop is recorded `gave_up`
  (Claude Code also caps stop-hook continuations at 8 in a row);
- escape: the block message carries a token (`skills-exc:<10 hex>`); a line with that token, the item and
  the reason in the exceptions queue (`$SKILLS_EXCEPTIONS_FILE`) lets the stop through as `exception`;
- any error (bad event, missing transcript) lets the stop through as `error`.

Every outcome is a JSON line in `<state>/adherence.jsonl` (same state folder as the prompt log): lane,
risk, outcome, missing items, seat; never transcript text. `harness/exit_hook.py --report` counts
outcomes and missing items.

The review comment contract: the first word is `APROVADO`, and a line `seat: <12 hex>` holds the seat the
entry hook gave the reviewer (sha256 of `<session id>/<agent id>`). The guard finds the transcript with
that seat under `$SKILLS_TRANSCRIPTS_DIR` (default `$CLAUDE_CONFIG_DIR/projects`, else
`~/.claude/projects`; several folders separated by `:`), and checks it invoked `review` or `secure-review`
and did not open the PR. When gh cannot read the PR the merge is refused; check by hand with
`harness/guard.py --check-merge <PR> [-R OWNER/REPO]`.

Environment: `SKILLS_STATE_DIR`, `SKILLS_EXCEPTIONS_FILE`, `SKILLS_TRANSCRIPTS_DIR`, `SKILLS_GH` (the gh
command), `SKILLS_SHIP_BY_HAND=1` (an opened PR fills the ship slot, for a tool whose built-in command
shadows the core `ship`).

## Install

```bash
install/install.sh --tool claude-code --hooks --confirm   # links guard.py, prompt_log.py, entry_hook.py, exit_hook.py into ~/.claude/hooks
```

Then merge `harness/settings.example.json` into `~/.claude/settings.json` by hand (the installer
never edits settings). A blocked call exits 2 and Claude Code shows the reason to the agent.

Skill adherence hooks, step by step (the owner or the conductor installs, after review):

1. Link the hooks: the command above (the links point back into this repository; `tools/` must stay next
   to `harness/`).
2. Set the environment in the `env` block of `settings.json`: `SKILLS_EXCEPTIONS_FILE` (the exceptions
   queue), and `SKILLS_TRANSCRIPTS_DIR` when the transcripts are not under `~/.claude/projects`.
3. Merge the `UserPromptSubmit`, `SubagentStart`, `Stop`, `SubagentStop` and `PreToolUse` entries of
   `harness/settings.example.json` (the guard timeout is 20 s because a merge asks gh).
4. Prove it in a throwaway session: a prompt shows the entry line; a subagent that writes a file with no
   entry skill is blocked once; `harness/exit_hook.py --report` shows the block.
5. For Codex and other tools without these hooks, the plan runs `tools/pre-merge-adherence.sh <PR>`
   before every merge and merges only on exit 0.

Rollback: remove the entries from `settings.json`; nothing else changes.

## Test

```bash
python3 -I harness/tests/test_guard.py     # 41 block cases, 22 pass cases
python3 -I harness/tests/test_prompt_log.py
python3 -I harness/tests/test_entry_hook.py
python3 -I harness/tests/test_exit_hook.py
python3 -I harness/tests/test_merge_gate.py
python3 -I harness/tests/test_pre_merge.py
python3 -I tools/test-brief.py
```

Source: https://code.claude.com/docs/en/hooks (PreToolUse, exit code 2), checked 2026-12-09; UserPromptSubmit
and SubagentStart `additionalContext`, Stop and SubagentStop input and `decision: block`, checked 2026-12-21.
