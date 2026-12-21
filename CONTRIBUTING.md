# Contributing

Thank you for helping. A change here changes how agents work, so every change carries its proof.

1. Read `CONTRACT.md`. One owner per trigger: a method that serves one skill is a reference of that
   skill, not a new skill. Ids come from the closed list of `CONTRACT.md` section 4.
2. Change the skill and its `evals/<skill>/cases.md` together. A new rule needs a case that shows it.
   Budget of always-loaded text: a model follows roughly 150 to 200 instructions at once, and every line of
   a `SKILL.md` body, `AGENTS.md` or `START.md` competes for them. Before adding a rule, apply the removal
   test: "would the agent make a mistake if this line were gone?" If not, do not add it; if an older line
   fails the same test, remove it in the same change. A rule whose detail is long goes to `references/`
   (loaded at the step that cites it). An `@import` or an include does not save context: the file loads
   anyway.
3. Run `bash tools/verify.sh` until it prints `verify: ok` (the same checks as CI). When a
   `description` or an eval changed, also run `python3 tools/trigger-eval.py --runs 3` (target 98% or
   more on average) and, for a changed skill body, `python3 tools/behavior-eval.py --skills <name>`
   (target 95% per skill); then update `evals/RESULTS.md` with the date and the output of `python3 tools/trigger-eval.py
   --fingerprint`. Both need the `claude` CLI and use the `mechanical` role as the judge. The outside
   judge (Jev of TypeSafe) is an opt-in: set `SKILLS_EXTERNAL_JUDGE=jev` and `TYPESAFE_API_KEY` (load the key
   with `set -a; . <file>; set +a`, never paste it); a key alone changes nothing. `SKILLS_EXTERNAL_JUDGE=off`
   blocks the outside service, even for an explicit `--judge jev`.
   A test that commits in a throwaway repo (submodule clones too) sets its own identity
   (`GIT_AUTHOR_*` and `GIT_COMMITTER_*`, or `git -c user.name=... -c user.email=...`). `verify.sh`
   runs with no git identity and no global git config, as a CI runner does, so a test that leans on your
   `user.name` fails on your machine first.
4. Commits follow Conventional Commits (`feat:`, `fix:`, `docs:` ...), with no AI marks
   (`Co-Authored-By` of a tool, "Generated with"), no em dash, no company or person name, no model
   name outside `install/roles.*.yaml`, `install/speech.yaml`, `evals/RESULTS.md` and `evals/BEHAVIOR.md` (lint H5), no secret. The lint catches e-mails, private IPs, personal
   paths and unlisted domains.
5. English is the source and the `*.pt-BR.md` files are translations. Write the English file first, then
   change `README.md` and `README.pt-BR.md` together (also `CONTRACT.md` with `CONTRACT.pt-BR.md`, and
   `docs/TEAM-GUIDE.md` with `docs/TEAM-GUIDE.pt-BR.md`); the lint fails when their `##` sections,
   headings, code blocks or table rows differ in number. The glossary is `docs/GLOSSARY.md` only; its
   copy `core/workflow/deliver-task/references/glossary.md` is a plain copy (`tools/check-twins.py`).
6. Open a pull request that says the behavior that changed and the eval or test that proves it.

7. Third-party content (a skill, plugin, hook or package that an agent loads) enters only by the rule
   in `THIRD_PARTY.md`, "Entry rule for any third-party skill, plugin or hook": a `supply-chain`
   verdict, a pinned commit and a manifest line. Never from skills.sh or a ranking.

Security problems: do not open a public issue; see `SECURITY.md`. Conduct: `CODE_OF_CONDUCT.md`.
