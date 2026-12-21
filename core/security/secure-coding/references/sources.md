# Sources: secure-coding

Checked on 2026-12-08 against the primary page.

- OWASP Application Security Verification Standard 5.0.0, published 30 May 2025: levels 1 to 3,
  requirement id format `<chapter>.<section>.<requirement>`, chapters 1 to 17 (Encoding and
  Sanitization, Validation and Business Logic, Web Frontend Security, API and Web Service, File
  Handling, Authentication, Session Management, Authorization, Self-contained Tokens, OAuth and OIDC,
  Cryptography, Secure Communication, Configuration, Data Protection, Secure Coding and Architecture,
  Security Logging and Error Handling, WebRTC). Requirement ids and levels in `controls.json` were
  taken from the chapter files of the tag.
  https://owasp.org/www-project-application-security-verification-standard/ ,
  https://github.com/OWASP/ASVS/tree/v5.0.0/5.0/en .
- OWASP Top 10:2025 (A01 Broken Access Control, A02 Security Misconfiguration, A03 Software Supply
  Chain Failures, A04 Cryptographic Failures, A05 Injection, A06 Insecure Design, A07 Authentication
  Failures, A08 Software or Data Integrity Failures, A09 Security Logging and Alerting Failures, A10
  Mishandling of Exceptional Conditions); CWE lists read from each category page.
  https://owasp.org/Top10/2025/ .
- OWASP Top 10:2021. https://owasp.org/Top10/2021/ .
- ASVS 5.0 chapters re-read on 2026-12-08 for the themes csrf (3.3, 3.5, 4.4.2), oauth-oidc
  (chapter 10), concurrency (2.3.3, 2.3.4, 15.4), resource (2.4, 15.2.2, 4.3.1, 5.2) and privacy
  (chapter 14). CSRF lives in 3.5 Browser Origin Separation, not in chapter 8 Authorization.
  https://github.com/OWASP/ASVS/tree/master/5.0/en .
- OWASP API Security Top 10 2023, item 4 Unrestricted Resource Consumption. https://owasp.org/API-Security/ .
- LGPD, Law 13.709/2018 (arts. 6, 7, 11, 14, 15, 16, 18, 19, 33 to 38, 46, 48, 49);
  Resolutions CD/ANPD 15/2024 and 19/2024.
  https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm .
- GDPR, Regulation (EU) 2016/679, Official Journal of the EU L 119 of 4 May 2016 (arts. 5, 6, 8, 9,
  12, 15 to 22, 25, 30, 33 to 35, 44 to 49). https://eur-lex.europa.eu/eli/reg/2016/679/oj .
- 2025 CWE Top 25 Most Dangerous Software Weaknesses (page updated 29 January 2026).
  https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html .
- OWASP Cheat Sheet Series: Input Validation, Cross Site Scripting Prevention, SQL Injection
  Prevention, OS Command Injection Defense, Authentication, Password Storage, Forgot Password,
  Authorization, Session Management, JSON Web Token for Java (algorithm and claim checks),
  Cryptographic Storage, Secrets Management, Error Handling, Logging, File Upload, Server Side Request
  Forgery Prevention, Deserialization, XML External Entity Prevention, Mass Assignment, Prototype
  Pollution Prevention. https://cheatsheetseries.owasp.org/ .
- NIST SP 800-63B-4, Digital Identity Guidelines: Authentication and Authenticator Management (final
  2025), section 3.1.1.2 Password Verifiers: 15 characters minimum for a single-factor
  password, 8 only when the password is part of multi-factor authentication, 64 or more accepted.
  Re-read on 2026-12-08 together with ASVS 5.0 6.2.1 and 11.4.2 and the OWASP Password Storage Cheat
  Sheet (argon2id, scrypt, bcrypt 72 bytes, PBKDF2 600,000). https://pages.nist.gov/800-63-4/sp800-63b.html .
- NIST SP 800-218 SSDF 1.1 (February 2022): PW.5.1 (follow secure coding practices), PW.1.1 (risk
  modeling feeds the requirements), PW.8.2 (tests of executable code).
  https://csrc.nist.gov/pubs/sp/800/218/final .
