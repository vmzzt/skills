# Sources: supply-chain

Checked on 2026-12-08 against the primary page (version and date as published).

- OWASP Top 10:2025, A03:2025 Software Supply Chain Failures and A08:2025 Software or Data Integrity
  Failures. https://owasp.org/Top10/2025/ . Previous edition OWASP Top 10:2021, A06:2021 Vulnerable
  and Outdated Components and A08:2021. https://owasp.org/Top10/2021/ .
- OWASP Application Security Verification Standard 5.0.0 (30 May 2025), chapter 15.1 (documented
  remediation time frames 15.1.1, SBOM inventory 15.1.2, risky components 15.1.4) and 15.2 (components
  within the update policy 15.2.1, from expected repositories 15.2.4).
  https://owasp.org/www-project-application-security-verification-standard/ ,
  https://github.com/OWASP/ASVS/tree/v5.0.0/5.0/en .
- NIST SP 800-218 Secure Software Development Framework (SSDF) Version 1.1, February 2022: PW.4.1
  (acquire well-secured components), PW.4.4 (verify acquired components), PS.2.1 (integrity
  verification information), PS.3.2 (provenance data, SBOM), RV.1.1 (monitor vulnerability sources).
  https://csrc.nist.gov/pubs/sp/800/218/final . Draft SP 800-218 Rev. 1 (SSDF 1.2), initial public
  draft of 17 December 2025: https://csrc.nist.gov/pubs/sp/800/218/r1/ipd .
- SLSA specification v1.2 (Approved): Build track levels 1 to 3 (provenance exists, hosted build with
  signed provenance, hardened build) and Source track levels 1 to 4. https://slsa.dev/spec/v1.2/ .
  v1.0 and v1.1 are marked retired on the site.
- OpenSSF Scorecard v5.7.0, checks documentation. https://github.com/ossf/scorecard/blob/main/docs/checks.md .
- OpenSSF Package Manager Best Practices (npm guide: lockfiles, `npm ci`, install scripts, scopes).
  https://github.com/ossf/package-manager-best-practices .
- OpenSSF Concise Guide for Evaluating Open Source Software.
  https://best.openssf.org/Concise-Guide-for-Evaluating-Open-Source-Software .
- OSV-Scanner v2.7.1 usage (`scan source`, `scan image`, `--format json`).
  https://google.github.io/osv-scanner/usage/ . OSV database: https://osv.dev/ .
- CycloneDX specification 1.7 (Ecma-424 published 2025-12-10). https://cyclonedx.org/specification/overview/ .
- SPDX 3.0.1 specification. https://spdx.dev/use/specifications/ .
- Syft v1.57.2 (SBOM generator). https://github.com/anchore/syft .
- MITRE CWE: CWE-506 Embedded Malicious Code, CWE-829 Inclusion of Functionality from Untrusted
  Control Sphere, CWE-494 Download of Code Without Integrity Check, CWE-1357 Reliance on Insufficiently
  Trustworthy Component. https://cwe.mitre.org/ .
