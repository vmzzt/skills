# Plan

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Inventory and plan

Ask the package manager for the outdated list, in JSON when it can:

| Stack | Command |
|---|---|
| npm, pnpm | `npm outdated --json > outdated.json` (`pnpm outdated --format json`); exit 1 means packages are outdated, not an error |
| Python (pip) | `pip list --outdated --format=json > outdated.json` |
| Other (cargo, dotnet, go) | write `name current target` per line in `outdated.txt`, from `cargo update --dry-run --verbose`, `dotnet list package --outdated --format json` or `go list -m -u -json all` |

```
"$SKILLS_DIR/dependency-upgrade/scripts/upgrade_plan.py" --npm outdated.json [--to latest|wanted]
"$SKILLS_DIR/dependency-upgrade/scripts/upgrade_plan.py" --pip outdated.json
"$SKILLS_DIR/dependency-upgrade/scripts/upgrade_plan.py" --list outdated.txt
```

Within the current major first: npm `--to wanted`; in pnpm `wanted` is the installed version, so save
`pnpm outdated --compatible --format json` and plan it with the default `--to latest`. After those batches,
list again and plan the latest. In a workspace, each version in use gets its own line.

It classifies each package as patch, minor or major (a minor bump below 1.0.0 counts as major: semver
allows breaking changes there; `--pip` versions are read by PEP 440; a version it cannot parse in its
ecosystem goes to the `manual` list, never into a batch: decide it by hand) and prints the batches:
batch 1 every patch, batch 2 every minor, then one batch per major in name order; pass
`--first <name>` for the runtime and framework majors so they lead. Keep that order unless a major blocks a security patch; then that major goes first, alone.

Security patch (CVE): the target is the smallest version that fixes it, not the latest. Confirm the
advisory range against the version in the lockfile. Which CVE goes first and by when (tier and SLA
from KEV, EPSS, CVSS and reachability) comes from `vulnerability-management`; this skill does the bump.
