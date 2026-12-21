# Tools: delivery-pipeline

Delivery metrics (the DORA metrics: deployment frequency, lead time for changes, change fail rate,
failed deployment recovery time, deployment rework rate) come from the CI and incident data through a
maintained tool. No in-house calculator.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| DORA dashboard from GitHub, GitLab, Jenkins and the tracker | Apache DevLake | current release |
| A quick count from the CI | GitHub CLI `gh run list` | current |

## Fast lane (local, a quick look)

```bash
gh run list --workflow deploy.yml --branch main --status success --created ">=2026-11-01" --limit 1000 --json createdAt --jq length
```

This counts successful deploy runs since a date (1000 means the limit was reached: narrow the date); it is an indicator, not the metric.

## Slow lane (team metric)

Run DevLake with the GitHub (or GitLab) connection, define what a deployment and an incident are in
its transformation rules, and read the built-in DORA dashboard. Review the numbers monthly.

## Reading the result

- DevLake counts deployment frequency by deployment days, not number of deploys.
- Lead time starts at the first commit of a merged pull request by default; adjust when the team
  merges through an intermediate branch.

## Only a human decides

- What counts as a deployment and as an incident for the team.
- The target per metric. A metric is never a target for a single person.

## Sources (checked 2026-12-09)

- https://dora.dev/guides/dora-metrics-four-keys/
- https://devlake.apache.org/docs/DORA
- https://cli.github.com/manual/gh_run_list
