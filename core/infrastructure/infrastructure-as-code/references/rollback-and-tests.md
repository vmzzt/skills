# Rollback per change and tests that are born

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| Change | Way back | Proof before apply |
|---|---|---|
| Config attribute | revert the commit, plan, apply | the revert plan is the inverse of the forward plan |
| Replace of a stateless resource | create before destroy (`create_before_destroy`), traffic moves last | staging run of the same plan |
| Stored data (database, bucket, disk, key) | restore from the named backup or snapshot, time measured | a restore of THAT backup or snapshot (or one taken by the same job, under the same key, restored by the same identity and path) in a non-production copy, with its time measured; a restore of another backup or key does not prove this way back (`cloud-security` step 6) |
| Perimeter or IAM that can lock you out | keep the old path open until the new one is proven, then remove it in a second change | break-glass access tested; a session open on the old path during apply |

| Change | Test |
|---|---|
| New module | `terraform test` / `tofu test` with a plan-only run that asserts the defaults (private, encrypted) |
| House rule | Rego policy with a failing and a passing plan fixture |
| Refactor | plan shows zero destroy and zero create (only `moved`) |
| Flagged plan | `plan_summary.py` output in the PR and the owner OK recorded |
