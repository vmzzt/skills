---
name: study
description: >-
  Read-only investigation whose deliverable is a report, in two modes. study: feasibility, options with
  trade-offs, gap matrix. verify-text: check each sentence of a card comment, PR description, doc or
  message against its sources before it goes out. Every claim carries file:line, output or link; no
  code, no write. Not for where a rule lives (impact-map), nor whether a review finding is real
  (secure-review). Gatilhos "só estudo", "viabilidade", "matriz de lacunas", "confere esse texto",
  "verifica o comentário do card", "read-only study", "feasibility", "fact-check this PR description".
---

# study

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Two kinds of work recur without a code change: studying a question, and checking a text before it
reaches people. Both produce a document, both live or die by evidence, and both are read-only. A study
that turns into code becomes a task through `task-intake`; a text that fails the check goes back to its
author with the table.

Boundary: "where is the rule of X" or "what breaks if I change Y" is `impact-map`; a review of a spec,
plan or process document by cold readers is `review` (document mode); a bug with a cause to find is
`debugging`.

## Step 0. Load the profile and pick the mode

Read `records.studies` (default `.agent/studies/`), `limits.study_min` (default 120 min), the status
states, the words the profile forbids in published text, and who may be named in text that goes out.
Mode `study` when the request is a question; mode `verify-text` when the request is a text to check.

## Read-only rule (both modes)

Allowed: read files, search, `git log`, `git show`, `git blame`, read-only `gh` and tracker reads,
GET requests to non-production environments, running a test or a script that writes only to a
temporary folder. Never: commit, push, branch, install into a project, write to a tracker, a chat or a
database, any request that changes state in any environment. A step that needs a write stops and asks.

## Mode study

### Step 1. Frame

Write at the top of `<records.studies>/<slug>.md` (template in `references/study-template.md`):
the questions numbered `#1`, `#2`, ...; for each one the done criterion ("answered with evidence" or
"not answerable: what is missing"); the time box (the one the owner gives in the request wins over
the profile default; state the number); what is out of the study. A question that cannot be
checked ("is this good?") is rewritten into one that can ("does it meet budget X on route Y?").

### Step 2. Collect evidence

Role `mechanical` collects, one question per subagent when they are independent. Each fact is a row
`claim | evidence | stamp`: evidence is `path:line` at a commit SHA, a command with its exit code and
the decisive output line, or a URL with the date read. A fact with no stamp is not used.

### Step 3. Synthesize

Role `strong`, by the conductor. For each question: the answer in up to 3 sentences, the claim rows
that support it, and a confidence (high, medium, low) with the reason. Add when the request asks:

- **Options**: table `option | what it costs | what it risks | what it needs first`, with one
  recommendation and the fact that decides it.
- **Gap matrix**: table `expected | today | gap | evidence | effort range`. Every effort cell is a
  range with two numbers and a unit (`2 to 4 h`, `1 to 2 d`), never a single number, even for a small
  gap; below the table, one line says what would narrow the widest range.
- **Not checked**: every source you could not open and what it would change.

### Step 4. Cold check

A different agent (role `standard`) receives only the report and the evidence, never your reasoning,
and fills the claim table of `references/verify-text.md` for every sentence of the answers. Then
`"$SKILLS_DIR/study/scripts/check_claims.py" <claims.md> --text <report>` must exit 0: a claim not supported is proven or removed.

### Step 5. Deliver

The report file, plus at most 5 lines to the owner: the answers, the recommendation, the confidence,
the path. A next step that changes code is offered as a task for `task-intake`, never started here.

## Mode verify-text

The verifier never wrote the text. The author agent may not check its own text.

### Step 1. Inputs

The text (file), and its sources: the diff (`git diff <merge-base>..HEAD`), the matrix, the
finish-line ledger, the tracker card, the PR, the record the text cites.

### Step 2. Claim table

Split the text into sentences; every sentence that states a fact (a number, a state, a name, a date,
"tested", "fixed", "deployed", "no impact") is one row of the table in `references/verify-text.md`.
Each row gets one verdict:

Verdicts `SUPPORTED`, `CONTRADICTED` (cite the true value), `UNSUPPORTED`, `RULE` (breaks a profile rule; the rewrite is final text): definitions in `references/verify-text.md`.

"Tested" needs where and on which build; "fixed" needs the original symptom checked after the fix;
a number needs the command that produced it in this code state.

### Step 3. Check and return

Each row carries exactly one verdict. The claims file opens with `Text sha256:<12 hex>` from
`"$SKILLS_DIR/study/scripts/check_claims.py" --digest <text-file>`: the table verifies that exact text,
and any later edit makes it stale. Run `"$SKILLS_DIR/study/scripts/check_claims.py" <claims.md> --text <text-file>
[--forbid <word> ...]` and state its pass rule with it: exit 0 only when
every row is `SUPPORTED`, every sentence of the text is a row or is listed under `## Not claims`, and
the text has no em dash and no forbidden word. Otherwise return the table
and a corrected text where each failing sentence is rewritten with the true value or removed. A
forbidden status word becomes a status the profile allows; a person named becomes the role. The
author publishes; this mode never posts.

## Never

- Change any file of the project, any record outside `records.studies`, or any external system.
- State a fact without its stamp, or keep a claim the cold check could not support.
- Let the author of a text be its verifier.
- Turn a study into code in the same session without a task.
