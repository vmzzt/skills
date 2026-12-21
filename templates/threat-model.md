# Threat model: <feature or change>

Required when: the list of `threat-model` Step 0. None of them: write "no new surface" and move on.

## Threats

| # | Boundary | STRIDE | Threat (one sentence) | Existing control (file:line) or "does not exist" | Gap | Severity | Test that is born |
|---|---|---|---|---|---|---|---|
| 1 | e.g. browser to API | T | cross-site request on the new route | `src/require-json.ts:12` | route not in the guarded list | Important | `csrf-content-type.test.ts` covers the route |
| 2 | e.g. public to API | I | account enumeration by the error message | `api/auth.ts:40` | message differs for existing and missing accounts | Important | uniform response plus regression test |

- New sensitive data: <field> -> in the log mask / audit sanitizer? (yes, file:line / no)
- New route: guard <x>, permission <y>, rate limit <z>, audit count +1 in <spec>
- Already exploited here: <past finding, link> -> covered by row <#>
- OWASP Top 10:2025 mapping: <category: rows>
- Controls to write: <output of `secure-coding` Step 1 for the risk and the themes of the rows>
- Money: double spend row <#>, replay row <#>, CSRF row <#> or "bearer only"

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
