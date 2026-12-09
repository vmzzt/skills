# Sources: delivery-pipeline

- Jez Humble, David Farley, *Continuous Delivery*, Addison-Wesley, 2010. Deployment pipeline, commit
  stage, build binaries once, same artifact through environments, rollback.
- Nicole Forsgren, Jez Humble, Gene Kim, *Accelerate*, IT Revolution, 2018. Small batches, trunk-based
  development, deployment frequency, lead time, change failure rate, time to restore.
- DORA, "DORA's software delivery metrics", re-read on 2026-12-08: five metrics in two factors,
  throughput (change lead time, deployment frequency, failed deployment recovery time) and instability
  (change fail rate, deployment rework rate: unplanned deploys made because of a production incident).
  "Time to restore service" was renamed failed deployment recovery time in 2023; rework rate was added
  in 2024. https://dora.dev/guides/dora-metrics/ .
- Pete Hodgson, "Feature Toggles (aka Feature Flags)", martinfowler.com, 2017.
  https://martinfowler.com/articles/feature-toggles.html . Toggle categories (release, experiment,
  ops, permission), lifetimes, testing both paths, removing toggles.
- Google, *Site Reliability Engineering*, O'Reilly, 2016, ch. 8 "Release Engineering".
  https://sre.google/sre-book/release-engineering/ . Hermetic builds, versioned artifacts.
- Google, *The Site Reliability Workbook*, O'Reilly, 2018, ch. 16 "Canarying Releases".
  https://sre.google/workbook/canarying-releases/ .
- Tom Preston-Werner, Semantic Versioning 2.0.0. https://semver.org/ .
- Conventional Commits 1.0.0. https://www.conventionalcommits.org/ .
- Keep a Changelog 1.1.0. https://keepachangelog.com/ .
- GitHub Docs, "Using concurrency" and "Security hardening for GitHub Actions" (pin actions to a full
  commit SHA, least-privilege `GITHUB_TOKEN`). https://docs.github.com/actions/using-jobs/using-concurrency ,
  https://docs.github.com/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions .
- SLSA specification v1.2 (approved; read 2026-12-08), Build track L1 to L3, provenance format.
  https://slsa.dev/spec/v1.2/ . The v1.0 page is marked retired.
- GitHub Docs, "OpenID Connect" (read 2026-12-08): short-lived cloud credentials per run, no cloud
  secret stored in CI, subject claims for repository and environment.
  https://docs.github.com/en/actions/concepts/security/openid-connect .
- GitHub Docs, "Deployments and environments" (read 2026-12-08): required reviewers, branch and tag
  rules, environment secrets.
  https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments .
- GitHub Docs, "Using artifact attestations to establish provenance for builds" (read 2026-12-08).
  https://docs.github.com/en/actions/security-for-github-actions/using-artifact-attestations/using-artifact-attestations-to-establish-provenance-for-builds .
- Paul Hammant et al., trunkbaseddevelopment.com. Short-lived branches, flags for incomplete work.

Field lessons, kept as principles: red CI visible to the team is never acceptable, so the
local gate mirrors CI scope exactly and the first run is watched; a pipe masks the gate's exit code;
an automated merge must verify the head SHA changed and checks are newer than the update; validate
on the artifact before tagging a release; CI longer than about 10 minutes is a defect; no new
schedules without the owner.
