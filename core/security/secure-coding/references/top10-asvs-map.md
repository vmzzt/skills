# Map: theme, ASVS 5.0 level, OWASP Top 10, CWE

The data lives in `scripts/controls.json` (single source); this page explains how to read it.

## ASVS level by risk

| Risk (deliver-task) | ASVS 5.0 level | Meaning |
|---|---|---|
| R0 | none | no behavior change; no requirement to verify |
| R1 | level 1 | the minimum, about 20% of the requirements, first layer of defense |
| R2 | level 2 | the target of most applications, levels 1 and 2 (about 70%) |
| R3 | level 3 | money, auth, permission, tenant, secrets: all three levels on the themes the change touches |

Money (trait `money`) always brings `concurrency`, `csrf`, `resource` and `session` besides input,
authz and errors-logs: double spend and replay are the money bugs that a status-code test never sees.

ASVS says the organization picks the level by its risk; this table is that decision for a single
change. A house rule of the profile may raise the floor, never lower it (for example, level 2 for every change of a regulated product).
ASVS levels are cumulative. A requirement id (`8.2.2`) is chapter, section, requirement; cite it with
the version (`v5.0.0-8.2.2`) in reports that leave the team.

## Themes to categories

| Theme | OWASP Top 10:2025 | OWASP Top 10:2021 | CWE (in bold: in the 2025 CWE Top 25) | ASVS 5.0 chapters |
|---|---|---|---|---|
| input | A05 Injection, A06 Insecure Design | A03, A04 | **CWE-20** | 2 (validation and business logic), 1.1 |
| output | A05 Injection | A03 | **CWE-79** | 1.2, 1.3, 3.2 |
| injection | A05 Injection | A03 | **CWE-89**, **CWE-78**, **CWE-77**, **CWE-94** | 1.2, 1.3 |
| authn | A07 Authentication Failures | A07 | **CWE-306**, CWE-307 | 6, 11.4.2 |
| authz | A01 Broken Access Control; A08 for mass assignment | A01 | **CWE-862**, **CWE-863**, **CWE-639**, **CWE-284**, CWE-915 | 8, 15.3 |
| csrf | A01 Broken Access Control | A01 | **CWE-352**, CWE-1275, CWE-346 | 3.5 (Browser Origin Separation), 3.3.2, 4.4.2 |
| oauth-oidc | A07 Authentication Failures, A01 | A07, A01 | CWE-287, **CWE-352**, CWE-601 | 10 (OAuth and OIDC) |
| concurrency | A06 Insecure Design | A04 | CWE-362, CWE-367, CWE-837 | 2.3.3, 2.3.4, 15.4 |
| resource | A06 Insecure Design (API Top 10 2023: resource consumption) | A04 | **CWE-770**, CWE-400, CWE-799 | 2.4, 15.2.2, 4.3.1, 5.2 |
| privacy | A01, A04 | A01, A02 | CWE-359, **CWE-200** | 14 (Data Protection) |
| llm | A05 Injection, A01 | A03, A01 | **CWE-77**, **CWE-79**, **CWE-770** | none (OWASP Top 10 for LLM Applications 2025) |
| session | A07 Authentication Failures | A07 | CWE-384, CWE-613 | 7, 9, 3.3 |
| crypto | A04 Cryptographic Failures | A02 | CWE-327, CWE-330, CWE-916 | 11 |
| secrets | A07 (hard-coded credentials), A04, A02 Security Misconfiguration | A07, A02, A05 | CWE-798, **CWE-200** | 13.3, 14 |
| errors-logs | A09 Security Logging and Alerting Failures, A10 Mishandling of Exceptional Conditions | A09, A04 | CWE-209, CWE-532 | 16 |
| upload | A06 Insecure Design, A01 | A04, A01 | **CWE-434**, **CWE-22** | 5 |
| ssrf | A01 Broken Access Control | A10 | **CWE-918** | 1.3.6, 15.3.2, 13.2 |
| deserialization | A08 Software or Data Integrity Failures, A02 (XXE) | A08, A05 | **CWE-502**, CWE-611, CWE-1321 | 1.5, 15.3 |

What changed from 2021 to 2025 that matters here: SSRF folded into Broken Access Control (A01);
"Vulnerable and Outdated Components" became A03:2025 Software Supply Chain Failures (skill
`supply-chain`); A10:2025 Mishandling of Exceptional Conditions is new (fail closed, no leaking
errors); Security Misconfiguration rose to A02.

## Memory-safe languages and the CWE Top 25

Out-of-bounds write and read, use after free, buffer overflows and null dereference (CWE-787, 125,
416, 120, 121, 122, 476 in the 2025 list) concern native code: in Rust they live only in `unsafe`
blocks and FFI (adapter `rust/security.md`); in C# in `unsafe` and interop. In TypeScript and Python
they come back through native addons and extensions, which is a `supply-chain` concern.
