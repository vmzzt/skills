---
name: decision-record
description: Writes an architecture decision record (MADR style) for a choice that is irreversible or expensive to undo, with context from real sources, the decision, the alternatives that actually appeared, consequences, the test that guards the new invariant, and how to reopen it; numbers it, indexes it and links it from the rules index. Gatilhos "registra essa decisão", "ADR", "por que decidimos", "decisão de arquitetura", "record this decision", "architecture decision", "why did we choose".
---

# decision-record

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A decision that is not written gets rediscussed. Each decision gets a file (MADR format), a number, a status and a
place in the index, so whoever reviews, implements or reopens it finds it in seconds.

## When it fits

Fits: schema or index (unique, sparse, composite), natural or idempotency key, contract between repos
(envelope, header, event), state machine, choice of dependency or external service, concurrency
strategy (lock, compare-and-set, version), security policy (what is encrypted, masked, kept), what
stays out of a version, any decision a teammate or the owner closed in conversation or review.

Does not fit: names, style, refactoring without behavior change, a bug fix with no choice between
alternatives. That goes in the PR. Test before writing one: hard to reverse, surprising without
context, and a real trade-off; all three, or no record. The project glossary (one canonical term per
concept, near words it must not be confused with, where it appears in code) is kept by the same
rules: `references/glossary.md`.

`deliver-task` calls this before G5 when the task has an irreversible choice; `spec-bdd` calls it when
the chosen approach locks something in.

## Step 0. Load the profile

`records.decisions` (folder of records and its index), `records.rules_index`. No folder in the
profile: ask once and propose adding it.

## Step 1. Gather before writing

- Search `INDEX.md` and the records for the subject first. A question about a past decision is answered from
  its record, with the link and no new file.
- Where the decision already appears: contract docs, repo docs, code comments, review threads, session
  notes. Cite each source (file:line or URL).
- Who decided and when, from the record itself, never from memory.
- Alternatives that were actually considered, as they appear in the sources. Never invent an
  alternative to fill the section; a short true section beats a long false one.
- What the decision locks: repos, collections or tables, env, deploy order.

## Step 2. Create and write

```
"$SKILLS_DIR/decision-record/scripts/new_record.sh" <records.decisions> "<short title in code vocabulary>" [--supersedes NNN]
```

It picks the next number, creates `ADR-NNN-<slug>.md` from the template, and appends the line to
`INDEX.md` of that folder. Fill the file:

the template of `references/template.md` (context, decision, alternatives considered, consequences, how to
reopen).

## Step 3. Link

1. `INDEX.md` line created by the script; check it reads: number, title, status, date, repos. The
   script leaves Repos blank: fill it in the file and in the index.
2. One line in `records.rules_index` under the right theme, pointing to the record.
3. With `--supersedes NNN`: the new record links the old one (`origin: supersedes ADR-NNN`); the old
   record stays in force. Only when the new record is accepted, run
   `"$SKILLS_DIR/decision-record/scripts/new_record.sh" <records.decisions> --accept <new>`: the new
   status becomes `accepted` and the old one `superseded by ADR-<new>`, in the files and `INDEX.md`; read the result.
   Exit 1 when the old record is no longer in force (another successor was accepted first): write a
   new proposal that supersedes the record in force, or reject this one.
4. Two files with one number (parallel branches): the script refuses the number. Keep the one merged first;
   give the other the next number in the file name, `adr:`, the heading and `INDEX.md`.
5. A decision listed inside a contract table: add "see ADR-NNN" next to it.

## Rules

- Status stays `proposed` until the owner or the team closes it; only then `accepted` (`--accept`), with
  who and when in `decided_by` and `date`. Meeting notes that record the agreement (file:line) close it:
  accept with the people and the date of those notes. A proposal never retires the record in force.
- After `--accept`, the new record says `supersedes ADR-NNN` and the old one `superseded by ADR-<new>`;
  read both files and `INDEX.md` to check the two links. The script keeps the creation date: write
  `decided_by` and `date` in the file, and the same date in `INDEX.md`.
- No secret, token, real customer data or personal data in the record; examples are synthetic.
- No em dash. Code vocabulary, not invented synonyms.
- Accepted records are not edited to change the decision; a new record supersedes them.

## Go

Record file exists with every section filled from sources, index line present, rules index linked,
status correct, guard test named or "no guard" sent to `tdd`.
