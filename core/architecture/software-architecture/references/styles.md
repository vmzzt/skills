# Styles

Detail moved from `SKILL.md`; read it at the step that cites this file.

## Domain-driven design with bounded contexts

1. **Language first.** List the domain terms with the domain expert's words. One term with two
   meanings (an "account" for billing and for login) marks two contexts.
2. **Bounded context = model + language + owner.** Inside, one meaning per term. Across, explicit
   translation.
3. **Context map.** Write the relation of each pair: shared kernel, customer/supplier, conformist,
   anticorruption layer, open host service with published language, separate ways. Template in
   `references/context-map.md`.
4. **Aggregates.** One aggregate is the consistency boundary for one transaction. Reference other
   aggregates by id. Invariants that span aggregates become eventual (see `distributed-systems`).
5. **Anticorruption layer** at every external system or legacy model you do not control: their model
   never enters your domain.

When NOT: a domain with little logic (reporting, admin CRUD, data pipeline). Use the strategic part
(contexts and language) and skip tactical patterns (aggregates, repositories per entity).

## Clean architecture: the dependency rule

Source dependencies point inward only: frameworks and drivers, then interface adapters, then use
cases, then entities. Inner circles never name an outer one (no ORM entity, HTTP type or framework
annotation in the domain). This is the same rule as MR-4 of the module rule (step 6) seen from layers.

Check on a diff: `grep` the domain folder for framework imports; any hit is a finding. Data crossing
a boundary is a plain structure owned by the inner side.

When NOT: four concentric layers in a small service cost more than they protect. Keep the rule
(inward dependencies) and collapse layers that have nothing in them.

## Hexagonal (ports and adapters)

The application core defines **ports** (interfaces it needs or offers). **Adapters** implement them
for a technology: HTTP controller, database repository, message consumer, external API client.

| Element | Lives in | Depends on |
|---|---|---|
| Domain types a port names | the module's own `api` | `kernel` only |
| Use cases and rules no port names | the module's own `impl` | own `api`, other modules' `api`, `kernel` |
| Driving port (use case interface) | own `api` | domain types of that `api` |
| Driven port (repository, gateway, clock, id generator) | own `api` | domain types of that `api` |
| Driving adapter (HTTP, CLI, consumer) | adapter `impl` | driving port |
| Driven adapter (SQL, HTTP client, queue producer) | adapter `impl` | driven port |
| Wiring | `root` | everything |

Use when: business rules worth testing without infrastructure, more than one entry point (HTTP and
queue), or an external dependency likely to change. Test: every use case runs in a unit test with
in-memory fakes of the driven ports.

When NOT: CRUD with no rule beyond validation (a port per table adds files and no value), or a thin
proxy. Then use the framework directly and keep one seam at the external client.

## Deciding (the procedure)

1. State the forces: quality attributes that matter for this system (change speed, availability,
   latency, cost, compliance, team size). Rank the top 3 with the owner.
2. List options that actually apply (usually 2 or 3). For each: what it costs now, what it costs to
   undo, which force it serves.
3. Choose the simplest option that satisfies the top 3 forces. Write it with `decision-record`
   (context, options, consequences, the test that guards it, how to reopen).
4. Turn the enforceable part into gate rules: module kinds and allowed edges in
   the module rule (step 6); forbidden imports (framework in domain); contract tests between contexts
   (`api-contract`).
5. Fitness check: a test or script that fails if the decision is violated. A decision without a
   check decays.

## Default: modular monolith

Start every new system and every unclear split as **one deployable unit with strict modules**:

- Each module owns its data (its tables or collections); no other module reads them directly.
- Modules talk through their `api` (interfaces, DTOs, domain events in process), never through
  another module's internals. The module rule (step 6) enforces it.
- One module per business capability (bounded context, step 4), not per technical layer.

Extract a module into a separate service only when at least one is true and written in the record:
(a) it needs an independent scaling profile measured in production; (b) a separate team must deploy
it on its own cadence; (c) a different runtime, security or compliance boundary is required; (d) its
failure must be isolated from the rest (measured incident, not hypothesis). "Microservices are modern"
is not a reason. Extraction is cheap when the module boundary was already clean.

When NOT: a single script, a CLI, or a prototype that will be thrown away does not need modules.

## Rewrite and port (to another framework, language or stack)

A rewrite moves behavior the old framework gave for free. Plan it before the first line of new code:

1. **Map the implicit subsystems of the source framework** (sessions, CSRF, rate limit, background jobs,
   mail, i18n, migrations, asset pipeline, caching, auth). For each, write what replaces it in the target
   (a library, a platform feature, or a conscious omission). A subsystem with no row is a feature that
   disappears without anyone deciding it.
2. **Separate product parity from internal parity.** Product parity is what a user or a client sees: it
   must match, proven by the differential test (`test-strategy/references/test-types.md`). Internal
   parity (private formats, record layouts, ordering of internal tables) is not copied; do not emulate an
   internal format of the old system that nothing outside reads.
3. **Reuse before reimplementing.** Search the target ecosystem for a maintained library of each subsystem
   first. Cryptography, CSRF and rate limiting are never written by hand: use the platform's or a
   reviewed library (`secure-coding`).
4. **Watch the size.** A jump of lines that is far above the old system (4k to 26k) signals infrastructure
   being reinvented. `quality-gate` reports the sudden growth; each module past the threshold gets a reuse
   review before the next one starts.
5. **Port in slices that ship.** Each slice runs against the oracle and goes to users or a canary before
   the next one; the old system stays until the scoreboard of verified behaviors is complete.
