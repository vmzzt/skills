---
name: dependency-upgrade
description: >-
  Plans and runs patch and minor dependency updates and their bot PRs without surprises: inventory
  from the package manager, batch plan by script (each major alone), release notes first, usages
  mapped, lockfile by the tool, gate and rollback; or only the plan of a major. NOT a major to DO
  ("upgrade Next 14 to 15", a bot PR to a new major), any CVE fix, or an SDK or API major: that is
  deliver-task, which calls this. Gatilhos: "atualiza as dependências", "plano do major", "PR do
  Dependabot", "Renovate", "bump patch".
---

# dependency-upgrade

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

An upgrade is a change of code you did not write. Treat it like one: read what changed, map where you
use it, change one thing at a time, and prove it in the gate. "Bump everything to latest and see what
breaks" turns one failure into twenty with no way to tell which version caused which.

Boundaries: this skill owns the mechanics of moving versions. Whether a package or a new version may
enter (vulnerabilities, malice signals, install behavior, license, SBOM, pinning) is `supply-chain`;
every version this skill brings passes that gate. A vulnerability finding and its reachability in our
code is `secure-review`. A CI or build image change is `delivery-pipeline`.

## Step 0. Load the profile

Read the adapter of the stack (`../_adapters/<language>/README.md`: package manager, lockfile, test
command per area) and the gate commands. Read `review.team_rubric` for a rule on pinning or update
windows. Unknown package manager: ask once.

## Step 1. Inventory and plan

Save the outdated list as JSON (`npm outdated --json`, `pip list --outdated --format=json`; other
stacks: `name current target` lines) and run `"$SKILLS_DIR/dependency-upgrade/scripts/upgrade_plan.py" --npm|--pip|--list <file>`: batch 1 every patch,
batch 2 every minor, then one batch per major (`--first <name>` for runtime and framework; a minor
below 1.0.0 counts as major; an unparsed version goes to `manual`). Plan twice: first what the current major
still offers (npm `--to wanted`), then the latest for what is left, or a major hides today's fix. The script
does not know peers: join by hand the batches of packages that must move together. A security patch is a
`--list` line with its own target, the smallest fixing version, confirmed against the lockfile; its priority
comes from `vulnerability-management`. Commands per stack: `references/plan.md`.

A vulnerable transitive package is not in the outdated list. Find who brings it (`npm ls <pkg>`, `pnpm why
<pkg>`, `cargo tree -i <pkg>`). In order: refresh the lockfile when the parent range already allows the fix
(`npm update <pkg>`, `cargo update -p <pkg>`); bump the parent; last, a pinned override (`overrides` in npm
and pnpm, `resolutions` in yarn) with the advisory and when to remove it written in the PR.

## Step 2. Read before the bump (every major, every runtime or framework)

1. Release notes and the migration guide for every version between current and target, not only the
   last one. Note each breaking change, removed API, changed default and new engine requirement.
2. Map each breaking change to our code: `"$SKILLS_DIR/impact-map/scripts/find_consumers.sh" <repo> <symbol>` for
   each removed or changed API. No usage found: write "not used: searched <names>".
3. The notes are silent on a behavior the code depends on, or a symbol looks missing: read the source
   of the installed version (`references/dependency-source.md`: pinned tag, HTTPS, ignored folder,
   never run anything there).
4. Peer dependencies and plugins that must move together (a framework and its adapter, a test runner
   and its plugin): same batch, named in the plan.
5. Codemods published by the project: run them as their own commit, then review the diff like any
   other code.
6. The new version passes `supply-chain` before the bump lands: the malice signals of the old and the
   new tarball compared (a new install script, network code or maintainer in a patch release blocks
   until a human reads the diff), and the `supply-chain` verdict (osv-scanner) on the final lockfile
   of the batch.

## Step 3. One batch at a time

- Change the manifest, then regenerate the lockfile with the package manager (`npm install`,
  `pnpm install`, `pip-compile`, `cargo update -p`), never by hand. In a project with husky, put
  `HUSKY=0` on that install only (`HUSKY=0 npm install`), then reinstall the project hooks
  (`pre-commit install` or its setup) so `core.hooksPath` is what the project expects. Then read the resolved version back
  from the lockfile (for example the entry of the package in `pnpm-lock.yaml`) and state it.
- Run the area tests of the code that uses the package, then the full gate once per batch, through
  `"$SKILLS_DIR/implement/scripts/run_gate.sh"` (exit code read, never through a pipe).
- New deprecation warnings in the build or test log are findings: fix them in the batch or write them
  as a follow-up with the version where they become errors.
- One commit per batch: `chore(deps): <batch> <package> <from> -> <to>`; a major gets its code
  changes in the same branch, in commits after the bump.
- Red after a batch: revert that batch only, then `debugging` on it alone. Never pile the next batch
  on a red one.

## Step 4. Prove beyond the unit tests

- Runtime or framework major: build the distributable and run the finish-line or client journey
  (`"$SKILLS_DIR/client-sim/scripts/run_journey.py" --all`) on it.
- Package used in a path without tests: write the test first (`tdd`), on the current version, then
  bump.
- Bot upgrade PR (Dependabot, Renovate): the same steps; a green bot CI run is input, not proof.

## Step 5. Deliver

PR description lists each batch with from, to, kind, the breaking changes that touched our code and
how they were handled, deprecations left with their deadline, and the rollback (revert the batch
commit; a lockfile-only revert is enough for patches). `ship` takes it from there.

## Never

- `--force`, `--legacy-peer-deps`, `--no-verify` or an ignore list to silence a resolver or a test,
  without a written reason and the owner OK.
- Mix an upgrade with a feature or a refactor in the same commit.
- Upgrade every major at once, or a major and its peers in separate PRs when they must move together.
- Edit a lockfile by hand, or commit a manifest change without the regenerated lockfile.
- Widen a version range in production code to "pick up fixes automatically".

## Go

`upgrade_plan.py` output in the PR, the `supply-chain` verdict table of the final lockfile,
each batch green in the gate with its exit code, majors with
their breaking changes mapped to file:line or "not used", deprecations handled or dated, journey
proof for runtime and framework majors.
