---
name: client-sim
description: Runs a simulated client, a separate agent with NO access to the repository, that receives only the distributed build, the approved design and the user journeys, executes each journey as a script (Playwright, CDP, CLI, API) with a screenshot per step, explores like a real user, and returns each bug with numbered reproduction steps and evidence; every bug then becomes a test through tdd. Gate G6. Gatilhos "cliente simulado", "testa como usuário", "QA do build", "clica tudo", "teste ponta a ponta no instalado", "simulated client", "test as a user", "dogfood the build".
---

# client-sim

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Whoever wrote the code does not approve it. The simulated client never saw the code, never read the
author's conclusion, and only knows what a real user knows: the build, the design, the journeys.

## Roles

- **Conductor** (the session that owns the task): builds the client packet, launches the client,
  receives bugs, routes each one to `debugging` and `tdd`, ships a new build.
- **Client** (separate agent, role `standard`; `strong` for R3): runs journeys and explores. It has
  no repository, no source, no diff, no matrix, no spec text beyond the journeys.

## Step 1. Client packet

Create an empty sandbox folder outside any repository with only:

```
packet/
  build.txt          # key: value lines, each once. target (URL, install folder or host name),
                     # build_id (of the release-install receipt), version (what the running build reports),
                     # ONE of probe_cmd (installed program or system tool, never a packet file) or
                     # probe_url (same origin as the target); the probe prints the build id, or
                     # artifact (file the target runs) and sha256 (its receipt hash; with a payload in
                     # the receipt, the payload file, never the package) are given
  journeys/*.json    # one file per journey, format in references/journeys.md
  features.txt       # when the product has a feature map: the touched entries, "id: words of a user"
  design/*           # approved screens (images or exported pages) for side-by-side comparison
  accounts.txt       # one line per role, "<role>: <ENV NAME> <ENV NAME>": names, never values, and no
                     # key called password, token or secret (the check reads what follows as a value)
  brief.md           # 10 lines max: what the product is for and who uses it, in user words
```

Run `"$SKILLS_DIR/client-sim/scripts/check_packet.py" packet/ --receipt <receipt.json>` (the release-install receipt, kept
outside the packet). It fails on source files, `.git`, diffs, secrets patterns, unknown files, a build
id or version that is not the receipt's, or a target folder that does not exist. Fix the packet until it passes.

Journeys come from the finish lines (G0) and the scenarios (G2), rewritten in user words: goal, start
state, steps, expected result per step. When the product has a feature map (`references/feature-map.md`),
it is the standing checklist: the journeys cover every map entry the change touches (each journey lists
its entries in `features`), the packet carries the entry list in `features.txt`, and
`"$SKILLS_DIR/client-sim/scripts/check_feature_map.py"` exits 0. Installed products always get two extra journeys: fresh
install on a clean machine, and update from the previous release through the product's own update
flow (the new build installed directly proves nothing about the update). A service that launches the
installer must survive it: the update journey checks the new version is running and the service is
back. Add one journey per role touched (every screen and action of
that role) and the journeys of consumers that a user can reach.

## Step 2. Launch the client

Start the client agent with its working directory set to the sandbox and this contract:

- Read only `packet/`. Do not search the disk, do not open any repository, do not read other paths.
- Use only the build in `build.txt`. Never a dev server, never a local source build.
- Run each journey with `"$SKILLS_DIR/client-sim/scripts/run_journey.py"`, then explore freely for at most the time box given.
- Report bugs in the format below. No fixes, no guesses about code.

Environment of the client (anti-cheat): start it with `GIT_CEILING_DIRECTORIES=<parent of the sandbox>` (git
never climbs into the repository), a temporary `HOME` and `XDG_*` folders (no shell history, no tool
config, no saved login of the conductor; copy in only the login the agent tool needs), and no variable
that points to the repository. Pass in the absolute `SKILLS_DIR` (an install
outside the repository, never the `.agent/skills` of the project) and `PLAYWRIGHT_BROWSERS_PATH` of the
conductor (a new `HOME` hides both): running `run_journey.py` from there is the one allowed read outside
`packet/`. While the round runs, answer keys, expected-output files and earlier
reports are outside the repository tree the client can reach. A run that read any of them is void.

Isolation check after the run: the report must not cite source paths, function names or diff lines.
If it does, the client saw what it should not; discard the run and rebuild the packet.

## Step 3. Run and explore

For each journey, from the sandbox folder (`evidence/` and `bugs/` stand beside `packet/`, never inside it):
`"$SKILLS_DIR/client-sim/scripts/run_journey.py" packet/journeys/<j>.json --out evidence/<build id>/<j> --build packet/build.txt --all` (exit 0
only if the probe exits 0, its one canonical version equals `build.txt` and the build is identified
(the probe prints the build id, or the artifact has the receipt hash) before and after the steps,
and every step passed; a screenshot per step; console errors and failed requests recorded;
`report.json` names the build id and what the probe read). Exit 2 when the probe or a step is not bound
to the target: fix `build.txt`, never the check.

With a feature map, every touched entry also gets its proof under `evidence/<build id>/<feature id>/`
(a screenshot or a video of the path, the end state of its `Proof:` line). Then exploratory passes, each one time-boxed, screenshot on every anomaly:

Passes: design side by side, states (empty, loading, error, long, offline), navigation, every role, input limits and double submit, platform, language; table in `references/passes.md`.

## Step 4. Bug report

One file per bug in `bugs/`, from `references/bug-report.md`:

Format: `BUG-<n> [blocker|major|minor]` title, build, environment, role, numbered steps, expected, actual, evidence, reproduced count.

A bug without numbered steps, a build id and evidence is not reported. Reproduce twice before filing;
once out of two keeps its severity and gains the tag `[intermittent]`, with both runs. The Go counts by
severity: an intermittent blocker is a blocker.

## Step 5. Every bug becomes a test

The conductor writes this order for every bug of the report, minor ones included (a minor left
open goes to "Out of PR" with owner OK and keeps its order for when it is taken):

1. Reproduce it with the client's steps on the same build.
2. `debugging` for the root cause.
3. `tdd` writes the test that fails for that cause, at the lowest layer that proves it.
4. `implement` fixes; the test turns green.
5. New build distributed; the client reruns every journey on it, the failing ones first.

The matrix gets one row per bug (source: `client-sim BUG-<n>`). A bug found here that G1 should have
listed also goes to `records.incidents`.

## Go (G6)

The verdict is bound to the patch too: write the `patch_id_check.py id` of the change next to each
`report.json`; after a rebase, `"$SKILLS_DIR/ship-wave/scripts/patch_id_check.py" check <wt> <base> --patch-id <id>`
exit 0 keeps the verdict (still run the build id check: a new build needs its own pass), exit 1 voids it.

All journeys pass on the same build id that will ship (each `report.json` names it; a report with
`"build": "not identified"` does not count), the touched map entries have their proof and
`check_feature_map.py` exits 0 (when the product has a map), zero open blocker or major (`[intermittent]` or not), minors listed in
"Out of PR" with owner OK, evidence links in the matrix. Ceilings of rounds and cost come from the
finish-line ledger; on `CEILING`, stop and report.

## Never

- Let the author agent play the client, or give the client the diff or the author's summary.
- Accept a pass from a different build than the one shipped.
- Close a bug without the test that would have caught it.
- Put real customer data or real credentials in the packet; accounts are env var names.
