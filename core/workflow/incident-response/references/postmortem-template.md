# Incident and postmortem template

One file per incident. The timeline is written during the incident; the other sections after it.
The gate is the list of `SKILL.md` Step 5 item 5, read by a person.

```markdown
# <yyyy-mm-dd> <short title>

Severity: SEV1 | SEV2 | SEV3
Incident lead: <role>
Status: open | mitigated | resolved | postmortem done
Caused by deploy: <tag> | none
Fixed by deploy: <tag of the unplanned deploy that fixed it, comma separated> | none
Security incident: no
<!-- "yes" for data exposure, intrusion, a leaked credential that was used, or active exploitation
(incident-response step 6); then also write these three lines with one value each:
Personal data affected: yes | no | unknown
Credentials exposed: yes | no | unknown
Notification law: LGPD | GDPR | LGPD, GDPR | none (the profile says which applies) -->

## Summary
Two or three sentences: what users saw, for how long, what stopped it.

## Impact
Who was affected (segment, share of users or requests), what failed, data or money affected, SLO
budget consumed.

## Timeline

All times in one zone, written as it happens. Markers in brackets: [start], [detected], [mitigated],
[resolved]; each appears once. A security incident adds [aware] (the lead confirmed a security
incident, or that personal data was affected: the notification clock starts here), [evidence] (logs,
disk or memory and the failing artifact copied, with sha256, before any rollback, restart or scale
down), [revoked] (exposed credentials revoked and rotated), [notified-authority] and
[notified-subjects].

| Time | Event |
|---|---|
| 2026-12-08 14:02 | [start] deploy 1.8.0 reaches 100% of production |
| 2026-12-08 14:09 | [detected] burn rate alert on checkout errors |
| 2026-12-08 14:15 | lead approves rollback to 1.7.3 |
| 2026-12-08 14:21 | [mitigated] checkout error rate back under the SLO threshold |
| 2026-12-08 14:40 | [resolved] 15 min stable, journey checkout passes on production |

## Detection
How it was detected (alert, user report, someone looking). Would an alert have caught it earlier?

## Root cause
The mechanism, with file:line and the commit, found with debugging after the mitigation. Which
system let it reach production (missing test, missing check, unclear signal).

## Mitigation
What stopped the harm and why that option was chosen.

## Notification
Security incident with personal data only (otherwise leave empty). One line each:
Authority: notified <YYYY-MM-DD HH:MM>, <protocol> | not required: <reason, who decided>
Data subjects: notified <YYYY-MM-DD HH:MM>, <channel> | not required: <reason, who decided>
Record kept: <where the incident record is kept, and for how long>

## What went well

## What went wrong

## Action items

| Action | Kind | Owner | Due | Ticket |
|---|---|---|---|---|
| Regression test for the null discount path | prevent | backend team | 2026-12-12 | TRK-101 |
| Alert on checkout 5xx at 2% for 5 min | detect | platform team | 2026-12-15 | TRK-102 |

Kind: prevent, detect or mitigate.
```

Rules:

- Blameless: describe systems and decisions. "Human error" is never a root cause.
- Every action item has an owner, a due date (YYYY-MM-DD) and a ticket in the tracker of the profile.
- No customer data, secret or personal name in the file; roles instead of names.
- Security incident: compute `lgpd_deadline` and `gdpr_deadline` from [aware]
  as soon as the header says personal data is affected (weekends and national holidays skipped in the first).
