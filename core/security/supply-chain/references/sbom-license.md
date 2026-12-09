# SBOM, license and Scorecard

## SBOM

- Format: CycloneDX JSON (Ecma-424; specification 1.7 at the time of writing) or SPDX JSON (ISO/IEC
  5962; SPDX 3.0.1). Pick one per organization and keep it; osv-scanner reads both (`--sbom`).
- Generate from the lockfile of the change and of the merge base (`sbom.sh`); the gate judges the
  difference. Generate again from the built artifact or image before a release: the image can hold
  packages the lockfile does not.
- Publish the SBOM next to the release artifact and keep it with the version tag. It is what answers
  "are we affected?" on the day of the next advisory (`osv-scanner scan --sbom`).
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
read as AND. With `--base-sbom`, every component that enters AND every component whose version or
license changed is read (a version that moves from MIT to AGPL blocks); it is also a review item of
`dependency-upgrade` step 2.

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

## Full text of Steps 5 and 6 (moved from SKILL.md)

## Step 5. Known vulnerabilities (osv-scanner)

```bash
osv-scanner scan source -r . --format json > osv-head.json        # on the change
git worktree add /tmp/base <merge base>; osv-scanner scan source -r /tmp/base --format json > osv-base.json
```

No local binary: the container `ghcr.io/google/osv-scanner` pinned by version (commands in
`references/sandbox.md`). The ecosystem audit of the adapter is a second opinion, not a replacement.
Fix version first: the smallest version that closes the advisory. An accepted risk is an entry in
the exceptions file with id, package, scope, expiry, approver and tracker item; an expired one blocks.
Priority and deadline of a known vulnerability (KEV and EPSS before CVSS, SLA per tier) come from
`vulnerability-management`; its exception file uses the same fields (`match`, `owner`, `approver`,
`reason`, `compensating_control`, `tracker`, `expires`), so one file serves both skills.

## Step 6. SBOM, license and Scorecard

```bash
"$SKILLS_DIR/supply-chain/scripts/sbom.sh" . --out sbom-head.cdx.json         # and on the merge base: sbom-base.cdx.json
scorecard --repo=<source repo> --format json > scorecard.json      # needs a read-only token
```

CycloneDX JSON by default (SPDX JSON with `--format spdx-json`). License: allow and deny lists of
the profile; unknown or missing license asks the owner. Scorecard: below the profile minimum, or zero
on Dangerous-Workflow, Maintained, Code-Review or Binary-Artifacts, asks review. Publish the SBOM with
the release artifact (`delivery-pipeline`). Format and policy notes: `references/sbom-license.md`.

