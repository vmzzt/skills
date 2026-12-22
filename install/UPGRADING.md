# Upgrading an existing install

For someone who already ran `install.sh` and now runs `git pull`. The rule behind this page: an update
never shows a raw error, never loses what the user wrote, and tells the user what changed.

## What the installer owns and what the user owns

| File or folder | Owner | What a rerun does |
|---|---|---|
| `<skills folder>/<skill>` links, `_adapters`, `_roles*.yaml`, `_stages.yaml`, `_speech.yaml` | the repository | relinked to the new path; a link that already points right is left alone |
| prefixed copies (`--prefix`) | the repository, generated | rebuilt whole from the repository (rerun after every `git pull`) |
| the lane block in `CLAUDE.md` or `AGENTS.md` | the repository, between its two markers | replaced between the markers; every line outside them is kept; a missing file is created |
| `settings.json`, hook entries | the user | the hook entries are never edited (the installer prints what to merge by hand); with `--confirm` it adds one key, `skillOverrides["ship-local"]: "off"`, only when the key is missing, and never changes another rule |
| any entry the repository did not create | someone else | reported as `skip`, never removed |

## First run after an update

1. `git pull`, then run the same command as before. Add `--dry-run` first when unsure: it writes nothing.
2. A skill renamed or removed upstream leaves a dangling link of ours. The rerun prints
   `stale: <name>`. Run it again with `--prune` to remove those entries; a foreign entry and a live
   link are never touched.
3. A name the repository now uses that your folder already holds from someone else is a collision:
   exit 3 with the fix (`--prefix sk-`). Nothing was overwritten.

## Half-migrated states and how to see them

| State | How to detect | Repair |
|---|---|---|
| Link to a skill that no longer exists | `stale:` line on a rerun | `--prune` |
| Profile copied from an older template | `rules_index`, `reviews` or `studies` sits under `transcription:` | move the three to `records:`; no skill reads them under `transcription:` |
| Profile with `wave.log` under `.agent/` | `wave.log` starts with `.agent/` | `git mv` the file to `docs/waves/` and change the key: the installer excludes `.agent/` from git, and the risk scan reads it as R3 |
| Profile with a key no skill reads | `project.house_skills`, `pr.one_pr_per`, `review.remote_reviewers`, `estimates.unit`, `estimates.step` or `ci` is set | delete it (`delivery.pr_granularity` holds the PR rule, `limits.remote_agents` the remote cap) |
| Unprefixed links left after you switch to `--prefix` | both `review` and `sk-review` exist | remove the old links by hand (they are links, nothing is lost); a rerun never guesses |
| Prefixed copy older than the repository | the note inside the copy; `git pull` happened after the run | rerun with the same `--prefix` |
| Two lane blocks in one file | the markers appear twice | keep one pair by hand, rerun: the first pair is replaced |

## Compatibility rules for a file a user keeps (config, profile, role table override)

A new version of this repository, or of a tool built from these skills, follows these rules for any
local file a user may have edited:

- Never remove or rename a field. A renamed field keeps the old name as an alias for at least one
  release, reads both, and writes the new one.
- Never change the type of a field.
- A new field has a default, so a file written by the old version still loads.
- An unknown field is ignored and kept when the file is saved back, never an error.
- A change of name, key, credential location or default says what happens to the old value on first run
  (migrated, kept, or ignored), and a half-migrated state is detectable and repairable without loss.
- Before the change, write a regression test that loads a file produced by the old version and checks
  the new version reads it. The test stays.

The same rules, as a checklist for application code, belong in the `data-evolution` skill.
