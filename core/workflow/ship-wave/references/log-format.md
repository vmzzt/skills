# Wave log format

One JSON object per line (JSON Lines), appended by `wave_log.py append`, checked by
`wave_log.py check`. The path is `wave.log` of the profile (default `.agent/wave-log.jsonl`). The
log only grows: `check --previous <log at the base>` fails when an old line changed or vanished.

| Field | Value | Rule |
|---|---|---|
| `date` | `YYYY-MM-DD` | the day the outcome was reached |
| `ticket` | tracker key | |
| `pr` | URL or `null` | full URL |
| `merge_sha` | commit or `null` | the merge commit; `incident-response` Step 7 joins on it |
| `target` | branch merged into | an agent merge only into the integration branch |
| `policy` | 12 hex characters | the hash `roles.py` printed (of the parsed tables: comments do not change it); `append` refuses another one; `check` reports a line of an older hash as "old policy" |
| `level_triage`, `level_scan`, `level_final` | `R0` to `R3` | scan: `risk_scan.py` on the merged head, required unless the result is stopped, needs-human or waiting-human; the merge level is the highest of the three |
| `owner_override` | `{date, approval, text?}` | required when `level_final` is below triage or scan: `approval` is the id of the Step 3 approval, present in the approval record (`--approvals`, JSON Lines `{"id", "date", "ticket", "from", "to"}`, read from the base ref, `origin/main` by default) with the same date, for this ticket, lowering from the highest of triage and scan to `level_final`; `text` is only a note, free text is no approval; then the merge level is `level_final` |
| `stages` | `{stage: {role, tool, model, account, level, climb, strong_failures}}` | `level`: the level in force when the stage ran (default `level_final`), never below `level_triage` (or `level_final` when the owner lowered it); role never below the cell of that level; above it one role with `climb.reason`; `frontier` only with `strong_failures` >= 2; on a merge, review and security-review also meet the merge level |
| `review` | `{type, seats, rounds, first_pass}` | `type` agent, human or both; every seat names a tool with a role table; seats as the policy asks at the merge level; more than `--max-rounds` (default 3) on an agent-reviewed merge fails |
| `cost` | `n/d` or `<number> <unit>` | read from the runtime; never an estimate |
| `merged_by` | `agent`, `person` or `null` | `person` at every `human-merge: yes` level |
| `post_deploy` | `green`, `red`, `none-listed`, `not-deployed` | `not-deployed` on a merged ticket needs `deploy_note`; `red` makes the result `reopened` |
| `result` | `merged`, `waiting-human`, `needs-human`, `stopped`, `reopened` | a `reopened` line keeps its `merge_sha`: the escape report counts it as merged |

Example (one line, wrapped here for reading):

```json
{"date": "2026-12-18", "ticket": "TRK-7", "policy": "e4948b0a635a", "level_scan": "R2", "pr": "https://git.example.com/acme/app/pull/41",
 "merge_sha": "3f2a9c1", "target": "dev", "level_triage": "R2", "level_final": "R2",
 "stages": {"triage": {"role": "mechanical", "tool": "tool-a", "model": "<id>", "account": "team"},
            "spec": {"role": "strong", "tool": "tool-a", "model": "<id>", "account": "team"},
            "test-author": {"role": "standard", "tool": "tool-a", "model": "<id>", "account": "team"},
            "implement": {"role": "strong", "tool": "tool-a", "model": "<id>", "account": "team",
                          "climb": {"reason": "two red CI rounds on the same contract test"}},
            "review": {"role": "standard", "tool": "tool-b", "model": "<id>", "account": "personal"},
            "security-review": {"role": "ci-only"}},
 "review": {"type": "agent", "seats": [{"seat": "spec-guard", "tool": "tool-b"}], "rounds": 2, "first_pass": false},
 "cost": "n/d", "merged_by": "agent", "post_deploy": "green", "result": "merged"}
```

`tool-a` and `tool-b` stand for the names of `install/roles.<tool>.yaml`; `<id>` is the model the
table gave at dispatch time (the table may change later; the log keeps what ran).
