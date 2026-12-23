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

## Step 0. For whom, in what format, then the profile and the mode

One line before anything: `ready.py check <card.json>` of `task-intake` with who reads the report, its format
and size, what is in, what is out, and how we know it is done. Exit 0 go; exit 3 print the one question it
returns and wait; exit 2 fix the card. Without `ready.py` installed, say so, fill the six fields with what the request already says, write them in the first message, and ask at most one question: the one that changes the result. Default: a short answer in the channel of the request; a document, PDF or sheet only
when the person asked or the reader receives it that way. In doubt, ask that closed question first. The report file of Steps 1 and 5 is the record; what the person reads in the channel is the short answer.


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

Copy the text of the answers, the recommendation and the option and gap tables to `<slug>-answers.md` in the
same folder, without headings, evidence pointers or confidence lines; that file is the text to check. A
different agent (role `standard`) receives only the report and the evidence, never your reasoning, and fills
the claim table of `references/verify-text.md` for it. Then
`"$SKILLS_DIR/study/scripts/check_claims.py" <claims.md> --text <slug>-answers.md` must exit 0: a claim not
supported is proven or removed, in both files.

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
every row is `SUPPORTED`, every sentence of the text is a row or is listed under `## Not claims`, every
data row of its tables is under `## Table rows checked` with its evidence (a table with a source column is
different: the source is a place someone opens, in the row, and the claims file says `Table rows verified: N of N SUPPORTED`; `references/verify-text.md`), and the text has no em dash
and no forbidden word. Otherwise return the table and a corrected text where each failing sentence is rewritten with the true value or removed. A
forbidden status word becomes a status the profile allows; a person named becomes the role. The
author publishes; this mode never posts.

### Step 4. Second pass, for text that leaves the company or carries high risk

A text for a customer, a public post, a proposal or a high-risk claim gets a second pass after the
author applies the fixes. A different verifier (never the first one, never the author) extracts the
claims again from the corrected text, builds a new table with the new `Text sha256`, and checks two
things: every correction landed as written, and no correction brought in a new unsupported claim. The
first table is not reused: a fixed sentence is a new sentence. Internal text at low risk stops after
Step 3.

### Step 5. The author's opinion is not yours to fix

The verifier checks facts, never conclusions, tone or style. An opinion or a recommendation stays
untouched and goes under `## Not claims`. When a checked fact removes the ground of a conclusion
(the number the recommendation stands on is wrong), do not rewrite the conclusion: list it in a
section `Confirm before rewriting` with the fact, its evidence and the sentence it undermines, and
wait for the author. Fixes that leave the conclusion standing (a wrong date, a name, a count) go in
the corrected text.

## Never

- Change any file of the project, any record outside `records.studies`, or any external system.
- State a fact without its stamp, or keep a claim the cold check could not support.
- Let the author of a text be its verifier, or the first verifier run the second pass.
- Rewrite an opinion or a conclusion; a fact that breaks one goes to the author.
- Turn a study into code in the same session without a task.
