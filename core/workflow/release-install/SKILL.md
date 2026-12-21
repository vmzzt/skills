---
name: release-install
description: >-
  Builds the deliverable once from a clean commit, installs that exact artifact on a target the profile
  names (test server, VM, device, lab machine), and proves it there: artifact hash recorded and checked
  on the target, installed version read back, finish-line script run on the target, update path and way
  back tested, target left clean. Gatilhos "gera o build", "instala na VM", "sobe no servidor de teste",
  "empacota e instala", "instala e prova", "build and install on the target", "deploy to the test box".
---

# release-install

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A build that was never installed proves nothing about the installed product. This skill closes the gap
between "it builds" and "it runs where the user runs it": one artifact, one hash, installed on a named
target, version read back from that target, the finish line run there.

Boundary: CI, tags, canary and production rollout are `delivery-pipeline`; testing the installed build
as a user is `client-sim` (it reads the receipt this skill writes); the goal and the loop are
`finish-line`. Code that runs where we have no access follows `ship` Step 6. A mobile app (Android or
iOS) follows the same steps with `references/mobile.md`: signing, version code, device install and
read back, update path, MASVS checks before the store, staged rollout.

## Step 0. Load the profile

Read `targets` (per target: name, kind, build command, access by env var names, install, version and
rollback commands, baseline of tools and versions, shared or not), `environments.distribution`,
`human_ok` and `records.deliveries`. A target not in the profile is not used: ask the owner to add it.

## Step 1. Build once

1. Worktree at the exact commit, clean tree (`git status --porcelain` empty), base fetched with the
   exit code read. Never build from a working copy with local changes.
2. Run the `build` command of the target once. None there: the release build the adapter names
   (`../_adapters/<language>/README.md`); none there either: ask once and propose the key. The artifact name carries the version and the short
   commit.
3. Record the receipt: `"$SKILLS_DIR/release-install/scripts/install_receipt.py" build --artifact <file> --commit <sha> --version <v> --out <receipt>`.
   The receipt holds the sha256 of the artifact and the build id carries its first 12 hex
   (`<version>+<short commit>.<digest>`), so two artifacts never share an id; every plan and report states both (a planned build too:
   "receipt with its sha256 and build id").
   Every later step names this build id. A rebuild is a new build id; never reuse a receipt.
   A package (zip, msi, deb, installer) holds the file the product runs: add `--payload <that file>`
   from the build output, once per file, so Step 5 can check the installed file. The script opens
   zip, tar and deb itself; msi and exe installers with the first of `msiextract`, `7z` (MSI, NSIS) or
   `innoextract` (Inno Setup) on the build machine. It refuses a payload that is not a member with the
   same bytes, or a package no extractor lists (exit 2). No extractor reads it: no `--payload`, and
   Step 5 checks the build id the installed product prints. An older receipt without it: write a new
   receipt of the same artifact with `--payload` to a new path.

## Step 2. Pre-flight on the target

Table `need | target has | verdict`, one row per tool, runtime version, path, permission, port,
service and free space the install needs. Fill "target has" by reading the target (command output),
not from memory. A need that the target baseline does not guarantee is replaced by one it does, and the
replacement is written in the table. Record the version installed now: it is the way back.

Shared target (other people use it) or production-like data: owner OK before Step 4.

## Step 3. Transfer and verify

Copy the artifact, compute its hash on the target and check it with
`"$SKILLS_DIR/release-install/scripts/install_receipt.py" verify --receipt <receipt.json> --sha256 <hash read on the target>`. Exit 1 means a different file reached the target: copy again, never install it.

## Step 4. Install

Run the install command of the target, save its full log, read the exit code. A product that updates
itself also runs the update path: install the previous release first, then update through the
product's own update flow; a direct install of the new build proves nothing about the update. A service
that launches the installer must be running again after it.

## Step 5. Read back

Read the installed version on the target and the hash of the file the product runs after the install.
With a payload in the receipt that is a payload file, never the package of Step 3: its hash proves the
copy and says nothing about what was installed (`check` refuses it). Then
`"$SKILLS_DIR/release-install/scripts/install_receipt.py" check --receipt <receipt.json> --installed "<output of the version command>" --sha256 <hash read on the target>`.
Exit 0 only when the build field of the output (`build_id` of a JSON object, one `build:` line, or a
one-line output) is the build id, or its one canonical version (`version` of a JSON object, one
`version:` line, or the one version on a one-line output) equals the receipt AND the hash equals a
`--payload` file of the receipt (the artifact when it has none). A field that contradicts the receipt fails. A version alone never names the artifact: two builds of one commit share it.
Services and ports of the pre-flight table answer.

## Step 6. Prove on the target

Run the finish-line script of the task against this target and record the round in the ledger with
the build id of the receipt (`finish-line` Step 2). Hand `client-sim` a `build.txt` with the target, the
build id, the version and the command or URL that reads it (`client-sim` Step 1). A pass on another
build id does not count.

## Step 7. Way back and cleanup

1. Way back: on a target that is not shared, run the rollback or uninstall command once for every new
   install mechanism and read back the previous version. On a shared target, show that the previous
   artifact is kept and write the rollback command in the report.
2. Remove from the target every script, test binary and temporary file this skill copied.

## Step 8. Report

At most 5 lines to the owner plus a table `step | result | evidence`: build id, hash verified,
install exit code, version read back, finish-line result, way back, cleanup. Receipt and log paths go
to `records.deliveries` (empty: the default file of `deliver-task` Step 5).

## Never

- Install an artifact whose hash was not checked on the target, or a build from a dirty tree.
- Declare it installed from the install exit code alone; the version read back is the proof.
- Change a shared target without the owner OK, or leave test files on it.
- Put credentials of the target in the receipt, the log or the report; only env var names.
