# Tools: work-communication

Text is checked by Vale (prose rules) and, for documentation, markdownlint and lychee (links). The
house rules (short sentences, active voice, no em dash, no AI mark) live in a Vale style of the
project. No in-house text checker.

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

A minimal `.vale.ini` at the root of the repository:

```ini
StylesPath = styles
MinAlertLevel = suggestion
Packages = Microsoft, write-good

[*.md]
BasedOnStyles = Vale, Microsoft, write-good
```

Then `vale sync` downloads the packages. House rules go in `styles/House/` as Vale rules (for example
an `existence` rule with the token of the em dash, a `substitution` rule for AI tells).

## Fast lane (local, seconds)

```bash
vale <file.md>                     # a PR body, a message or a changed document
```

## Slow lane (CI gate for docs)

```bash
vale docs/ README.md
markdownlint-cli2 "**/*.md" "#node_modules"
lychee --offline docs/ README.md     # --offline checks only local links; drop it for external ones
```

## Reading the result

- Vale prints file:line:col, severity (error, warning, suggestion) and the rule. Exit 1 on an error.
- lychee lists each broken link with its status; exit 2 when any link fails.

## Only a human decides

- Tone and what the reader needs to hear first.
- Adding a word to the accepted vocabulary of the style.

## Sources (checked 2026-12-09)

- https://vale.sh/docs/
- https://github.com/DavidAnson/markdownlint-cli2
- https://github.com/lycheeverse/lychee
- https://www.asd-ste100.org/
