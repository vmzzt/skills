# Dependency review (moved)

The dependency gate is the skill `supply-chain`: vulnerabilities with osv-scanner, malice signals,
install in an isolated container, SBOM, license, pinning and lockfile, Scorecard, and the verdict of
the `supply-chain` verdict (osv-scanner plus the checks of `supply-chain/references/tools.md`). The whole-tree audit and the audit command per ecosystem are in
`supply-chain/references/tree-audit.md`.

What `secure-review` still checks by reading the diff (step 3):

- a manifest or lockfile in the diff has the `supply-chain` verdict table in the change description, run on the
  final lockfile; no table means "not covered: supply-chain";
- lockfile changes are reviewed like code: an unexpected transitive upgrade of a driver, serializer or
  crypto library is a behavior change and needs the consumers' tests;
- no version lower than the target branch; container base images and CI actions pinned by digest or
  commit.
