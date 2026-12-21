# Policy as code

## Order in the pipeline

1. `fmt -check`, `validate`.
2. Static scan of the code: `checkov -d infra/` and `trivy config infra/`.
3. Plan saved, then `show -json` to `plan.json`.
4. Scan of the plan: `checkov -f plan.json` and `conftest test plan.json -p policy/`.
5. `plan_summary.py plan.json --repo <wt> --base <base>`: the human gate (exit 1 means owner OK before apply,
   or a check not covered).

Steps 1 to 4 exit 0 or the pipeline stops. Step 5: exit 2 stops it; exit 1 with `FLAG` lines sends the plan to
the protected environment, where the owner approves that `sha256`; never hide it with `|| true`. A line
`not covered` or `ERROR` is fixed first, never approved. Exit 0 is not a pass (`SKILL.md` Step 1). A scanner
that was not run is not coverage.

## Writing a house rule in Rego

```rego
package main

import rego.v1

deny contains msg if {
  some rc in input.resource_changes
  rc.change.actions[_] == "create"
  not rc.change.after.tags.owner
  msg := sprintf("%s has no owner tag", [rc.address])
}
```

Test it with two fixtures, like any code: `policy/fixtures/bad.json` must produce the message,
`policy/fixtures/good.json` must produce nothing (`conftest verify` with unit tests, or two
`conftest test` runs with the expected exit codes).

## Skips

A skip carries the check id, a reason, an owner and, when temporary, a date. A skip without a reason
is a finding in review. Prefer fixing the code; a skip on a perimeter, IAM or data check needs the
owner OK like the change itself.
