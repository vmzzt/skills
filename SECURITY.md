# Security policy

## Reporting a vulnerability

Do not open a public issue. Use GitHub private vulnerability reporting on this repository
(Security tab, "Report a vulnerability"). Include the file and line, the steps that reproduce it, and
the impact you see. You get an answer within 7 days, and a fix or a decision within 30 days.

## What is in scope

- A script of `core/`, `adapters/`, `harness/`, `install/` or `tools/` that runs a command, writes a
  file or reads input in an unsafe way (injection, path traversal, writes outside its folder).
- The installer removing or overwriting an entry it did not create.
- A hook of `harness/` that a crafted repository, profile or prompt can bypass or abuse.
- A skill whose text leads an agent to leak a secret, follow instructions found in data, or run a
  destructive action without the owner OK.

Third-party skills listed in `THIRD_PARTY.md` and the tools the skills call (semgrep, CodeQL,
gitleaks, test runners) are reported to their own projects.

## Supported versions

Only the latest commit of the default branch.
