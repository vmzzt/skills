# Versioning and tags

Method loaded on demand by `delivery-pipeline` (tag part of G8).

Marked versions turn "it worked last week" into a search over a short, ordered list. The search itself
(bisect between tags) is `debugging/references/bisect.md`.

## 0. Inputs

1. Project profile: version scheme, who decides version numbers, where releases are published, which
   environment proves a release, tag prefix (for example `v`).
2. The gate command and the environment that proves a release.

Roles: `mechanical` checks tags, changelog and release notes; `strong` decides the version number
when the change type is ambiguous.

## 1. Versioning rules

| # | Rule | Check |
|---|---|---|
| V1 | Main is always releasable: merged work passes the gate on main | CI status of main is green |
| V2 | Every delivery that reaches users gets a tag on main, after the merge | `git tag --points-at <merge>` not empty |
| V3 | Semantic version: patch for fixes, minor for compatible features, major for breaking changes | Conventional Commits since the last tag PROPOSE the bump; V6 and V12 decide who confirms the number |
| V4 | Annotated tag with a one-line summary; never move or delete a published tag | `git cat-file -t <tag>` is `tag` |
| V5 | Tag only AFTER the build was proven in the target environment (installed app, staging route), and with the owner OK when the profile `human_ok` lists `tag_and_version` | proof link and the OK (date, time) in the release notes |
| V6 | Who may change major or minor numbers is in the profile; agents never invent a new number line | profile field "version owner" |
| V7 | Release notes generated from commits between tags, grouped by type | notes list each `feat` and `fix` |
| V8 | Build artifacts are kept per tag for the retention window in the profile | artifact list per tag |
| V9 | Installed products: install and update proven on a clean machine of the target OS before the tag; the update path is proven by installing the PREVIOUS release and running the real update flow (check, download, apply, new version running), never by installing the new build directly | recording or log of the update run, both version numbers |
| V10 | Code signing and publishing to an update channel happen only on an explicit order of the version owner for that moment, given as an order (an intention like "later we sign" is not one); a validation build is never signed; signing and publishing are two separate OKs | the order quoted with its time; a test signature proves the signing device is present |
| V11 | Update manifests keep the key the installed base accepts until telemetry shows the base migrated | key id in the manifest vs key accepted by the oldest supported release |
| V12 | A version or wave label is a name until the version owner assigns a number; agents never write a new X.Y.Z in code, docs, commits or UI | grep of the diff for a new version string |

Commands for the bump and the notes:

```bash
git describe --tags --abbrev=0                       # last tag
git log --format='%s' <last-tag>..HEAD               # commits since; feat -> minor, fix -> patch, ! or BREAKING -> major
git tag -a v1.4.3 -m "fix: <summary>" <merge-commit> # only after V5
git push origin v1.4.3                               # tag pushed with the delivery, never left local
```

Regression hunting between tags is in `debugging/references/bisect.md` and `debugging/scripts/bisect-tags.sh`.

## 2. Release checklist

- [ ] Main green; the change merged through review.
- [ ] Proof on the target environment recorded (screenshot, command output, link).
- [ ] Version decided by the rule V3 and allowed by V6.
- [ ] Annotated tag created on the merge commit and pushed.
- [ ] Release notes from Conventional Commits; breaking changes at the top with migration steps
  written out now (the commands or actions the user runs, in order), never a placeholder to fill later.
- [ ] Artifacts stored per tag (V8).
- [ ] Installed product: clean-machine install and update from the previous release proven (V9).
- [ ] Signing and channel publication only with the explicit orders recorded (V10, V11).

## 3. Output

```
Release: <tag> on <commit> | proven on: <environment, evidence> | notes: <link or path>
Regression: first bad <sha> "<subject>" | good tag <tag> | bad <ref> | skips <n> | log <path>
```
