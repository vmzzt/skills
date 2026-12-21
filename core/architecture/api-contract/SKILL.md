---
name: api-contract
description: >-
  Designs and evolves API contracts (REST and events) so consumers never break: one error format,
  cursor pagination, idempotent writes, OpenAPI and AsyncAPI as source, compatible change rules,
  dated deprecation, contract tests, breaking-change diff. Use to design or plan a route, field,
  event, webhook or cross-repo contract, or a consumer broken by a vanished field. A breaking change
  to DO (rename a public field) is deliver-task, which calls this. Gatilhos: "contrato de API",
  "como mudo o payload", "breaking change", "formato de erro", "evento novo", "enum novo", "API
  design".
---

# api-contract

Commands here run as `"$SKILLS_DIR/<skill>/scripts/<file>"`. If `$SKILLS_DIR` is unset (a subagent, a fresh shell), run first `SKILLS_DIR="${SKILLS_DIR:-$(dirname "<dir of this SKILL.md>")}"`: the folder that holds this skill and its siblings, taken from the path as loaded (never `..`, `cd` or `realpath`: the skill folder is a symlink into its group).

A contract is a promise to code you do not see. The provider cannot know every consumer; the
consumers can tell it what they use. Rules: the spec file is the truth, changes are additive by
default, and a machine checks compatibility before merge.

Roles: `mechanical` runs the spec lint and the breaking diff; `standard` writes contract tests;
`strong` decides versioning, error model and anything breaking.

## Step 0. Inputs

1. Project profile: `stack.adapter`, `project.repos` (repos that may consume the contract). Where specs
   live (`openapi.yaml`, `asyncapi.yaml`), spec lint command, contract test tool and consumers outside
   those repos: the repository shows most; the rest are House rules of the profile, else ask once.
2. `impact-map`: every consumer of the route or event (file:line in each consumer repo). A consumer
   you did not list is a consumer you will break.
3. The current spec from the base branch (for the diff in step 4).

## Step 1. Design rules (REST over HTTP)

Rules AC-1 to AC-11, each with its check (HTTP semantics, status codes, one problem-details error format, no internals in errors, cursor pagination from day one, idempotency key, ETag, field conventions, open enums, validation at the boundary, auth per operation): table in `references/rules.md`.

## Step 2. Design rules (events and messages)

Rules EV-1 to EV-6 (past-tense event names, CloudEvents envelope with id and schema version, partition key, payload decision, AsyncAPI with registry compatibility, tolerant consumers): table in `references/rules.md`.

## Step 3. Compatible change rules

Safe (additive): new optional request field; new response field; new endpoint; new optional query
parameter; new enum value **only if** AC-9 is documented and tested; new event type.

Breaking: remove or rename a field, endpoint or event; make an optional field required; change a type
or format; narrow accepted values; change default behavior or default page size; add pagination to an
unpaginated list; change error code meaning; change auth requirement; change event key or ordering.

Breaking change procedure (expand and contract, same as `data-evolution`):
1. Expand: add the new field, route or version next to the old one.
2. Announce: `Deprecation` header (RFC 9745) and `Sunset` header (RFC 8594) with dates on the old
   one, a `Link` with `rel="deprecation"` to the notice, changelog entry.
3. Migrate: track usage of the old contract by metric (calls per consumer). Contact owners.
4. Contract: remove only when usage is zero for the agreed window and after the sunset date.

Versioning: version the whole API in the path or media type only for a breaking change no expand and
contract can absorb. Prefer evolving one version additively. Events: new event type or new schema
version, producers dual-publish during migration.

## Step 4. Proof in the gate

1. **Spec lint** (the profile command, for example an OpenAPI linter) on every change of the spec.
2. **Breaking diff**: `"$SKILLS_DIR/api-contract/scripts/openapi_diff.py" <base-spec.json> <head-spec.json>` (JSON; convert YAML
   first with the profile tool). Export each revision with its referenced files to its own folder
   (`git archive <base> <spec folder> | tar -x -C base/`); two documents in one folder read one copy
   of each `$ref` file and the diff says `not covered`. Exit 1 on breaking change or on any `not
   covered` (fix the ref, diff the bundled spec, or read the named keyword against Step 3 and write the
   verdict in the PR). An INFO `default added` is read by hand too: it may change behavior. A breaking change passes only with a decision record and the
   deprecation plan in the PR.
3. **Implementation matches spec**: request and response validation against the spec in the API
   tests (schema validation middleware in test mode, or a spec-driven test runner).
4. **Consumer-driven contract tests**: each consumer publishes the interactions it uses (pact or
   equivalent); the provider build verifies all of them; deployment asks "can I deploy this version
   to this environment?" before release. Events: message pacts or schema compatibility check in the
   registry.
5. **Consumers executed in their environment**: for a contract between repositories, run each
   consumer against the new provider (or its pact) where it really runs. Reading the consumer code is
   not proof.

## Step 5. Checklists, tests and signals

Read `references/checklists.md` at two moments: while building, tick every box of its building
checklist; while reviewing, tick every box of its reviewing checklist, each with file:line. Each row
of its "Tests that are born" table that applies to the change becomes a test written red first
(`tdd`). Its "Signals it does not fit" list says when to hand the task to another skill.

## Step 6. Output

Fill the template of `references/output.md`, every line.

Sources: `references/sources.md`. Error and pagination shapes: `references/shapes.md`.
