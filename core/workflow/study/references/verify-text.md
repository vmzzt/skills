# Claim table (verify-text, and the cold check of a study)

`scripts/check_claims.py` reads the first table whose header starts with `#` and has a `Verdict`
column, and the line `Text sha256:<12 hex>` that `check_claims.py --digest <text>` printed for the
text this table verified. Each row quotes one whole sentence of that text (a fragment covers nothing).

```markdown
Text sha256:1a2b3c4d5e6f

| # | Sentence | Verdict | Evidence | Correction |
|---|---|---|---|---|
| 1 | "The export now includes the tax column." | SUPPORTED | `src/export.ts:42` at a1b2c3d; test `export includes tax` exit 0 | |
| 2 | "Tested in staging." | UNSUPPORTED | no ledger entry for staging on this build | "Tested locally on build 812 (ledger round 3)." |
| 3 | "No impact on the mobile app." | CONTRADICTED | `mobile/api/report.ts:10` calls the changed route | "The mobile report screen calls this route; covered by scenario S4." |
| 4 | "Everything is done." | RULE | forbidden status word in the profile | "PR open; in QA after merge." |
```

## What counts as a claim

Any sentence that a reader could act on: a number, a state ("merged", "deployed", "in QA"), a scope
statement ("only X changed", "no impact on Y"), a proof statement ("tested", "fixed", "covered"), a
name of a file, route, flag, version or environment, a date.

Opinion and intent ("we suggest", "next step is") are not claims: list each one, quoted, under a
`## Not claims` heading below the table (`- "We suggest a second pass."`). Every sentence of the text
is a row or is listed there; a sentence in neither place fails the check.

## Evidence that counts

| Claim | Evidence |
|---|---|
| Code does X | `path:line` at the head SHA the text describes |
| Tested | where, on which build, the command or ledger round, exit code |
| Fixed | the original symptom checked after the fix, on the same environment |
| No impact on Y | the consumer search (`impact-map`) result for Y |
| A number | the command that produced it in this code state, with its output line |
| Deployed | the build of the target branch read to its conclusion, plus the smoke |

## Rule checks (verdict RULE)

- Status words the profile forbids (for example "done", "almost", "just missing").
- People: only the names the profile allows in that channel; otherwise the role.
- Customer data, secrets, internal addresses: removed.
- AI marks and em dash: removed.
- Language of the channel (the profile language for team text).

| Verdict | When |
|---|---|
| `SUPPORTED` | the evidence was opened and says the same; cite it |
| `CONTRADICTED` | the evidence says otherwise; cite it and write the true value |
| `UNSUPPORTED` | no evidence found in the sources |
| `RULE` | the sentence breaks a rule of the profile: forbidden status word, person or customer data, secret, AI mark, em dash, wrong language. The rewrite keeps the meaning and is final text, never a placeholder: a status word becomes one of the profile states written out, a name the profile does not allow becomes the role ("the on-call dev"), never a plain cut |
