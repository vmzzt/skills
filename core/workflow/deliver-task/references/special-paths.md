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
| Answer to a review on our PR | Mark the review-round row of `gate-selection.md`. Each review comment becomes a matrix row and a row of the `review` response table. Fix all items of the round together, each with its test. `review` on the delta once, pre-PR check once. One short reply per comment with the commit link. Push and replies go out in the exit package. |
| Someone else pushed to our PR | Update with `pull --rebase` without force. Re-read the matrix. Their commit is a new code state: the review record and the pre-PR check of the old head no longer hold (`ship` Step 1). Run `review` on the delta (old head to new head) and the pre-PR check once on the new head before merge. Green team CI alone does not cover it. |
| Task in 2 or more repos | One matrix, one review over all diffs together, one pre-PR check per repo, one PR per repo with the same task id, deploy order written in every PR. |
| Problem reported by a teammate | Intake to G2. Tell the owner: problem, solution, whether it becomes a PR. Prove with screenshot. Proceed on the owner's word. |
| Missing access | Ask only for the access, to whoever grants it, through the owner. Register the blocker with date. |
| Production broken (hotfix) | Only if the profile defines a hotfix path. Minimal fix with regression test, [Spec axis and Guard axis](glossary.md#spec-axis) review on the delta, merge per profile, full review afterwards on the merged diff. |

Waiting is not a gate: register the blocker (who, what, since when) and take the next task, below the
work-in-progress cap of `deliver-task` Step 4.
