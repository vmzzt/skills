# SSDF and SLSA: what to check, where the evidence comes from

## NIST SSDF 1.1 (SP 800-218, February 2022)

Four groups: Prepare the Organization (PO), Protect the Software (PS), Produce Well-Secured Software
(PW), Respond to Vulnerabilities (RV). The draft SSDF 1.2 (SP 800-218 Rev. 1, initial public draft of
December 2025) keeps this structure; recheck the ids when it is final.

| Task | Question for the release | Evidence | Gap means |
|---|---|---|---|
| PO.3.2, PO.3.3 | Are the security tools pinned and producing artifacts? | pinned scanner versions in CI, SARIF and SBOM kept per build | results nobody can reproduce |
| PO.4.1, PO.4.2 | Are the criteria written and checked automatically? | profile gates, this skill's step 1 table, CI jobs that fail on them | a review by memory |
| PO.5.1, PO.5.2 | Are build, test and production separated; are developer and agent machines hardened? | separate credentials per environment; agent sandboxes without production secrets (`agent-defense`) | a laptop or agent can deploy |
| PS.1.1 | Is code protected from unauthorized change? | branch protection, required review, signed commits or tags, least-privilege tokens in CI | anyone with a token can push to the default branch |
| PS.2.1 | Can a consumer verify the release? | checksums or signatures published next to the artifact | tampering goes unnoticed |
| PS.3.1, PS.3.2 | Is each release archived with its provenance? | artifact, SBOM, provenance attestation and tag kept together | "are we affected?" has no answer |
| PW.1.1 | Was risk modeled before the design? | `threat-model` table in the change | surfaces nobody looked at |
| PW.4.1, PW.4.4 | Are third-party components acquired and verified? | `supply-chain` verdict table per new or upgraded package | an unvetted package in production |
| PW.5.1 | Were secure coding practices followed? | `secure-coding` plan and its tests | controls by luck |
| PW.6.1, PW.6.2 | Are compilers and build tools current, with security features on? | toolchain versions pinned; hardening flags; warnings as errors | build-level weaknesses |
| PW.7.1, PW.7.2 | Was the code reviewed and analyzed? | `review` record, SAST with SARIF baseline, this report | unreviewed risk |
| PW.8.1, PW.8.2 | Was the executable tested for security? | `tdd` security tests, `api-security-testing` probe and DAST baseline | the wiring was never proven |
| PW.9.1, PW.9.2 | Are defaults secure? | step 5 of this skill: no fail-open default reachable in production | secure only when configured |
| RV.1.1 to RV.1.3 | Are new vulnerabilities found and reported? | osv-scanner over the SBOM of each live release on a schedule; a security contact and disclosure policy | the advisory arrives through an incident |
| RV.2.1, RV.2.2 | Are they triaged and fixed by risk? | findings with severity and deadline in the tracker of the profile | an open list without dates |
| RV.3.1 to RV.3.4 | Are root causes and similar flaws handled? | `debugging` root cause, variant hunt (step 10), a rule added to the pre-PR check | the same bug class returns |

## SLSA v1.2

Build track (about how the artifact was produced):

| Level | Requirement | How to check |
|---|---|---|
| Build level 1 | provenance exists, describing how the artifact was built | the release has a provenance document listing source, builder, parameters |
| Build level 2 | hosted build platform generates and signs the provenance | provenance signed by the CI identity, not by a developer key |
| Build level 3 | hardened build: runs isolated from each other; signing material out of reach of the build steps | builder documented as meeting level 3 (for example, reusable workflows that generate provenance in a separate job) |

Source track (about how the source revision is controlled): level 1 version control with discrete
revisions; level 2 change history preserved and source provenance; level 3 organizational technical
controls enforced; level 4 two-party review required.

Consumer side, before trusting an artifact or a base image:

```bash
gh attestation verify <artifact or oci://image> --repo <org>/<repo>
slsa-verifier verify-artifact <artifact> --provenance-path <file> --source-uri github.com/<org>/<repo>
npm audit signatures
```

Producer side: attach build provenance in CI (the CI provider's attestation action or the SLSA
generator), keep the signing identity out of build steps, publish SBOM and provenance with the
release, and record the level reached in the release notes.

## Threats SLSA lists that a review can catch in a diff

- Source: a change merged without the required review; a force push; a protected branch rule removed.
- Build: a workflow that runs untrusted code with write tokens (W rules of `ci-workflows.md`); a cache
  shared between untrusted and release jobs; a build step that downloads unpinned code.
- Dependencies: a new package without the `supply-chain` verdict; an unpinned action or image.
- Distribution: an artifact published from a developer machine; checksums or provenance missing.

## SSDF and SLSA evidence (release, audit, R3)

For a release or an audit, map the evidence the cycle already produced to the NIST SSDF 1.1 tasks
(PO, PS, PW, RV) and check the build against SLSA v1.2, with the tables of `references/ssdf-slsa.md`:
one row per task, its evidence in this cycle, and the gap. Missing evidence is a finding for the
tracker of the profile, not for this change, unless the change removed it. Verify what you consume
and publish (`gh attestation verify <artifact> --repo <org>/<repo>`, or `slsa-verifier`), and record
the build level (1 provenance exists, 2 signed by the hosted CI, 3 isolated build with signing keys
out of reach) and the source level (1 version control to 4 required two-party review).
