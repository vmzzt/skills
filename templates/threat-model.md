# Threat model: <feature or change>

Required when the change creates a route, a persisted field, an external integration, a job, a new
permission or a channel between processes. Without any of these, write "no new surface" and move on.

## Threats

| Threat (STRIDE) | Existing control (file:line) | Gap | Severity | Test that is born |
|---|---|---|---|---|
| e.g. cross-site request on the new route | `src/require-json.ts` | route not in the guarded list | Important | `csrf-content-type.test.ts` covers the route |
| e.g. account enumeration by the error message | `api/auth.ts` | message differs for existing and missing accounts | Important | uniform response plus regression test |

## Abuse cases

| Actor | Goal | Steps | Control that stops it |
|---|---|---|---|
| | | | |

## STRIDE reminder

- **Spoofing:** someone acts as another identity (session, account, service).
- **Tampering:** data changed in transit or at rest.
- **Repudiation:** an action with no trace of who did it.
- **Information disclosure:** data reaches someone who should not see it (including an extra field in a response).
- **Denial of service:** a route or job without limits becomes a hammer on the database or a provider.
- **Elevation of privilege:** an action runs with more power than the role should have.
