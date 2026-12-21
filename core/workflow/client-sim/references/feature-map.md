# Feature map: the standing checklist of what a user can do

Journeys rewritten each wave depend on what that wave remembered. The feature map is the standing
source: one committed file per user-facing feature of a product, read by the conductor when it builds
the packet and used as the verification checklist. A feature with no entry is untested by design.

## Where it lives and how it is named

A folder in the product repository (default `.agent/features/`), committed, reviewed like code:

```
.agent/features/
  README.md        # the index: one line "- [export](export.md): what the user does" per feature
  export.md        # one file per feature; the file name is the id used everywhere
  login.md
```

## One feature file (four sections, in this order)

```
# Export a report

## Sub-features
- Export as PDF, as CSV; with and without filters; a report with 0 rows.

## How to reach it
Sign in as an editor, open Reports, press Export (top right). In the installed app: menu File > Export.

## How to drive it
1. Open Reports with the seeded account `editor`.
2. Click `role=button[name=Export]`, choose CSV.
3. Wait for the download toast.
Proof: the file downloads, opens, and has the header row and the rows of the filter.

## Gotchas
- The seed has no report with 0 rows: that sub-feature reports a failure, never a pass.
- The button is disabled until the table finishes loading.
```

Rules:

- Written from the user's point of view: what is on the screen, not which function runs.
- `Proof:` is an observable end state (a file, a row, a message, a state after reload), not "no error".
- A precondition the seed data lacks goes in `Gotchas` and the run reports a failure with the reason.
  Never weaken a journey to make it pass, and never edit the map to hide a failure.
- The map holds no secret, no real customer data, no source path. Accounts are env var names.

## The product-side runner

The product repository keeps one runner skill or script that a client agent can run cold, with these
headings (each filled with this product's real commands, no placeholders):

| Heading | Content |
|---|---|
| Launch | The command that starts the build under test from an empty data folder, and how to tell it is ready (usable, not just a process that answers). Includes teardown |
| Doctor | One read-only check: is this instance worth driving (right build id, port owned by us, login valid)? Run it first when anything looks off |
| Drive | The recipe with this product's real selectors, commands and routes; stable handles before coordinates |
| Evidence | What to capture per feature and where it goes: a screenshot per step and a video of the full path for a feature that moves; side effects checked beside the screen |
| Cleanup | Stop what the run started, never by process name. Cleanup removes instances and scratch state, never the evidence |

Before the runner is handed over it is run once end to end: launch, doctor, drive one mapped feature,
capture evidence, clean up, and confirm the evidence still exists after the cleanup. A runner never
executed is a draft.

## Use in a client-sim round

1. Choose the touched entries: the features the change reaches (`impact-map`), or `--all` for a release.
2. Every touched entry is covered by a journey that lists it in a top-level `features` array
   (`journeys.md`), and appears in the packet `features.txt` as `id: words of a user`.
3. Evidence goes to `evidence/<build id>/<feature id>/`: at least one screenshot or video each.
4. `"$SKILLS_DIR/client-sim/scripts/check_feature_map.py" --map <map> --packet <packet> --evidence <evidence/build id> --touched a,b`
   (or `--all`) exits 0. It fails on a map file missing a section or the `Proof:` line, a file missing
   from the index, a touched entry with no journey, a journey naming an entry that does not exist, an
   entry missing from `features.txt`, and an entry with no screenshot or video.
5. The Go of `client-sim` also needs this exit 0 for the touched entries.

## Maintenance run (read-only on product code)

Run it on a schedule and after a release that changed screens. It keeps the map true:

1. Per feature, read the source of that feature and the map file; list what the map misses or has wrong.
2. Drive every mapped feature live with the runner, evidence per feature.
3. End each feature in one of three states: `clean` (map and product agree, proof captured), `changed`
   (the product legitimately changed: update the map in a PR that says so), `blocked` (the run could
   not drive it: say why, never skip silently).
4. A product regression found by the run is reported as a bug (`bug-report.md`), never hidden by
   editing the map to match the broken product.
5. The report: `feature | state | evidence path | map change`. The run changes no product code.
