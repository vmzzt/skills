# Security incident: evidence, containment, notification clock

Read with `incident-response` step 6. The goal does not change (stop the harm), but three things
change: the running state is evidence, a credential the attacker holds keeps the harm going after a
rollback, and a law starts a clock the root cause does not stop.

## 1. Is it a security incident?

| Signal | Security incident | Not one (normal branch) |
|---|---|---|
| Data of one user or customer readable by another, or by anyone | yes | |
| Login, token or key used from an unknown source; a new admin account nobody created | yes | |
| An indicator of compromise of a threat feed matches our logs (`vulnerability-management` threat intel) | yes | |
| A secret in a public commit, used by someone | yes | |
| A secret in a commit or a log, no sign of use | | `vulnerability-management` rank 1: revoke and rotate in hours |
| A CVE in a dependency, no sign of exploitation | | `vulnerability-management` |
| Outage with no data reached and no access gained | | normal branch |

Doubt counts as yes until the lead decides; downgrading later costs a header line, upgrading late
costs the evidence and part of the clock.

## 2. Evidence before rollback

Order: isolate, copy, record, then change. Each copy is its own production action with the lead OK.
Revoking credentials (section 3) is not a change of that kind: it runs in parallel with the
copy and never waits for it.

| What | How (adapt to the profile's platform) | Record |
|---|---|---|
| Container logs | `kubectl logs <pod> --all-containers --timestamps > pod.log` (also `--previous` for a restarted container) | sha256, where kept |
| Pod and node state | `kubectl get pod <pod> -o yaml`, `kubectl describe pod <pod>`; node: the provider's disk snapshot | snapshot id |
| Access and audit logs of the window | the gateway, load balancer, database audit and cloud audit trail, from `[start]` minus one hour | query, row count, sha256 |
| The failing artifact | image digest and build id of the running version, not only the tag | digest |
| Memory | only when the profile has the tool and the lead asks; a reboot erases it | tool, sha256 |

- Isolate instead of kill: a network policy that denies all traffic, the instance moved to a
  quarantine security group, the account disabled. The state stays for the copy.
- The copy goes to storage the compromised credentials cannot reach or delete (another account or
  a write-once bucket). Write the sha256 of each file into the timeline row.
- Only after `[evidence]`: rollback, restart, redeploy, scale down. A timeline row that
  ran one of them before `[evidence]` is a finding in the postmortem.

## 3. Contain credentials

1. List what the attacker had or could read: secrets in the exposed environment, tokens in the
   logs, API keys of the affected service, sessions of the affected accounts, CI secrets when the
   pipeline was the way in.
2. Revoke at the issuer (the provider console or API), then rotate: a new value deployed from the
   vault. Removing the line from the repository or the environment file does not revoke anything.
3. End sessions of the affected accounts and force a password reset when passwords or their hashes
   were exposed.
4. Check the use after the revocation: requests with the old key are now refused (the issuer's log).
5. One `[revoked]` row when the list is done; one row per action before it.

## 4. The notification clock

The lead and the data protection officer (`incident.data_officer`) decide; the agent computes the dates,
drafts the texts and records the decision. The agent never sends a notice.

| | LGPD (Brazil) | GDPR (EU) |
|---|---|---|
| Duty | art. 48: notify the national authority (ANPD) and the data subjects of an incident that may cause relevant risk or harm | art. 33: notify the supervisory authority unless the breach is unlikely to result in a risk |
| Deadline to the authority | 3 working days from the controller learning that personal data was affected (Resolution CD/ANPD 15/2024) | 72 hours from becoming aware; later only with the reasons for the delay |
| Data subjects | also 3 working days (Resolution CD/ANPD 15/2024) | art. 34: without undue delay when the risk to them is high |
| Processor | tells the controller; the controller notifies | art. 33(2): tells the controller without undue delay |
| Facts still unknown | a complementary notice later; the first one goes on time | information in phases, art. 33(4) |
| Record | keep the incident record (the incident file and its evidence) for at least 5 years | document every breach, notified or not, art. 33(5) |

Compute both deadlines from `[aware]`:

- `lgpd_deadline`: the day of `[aware]` does not count; skip weekends and the national
  holidays, count by hand and write the days counted; the deadline is 23:59 of the 3rd working day. No
  holiday calendar at hand: skip only weekends, so the date can come out earlier, never later.
- `gdpr_deadline`: `[aware]` + 72 hours, calendar hours.
- All times in the zone of the timeline.

When `incident.notification_law` is another one, write its deadline in that field and in the first
update. Empty: ask the lead which law applies, never assume `none`.

## 5. Notice drafts

To the authority (the lead fills and sends through the authority's form):

```text
Controller and contact of the data protection officer: <incident.data_officer>
What happened: <one sentence, the mechanism without exploit detail>
When: started <start>, detected <detected>, confirmed <aware>
Data affected: <categories, e.g. name, e-mail, document number; sensitive data yes/no>
People affected: <number or best estimate, and how it was counted>
Measures taken: <containment, revocation, mitigation, with times>
Risks to the people: <what someone could do with the data>
Measures for the people: <password reset, monitoring, contact channel>
Still unknown: <what a complementary notice will add>
```

To the affected people: what happened, which of their data, what was done, what they should do now
(change a password, watch for messages that ask for data), the contact. Plain words, no blame, no
exploit detail, no data of other people.

## 6. In the record

Header lines to fill: `Security incident`, `Personal data affected`, `Credentials exposed`,
`Notification law`. Markers: `[aware]`, `[evidence]`, `[revoked]`, `[notified-authority]`,
`[notified-subjects]`. Section `## Notification` with `Authority:` and `Data subjects:`, each
"notified <time>" or "not required: <reason, who decided>". The postmortem gate fails on a missing
marker, a late notice, "unknown" personal data at close, or a notification line without a decision.
