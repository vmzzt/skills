# Special paths

| Situation | Path |
|---|---|
| Investigation only, no code | `study` (mode study): questions, stamped evidence, cold check, report. A bug with a cause to find: `debugging`. No branch. |
| Text to check before it goes out (card comment, PR body, doc, message) | `study` (mode verify-text) by an agent that did not write the text. |
| Task badly described, no code yet | `task-intake` alone: brief, discovery, questions, description for the owner OK. |
| Build and install on a target only | `release-install`: receipt, hash on the target, version read back, finish line on the target. |
| Change without PR (config, data, registration) | Intake, G0, G1, G2. Execute only with owner OK. Prove where it was applied (read back). Record in the tracker. Final state `proven in <env>` or `in QA`. Touching production data by hand: record the exact statement in `records.deliveries`. |
| Infra only | Same gates. Pre-PR check is the infra one: render every environment, schema-valid manifests, secret scan on the diff. State who applies and the order (lower environments first, restart when config is read at boot). Terraform or OpenTofu: `infrastructure-as-code` (saved plan, `plan_summary.py`); containers: hadolint, Trivy config and Checkov (`containers`); perimeter or identity: R3 by `cloud-security` step 1. |
| Review of someone else's PR | Call `review` in third-party mode directly. No matrix pre-flight. Output is the verdict, the findings and the feedback text for the author, for the owner to send; a fix only when the owner asks, as a separate patch. Never comment, approve or merge. |
| Answer to a review on our PR | `review-round.md` (same PR, one row and red test per comment, one review on the delta, one pre-PR check, replies and push after the owner OK; a fast-lane PR without a trigger goes to `fast-lane` Step 7). |
| Someone else pushed to our PR | Update with `pull --rebase` without force. Re-read the matrix. Their commit is a new code state: the review record and the pre-PR check of the old head no longer hold (`ship` Step 1). Run `review` on the delta (old head to new head) and the pre-PR check once on the new head before merge. Green team CI alone does not cover it. |
| Task in 2 or more repos | One matrix, one review over all diffs together, one pre-PR check per repo, one PR per repo with the same task id, deploy order written in every PR. |
| Problem reported by a teammate | Intake to G2. Tell the owner: problem, solution, whether it becomes a PR. Prove with screenshot. Proceed on the owner's word. |
| Missing access | Ask only for the access, to whoever grants it, through the owner. Register the blocker with date. |
| Production broken (hotfix) | Only if the profile defines a hotfix path. Minimal fix with regression test, [Spec axis and Guard axis](glossary.md#spec-axis) review on the delta, merge per profile, full review afterwards on the merged diff. |

## Size found after the diff

The code is ready and the scan of the WIP commit prints `"size_only": true`: the changed lines of row 10 are the only
verified signal. No hint was confirmed, and the task fits one day and one repository with no contract change. The code
stays; it does not go back to the spec.

1. Save the scan outside git and make the short matrix, one row per item of the request with the test that proves it:
   `"$SKILLS_DIR/deliver-task/scripts/new_matrix.py" <task> --title "<title>" --base <base> --request <file with the text> --link <where it is> --scan <scan.json>`.
2. Complete the rows. `"$SKILLS_DIR/deliver-task/scripts/check_matrix.py" <matrix> --stage ship --scan <scan.json> --base <base>`
   exits 0; a new commit needs a new scan.
3. Independent `review` at R2, then `ship`. Above 400 lines the scan asks to split: split, or write in the PR why not.

Any other trigger, or an item the check refuses as vague: the normal path, from `deliver-task` Step 1.

Waiting is not a gate: register the blocker (who, what, since when) and take the next task, below the
work-in-progress cap of `deliver-task` Step 4.
