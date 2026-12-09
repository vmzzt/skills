# Sensitive data

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Sensitive data

- Classify every new field: public, internal, personal, sensitive personal (health, biometrics,
  ethnicity, religion, financial, children), secret (password, token, key).
- Personal and sensitive: purpose written; minimum collected; retention defined; encrypted at rest
  where the profile requires; access restricted; excluded from logs, analytics exports and test
  fixtures; deletion path exists (right to erasure).
- Secrets: hashed (passwords with a slow password hash) or encrypted with a managed key; never in
  plain columns.
- Copies of production to lower environments are masked or synthetic. Fixtures never contain real
  personal data.
- Migrations that move personal data across systems or regions need the owner OK.
