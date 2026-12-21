# Templates

Project-level documents that a team keeps in its own repository. The per-gate templates live next to
the skill that owns the gate, so they are listed here and not copied.

| Template | Used by |
|---|---|
| `issue.md` | intake of a task (`deliver-task` step 1) |
| `adr.md` | `decision-record` (short form, for a project without a records folder; `new_record.sh` reads only its own MADR format) |
| `threat-model.md` | `threat-model` output (G2) |
| `security-boundaries.md` | `threat-model` living inventory of guards, the code that enforces each and its adversarial test (read by `secure-review` step 3) |
| `roadmap.md` | `plan-and-execute` step 3 |
| `requirements-matrix.md` | `deliver-task` (copy of `references/matrix-template.md`, kept identical by `tools/check-twins.py`) |
| `ci/security.yml` | CI gate of the project: gitleaks, OSV-Scanner, Semgrep, zizmor, actionlint, hadolint, Trivy config, Checkov; each job by path |
| `pre-commit-config.yaml` | pre-commit hooks: gitleaks, private key, large files, no real `.env` |

`tests/test_templates.py` checks both: actions pinned by SHA, binaries by sha256, read-only token,
the path rules of each job, and the `.env` rule (real files blocked, the four template names pass).

Templates owned by a skill: `core/workflow/deliver-task/references/matrix-template.md`,
`core/workflow/spec-bdd/references/spec-template.md`, `core/workflow/plan-and-execute/references/plan-template.md`,
`core/workflow/finish-line/references/finish-line-template.md`, `core/workflow/ship/references/pr-body.md`,
`core/workflow/client-sim/references/bug-report.md`, `core/security/secure-review/references/report.md`,
`core/design/frontend-craft/references/audit-template.md`, `core/architecture/observability/references/runbook.md`.
