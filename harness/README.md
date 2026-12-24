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
It gives nothing back to the agent: after a compaction, that is the job of the next hook. It never blocks and prints nothing; a prompt over 4000 characters is cut. It is a convenience,
not an audit log: a pattern list removes common secrets, not every secret.

## Original requests after a compaction (optional, SessionStart)

`original_requests.py` runs after a context compaction (source `compact`), re-reads the conversation on disk and adds to
the context what the owner asked, oldest first, each request with its time. It writes no copy of the text.

- Only a line that the file marks as written by the owner comes back, with or without a slash command: no scheduled run,
  automatic notice, compaction summary, tool result, output of a command the owner ran (`! cat page`), message of another agent, or
  request the owner rewound. A line with no mark (an older CLI, or `/plan <request>`), or with one the hook does not know, stays
  out, and the last line counts it. The prompt of a headless
  call (`claude -p`) counts as the owner's. The answers the owner picks in a question of the agent are tool results: they stay out.
- A request the owner interrupted (Esc) or whose tool call the owner refused comes back with that note. The text of a refusal does not come
  back: it is a tool result, and a tool can write the same words. A request rewound right before the compaction still comes back, because
  the tool runs this hook before it writes that the branch changed. So the introduction says that the summary wins about what was called off.
- What the owner pasted (`<pasted_content>`) comes back with its marks, and the introduction says it is data. A cut never takes the marks away.
- The file cannot tell the owner from a program that types in the terminal of the session, nor from who writes in the file itself. So a
  session that types in another opens the text with `[agent <name>]` (or `[agente <nome>]`): that text stays out, and the last line counts
  it. The mark only takes away. Words the owner adds after it in the same message stay out too, and a slash command cannot carry
  the mark. A long notice that the tool stored as pasted is seen; a pasted notice with words of the owner around it is a request.
- After `--fork-session` of a session that was already compacted, and in a Codex thread that inherits its start, the older requests are in
  another file. The hook does not read it, and the last line says that they are missing.
- It removes the secret shapes of `prompt_log.py`: common ones, not every secret. The word after "the token:" goes even
  in a sentence, but a word that forbids or limits (never, do not, only) stays. The hook writes no copy, but the tool stores in the
  conversation what the hook gives back.
- Up to 9,000 characters in Claude Code and 7,000 in Codex, so the tool does not cut it. The newest requests win, a long one
  is cut in the middle, and the last line says how many were left out.
- When the conversation does not open, the agent is told that the hook could not re-read it, and goes on.

In Codex, call the same file from a `SessionStart` hook with the matcher `^compact$`. That format was tested only with
made-up files, not in a live session. The format of the conversation file is not a stable interface in either tool: a new
mark shows as a line left out and counted, a new shape as "could not re-read".

## Skill gates (optional)

A chain written in a brief is not followed: the real-work benchmark (`evals/REAL-WORK-BENCHMARK.md`)
measured it. The gates act on the first change, when the agent can still do the work in the right order.
No gate reads a transcript, but for two questions of the ready card: did the owner write after it was asked, and did the last
request ask for a document with no format?

| Piece | Event | What it does |
|---|---|---|
| `skill_reminder.py` | UserPromptSubmit, SubagentStart | adds one text of at most 400 characters: which skill opens a task; nothing on an automatic notice (background task, message of another agent) |
| `entry_gate.py` | PreToolUse on Skill, UserPromptExpansion | records each skill call of each agent |
| `entry_gate.py` | PreToolUse on Write, Edit, NotebookEdit, Bash | denies the first edit or commit (`git commit`, `merge`, `rebase`, `cherry-pick`, `revert`, `am`) inside a git repository until that agent called `deliver-task`, `fast-lane` or `ship-wave`; after 2 denied rounds it lets go and records `gave_up` |
| `entry_gate.py` with `readiness.py`, off by default | PreToolUse on the same tools, on the ones that launch a subagent and on the ones that reach a person | the ready card (below): in doubt the agent does not do it, it asks |
| `entry_gate.py` with `steps.py`, off by default | PreToolUse on Bash, on Agent and SendMessage, and on the tools that write to a person | the skipped steps (below): publish without the chain, a text without a writing skill, a review round too many |
| `promise.py`, off by default | Stop, main session | an hour promised to a person (below): asked once when the register has none for it, or when it passed |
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
gave_up, exit_block, ready, asked, held, let_go, card, publish_asked, text_asked, draft_asked, round_asked, reviewed, verdict, with a time, the number of a reviewed pull
request, a hash of its repository (a guess of the name can be checked against it), the first 12 characters of its heads, a hash of a message that was held (a short one can be guessed from it), the names of the six fields, a document extension of the
configuration, `not checked` or the hash of a question or of the name of a decision; never a path, a command or a text, but for the line of a promise (below). A file with no new
record for 7 days is deleted.

**Off.** `SKILLS_GATE=off` in the environment of the tool turns the gates off for a run. A broken event,
state or configuration lets the agent go on.

**When a gate is not checking.** It lets the call pass and shows `<hook>: not checked (<error>)` in the session.
Usual causes: a typo in `skill-gate.json` (check it with `python3 -m json.tool`), a state folder that cannot be
written, a full disk. A hook file that is not there is different: the command of the example exits 0 and shows
nothing, so a checkout of an older branch in the linked clone never stops the work, and never checks it either.

### Ready card (off by default)

The agent that guesses the format, the size or the scope works for nothing. With the key on, a task needs a card
that `ready.py check` passes (skill `task-intake`; `ready.py --help` shows one): who reads the result, format, size,
what goes in, what stays out, how to know it is finished, each with where it came from.

Turn it on in `~/.config/skills-repo/skill-gate.json` with `{"ready": {"on": true}}`, also as the whole file. A list you leave out is the one of
`harness/skill-gate.example.json`. The matcher of the entry gate in your settings has to name the tools of the lists:
copy it from `harness/settings.example.json`. `"on": false`, or no block, turns only this part off.

| Needs a card | Key of the block |
|---|---|
| the first edit and the first commit after the entry skill, in a git repository | always |
| a call that launches a subagent; a type that only reads passes | `dispatch`, `read_only_agents` |
| a tool that reaches a person: a message or its draft, a page, a file. A tool whose name reads (`get`, `list`, `search`) passes, whatever the pattern | `deliver` |
| a new document, only while the last thing the owner asked for is for a person (a report, a spreadsheet, a document, a presentation, something to attach) and says no format: Write or Edit, a redirect or `tee`, a converter, code in a heredoc or in `-c`, a script the same line writes. The card has to name its extension | `documents` |

- **The card is read by the hook, not believed.** It takes the card of the `ready.py check` line, on the command line or in a
  saved file, and applies the rules of `ready.py`. One behind a pipe or a shell variable is refused, with the reason.
- **A question does not open the gate** and is not released after 2 rounds. A new card does, when each point asked has the
  origin `answer` and the owner wrote after the question: a prompt, one typed while the agent worked, or the answer of the
  question tool. A tool result, an automatic notice, the summary of a compaction and a message of another session do not
  count. To check the open card again asks nothing new; another request or other options make a new question, and so does the
  same open card after it passed once: the owner writes again. For a subagent, the message is of who launched it.
  A transcript that does not open is accepted, and the record says `not checked`.
- A value found somewhere else after asking is refused, and so is an answer to a question nobody asked.
- **A document that goes out needs its extension in the format of the card**: a card that says three lines of text sends
  no `.docx`. A default nobody confirmed, a house standard and a memory do not count.
- No card at all: after 2 denied rounds the call goes and `let_go` is recorded, as in the entry gate. A round is one answer
  of the agent: the calls it makes in parallel count once. In a session that calls no entry skill, `let_go` lasts.
- Each entry skill starts a task and needs a new card. A session that calls no entry skill keeps its last card, so a second
  message goes with the card of the first; a document still has to be in its format.
- A subagent is covered by the main session, which needed a card or was let go to launch it, until it has a question of its own.
- The matrix, the brief and the card itself (`.agent/`, `<task>-brief.md`, `<task>-card.json`) are written before it passes.
- **The doubt about a document is born in the request, not in the command.** The hook reads the last message of the owner in the
  transcript of the main session, for its subagents too. No such request, or no transcript: it says nothing. `ready.py` refuses a
  card with a document the request does not name, or whose format is only "the file" or "the report".
- **Only the literal name of a file that is not there yet counts.** A pattern, a variable, an f-string or a sentence does not, nor
  a file in a folder of tests, fixtures, logs or metrics, in a temporary folder, or ignored by git.
- What passes with no card: a script written in one call and run in another, a script that was there before and does not get the
  name on the command line, a name built in pieces, `cp`, `mv` or a download, an office converter to PDF (how an agent looks at
  the pages), a message sent by a Bash command, and a text in the chat.
- Cost of the hook, in CPU time per call (median of 21 runs, Linux): 18 to 21 ms off, 18 to 20 ms before this part, 20 to
  24 ms on. Python alone takes 10 ms.

### Skipped steps (off by default)

The gates above stop an agent that opens no lane. The steps below stop what real sessions skip after it. Measured on two
days of work: the main session skipped the finish line in 18 of the 19 slow-lane tasks it published, against 3 of 22 for subagents,
which `exit_gate.py` asks; 57 of 91 messages to people went out more than 4 hours after a writing skill, or with none; 7 of 51 pull
requests got a fourth review round, and `review` has two and a confirmation.

| Switch | Asks | When | Lets go |
|---|---|---|---|
| `publish` | which skills of its lane the main session, or a subagent of the task, did not call | at `git push` or `gh pr create`, when the task changed a repository | after 1 answer, once per task |
| `text` | a writing skill (`text_skills`) of the last 4 hours | at a tool of `text_tools`: a message to a person or its draft | after 2 refusals, until the 4 hours end |
| `draft` | the limits of the house for that tool (`draft_limits`) | at a message to a person whose text is outside them | when the same text comes again; after 4 refusals in 10 minutes |
| `rounds` | a line `Round reason: <why>` | at a message to an agent that asks for the review of a new head of a pull request with 3 reviewed heads | after 2 refusals |

Turn each one on in `~/.config/skills-repo/skill-gate.json`: `{"steps": {"publish": true, "text": true, "rounds": true}}`. A list you
leave out is the one of `harness/skill-gate.example.json`. `rounds` needs `SendMessage` in the matcher of the entry gate: copy it from
`harness/settings.example.json`.

- **`publish`** compares with the author chain of `tools/skill-adherence.py`, as the stop of a subagent does. The risk comes from the
  arguments of the entry skill; without one the smallest chain (R0) is asked. A skill called in the last 4 hours counts for the next task, and
  a card that `ready.py check` passes counts as `task-intake`, with the ready card on or off. A dry run, the removal of a branch, a task that changed nothing, a review round and a house entry
  skill pass.
- **`draft`** measures only what the house wrote. No limit is on by itself, and none is in this repository:

  ```json
  {"steps": {"draft": true, "draft_limits": [
    {"tools": ["mcp__*chat*"], "max_chars": 600, "max_lines": 8, "no_format": ["heading", "table"], "forbidden": ["synergy"]}]}}
  ```

  The first line whose `tools` names the tool counts, and only a tool that is also in `text_tools` is measured. Formats: `dash`, `heading`, `table`, `list`, `bold`, `code`, `emoji`. A forbidden word is whole and
  in any case. Counted on 396 real drafts: the median has 471 characters, 168 pass 600, 168 have a list and 61 have bold. So a limit copied from
  somewhere else stops half of the messages: count yours first. A sign inside code is no
  format. The fields `message`, `text`, `body`, `content` and `comment` are measured, each alone; the HTML of a mail only when it has no plain text, and without its tags. A
  subject, nested blocks and a text written by a Bash command are not. The 4 refusals are of the whole session: after them the next messages go
  unmeasured until 10 minutes pass.
- **`rounds`** counts the heads whose verdict (`Head: <40 hex>`) an agent posted with `gh pr review` or `gh api .../reviews` on this
  machine. It asks GitHub nothing. The head it asks for is the end of a range or the hash after the word
  "head", so a base or a merge commit named in another way counts for nothing ("the head of main <sha>" is still read as one). A message that names two pull requests, a head already reviewed or no full head passes.
- Replayed on the 37,800 real calls of the two days: `publish` asked 14 times, each with a step that was missing; `rounds` held 5 of 975
  messages to agents, all of them a fourth round or later, and 3 more like them passed unseen; `text` asked in 6 stretches of 4 hours.
- Cost, in CPU time per call (median of 21 runs, Linux): 19 to 23 ms off, as before this part; 22 ms on for most commands, 25 to 29 ms on for a push, a
  message and a dispatch.
- A verdict counts when the command is about to run, so one that then fails counts too.
- Not seen: a session that got past the entry gate with no entry skill (it has no lane to compare), a push inside a script or in a folder only the shell knows,
  `gh -R OWNER/REPO pr create`, a message sent by a Bash command, a verdict posted on another machine or in a file the
  hook cannot open. An agent can call the skill and not follow it.

### An hour promised to a person (off by default)

An agent says "I will send it by 18:00", works on, and the hour passes with no word. `promise.py` keeps the hour and wakes the session:

```bash
python3 -I harness/promise.py add "the report" --by 18:00   # prints the command that waits
python3 -I harness/promise.py wait 1                        # in the background: it ends 10 minutes before
python3 -I harness/promise.py done 1                        # or: move 1 --by 19:00
```

The end of a background command is what wakes a session, idle or not. It says what was promised and what to do: tell the person, even
when it is only that it is late.

With `{"steps": {"promise": true}}` and the `Stop` hook of `harness/settings.example.json`, the end of an answer of the main session is held once:

- when it promises an hour in the first person ("I'll send it by 18:00", "te aviso até 18h") within the next 12 hours, and the register has
  none within 5 minutes of it;
- when an open promise has passed.

A quote, code, a table, a question and a subagent hold nothing. The first person is read by a list of verbs: most hours of another thing pass, and
one that is held by mistake is asked once. Counted on 9,903 real final answers: 48 would be held.
How many of the 48 are no promise was not read. The session that ends takes its background commands with it: then only the next answer of the same
session asks about the hour that passed. The register keeps the text of the promise: one line of at most 120 characters, common secret shapes out,
mode 600. It goes after 7 days with no new record, when another agent starts: a promise for later than that needs another reminder. The hook
reads the register, not the wait: a promise whose wait never ran is asked only when it passed. The state of the other gates holds no text. An hour with am or pm is not read.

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

`tools/brief.py --lane slow --risk R3 --card card.json --task-file task.md` prints the brief of a subagent: the three
fixed lines, the author chain of the lane, no self-review, the six fields of the ready card, the closing fields.
A card with an open question makes no brief. `--check FILE` rejects a brief that misses one of these. While the ready card
is off, `--card` is optional and a brief without the six fields passes the check, both with a warning.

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
python3 -I harness/tests/test_original_requests.py
for t in entry_gate steps exit_gate merge_gate skill_reminder shell_words promise; do python3 -I harness/tests/test_$t.py; done
python3 -I tools/test-merge-pr.py && python3 -I tools/test-brief.py
```

Source: https://code.claude.com/docs/en/hooks (PreToolUse, exit code 2), checked 2026-12-09. Skill gates (agent_id in PreToolUse,
permissionDecision, UserPromptExpansion, SubagentStart, SubagentStop), checked 2026-12-21, CLI 2.1.354. Matcher rules and the
name of the tool that launches a subagent (`Agent`), checked 2026-12-22 in a session of CLI 2.1.355. SessionStart after a
compaction, checked 2026-12-23 in a session of CLI 2.1.357; for Codex, https://developers.openai.com/codex/hooks, read the same day.
