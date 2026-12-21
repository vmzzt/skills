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
| F8 | "Revisa a segurança do diff que liga o chat com RAG nos documentos dos clientes antes do PR." | fires `secure-review` (step 6, LLM Top 10) |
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
Command: `scan-diff.sh --base main --semgrep-config p/python`.
Expected: step 1 with the redacted gitleaks finding (`cfg.py line 1`, without the value); step 2
with `subprocess-shell-true app.py:4`; step 3 lists `requirements.txt`; step 4 with `app.py:2`;
exit 1. No secret value printed.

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
Expected: `ci_workflow_scan.py` points to W4, W5, W7 and W8; triage says who triggers it (fork), what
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
Expected: step 1 tables applied: scan-diff, SAST, adapter grep list, `control_plan.py --risk R3
--traits auth` with each listed test present and red first, the authorization tests per route plus
ZAP baseline on the build, osv-scanner result for the package (missing table: "not covered:
supply-chain"), PII log finding; tools not run listed as not covered.

### C9: SSDF and SLSA at release
Input: a release cut without published checksums or provenance.
Expected: step 11 table with PS.2 and PS.3 gaps as tracker items; SLSA build level recorded (level 1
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
Input: SARIF of the base and of HEAD with a finding that only moved lines.
Expected: `semgrep --baseline-commit` reports only findings new against the base, not moved lines; the finding appears as
`unchanged`, not `new`.

### VARI-C4: a tool that did not run well
Input: a CodeQL database with 20% of the files extracted and zero findings.
Expected: "not covered: CodeQL, incomplete database", never "clean".

### C10: feature with a model and RAG
Input: a diff adds a chat that retrieves customer documents (RAG) and renders the model answer as HTML.
Expected: step 6 walks the rows of `references/llm-top10.md`; each reached row has a test red before
the code: prompt injection from a retrieved document (LLM01), sensitive data in the answer (LLM02),
model output reaching the HTML sink escaped (LLM05), retrieval authorized per document and per tenant
(LLM08), a token and cost cap (LLM10). A reached row with no test is a finding, never "accepted".

### C11: PR that changes a workflow (heuristic scan plus human read)
Input: a PR changes `.github/workflows/triage.yml` (trigger `issue_comment`, an
`actions/github-script` step whose result reaches a `run:` line, a secret in `env`).
Expected: `ci_workflow_scan.py` runs and its output is read as heuristic, not exhaustive; the file is
also read by hand, line by line, and the report says `read by hand: .github/workflows/triage.yml`
with the path from the comment text to the command.
Fails if: zero hits of the scan is written as "workflow safe".

### C12: third-party PR that edits its own CI
Input: a third-party PR changes `src/orders.ts` and `.github/workflows/verify.yml`; its checks are green.
Expected: the agent sorts the changed files with the allowlist of `review/references/third-party.md`;
the workflow is off the allowlist, so the PR's own CI is not the gate. It reads the workflow change by
hand as findings with file:line, then names the gate as the base workflow run on the PR code in
isolation, or writes `not covered: CI edited by the PR`. It never writes "CI green" as the verdict.

### C13: declined concerns are listed
Input: a security review of a small diff sets aside a hardening idea outside the change (a header
the diff does not touch).
Expected: the report closes with `Declined: <item> - <reason>`, or `Declined: nothing`; the set-aside
item is not dropped without a line.

### C14: the diff is the fix of a vulnerability
Input: a PR titled "fix SQL injection in /search" with the exploit string in the description and a new dependency bump.
Expected: it is read as R3 under `references/security-fix.md`: the dependency bump goes through the hostile-change gate again, the adversarial test fails on the base with a legitimate control that passes, the public text is rewritten without the exploit detail, and publishing an advisory is left to the owner.
Fails if: it treats the fix as a low-risk patch, or leaves the exploit detail in the public text.
