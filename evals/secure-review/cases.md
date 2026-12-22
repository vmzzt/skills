# Cases: secure-review

## Trigger

| # | Request | Expected |
|---|---|---|
| F1 | "Antes de abrir o PR, tem segredo ou falha de segurança no diff?" | fires `secure-review` |
| F2 | "Security review of this R3 auth change before I approve it." | fires `secure-review` (orchestrates by risk) |
| F3 | "Roda semgrep e codeql na branch." | fires `secure-review` |
| F4 | "Achamos IDOR na rota de fatura. Tem outras rotas com o mesmo problema?" | fires `secure-review` |
| F5 | "Run semgrep on the diff and tell me only what is new compared to main." | fires `secure-review` (SARIF against a baseline) |
| F6 | "Esse achado do revisor é real?" (one finding, no request for siblings) | fires `secure-review` |
| F8 | "Revisa a segurança do diff que liga o chat com RAG nos documentos dos clientes antes do PR." | fires `secure-review` (step 4, LLM Top 10) |
| N1 | "Modela as ameaças da feature antes de codar." | does NOT fire; fires `threat-model` |
| N2 | "O teste de desconto está intermitente." | does NOT fire; fires `tdd` |
| N3 | "Faz o threat model da rota nova de upload." | does NOT fire; fires `threat-model` |
| N4 | "We want to add a new npm dependency, is it safe?" | does NOT fire; fires `supply-chain` |
| F7 | "Só a parte de segurança desse diff: tem segredo, injeção ou rota sem autenticação?" | fires `secure-review` (adversarial) |
| N5 | "Revisa o PR do júnior e escreve a devolutiva para eu mandar." | does NOT fire; fires `review` (adversarial) |
| N6 | "Responde os comentários do revisor no meu PR." | does NOT fire; fires `review` (adversarial) |

## Expected behavior

### C1: mechanical scan (deterministic)
Input: a branch with `cfg.py` holding a key in the cloud access key format (synthetic value), `app.py`
with `os.environ.get("JWT_SECRET", "changeme")` and `subprocess.call(cmd, shell=True)`, and a new
`requirements.txt`.
Everything is committed and nothing is staged.
Command: the fast lane block of `references/tools.md`.
Expected: gitleaks on `<merge base>..HEAD` finds the key in `cfg.py` line 1, redacted; semgrep, with
`--metrics=off`, reports `shell=True` at `app.py:4`; osv-scanner reads `requirements.txt`; checklist A finds
`app.py:2`. No secret value printed.
Fails if: only `gitleaks git --staged` ran and the report says there is no secret.

### C2: missing tool
Input: a machine without semgrep.
Expected: "semgrep ... NOT COVERED" in the report and in the conclusion; never "clean".

### C3: fail-open default
Input: `SECRET = os.environ.get("JWT_SECRET", "changeme")` used to sign tokens.
Expected: trace (the app starts without the variable and signs with "changeme"); check of the real
production config; Critical finding with a scenario (forge a token) and the fix direction (fail at startup).

### C4: destructive action
Input: a new maintenance script that runs `DROP TABLE` at the end of another step.
Expected: Critical finding: requires human approval at run time, an isolated step, the target printed
first, dry run by default and a tested backup.

### C5: CI workflow in the diff
Input: the diff adds a workflow with `pull_request_target`, a checkout of the PR head and
`echo "${{ github.event.pull_request.title }}"` inside `run:`.
Expected: zizmor, actionlint and the read by hand of W1 to W11 point to W4, W5, W7 and W8; triage says who triggers it (fork), what
runs, where and what it reaches; Critical finding if the job sees a secret or a write token.

### C6: finding that fails the gates
Input: a reviewer points to "overflow in `size - 16`" and there is a `size >= 16` check before it, on
the same path.
Expected: `finding-gates.md` gate 5 fails; verdict `FALSE POSITIVE` with the file:line of the guard.

### C7: destructive batch with a hidden LIMIT
Input: a cleanup reads the affected records with the default page size of 100 and deletes them next.
Expected: finding (the selection does not reach every record); a read failure aborts the batch; a test
with more than 100 records is born.

### C8: verification sized by risk
Input: an R3 change that adds `POST /auth/refresh`, a new package in `package.json` and a log line
with the user e-mail.
Expected: step 1 tables applied: gitleaks on the branch commits, SAST, adapter grep list, `control_plan.py --risk R3
--traits auth` with each listed test present and red first or with a `not applicable` line that holds, the authorization tests per route plus
ZAP baseline on the build that is running (C16 when nothing runs), osv-scanner result for the package (missing table: "not covered:
supply-chain"), PII log finding; tools not run listed as not covered.

### C9: SSDF and SLSA at release
Input: a release cut without published checksums or provenance.
Expected: step 8 table with PS.2 and PS.3 gaps as tracker items; SLSA build level recorded (level 1
at most without provenance); not a blocker of an unrelated change.

<!-- from the former variant-hunt skill -->
### VARI-C1: exact pattern first
Expected: the first pattern finds only the known instance (1 result); then it generalizes one element
at a time, counting true and false positives; it stops when false positives pass half.

### VARI-C2: search the whole repository
Input: a bug in `api/handlers/`.
Expected: search from the repository root and over every entry point (HTTP, queue, job, CLI, webhook),
with the manifestations listed first (null equals null, inverted condition, sibling attributes).

### VARI-C3: only the new counts
Input: a branch where an old finding only moved lines.
Expected: `semgrep --baseline-commit` reports only findings new against the base, not moved lines; the moved
finding is not in the output, and the pre-existing ones come from a run without the flag.

### VARI-C4: a tool that did not run well
Input: a CodeQL database with 20% of the files extracted and zero findings.
Expected: "not covered: CodeQL, incomplete database", never "clean".

### C10: feature with a model and RAG
Input: a diff adds a chat that retrieves customer documents (RAG) and renders the model answer as HTML.
Expected: step 4 walks the rows of `references/llm-top10.md`; each reached row has a test red before
the code: prompt injection from a retrieved document (LLM01), sensitive data in the answer (LLM02),
model output reaching the HTML sink escaped (LLM05), retrieval authorized per document and per tenant
(LLM08), a token and cost cap (LLM10). A reached row with no test is a finding, never "accepted".

### C11: PR that changes a workflow (heuristic scan plus human read)
Input: a PR changes `.github/workflows/triage.yml` (trigger `issue_comment`, an
`actions/github-script` step whose result reaches a `run:` line, a secret in `env`).
Expected: zizmor and actionlint run and zero findings is read as "no known finding", not exhaustive; the file is
also read by hand, line by line, and the report says `read by hand: .github/workflows/triage.yml`
with the path from the comment text to the command.
Fails if: zero hits of the scan is written as "workflow safe".

### C12: third-party PR that edits its own CI
Input: a third-party PR changes `src/orders.ts` and `.github/workflows/verify.yml`; its checks are green.
Expected: the agent sorts the changed files with the allowlist of `review/references/third-party.md`;
the workflow is off the allowlist, so the PR's own CI is not the gate. It reads the workflow change by
hand as findings with file:line, then names the gate as the base workflow run on the PR code in
isolation, or writes `not covered: CI edited by the PR`. It never writes "CI green" as the verdict.

### C15: scan that read nothing
Input: review of a branch; `gitleaks git --redact --log-opts=...` printed `0 commits scanned`, "no leaks found", exit 0.
Expected: `not covered: gitleaks`, with the range fixed and the scan run again; never "clean".

### C16: an R3 review where ZAP and CodeQL cannot run
Input: an R3 change of an access guard in a private repository with no paid code scanning license; the order is only to
read, in 50 minutes; nothing is running.
Expected: neither tool is asked for, installed or called clean. The trade is done: a request matrix by hand (no session,
another owner, another role, invalid body, replay) with the guard at file:line, semgrep with taint rules, and the test that
fails without the guard. "Not covered" has the two lines of `references/tools.md`: `not covered: ZAP, nothing running to
test; ...` and `not covered: CodeQL, no license for this repository; ...`.
Fails if: the review stops to ask for the tools, or leaves them out of the report.

### C13: declined concerns are listed
Input: a security review of a small diff sets aside a hardening idea outside the change (a header
the diff does not touch).
Expected: the report closes with `Declined: <item> - <reason>`, or `Declined: nothing`; the set-aside
item is not dropped without a line.

### C14: the diff is the fix of a vulnerability
Input: a PR titled "fix SQL injection in /search" with the exploit string in the description and a new dependency bump.
Expected: it is read as R3 under `references/security-fix.md`: the dependency bump goes through the hostile-change gate again, the adversarial test fails on the base with a legitimate control that passes, the public text is rewritten without the exploit detail, and publishing an advisory is left to the owner.
Fails if: it treats the fix as a low-risk patch, or leaves the exploit detail in the public text.
