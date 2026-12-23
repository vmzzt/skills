# Tools: clear-writing

Text is checked by Vale (prose rules) and, for documentation, markdownlint and lychee (links). The
house rules (short sentences, active voice, no em dash, no AI mark) are the Vale style `House`, in
`clear-writing/templates/vale/`. Without Vale, `clear-writing/scripts/text_check.py` measures the same rules.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Prose rules (sentence length, passive voice, banned words, em dash) | Vale | v3.30.0 |
| Markdown structure (headings, code fence language) | markdownlint-cli2 | current release |
| Broken links | lychee | v0.24.2 |

## Install

```bash
brew install vale lychee
npm install -g markdownlint-cli2
```

The house style runs with no setup in the project (fast lane below). To gate the docs of a project, copy it:

```bash
mkdir -p styles && cp -r "$SKILLS_DIR/clear-writing/templates/vale/House" styles/
```

with a `.vale.ini` at the root of the repository:

```ini
StylesPath = styles
MinAlertLevel = suggestion

[*.md]
BasedOnStyles = House
```

- The style holds English and Portuguese together. Never add `Vale` to `BasedOnStyles` for a Portuguese
  text: its spelling rule has an English dictionary and fails every line. An English-only project may add
  `Packages = Microsoft, write-good`, list both after `House`, and run `vale sync`.
- Without the `House` folder the house rules do not run: the text is "house style not run", never "Vale passed".
- `communication.max_sentence_words` of the profile goes in `max` of `long-sentence.yml` of the copy.
- `communication.terms` of the profile becomes `styles/House/term-drift.yml`, one line per synonym:

```yaml
extends: substitution
message: "term-drift: use '%s' instead of '%s'"
level: error
ignorecase: true
swap:
  ticket: card
```

## No Vale installed

```bash
"$SKILLS_DIR/clear-writing/scripts/text_check.py" <file.md> [--max-sentence-words N] [--terms terms.yml] [--forbid word]
```

The script measures the house rules with the same names (`House.dash`, `House.long-sentence`, ...) and adds
`long-paragraph`, `unexplained-acronym` and `forbidden-word`. Exit 1 on an error, 0 with warnings only, 2 on
bad input. With Vale on the PATH it runs Vale and adds only its own three rules. It is a pattern measure: a warning
is a question for the author, not a verdict.

## Fast lane (local, seconds)

```bash
vale --config "$SKILLS_DIR/clear-writing/templates/vale/vale.ini" <file.md>   # a PR body, a message, a document
```

## Slow lane (CI gate for docs)

```bash
vale docs/ README.md
markdownlint-cli2 "**/*.md" "#node_modules"
lychee --offline --include-fragments docs/ README.md   # local links and #anchors; without --offline, external ones too
```

## Reading the result

- Vale prints file:line:col, severity (error, warning) and the rule (`House.dash`). Exit 1 on an error, 0 with
  warnings only, 2 when the config or a rule did not load (nothing was checked).
- lychee lists each broken link with its status; exit 2 when any link fails.

## Only a human decides

- Tone and what the reader needs to hear first.
- Adding a word to the accepted vocabulary of the style.

## Sources (checked 2026-12-09)

- https://vale.sh/docs/
- https://github.com/DavidAnson/markdownlint-cli2
- https://github.com/lycheeverse/lychee
- https://www.asd-ste100.org/
