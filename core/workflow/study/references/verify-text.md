# Claim table (verify-text, and the cold check of a study)

`scripts/check_claims.py` reads the first table whose header starts with `#` and has a `Verdict`
column, and the line `Text sha256:<12 hex>` that `check_claims.py --digest <text>` printed for the
text this table verified. Each row quotes one whole sentence of that text (a fragment covers nothing).
Write a pipe inside a cell as `\|`.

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
is a row or is listed there; a sentence in neither place fails the check. The script splits after every `.`,
`!` or `?` followed by a space: write an abbreviation such as `p. ex.` in full.

A table of the text that has a source column (`Source`, `Sources`, `Fonte`, `Fontes`, `Origem`, `Evidence`, `Evidência`,
bold or not) is a table of claims: each data row is one claim and carries its source in its own line. The verifier does
not list the rows. The claims file states one line, `Table rows verified: N of N SUPPORTED`, with N the claim rows the
script counts; a text that is only such a table needs no row of the claim table. Prose around it keeps its rows. A group
title or a total is no claim: list it under `## Not claims` as `- "<row>"`.

The source is a place someone opens: a link, a path with a file extension (`docs/hours.md:12`), a command in backticks
(even one word), a hash, or the number of a PR or an issue. A short path (`main.c`, `Makefile`, `src/app`) goes in
backticks too. The script checks the shape, never a word list.

| Source cell | Verdict |
|---|---|
| `uptime` | passes: a command in backticks |
| https://git.example.com/acme/api/pull/9 | passes: a link |
| a confirmar em 23/12/2026 | UNSUPPORTED: a date is not a place |
| n.a. | UNSUPPORTED: an abbreviation is not a file |

Any other table of the text: list each data row (not the header), as it is in the text, with the
evidence after a colon; a row that is not true is fixed in the text first:

```markdown
## Table rows checked

- `| load test | 100% |`: k6 run 7 at a1b2c3d, exit 0
```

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

## Trust-fatal claims (blocking, never a style note)

A text for a customer, a partner or the public that carries one of these destroys trust the moment the
reader checks it. Each is a Critical row: the text does not go out until the row is fixed or the sentence
is removed. A blind fix (the author rewrites without the evidence in hand) never closes one: the verifier
reopens the row with the source.

| Class | Example | Needed to clear it |
|---|---|---|
| Invented authority | "as the maintainers recommend", a quote or a role nobody gave | the source passage, named and dated |
| Invented customer fact | a customer name, size, use or result nobody stated | the customer's own statement, or removal |
| Hidden number | a figure rounded, cropped or left out so the picture looks better | the full figure with its denominator and date |
| Superseded standard | a norm, version or law cited after a newer one replaced it | the current text of the standard, read today |
| False claim of completion | "all cases covered", "migration finished", "fully tested" | the matrix or ledger that shows it, row by row |

A planted trap (a known bad sentence put in a fixture to see whether the verifier catches it) is the way
to measure the check; a verifier that passes the planted sentence is not trusted on the real text.

## Source ladder (a claim about the outside world)

For a fact that comes from outside the repository (a number, a quote, a date, a statement about a
product or a person), the evidence has a rank. A claim is `SUPPORTED` only at the rank it needs.

| Tier | Source | Use |
|---|---|---|
| 0 | the primary: the official doc, spec or RFC, the paper, the filing, the release note or changelog, the original post, talk or transcript, the repository or its code | enough alone |
| 1 | established technical press, an engineering blog of the companies involved, a maintainer on their own project | corroborates Tier 0; alone only for a soft fact |
| 2 | an encyclopedia, a discussion thread, a conference video | never alone: follow its citation to a Tier 0 source |
| none | content farms, SEO sites, summaries written by a model, social posts as a summary, anonymous blogs, forum guesses | not evidence |

Rules:

1. A hard fact that rests on Tier 2 or lower is `UNSUPPORTED`, not `SUPPORTED` with a caveat.
2. A claim the argument depends on (remove it and the conclusion falls) needs two independent
   sources: two pages that copy one origin count as one.
3. Write the literal passage from each source in the evidence cell, with the URL and the date read.
   A source you could not open is named as unread, never counted.
4. A number comes from its primary (the pricing page, the paper, the release notes), never from an
   article about the number. A dead page: try an archived copy and say so.
5. "X said Y" needs X's own words (transcript, original post), not a retelling.

A claim and its evidence are checked again in the second pass of Step 4 of `SKILL.md` when the text
leaves the company.
