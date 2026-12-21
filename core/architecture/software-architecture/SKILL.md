---
name: software-architecture
description: >-
  Chooses, checks and enforces the shape of a system and owns the module rule: modular monolith
  first, hexagonal, clean, DDD bounded contexts and when not to use each; decisions recorded, then
  enforced in the gate (api apart from impl, no cycles, exceptions that only shrink). Use for a
  question, a decision, or a module rule the gate broke (an impl import, a cycle). Splitting a
  service or moving a module in code is deliver-task, which calls this. Gatilhos: "arquitetura",
  "monólito ou microsserviço?", "hexagonal", "DDD", "onde coloco esse código", "dependência
  cíclica", "regra de módulo".
---

# software-architecture

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

Architecture is the set of decisions that are expensive to change. This skill decides them on
evidence, writes each one, and hands the enforceable part to the gate through the module rule
(step 6, MR-0 to MR-6 and the exceptions file).

Roles: `mechanical` collects the dependency graph, change coupling and call sites; `strong` decides
boundaries and styles; `frontier` only when `strong` failed twice on the same boundary.

## Step 0. Inputs (evidence before opinion)

1. Project profile: `stack.adapter`, `gate.module_rule`, `project.repos`. Where modules live and the
   deploy units: read the repository. Team ownership: `CODEOWNERS` or the House rules, else ask once.
2. Current dependency graph from the adapter tool (step 6). Never from memory.
3. Change coupling: files that change together. `"$SKILLS_DIR/software-architecture/scripts/change_coupling.sh" <since> [min_count] [depth]`
   (depth 3 for `src/modules/<name>`, default 2) lists pairs of modules co-changed in the same commit;
   exit 2 is `not covered`, never "no coupling". High coupling across a proposed
   boundary means the boundary is wrong.
4. `impact-map` output for the task: current state, all consumers (file:line), target state.
5. Existing decision records (`records.decisions`). A new decision that contradicts one supersedes it
   explicitly, never silently.

## Step 1. Default: modular monolith

One deployable unit with strict modules: each module owns its data, talks only through its `api`, and
maps to a business capability. Extract a service only for a written reason: measured independent
scaling, a separate team cadence, a different runtime or compliance boundary, or measured failure
isolation; never "microservices are modern". A script, CLI or throwaway prototype needs no modules
(`references/styles.md`).

## Step 2. Hexagonal (ports and adapters)

The core defines ports (driving: use cases; driven: repository, gateway, clock); adapters implement
them (HTTP, consumer, SQL, client); `root` wires them. Use it when rules deserve tests without
infrastructure, there is more than one entry point, or an external dependency may change: every use
case runs in a unit test with in-memory fakes. Plain CRUD or a thin proxy skips it and keeps one seam
at the external client. Table and detail: `references/styles.md`.

## Step 3. Clean architecture: the dependency rule

Source dependencies point inward only; the domain never names an ORM entity, HTTP type or framework
annotation (MR-4 seen from layers). Check a diff by grepping the domain folder for framework imports;
a hit is a finding. Collapse empty layers in a small service. Detail: `references/styles.md`.

## Step 4. Domain-driven design with bounded contexts

Language first: one term with two meanings marks two contexts. A bounded context is model, language
and owner; write the relation of each pair in the context map (`references/context-map.md`).
Aggregates are the consistency boundary of one transaction and reference others by id; an
anticorruption layer stands at every external or legacy model. A domain with little logic uses only
the strategic part. Detail: `references/styles.md`.

## Step 5. Deciding (the procedure)

State the forces and rank the top 3 with the owner; list the 2 or 3 options that apply with the cost
now and the cost to undo; choose the simplest that satisfies the top 3 and write it with
`decision-record`; turn the enforceable part into gate rules (module rule, forbidden imports,
contract tests); add a fitness check that fails when the decision is violated
(`references/styles.md`).

## Step 6. Module rule in the gate (method: `references/module-rule.md`)

| # | Rule |
|---|---|
| MR-0 | Every module has exactly one kind: `api`, `impl`, `kernel` (pure shared types, no I/O) or `root` (wiring) |
| MR-1 | No dependency cycles, at any level |
| MR-2 | `api` does not depend on another `api` |
| MR-3 | `impl` does not depend on another `impl`; it depends on the other module's `api` |
| MR-4 | `api` does not depend on `impl` or `root` |
| MR-5 | `kernel` depends only on `kernel` |
| MR-6 | Nothing depends on `root` |

1. The graph comes from the adapter tool (`../_adapters/<language>/README.md`, "Module rule"); the
   dependency linter (dependency-cruiser, Import Linter, NetArchTest; `references/tools.md`) encodes MR-0 to
   MR-6 as rules. Never reason from memory.
2. Legacy violations live in a versioned exceptions file, one entry per edge with `reason` and
   `until`. The gate fails on a missing field (EX-1), an expired entry (EX-2) or an entry no longer
   needed (EX-3): the file only shrinks. Adding an entry needs `strong` review and the owner OK.
3. Crossing modules: `impl -> impl` becomes `impl -> api` (extract the contract, wire in `root`);
   `api -> api` moves the shared pure type to `kernel`; a cycle is broken by inverting the upward
   edge with an interface, or by merging modules that always change together.
4. New module: `api` and `impl` together, `api` first with the contract and a fake for tests. Keep
   modules deep (small interface, much behavior): `references/deep-modules.md`.
5. Summary of every change: rule output line and exceptions count before and after.

## Step 7. Checklists, tests and signals

Read `references/checklists.md` at two moments: while building, tick every box of its building
checklist; while reviewing, tick every box of its reviewing checklist, each with file:line. Each row
of its "Tests that are born" table that applies to the change becomes a test written red first
(`tdd`). Its "Signals it does not fit" list says when to hand the task to another skill.

## Step 8. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md`. Context map template: `references/context-map.md`.
