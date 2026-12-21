# Tools: capacity-and-cost

Infrastructure cost of a change is estimated by Infracost from the IaC. The sizing math (Little's law,
utilization, redundancy) stays in `references/model-input.md` and is done in the review, with the
price source and date cited.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Monthly cost of Terraform or OpenTofu, and the diff of a change | Infracost CLI | v0.10.54 |

## Install

```bash
infracost --version         # v0.10.x, from the release binary checked by sha256; `brew` takes the latest
infracost auth login        # free API key; prices come from the Infracost pricing API
```

## Fast lane (local)

```bash
infracost breakdown --path infra/
```

The 2.x CLI reference lists `scan`, not `breakdown` and `diff`: the commands of this file are for the pinned
version.

A change to instance size, count or a new paid service is slow lane.

## Slow lane (review gate)

```bash
base=$(mktemp -d)   # a second worktree: the working copy never changes branch
git worktree add --detach "$base/wt" "$(git merge-base HEAD origin/<branch.base>)"
infracost breakdown --path "$base/wt/infra" --format json --out-file "$base/cost.json"
infracost diff --path infra/ --compare-to "$base/cost.json"
git worktree remove "$base/wt"
```

Paste the diff table in the PR. Usage-based services need a usage file (`--usage-file`).

## Reading the result

- `diff` prints the monthly cost before, after and the change per resource. A resource without a price
  shows as not supported: price it by hand from the provider page, with the date.

## Only a human decides

- Whether the cost increase is worth it, and the budget owner's OK above the profile's limit.
- Usage assumptions (requests, storage growth).

## Sources (checked 2026-12-09)

- https://www.infracost.io/docs/
- https://github.com/infracost/infracost
- https://www.finops.org/framework/
