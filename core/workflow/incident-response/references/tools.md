# Tools: incident-response

No tool judges a postmortem. The template `references/postmortem-template.md` is the structure; a
human review is the gate. Timeline data comes from the systems that already record it.

| Job | Source |
|---|---|
| Timeline (deploys, alerts, pages) | CI run history (`gh run list`), the alerting tool, the chat channel of the incident |
| Changes around the start | `git log --since` on the deployed branch |
| Secrets exposed during the incident | gitleaks over the logs and messages that were shared |

## Fast lane

None: an incident is always slow lane.

## During the incident

```bash
git log --oneline --since "2026-12-09 10:00" origin/main      # what changed before the start
gh run list --workflow deploy.yml --limit 10                  # recent deploys
gitleaks dir ./incident-logs --redact                         # before sharing logs outside the team
```

## Reading the result

Copy times with their time zone into the timeline of the template. Every action item has an owner
and a date.

## Only a human decides

- The severity (SEV1 to SEV3) and who is told.
- The root cause statement and the action items; the review is blameless.
- When the incident is closed.

## Sources (checked 2026-12-09)

- https://sre.google/sre-book/postmortem-culture/
- https://cli.github.com/manual/gh_run_list
- https://github.com/gitleaks/gitleaks
