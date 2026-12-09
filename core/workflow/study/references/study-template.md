# Study report (template)

```markdown
# Study: <title>

Requested by: <role> on dd/mm   Time box: <min>   Code state: <repo>@<short sha>
Out of the study: <what is not looked at>

## Questions

| # | Question | Done when |
|---|---|---|
| #1 | <checkable question> | answered with evidence, or "not answerable: <what is missing>" |

## Evidence

| Claim | Evidence | Stamp |
|---|---|---|
| <fact> | `path:line` / `command` exit 0, "<decisive line>" / <URL> | <sha or dd/mm> |

## Answers

### #1
<answer in up to 3 sentences>. Evidence: rows 1, 4. Confidence: high, because <reason>.

## Options (when asked)

| Option | Cost | Risk | Needs first |
|---|---|---|---|

Recommendation: <option>, because <the fact that decides>.

## Gap matrix (when asked)

| Expected | Today | Gap | Evidence | Effort range |
|---|---|---|---|---|

## Not checked

| Source | Why not opened | What it could change |
|---|---|---|
```

Rules:

- Every answer points to evidence rows; a row without a stamp is not evidence.
- Confidence is high only when every supporting row was opened in this code state.
- An effort range is a range ("2 h to 6 h"), never a single number, and says what would narrow it.
- The report names roles, not people; no customer data, no secret values.
