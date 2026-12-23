---
name: clear-writing
description: >-
  Makes technical text clear and short with house rules adapted from ASD-STE100 and Smart Brevity:
  result first, one idea per sentence, short active sentences, one term per concept, measured numbers, no em dash, no marks of machine text; Vale measures it. Shortens or checks text
  already written, even an e-mail, and writes docs (README, runbook). The tone of a message toward a person
  (dry, rude) is work-communication. Gatilhos "deixa mais claro", "simplifica esse texto", "enxuga",
  "revisa a escrita", "tira a cara de IA", "ASD-STE100", "make this clearer", "tighten this text",
  "sounds like AI".
---

# clear-writing

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A reader at work gives a text about ten seconds. If the first sentence does not carry the point,
the reader loses it. This skill turns any technical text into text a tired reader, or a reader in a
second language, understands on the first pass. The rules are our own wording of two public methods.
One is a controlled technical language from aircraft maintenance (ASD-STE100). The other is a
newsroom method for short messages (Smart Brevity). Sources: `references/sources.md`; this skill
copies text from neither.

Boundaries:

- The shape and the tone of a work message belong to `work-communication` (PR, card, review comment,
  time log, status, e-mail, chat, bad news, request). It runs this skill as its last step.
- The sections of a decision record belong to `decision-record`; those of an alert runbook to
  `observability`.
- This skill owns the sentences inside all of them.

## Step 0. Load the profile

Read `communication.language` (per channel), `communication.terms` (file of fixed terms, one canonical
word per concept) and `communication.max_sentence_words` of the profile. Absent: language of the
request, the project glossary as terms when one exists, defaults below.

## Step 1. Name the reader and the one point

Write two lines before the text, for yourself. They never go out: the text you deliver starts with
its own title or first sentence, never with the Reader and Point lines.

- Reader: who reads it and what they already know ("QA analyst, knows the app, not the code").
- Point: the one sentence the reader must keep, and the action you want from them, if any.

No point in one sentence: you are not ready to write. Find the fact first.

## Step 2. Order: result first

Every message, section and paragraph follows the same order:

1. The point. What happened, what changed, or what you need. One sentence, with the number.
2. Why it matters, only when the reader cannot see it: the effect on them, in one sentence.
3. Details, in a short list the reader may skip.
4. Go deeper, optional: a link to the PR, the doc, the log. Never pasted in full.

Before and after pairs in English and Portuguese: `references/rules.md`.

## Step 3. Sentences

| Rule | Limit | Rule name in the house Vale style |
|---|---|---|
| One idea per sentence: one action or one fact | at most 2 joiners ("and", "but", "because", "e", "mas", "porque") | `many-ideas` |
| Short sentence | 20 words in a step, 25 in a description (profile may change) | `long-sentence` (above 25; count the 20 of a step by reading) |
| Active voice: the one who acts is the subject | passive only when the actor is unknown and does not matter | `passive` |
| A step is an order: imperative verb first, one action per step | numbered list for steps that run in order | (review by reading) |
| Present tense for what is true now; past only for what happened | no "will be done" for a fact of today | (review by reading) |
| No em dash and no " - " as a pause | a period, a comma or a colon | `dash` |
| No AI marks | no "Co-Authored-By", no "Generated with" | `ai-mark` |
| Full link | a PR, card or build is cited by its full URL, never "PR #31" alone | `bare-ref` |

Split a long sentence where a new subject or a new verb starts. Put a condition first ("If the
build fails, run X."), never in the middle.

## Step 4. Words

One term per concept, the word the code uses (`communication.terms`; synonym is `term-drift`); one
meaning per word; a number, name or date instead of a vague word (`vague-word`); measured before and
after instead of an adjective (`no-measure`); no hedge (`hedge`); verbs, not nouns made from verbs;
plain words; code names in backticks; no marks of machine text (`ai-tell`, full list in
`references/ai-tells.md`). Pairs and examples in English and Portuguese: `references/rules.md`.

## Step 5. Layout

One topic per paragraph (at most 3 sentences in a message, 5 in a document); numbered lists for
ordered steps, bullets otherwise, never a list of one; a table only to compare items, at most 5
columns; bold on at most one phrase per paragraph; no headings in a message to a person; headings
that say the content in a document (`references/rules.md`).

## Step 6. Documentation

One document type per page (tutorial, how-to, reference, explanation); the first screen says what it
is and gives the first command; every command ready to copy with its expected output; what ages
carries a date or version. How-to and runbook: the title names the task, steps start right after the
prerequisites (no overview or context paragraph before them), one imperative action each, a warning line with the way back before any step that
changes production data, and an end that says how to confirm. Docs are code: lychee and
markdownlint-cli2 exit 0 before the PR; a `<!-- doc-test -->` example runs in CI as written. Detail:
`references/docs.md`.

## Step 7. Check and cut

1. Run Vale with the house style on the draft, English or Portuguese:
   `vale --config "$SKILLS_DIR/clear-writing/templates/vale/vale.ini" draft.md` (a project that has the
   style in its own `.vale.ini`: `vale draft.md`; `references/tools.md`). The shared config has no
   `term-drift` and keeps 25 words: with `communication.terms` or `max_sentence_words` in the profile, use
   the project copy, or check both by reading and say so. No Vale on the machine: run
   `"$SKILLS_DIR/clear-writing/scripts/text_check.py" draft.md` (same rule names, English and Portuguese; with
   Vale present it runs Vale, with `--max-sentence-words` and `--terms` (profile values, either terms format) written into
   a temporary copy of the style, and adds `long-paragraph`, `unexplained-acronym` and `--forbid`; a file Vale does not read
   is measured by the script). Exit 0 says no error, not no finding: read the warnings too. Fix every finding, or keep it with a one-line reason you can show (a
   passive where the actor is unknown, a quoted error message). A run that did not name the `House`
   style is "house style not run", never "Vale passed". Say which measure ran: Vale or `text_check.py`. A chat or status message
   also respects the line cap of the profile.
2. Read the first sentence alone. Does it carry the point? If not, move the point up.
3. Cut: remove every sentence the reader can lose without losing the point or the action. A second
   pass usually removes a third of the words.
4. Read it as the reader of Step 1. A term they do not know gets one short definition or goes out.
5. Read the marks of `references/ai-tells.md` that a linter cannot see: a diff told line by line,
   the story of the investigation, a reflex list of three adjectives, a repeat of the last message.
6. Text still reads like a chatbot after Vale and the marks above: run `references/rewrite-pass.md`
   (mark, rewrite with the facts fixed, check against the original, read aloud). A separate
   `humanizer` skill (optional helper, pinned in `THIRD_PARTY.md`), if installed next to the core, may do the same pass; its output is checked
   against the original the same way.

## Rules

- Keep the meaning. Never drop a fact, a number, a risk or an exception to make the text shorter.
- Security warnings, irreversible steps and decisions the reader must take stay explicit, even when
  they make the text longer.
- Quoted errors, commands, code and identifiers stay exact; the rules apply to the prose around them.
- The language of the text follows the profile or the request; the rules hold in both English and
  Portuguese (`references/rules.md` has pairs in both).

## Never

- Open with context, greetings, or a story before the point.
- Use a synonym for variety; in technical text a new word means a new thing.
- Add adjectives that carry no measure ("robust", "seamless", "excelente", "incrível").
- Write like a school essay: formal padding, a slogan line, a recap of the paragraph above.
- Copy text from the ASD-STE100 specification or from the books; the rules here are our own words.

## Go

The first sentence of the draft carries the point. Vale shows no error, or every remaining finding
has a written reason. The text keeps no mark of `references/ai-tells.md`. The cut removed
no fact, number, risk or exception.
