---
name: infrastructure-as-code
description: >-
  Changes infrastructure through Terraform or OpenTofu safely: modules, remote state locked and
  protected, plan saved and reviewed before apply (plan_summary.py flags destroy, open network, IAM
  wildcard, public resource), policy as code, drift, environments, rollback. Use when writing or
  applying IaC. Gatilhos "terraform plan", "aplica o terraform", "cria o bucket", "módulo terraform",
  "drift", "estado travado", "tofu", "apply this plan", "IaC". Cloud controls are cloud-security.
---

# infrastructure-as-code

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Infrastructure changes are code changes with a wider blast radius: one `apply` can delete a database,
open a port to the internet or grant an admin role. The rule is simple: **no apply without a saved
plan that a human read**, and no change to perimeter, identity or data without the owner OK and a
way back that was proven.

Roles: `mechanical` runs `fmt`, `validate`, scanners and `plan_summary.py`; `standard` writes modules
and variables under review; `strong` reads every flagged plan, designs state moves, imports and
rollback. Controls (what a good IAM policy or network looks like) belong to `cloud-security`; this
skill owns how the change travels from code to the provider.

## Step 0. Inputs

1. Project profile: `cloud.provider`, `cloud.accounts`, `human_ok` (who may apply). Tool and version, state
   backend, policy tools and the pipeline that runs plan and apply: the code and the workflows; not
   there: the House rules of the profile, else ask once.
2. The current code, the lock file (`.terraform.lock.hcl`) and the last plan or apply run of the
   target environment (read them; do not assume the state matches the code).
3. Cloud adapter for the controls: `../_adapters/cloud/<provider>.md`.

## Step 1. Classify the change

| Change | Risk | Why |
|---|---|---|
| Tags, descriptions, outputs, formatting, a module refactor with `moved` blocks and an empty plan | R1 | nothing in the provider changes |
| New resource with no network exposure, no identity and no stored data (a log group, an alarm) | R2 | new thing, small blast radius |
| Perimeter (firewall, security group, route, load balancer, DNS, endpoint, WAF), identity (role, policy, binding, key), stored data (database, bucket, disk, key, backup), any destroy or replace | R3 | owner OK before apply; way back proven before apply |

`plan_summary.py` decides the floor: any flag other than `open-egress` makes the plan R3, whatever the
task said. Exit 0 is not a pass: it does not flag a new store, a listener or every public setting, so read
each address of the plan against this table; the higher risk wins. In `deliver-task`, mark the infrastructure row of `deliver-task/references/gate-selection.md`,
plus the perimeter, identity or data migration rows when they apply.

## Step 2. Code shape

Pin the tool, providers (lock file committed) and modules (exact version or commit). One purpose per
module, typed and validated inputs, private, encrypted and logged by default. One state, credentials
and apply job per environment. No secret in code or variables (vault references, `sensitive = true`;
the state is a secret). Refactor with `moved`, `import`, `removed`: zero destroy. `prevent_destroy`
and deletion protection on databases, keys, state buckets and backup vaults. Detail:
`references/state-and-environments.md`.

## Step 3. State: remote, locked, protected

Remote backend with locking (never `-lock=false`; `force-unlock` only after confirming no run holds
the lock); the state store private, encrypted, versioned, logged, delete protected, reachable only by
the apply identity and break-glass. A destructive command (`destroy`, `state rm`, `force-unlock`)
runs alone after its target was printed, with the owner OK for that command. Nobody edits state by
hand; `state mv`, `state rm` and `import` only after a state backup, reviewed like code. Detail:
`references/state-and-environments.md`.

## Step 4. Plan, review, apply

1. `fmt -check`, `validate` and the code scan (Step 5) exit 0 before a plan; the scan of the plan JSON
   runs right after it.
2. `plan -out=tf.plan` in the pipeline with the apply identity of the environment, `show -json` and
   `"$SKILLS_DIR/infrastructure-as-code/scripts/plan_summary.py" plan.json --repo <wt> --base <base>` pasted in the PR
   (it reads `.tf`, `.tofu` and their `.json` forms against `<base>` on the worktree itself, and any override file changed is R3; never a saved diff file; without them
   `prevent_destroy` is `not covered` and the exit is 1; a `prevent_destroy` added on another resource never offsets one removed); the plan
   file is stored like a secret. Record its identity: commit, pipeline run, environment, state serial
   and `sha256` of `tf.plan`.
3. Read the plan: every `replace` says why, every destroy is named in the PR, an unexpected change is
   drift (Step 6).
4. Apply exactly the reviewed plan (`apply tf.plan`): the apply job recomputes the `sha256` of
   `tf.plan` and checks commit, run and environment against the approval; any mismatch stops the
   apply. Never re-plan on apply, `-auto-approve` on an unsaved plan, or routine `-target`; moved code
   or state means a new plan and review.
5. Apply only in the pipeline with a protected environment (`delivery-pipeline` step 7), OIDC, one
   apply per state; never from a laptop to production. After apply a second plan is empty and the
   path is smoked from where the client stands. Detail: `references/state-and-environments.md`.

## Step 5. Policy as code

Scan the code and the plan JSON before any human reads it; the human reads what the tool cannot judge.

| Tool | Runs on | Use |
|---|---|---|
| Checkov | code and plan JSON | built-in checks for common misconfigurations (public bucket, open port, unencrypted store) |
| Trivy (`trivy config`) | code | misconfiguration checks, the same tool that scans images in `containers` |
| OPA / Conftest (Rego) | plan JSON | the house rules no built-in check knows (tags, allowed regions, allowed instance sizes, who may own a role) |

A skipped check carries an inline reason and an owner (`#checkov:skip=<check>:<reason>`); a skip
without a reason is a finding. New house rule: write the Rego policy with a failing and a passing
plan fixture, like any test (`references/policy-as-code.md`). Versions and commands: `references/tools.md`.

## Step 6. Drift

A scheduled `plan -refresh-only` (or `-detailed-exitcode`) per environment, with the owner OK and a
route for the result. Decide per resource, never in bulk: an emergency fix comes into code; an
unauthorized change is reverted by apply, and an incident when it touched perimeter, IAM or data
(`references/state-and-environments.md`).

## Step 7. Rollback

Write the way back in the PR before apply, and prove it where it is cheap to fail:

Way back and proof before apply per change (config attribute, stateless replace, stored data, perimeter or IAM): table in `references/rollback-and-tests.md`.

Never break access in production without a proven way back: if the way back is "recreate the role
from the console", the change is not ready.

## Step 8. Tests that are born

Tests per change (new module, house rule, refactor, flagged plan): table in `references/rollback-and-tests.md`.

## Step 9. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md`.
