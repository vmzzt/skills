# Sources: api-security-testing

Checked on 2026-12-08 against the primary page.

- OWASP API Security Top 10, 2023 edition. https://owasp.org/API-Security/editions/2023/en/0x11-t10/ .
  Rank 3 of 2023 merges the 2019 "Excessive Data Exposure" and "Mass Assignment".
- OWASP Application Security Verification Standard 5.0.0 (30 May 2025): chapters 3 (web frontend:
  cookies 3.3, headers and CORS 3.4), 4 (API and web service, GraphQL 4.3), 8 (authorization), 9
  (self-contained tokens), 12 (secure communication), 13.4 (unintended information leakage), 15.3
  (mass assignment 15.3.3, SSRF redirects 15.3.2), 16.5 (error handling).
  https://github.com/OWASP/ASVS/tree/v5.0.0/5.0/en .
- OWASP Top 10:2025, A01:2025 Broken Access Control, A02:2025 Security Misconfiguration.
  https://owasp.org/Top10/2025/ . OWASP Top 10:2021, A10:2021 Server-Side Request Forgery.
  https://owasp.org/Top10/2021/ .
- OWASP Cheat Sheet Series: Authorization, Mass Assignment, Server Side Request Forgery Prevention,
  REST Security, HTTP Headers, Session Management. https://cheatsheetseries.owasp.org/ .
- ZAP baseline scan (Docker): `zap-baseline.py`, exit codes 0 success, 1 at least one FAIL, 2 WARN and
  no FAIL, 3 other failure; image `ghcr.io/zaproxy/zaproxy:stable`.
  https://www.zaproxy.org/docs/docker/baseline-scan/ . API scan: https://www.zaproxy.org/docs/docker/api-scan/ .
- NIST SP 800-218 SSDF 1.1, PW.8.2 (scope, design and run tests of executable code, including
  dynamic testing). https://csrc.nist.gov/pubs/sp/800/218/final .
- MITRE CWE: CWE-639 Authorization Bypass Through User-Controlled Key, CWE-285 Improper Authorization,
  CWE-915 Improperly Controlled Modification of Dynamically-Determined Object Attributes, CWE-918
  SSRF, CWE-770 Allocation of Resources Without Limits, CWE-942 Permissive Cross-domain Policy.
  2025 CWE Top 25: https://cwe.mitre.org/top25/ .
- testssl.sh. https://github.com/testssl/testssl.sh .
