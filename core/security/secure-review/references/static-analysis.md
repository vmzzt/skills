# Static analysis: running and reading it

## semgrep

```bash
# rules from the repo or pinned files; never --config auto (it sends metrics)
semgrep scan --metrics=off --config <rules-dir-or-file> --sarif --output out/semgrep.sarif <target>
# only changed files (-r: an empty list scans nothing, not the whole tree)
git diff -z --name-only --no-renames --diff-filter=AM <merge-base>...HEAD | xargs -0 -r semgrep scan --metrics=off --config <rules> --sarif --output out/semgrep-diff.sarif --
# taint mode rule skeleton
rules:
  - id: user-input-to-raw-query
    mode: taint
    pattern-sources: [{pattern: req.query.$X}, {pattern: req.body.$X}]
    pattern-sinks: [{pattern: $DB.query($SQL, ...)}]
    pattern-sanitizers: [{pattern: escapeIdentifier(...)}]
    message: untrusted input reaches a raw query
    severity: ERROR
    languages: [javascript, typescript]
```

Every rule kept in the repo has a test file with one true positive (`// ruleid:`) and one near miss
(`// ok:`), run by `semgrep --test`.

Modes: "important only" keeps security rules with medium or high confidence and impact; "run all"
keeps everything and is for audits, not for the pre-PR check.

## CodeQL

Only under its license; without one, the trade of `tools.md` "When a tool cannot run".

1. Build the database with the real build (compiled languages); `build-mode none` only as a last
   resort, labeled in the report as partial.
2. Quality before analysis: count source files the extractor saw vs files in the repo, read the
   extractor diagnostics. Big gap: fix the build, do not analyze.
3. Run explicit suite files, not bare pack names (a pack's default suite may filter queries silently).
4. Framework wrappers the queries do not know (custom request parsing, custom query builders) need
   source and sink models, or the data flow stops at the wrapper.
5. Zero results is a question: wrong language, wrong suite, missing models or a bad database.

## SARIF essentials

- A file has `runs[]`; each run has `tool.driver.rules[]` and `results[]`.
- A result has `ruleId`, `level`, `message.text`, `locations[].physicalLocation.artifactLocation.uri`
  and `region.startLine`, and often `partialFingerprints` or `fingerprints`.
- Paths differ between tools (absolute, relative, `file://`, `%SRCROOT%`): normalize to repo-relative
  before comparing.
- Line numbers move between commits: compare by fingerprint, else by rule plus file plus the
  trimmed source line, never by line number alone.
- Validate the file is SARIF 2.1.0 before processing; tools emit optional fields inconsistently.

semgrep `--baseline-commit` and the code scanning platform apply these rules.

## Triage vocabulary

| Verdict | Meaning | Record |
|---|---|---|
| true positive | gates passed | finding with scenario and test |
| false positive | a gate failed | one line: which gate and the guard at file:line |
| accepted risk | real but left on purpose | owner OK, tracker item, suppression with the reason next to it |

A suppression comment without the reason next to it is itself a finding.
