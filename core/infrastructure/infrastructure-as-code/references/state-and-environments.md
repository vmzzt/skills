# State and environments

## Layout

```
infra/
  modules/<purpose>/        # reusable, no provider block, no backend
  envs/staging/             # root module: backend, provider, module calls, variables
  envs/production/          # same module calls, other variables, other state, other credentials
```

Workspaces of the CLI are acceptable for identical short-lived copies (preview environments); for
staging and production prefer separate root modules: a wrong `workspace select` must not be able to
apply staging variables to production.

## Backend checklist

| Item | Check |
|---|---|
| Remote backend with locking | `terraform init` prints the backend; a second concurrent plan waits or fails on the lock |
| Encryption at rest with a managed key | provider command in `../../_adapters/cloud/<provider>.md` (encryption row) |
| Versioning on | an older state version can be restored |
| Public access blocked | provider public-access check returns blocked |
| Access limited to the apply identity and break-glass | IAM policy of the bucket or container lists only them |
| Access logs on | a read of the state appears in the audit log |
| Delete protection | `prevent_destroy` on the backend resources and provider delete protection |

## Stuck lock

1. Read the lock info (who, when, operation) from the error.
2. Confirm no pipeline run or person holds it: the run listed is finished or cancelled.
3. `force-unlock <LOCK_ID>`; write it in the PR or the incident record.
Never release a lock held by a running apply: two writers corrupt the state.

## State surgery

Before `state mv`, `state rm`, `import` from the CLI:
1. `state pull > backup-<date>.tfstate`, stored as a secret, deleted when the change is closed.
2. Prefer the declarative blocks (`moved`, `import`, `removed`): they go through plan and review.
3. After the operation, `plan` must show only the intended difference.

## Promotion

The same commit goes staging first, then production. The production plan is reviewed on its own:
a plan that was empty in staging can destroy in production when the state differs.

## State: remote, locked, protected

- Remote backend only, with locking (a native lock file, `use_lockfile = true` on the S3
  backend, or the backend's built-in lock; the DynamoDB lock table is deprecated).
  Never `-lock=false`. A stuck lock is released with `force-unlock <id>` only after confirming no
  run holds it (`references/state-and-environments.md`).
- The state bucket or container: private, encrypted with a managed key, versioned, access logged,
  delete protected, reachable only by the apply identity and the break-glass role. OpenTofu can
  also encrypt state and plan files client side.
- A destructive command (`destroy`, `state rm`, `force-unlock`, deleting a snapshot or a state
  version) runs alone, never chained with other work, after a previous command printed its exact
  target; the owner approves that command by itself.
- Nobody edits state by hand. `state mv`, `state rm` and `import` run only with a backup of the
  state taken first (`state pull > backup.tfstate`, stored as a secret) and are reviewed like code.

## Code shape

1. **Pin everything.** `required_version` for the tool, `required_providers` with a version
   constraint, and the provider lock file committed. Modules from a registry pinned to an exact
   version; from git, pinned to a commit or tag, never a branch.
2. **Module = one purpose.** Inputs typed and validated (`validation` blocks), outputs only what a
   caller needs, no provider block inside a reusable module, no hidden defaults that open access
   (a module defaults to private, encrypted, logged; opening is an explicit input).
3. **Environments by root module or workspace with separate state**: each environment has its own
   state, its own credentials and its own apply job. Never one state for production and staging.
   Same module code, different variables (`references/state-and-environments.md`).
4. **No secret in code, variables files or state by choice**: read secrets from the vault at runtime
   or pass a reference (secret ARN, name, id); mark variables and outputs `sensitive = true`. The
   state still stores resource attributes in plain text, so the state is a secret (Step 3).
5. **Refactor without destroy**: rename with `moved` blocks, adopt existing resources with `import`
   blocks, drop from management with `removed` blocks. The plan of a refactor shows zero destroy.
6. **Protect the irreplaceable**: `prevent_destroy` on databases, key rings, state buckets and
   backup vaults; deletion protection enabled on the resource where the provider offers it.

## Drift

- Detect: a scheduled `plan -refresh-only` (or `plan -detailed-exitcode`, exit 2 means changes) per
  environment, with the owner OK for the schedule and a route for the result. `plan_summary.py`
  lists `resource_drift`.
- Decide per resource, never in bulk: the change outside code was an emergency fix (bring it into
  code), or unauthorized (revert by apply and open an incident when it touched perimeter, IAM or
  data). A console change to production without a record is a security event.

## Plan, review, apply

1. Local gate: `fmt -check`, `validate`, the code scan (Step 5). All exit 0 before a plan; the scan of the
   plan JSON runs right after it.
2. `plan -out=tf.plan` in the pipeline with the apply identity of the target environment, then
   `show -json tf.plan > plan.json` and
   `"$SKILLS_DIR/infrastructure-as-code/scripts/plan_summary.py" plan.json --repo <wt> --base <base>` (it reads the
   `.tf` diff from the worktree itself). Paste its output in the
   PR. The saved plan file is an artifact of that run; it holds sensitive values, so it is stored
   like a secret and expires with the run. The approval names the plan: commit, pipeline run,
   environment, state serial and `sha256sum tf.plan`.
3. Read the plan, not only the summary: every `replace` says why (the attribute that forces it);
   every destroy is intended and named in the PR. An unexpected change in a resource you did not
   touch is drift (Step 6), not noise.
4. **Apply exactly the reviewed plan**: the apply job checks `sha256sum tf.plan`, commit, run and
   environment against the approval and stops on any mismatch (two runs of one commit with other
   variables give other plans with the same counts); then `apply tf.plan`, never `apply` that plans again, never
   `-auto-approve` on an unsaved plan, never `-target` as routine (only in an incident, written in
   the record). If the code or the state moved after review, plan again and review again.
5. Apply runs in the pipeline with a protected environment (`delivery-pipeline` step 7): an
   approval from the owner for R3, short-lived credentials by OIDC, one apply at a time per state.
   No apply from a laptop to production.
6. After apply: a second plan must be empty; smoke the affected path (connect, resolve, call) from
   where the real client stands. Applied is not working.
