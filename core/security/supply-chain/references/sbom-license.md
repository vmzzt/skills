# SBOM, license and Scorecard

## SBOM

- Format: CycloneDX JSON (Ecma-424; syft writes specification 1.7) or SPDX JSON (syft writes SPDX 2.3).
  Pick one per organization and keep it; osv-scanner reads both (`-L <file>`, named `*.cdx.json` or
  `*.spdx.json`).
- Generate from the lockfile of the change and of the merge base (`sbom.sh`); the gate judges the
  difference. Generate again from the built artifact or image before a release: the image can hold
  packages the lockfile does not.
- Publish the SBOM next to the release artifact and keep it with the version tag. It is what answers
  "are we affected?" on the day of the next advisory (`osv-scanner scan source -L sbom.cdx.json`).
- An SBOM is an inventory, not a verdict: it adds nothing without the vulnerability scan and the
  license check on top of it.

## License policy (profile `security.licenses`)

| List | Default of the profile list | Effect |
|---|---|---|
| allow | mit, apache-2.0, bsd-2-clause, bsd-3-clause, isc, 0bsd, unlicense, cc0-1.0, zlib, blueoak-1.0.0, python-2.0, psf-2.0 | PASS |
| deny | agpl-1.0-only, agpl-3.0-only, agpl-3.0-or-later, sspl-1.0, busl-1.1, commons-clause | BLOCK |
| anything else or no license | | REVIEW: the owner decides with the product distribution model (weak copyleft such as mpl-2.0 or LGPL is often fine when linked unmodified; GPL in a distributed product rarely is) |

Use SPDX identifiers; they compare case-insensitively (the lists are written in lowercase here).
The whole expression is read: `A AND B` passes only when both are allowed, `A OR B` when one is; a
`WITH` exception, a term on neither list, a free-text name or an expression that does not parse is
REVIEW; a denied term the expression cannot avoid is BLOCK. Two license entries on one component are
read as AND. Compare the SBOM of the change with the SBOM of the merge base: every component that
enters AND every component whose version or license changed is read (a version that moves from MIT to
AGPL blocks); it is also a review item of `dependency-upgrade` step 2.

## OpenSSF Scorecard

`scorecard --repo=<host>/<org>/<repo> --format json` (needs a read-only token in the environment; never
print it). Checks that matter most for a dependency you consume:

| Check | Why it matters to a consumer |
|---|---|
| Maintained | abandoned projects do not ship fixes |
| Code-Review | an unreviewed push is how a stolen maintainer account ships malware |
| Dangerous-Workflow, Token-Permissions | a CI that runs untrusted code with write tokens can be hijacked to publish |
| Binary-Artifacts | binaries in the repository cannot be reviewed |
| Pinned-Dependencies | the project's own supply chain |
| Signed-Releases, Packaging | provenance you can verify (SLSA build provenance, registry attestations) |
| Security-Policy, Vulnerabilities | a way to report, and open advisories |

Default minimum score 5 (profile `security.scorecard_min`). A low score asks review; it is not a
block on its own: many small, healthy packages score low for missing badges.

## Provenance (SLSA)

When the registry offers it, verify the build provenance of the package before it enters:
`npm audit signatures` (registry signatures and provenance attestations), `gh attestation verify` for
artifacts published with GitHub attestations. A package that used to ship provenance and stops
shipping it in a new version is a REVIEW signal. For what you publish, see `secure-review` step 8.
