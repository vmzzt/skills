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
| `level_triage`, `level_final` | `R0` to `R3` | a lower final level needs `level_reason` (the owner's) |
| `stages` | `{stage: {role, tool, model, account, climb, strong_failures}}` | role never below the policy cell; above it one role with `climb.reason`; `frontier` only with `strong_failures` >= 2 |
| `review` | `{type, seats, rounds, first_pass}` | `type` agent, human or both; seats as the policy asks at the final level |
| `cost` | `n/d` or `<number> <unit>` | read from the runtime; never an estimate |
| `merged_by` | `agent`, `person` or `null` | `person` at every `human-merge: yes` level |
| `post_deploy` | `green`, `red`, `none-listed`, `not-deployed` | `not-deployed` on a merged ticket needs `deploy_note` |
| `result` | `merged`, `waiting-human`, `needs-human`, `stopped`, `reopened` | |

Example (one line, wrapped here for reading):

```json
{"date": "2026-12-18", "ticket": "TRK-7", "pr": "https://git.example.com/acme/app/pull/41",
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
