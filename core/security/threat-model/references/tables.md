# Threat model: STRIDE controls, output template, test shapes

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| Letter | Question | Typical control (cite file:line) |
|---|---|---|
| **S**poofing | Can someone pretend to be another actor? | authentication guard; HMAC signature on webhooks; hashed credential compared in constant time; service identity |
| **T**ampering | Can data be changed in transit or at rest without detection? | allowlist validation, conditional update (compare-and-set), size limits, integrity check |
| **R**epudiation | Can an action happen without a trail? | audit interceptor or middleware, locked audit count, actor recorded |
| **I**nformation disclosure | Can data leak? | log sanitization, sensitive-field mask, restricted projection, tenant scope, generic errors |
| **D**enial of service | Can input or volume exhaust the system? | rate limit, body size limit, regex escaping, pagination cap, job lock, retry cap |
| **E**levation of privilege | Can an actor gain rights? | permission guard, server-side tenant and scope resolution, no role or id taken from the client |

```
Feature: <name> | Repo: <repo> | Change: <id in the tracker of the profile>
| # | Boundary | STRIDE | Threat (one sentence) | Existing control (file:line) or "does not exist" | Gap | Severity | Test that is born |
|---|---|---|---|---|---|---|---|
New sensitive data: <field> -> in the log mask / audit sanitizer? (yes, file:line / no)
New route: guard <x>, permission <y>, rate limit <z>, audit count +1 in <spec>  (the locked-count test of `tdd/references/layers.md`, system invariant; none in the repo: say so)
Already exploited here: <past finding, link> -> covered by row <#>
OWASP Top 10:2025 mapping: <A01 Broken Access Control: rows 2, 5; A05 Injection: row 4; ...>
Controls to write: "$SKILLS_DIR/secure-coding/scripts/control_plan.py" --risk <R> --themes <themes of the rows; names: --list>  (ASVS level by risk)
Money: double spend row <#>, replay row <#>, CSRF row <#> or "bearer only" (money rule of step 5)
```

| Threat type | Test shape |
|---|---|
| Missing auth or permission | request without credential and with the wrong role is DENIED (status and no side effect) |
| Tenant or ownership | actor A requests resource of B: denied, and indistinguishable from "not found" when the rule says so |
| Spoofed webhook | wrong or missing signature rejected; replayed signature with old timestamp rejected |
| Replay / idempotency | same event twice produces one effect |
| Concurrency | two concurrent writes: one wins, the other gets a conflict, state is consistent (integration test); for money, N parallel spends and the balance read back |
| CSRF | cookie-authenticated state change without the anti-forgery token or with a foreign Origin: 403, no change |
| Personal data | a new personal field has a purpose and legal basis in the record of processing; the response of each role carries only the fields its purpose needs (`secure-coding` theme `privacy`) |
| LLM feature | each item of `secure-review/references/llm-top10.md` that the feature touches has its test |
| Input limits | body over limit, string over max length, regex metacharacters: rejected or escaped |
| Disclosure | response and logs contain no field outside the public projection; sensitive field masked |
| Repudiation | mutation produces an audit record with actor; audit count raised |
| Prompt injection | external text with instructions does not trigger a tool call or change the agent plan |
