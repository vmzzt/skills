# Versioning and tags

Method loaded on demand by `delivery-pipeline` (tag part of G8).

Marked versions turn "it worked last week" into a search over a short, ordered list. The search itself
(bisect between tags) is `debugging/references/bisect.md`.

## 0. Inputs

1. Project profile: `commit.version_file_owner` (who decides version numbers), `environments.staging` or
   `targets` (what proves a release). Version scheme (default semantic), tag prefix (default `v`) and
   where releases are published: House rules of the profile, else ask once.
2. The gate command and the environment that proves a release.

Roles: `mechanical` checks tags, changelog and release notes; `strong` decides the version number
when the change type is ambiguous.

## 1. Versioning rules

| # | Rule | Check |
|---|---|---|
| V1 | Main is always releasable: merged work passes the gate on main | CI status of main is green |
| V2 | Every delivery that reaches users gets a tag on main, after the merge (a patch of section 3: on its maintenance branch) | `git tag --points-at <merge>` not empty |
| V3 | Semantic version: patch for fixes, minor for compatible features, major for breaking changes | Conventional Commits since the last tag PROPOSE the bump; V6 and V12 decide who confirms the number; the category of the changelog entry under Unreleased decides the size (Removed or BREAKING is major; Added, Changed or Deprecated minor; Fixed or Security patch) and `scripts/changelog_check.py` prints it |
| V4 | Annotated tag with a one-line summary; never move or delete a published tag | `git cat-file -t <tag>` is `tag` |
| V5 | Tag only AFTER the build was proven in the target environment (installed app, staging route), and with the owner OK when the profile `human_ok` lists `tag_and_version`. A release candidate also needs the full platform matrix of the profile (every OS and runtime it lists) green on the exact SHA to tag; Linux alone does not count for a product that installs on Windows or macOS | proof link and the OK (date, time) in the release notes; the matrix run id and its SHA equal the tagged commit |
| V6 | Who may change major or minor numbers is in the profile; agents never invent a new number line | profile field `commit.version_file_owner` |
| V7 | Release notes generated from commits between tags, grouped by type; the changelog gate refuses a duplicate section, an edit inside a released section and a leftover merge marker (`<<<<<<<`, `=======`, `>>>>>>>`, `|||||||`) | notes list each `feat` and `fix`; `"$SKILLS_DIR/delivery-pipeline/scripts/changelog_check.py" CHANGELOG.md --previous <changelog at the base>` exits 0 |
| V8 | Build artifacts are kept per tag for the retention window of the House rules (none written: ask once) | artifact list per tag |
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
- [ ] A batch of more than 3 merges: `post-wave-audit` ran on the range since the last tag, before the tag.
- [ ] Changelog gate (V7): `changelog_check.py` exits 0 and its `bump:` agrees with the version proposed by V3.
- [ ] Full platform matrix green on the SHA to tag (V5).
- [ ] Proof on the target environment recorded (screenshot, command output, link).
- [ ] Version decided by the rule V3 and allowed by V6.
- [ ] Annotated tag created on the merge commit and pushed.
- [ ] Release notes from Conventional Commits; breaking changes at the top with migration steps
  written out now (the commands or actions the user runs, in order), never a placeholder to fill later.
- [ ] Artifacts stored per tag (V8).
- [ ] After the bump, grep the PREVIOUS version string outside the changelog, lockfiles and `.git` (`git grep -nF '<old>' -- ':!CHANGELOG*' ':!*lock*'`); every leftover is a finding fixed or explained.
- [ ] External tools the product calls (CLIs, services): flags and contract checked against their new version.
- [ ] Installed product: clean-machine install and update from the previous release proven (V9).
- [ ] Signing and channel publication only with the explicit orders recorded (V10, V11).

## 3. Patch on a released version

An urgent fix must not wait for a feature that main has not released.

1. The fix enters main first, through the normal review and gate. Never fix only on the maintenance branch.
2. Branch `release/<major>.<minor>` from the last released tag (`git switch -c release/1.2 v1.2.4`).
3. Cherry-pick the merged fix (`git cherry-pick -x <sha>`); a conflict means the code diverged, so
   re-prove the fix by its own test on this branch.
4. Run the gate and the proof of V5 on this branch, then tag the patch (V2 to V6 apply; the number is
   the version owner's, V12).
5. Batch by impact: a patch release carries fixes only; features wait for the next minor.
6. Delete the maintenance branch only when no supported release is left on that line.

## 4. Output

```
Release: <tag> on <commit> | proven on: <environment, evidence> | notes: <link or path>
Regression: first bad <sha> "<subject>" | good tag <tag> | bad <ref> | skips <n> | log <path>
```
