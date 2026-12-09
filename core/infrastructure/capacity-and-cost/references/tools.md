# Tools: capacity-and-cost

Infrastructure cost of a change is estimated by Infracost from the IaC. The sizing math (Little's law,
utilization, redundancy) stays in `references/model-input.md` and is done in the review, with the
price source and date cited.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Monthly cost of Terraform or OpenTofu, and the diff of a change | Infracost CLI | v0.10.54 |

## Install

```bash
brew install infracost
infracost auth login        # free API key; prices come from the Infracost pricing API
```

## Fast lane (local)

```bash
infracost breakdown --path infra/
```

A change to instance size, count or a new paid service is slow lane.

## Slow lane (review gate)

```bash
git switch main && infracost breakdown --path infra/ --format json --out-file /tmp/infracost-base.json
git switch -                && infracost diff --path infra/ --compare-to /tmp/infracost-base.json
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
