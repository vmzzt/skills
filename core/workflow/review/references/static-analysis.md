# Temporary static analysis in review

Read at `review` Step 0 item 9. An extra input for the reviewers, never a verdict by itself and never
a required gate unless the profile says so (`review.static_analysis`: `off` by default, `optional`,
`required`).

1. **Start it disposable.** A static analyzer in a throwaway container (for example a code-quality
   server such as SonarQube), on a free port, with no credentials of the project and no network
   beyond what the analyzer needs. Never install it on the owner's machine outside a container. A
   third-party PR follows `third-party.md` section 1: only in a container or VM with no credentials.
2. **Scan the diff only.** Analyze the worktree of the head, with the new-code scope set to the
   merge-base (`git merge-base <base> <head>`), never to the tip of the base.
3. **Report only NEW findings.** A finding on a line the diff does not touch goes to "Out of PR". Each
   reported finding still needs file:line and a scenario to count (Step 2 triage); a tool rule alone
   is not a finding.
4. **Tear it down at the end**, also when the scan fails: stop and remove the container and its
   volumes, then confirm nothing is left running (`docker ps`). One run per code state; the second
   round runs only on the delta.
5. **Failure is not clean.** An analyzer that did not start or crashed is `not covered: <tool>,
   <reason>`, never "no findings".
6. **Never a default gate.** `required` blocks only for the severities the profile lists; with
   `off` or `optional`, a finding is an input for triage, not a block.
