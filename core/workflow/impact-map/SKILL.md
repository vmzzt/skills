---
name: impact-map
description: >-
  Maps the impact of a change before any decision, and orients in unknown code: how it works today,
  every consumer with file:line (code, screens, jobs, other repos, scripts, docs, CI, deploy), where
  each business rule lives and which test guards it, config per environment, and how it will look
  after; not the rulebook itself (domain-knowledge). Gate G1. Gatilhos "mapa de impacto", "o que quebra se eu mudar", "quem usa isso", "onde está
  a regra de", "em que arquivo fica", "quem consome esse valor", "impact map", "who calls this", "what breaks if",
  "onboard me to this codebase".
---

# impact-map

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Context before decision. A change is safe only when you know which context it falls in, which
invariants live there, which test guards each one, and who consumes what changes. Fixing one thing
and breaking a consumer is a G1 failure, not bad luck.

Output is a table, not an opinion about the solution.

Orientation mode ("explain this repository", no change defined yet): `references/orientation.md`; no proposal there. When a change is defined, start at Step 1.

## Step 0. Load the profile

Read `records.rules_index` (business rules index), `environments.config_source`, `project.repos`,
`review.team_rubric`. Use the vocabulary the code and docs use; never invent synonyms.

## Step 1. Today

1. Locate the context: module, package or feature folder the change falls in. Confirm the branch you
   read is the updated base (`git fetch` with the project credential; never hide a fetch error, a
   silent failure leaves the base stale and every later answer wrong).
2. Search the rules index for each theme keyword (cross-cutting and specific) and list every
   matching line in the map; a keyword with no match is written as `none found for <keyword>`.
3. For each source, in this order, cite file:line:
   - **Repo doc** (`docs/`, `README`, `AGENTS.md`, `CLAUDE.md`): the rule in prose.
   - **Invariant in a test**: the test that fails if the rule breaks (file:line and test name).
     Locked counts, allowlists and snapshot of contracts are invariants too.
   - **Decision record** (`records.decisions`, contract docs): what was decided, by whom, status.
     "Open" is reopenable; "accepted" is not, without a new record.
   - **Code**, only after the three above: guards, constants, schemas (required, unique, index),
     env validation, migrations.
   The map lists the sources in this order, one row each, code rows last; a decision record is cited
   by file:line too. A source known only by its id (an ADR number with no path) is located first
   (`grep -rn "<id>" <records.decisions>`); when it cannot be opened, its row reads
   `<id> (<records.decisions>): location not verified`, in the same order, and it goes to "Not in
   index". Never write a line number you did not read.
4. When the sources diverge, none decides alone. Tests and code show today's behavior; the rule comes
   from the accepted decision record, the contract or the doc. The divergence is a finding and an open
   question for the owner (`task-intake`). A new test never takes its expected value from a legacy
   test (`tdd`, expected values from the source of truth).

A `mechanical` subagent may run the searches and return file:line lists. Reading and synthesis stay
with the conductor.

## Step 2. Consumers

Run `"$SKILLS_DIR/impact-map/scripts/find_consumers.sh" <repo> <symbol-or-path>...` for every name that changes (old name and
new name, route path, env var, table or collection, event name, file path). It lists hits grouped by
kind: code, test, docs, scripts, build, CI, deploy, config.

Then complete by hand what grep cannot see:

- Other repos that read the contract (list from `project.repos`; search each).
- Screens and roles: for a change tied to a role, list every screen and action of that role.
- Jobs, queues, webhooks, scheduled tasks, external systems calling in.
- Consumers outside CI: the command a developer runs from the README, install scripts, containers,
  deploy manifests, the platform the team actually uses (other OS included).

Each consumer becomes a row in the matrix and a line in the test plan. A consumer that cannot be
executed locally (production too, even with its config `MISSING`) is written `not covered: <reason>`
in the consumer table, never `ok`.

R3 code (auth, money such as payment, refund or credit, permission, tenant, signing, destructive
operations) or an audit: say in the map that the path is R3 and build the
deep context first (function by function on the risky path, invariants, trust boundaries), with no
findings yet: `references/deep-context.md`.

## Step 3. Environment config

Requirement that depends on environment (env var, CSP, CORS, bucket, network, permission, feature
flag): read the config of every environment from `environments.config_source` and write the value per
environment. The local proof reproduces the config of the target environment.

Run `"$SKILLS_DIR/impact-map/scripts/env_parity.py" <repo> origin/<base> --env <name>=<config path>` once the diff exists, with
one `--env` per environment of `environments.config_source` (the path may be in the deploy
repository). A key counts only where a non-comment line defines it; exit 2 means a config file was not read.
Every `MISSING` is a matrix row and a change in the config source inside the same task,
with its PR and the deploy order; never a note for later.

## Step 4. After

Describe in at most 10 lines how it will look: which files change, which contracts move, which
invariants are added or changed, deploy order (schema before code that reads it, or the reverse,
never both at once without compatibility).

## Step 5. Output

Fill the template of `references/output.md` (invariants, consumers, env per environment, migrations,
deploy order, today and after, no guard, depth, decisions to confirm, not in index), and nothing more.

- **No guard**: rule without a test. It goes to `tdd` and to the PR as a test that is born.
- **Decision to confirm**: the change alters a rule that no doc or record covers. Never implement it
  silently; it goes to the spec with context, options and a recommendation.
- **Not in index**: every rule or source of this map that has no line in `records.rules_index`, by
  name and file:line, also when a theme of the index already exists; Step 6 then adds each one.

## Step 6. Update the index

Every rule or source found without an index line enters `records.rules_index` now, in the right
theme, with the source path. A theme without a line costs an hour of discovery next time.

## Never

- Conclude "no consumers" from one grep of one name.
- Declare a consumer fine from reading its code; consumers are executed in their environment (G5, G7).
- Propose the solution here. That belongs to `spec-bdd`.
