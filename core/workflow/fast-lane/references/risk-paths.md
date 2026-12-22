# Sensitive paths: `.agent/risk-paths.json`

`scripts/risk_scan.py` reads a diff and reports the triggers of `fast-lane` Step 2 that paths and
added lines prove. Ids are the row numbers of Step 2 with a `T` (`T3` is row 3). `T6` from `pii_paths` is a
`hint` (floor R1): a personal data file was touched; read who sees it and where it goes.

Output: JSON with `base_sha`, `merge_base_sha`, `head_sha`, `signals`, `warnings`, `lines_changed`,
`incomplete`, `size_only` and `minimum` (`R0` to `R3`). `size_only` is true when the changed lines of row 10
are the only verified signal: the code stays (`deliver-task` route "Size found after the diff").
Each signal has an `origin`:
- `verified`: proven from paths or added lines. It raises `minimum`.
- `hint`: a path or line that often holds the trigger. It never raises `minimum`. Read the change
  and confirm it or rule it out.

Exit codes: 0 done, 2 the scan failed (counts as R3), 3 the scan is incomplete (counts as R3).
Uncommitted tracked changes, untracked code, hidden index entries and binary diff content make the
scan incomplete. Untracked docs only warn. A local work commit on the task branch is enough to scan; it
is amended or squashed later. The scan needs Python 3.11 or newer (`tomllib`): on an older one a diff
that touches `pyproject.toml` or `Cargo.toml` exits 2.

| Row | Forces | Scan |
|---|---|---|
| 3 schema or migration | R3 | paths |
| 4 auth, session, crypto, tenant, secrets | R3 | paths |
| 5 money | R3 | `billing/` paths verified; payment, invoice, pricing names are hints |
| 7 infrastructure, CI, agent config | R3 | paths |
| 8 new runtime dependency or major upgrade | R3 | manifest compared at base and head; other manifest edits are hints |
| 10 large change | R2; R3 for 2 or more `services` | changed lines (no lockfiles, no generated files) |
| 11 route, webhook, job | R2 | hints |
| 13 hard to reverse | R3 | `DROP` and `TRUNCATE` statements verified (a destructive word in a whole-line comment is a hint); `DELETE` and drop operations are hints |
| 14 weaker test or check | R2 | added lines and removed test files |
| platform hotspot (`PLATFORM`) | hint | an added line with a path separator, `realpath`, a file lock, git plumbing or a CRLF ending: the platform job of the profile (Windows, macOS) must be green before merge, not Linux alone (`review` Step 0) |
| 6 personal data file touched (`pii_paths`) | R1 (hint) | paths; read the change: a new audience or sink is a row 6 trigger and slow lane, a person editing their own contact field is not |

Rows 1, 2, 9 and 12 need judgment, and so does the full row 6: the scan cannot see them. Above 400 changed lines the scan
warns: split the work before review.

## Config

The scan has defaults (below). A repository adds its own paths in `.agent/risk-paths.json`. The file
is reviewed: a person approves a change to it, never an agent that wants a check to pass. The scan
reads it from the BASE ref, so a branch cannot change the rules that judge it, and an edit to it is
itself a row 7 signal.

```json
{
  "version": 1,
  "paths": {
    "T4": ["app/core/security/**", "src/guards/**"],
    "T5": ["app/billing/**"]
  },
  "pii_paths": ["app/models/person*.py"],
  "services": ["api/**", "worker/**", "frontend/**"],
  "generated": ["**/openapi.gen.ts"],
  "large_lines": 300
}
```

- `paths`: extra globs per trigger (`T3`, `T4`, `T5`, `T7`, `T8`, `T11`), added to the defaults. A
  match is verified.
- `pii_paths`: files that hold personal data. A match is a `T6` hint with floor R1, never verified:
  read the change to decide if it is a new audience or sink (the full row 6).
- `services`: one glob per deployable unit or shared package. A diff that touches two or more fires
  row 10 at R3.
- `generated`: files left out of the line count and the line checks, besides the lockfiles.
- `large_lines`: the row 10 line threshold (default 300), a positive integer.
- `exclude_defaults`: default globs this repository does not treat as sensitive, written exactly as
  in the table below. A glob that is not a default fails the scan. `.github/**` and the agent files of
  row 7 can never be excluded.
- `version`: 1. Any other key, a wrong type, or a glob with braces or a leading `/` or `./` fails the
  scan with exit 2. Globs support `**`, `*` and `?`; brackets are literal, so `app/[id]/**` works.
  List each path instead of `{a,b}`.
- Binary content outside the line-count exclusions is listed in `warnings` and routes to the slow lane.

## A folder that holds almost the whole repository

`**/infra/**`, `**/deploy/**`, `**/terraform/**`, `**/k8s/**` or `**/helm/**` that covers 80% of the files of
the base (20 files or more) says where the repository lives, not what changed: at that share it marks four of five
files picked at random. In 38 repositories measured, the largest share of any default glob was 66% and the next 37%.
The folder then becomes a warning that shows the `.agent/risk-paths.json` to write. Inside it the signal stays for:

- every other glob of the table, and names of money, login and secrets (`invoice`, `login`, `token`, `password`);
- infrastructure by type. The list of what may go down is closed: text (`.md`, `.mdx`, `.rst`), image and application
  code. Every other type stays, whatever its content or name: JSON (`.tf.json`, `.tfvars.json`, `values.json`, a
  dashboard too), YAML, CSV, `.txt`, shell, no extension, an extension nobody listed;
- names such as `iam`, `role`, `network` or `deploy`, also on code.

A folder of dashboards or fixtures that should not count is a decision of the owner, in `.agent/risk-paths.json`.

Never a warning: schema, money and access globs, agent files, a glob of `paths`, and any folder of a repository
that writes its infrastructure in code (`cdk.json`, `Pulumi.yaml`, `sst.config.ts`). The share is read from the base,
so a branch cannot move it.

A workflow of `.github/workflows/` is also only a warning when its parsed YAML changed nothing but the `name`
of a step or a `timeout-minutes` in whole minutes. The name of a job (a required check matches it) and the name of the
workflow (`workflow_run` reads it) stay signals. An expression in the new value, a repeated
key, a comment that switches a scanner off, YAML that does not parse or no PyYAML installed keeps the signal.

## Default sensitive paths

A glob matches a changed file when it matches the path or any folder above it, so `**/guard*` covers
`src/guards/admin.ts` and `**/.claude` covers `pkg/.claude/settings.json` and a link of that name. A change behind a
link named as an agent file is a row 7 signal too. Matching ignores letter case.

| Row | Default globs |
|---|---|
| 3 | `**/migrations/**`, `**/migrate/**`, `**/alembic/**`, `**/*.sql`, `**/schema.prisma`, `**/models.py`, `**/models/**`, `**/entities/**` |
| 4 | `**/auth/**`, `**/*auth*.*`, `**/security/**`, `**/permission*`, `**/polic*`, `**/guard*`, `**/session*`, `**/crypto*`, `**/rbac*`, `**/tenant*`, `**/secret*`, `**/.env*`, `**/vault*`, `**/*.pem`, `**/*.key` |
| 5 | `**/billing/**` (verified); `**/payment*`, `**/invoice*`, `**/pricing*` (hint) |
| 7 | `.github/**`, `**/Dockerfile*`, `**/docker-compose*`, `**/*.tf`, `**/terraform/**`, `**/k8s/**`, `**/helm/**`, `**/deploy/**`, `**/infra/**`, `.gitlab-ci.yml`, `skills/**`, `**/prompts/**` |
| 7, agent files | `**/CLAUDE.md`, `**/CLAUDE.local.md`, `**/CLAUDE.override.md`, `**/AGENTS.md`, `**/AGENTS.local.md`, `**/AGENTS.override.md`, `**/GEMINI.md`, `**/GEMINI.local.md`, `**/GEMINI.override.md`, `**/SKILL.md`, `**/.mcp.json`, `**/.agent-guard.json`, `**/.devcontainer.json`, `**/opencode.json`, `**/hooks/hooks.json`, `**/.cursorrules`, `**/.windsurfrules`, `**/.clinerules`, `scripts/agent_guard/**`, `**/.claude`, `**/.claude-plugin`, `**/.agent`, `**/.agents`, `**/.codex`, `**/.cursor`, `**/.gemini`, `**/.vscode`, `**/.devcontainer`, `**/.windsurf`, `**/.opencode`, `**/.roo`, `**/.amazonq`, `**/.kiro`, `**/.junie`, `**/.continue` |
| 8 | `**/package.json`, `**/pyproject.toml`, `**/requirements*.txt`, `**/go.mod`, `**/Cargo.toml`, `**/*.csproj`, `**/Gemfile`: a new name, a new major version, a changed spec that points to another source (an `npm:` alias, a git or URL source, `file:`, `workspace:`), a PEP 508 direct reference (`name @ url`) whose URL changes, or a changed `package.json` install script (`preinstall`, `install`, `postinstall`, `prepare`, `prepublish`) is verified (Cargo also reads `[workspace.dependencies]` and `target.*` dependency tables); any other manifest change is a hint; a lockfile alone is nothing. A manifest that does not parse fails the scan |
| 11 | `**/webhook*`, `**/jobs/**`, `**/tasks/**`, `**/celery*`, `**/cron*`, `**/consumers/**` (hint) |
| 13 | added lines with `DROP TABLE`, `DROP COLUMN`, `DROP SCHEMA`, `DROP DATABASE`, `TRUNCATE TABLE`, an upper-case `TRUNCATE <name>` right after a quote (SQL in a string), or a `TRUNCATE` statement in a `.sql` file (verified); any other upper-case `TRUNCATE <word>`, `--accept-data-loss`, `--force-reset`, `migrate reset` (verified); `DELETE FROM`, `.delete()`, `deleteMany(`, `delete_many(`, `.remove({})`, `.drop()`, `dropDatabase`, `dropCollection`, `drop_collection`, `op.drop_*`, `drop_column`, `drop_table`, `DROP INDEX`, `DROP CONSTRAINT`, `DROP VIEW`, `DROP TYPE`, `DROP SEQUENCE`, `rm -rf`, `FLUSHALL` (hint). The lower-case word truncate, as in a comment or a CSS class, is nothing |
| 14 | removed files under `tests/`, `test/`, `__tests__/` or named `test_*.py`, `*_test.py`, `*.test.*`, `*.spec.*`, `*Tests.cs`, `*_test.go`; added lines with a skip, `xfail`, `.only`, `.todo`, focused test (`fit`, `fdescribe`), `@Disabled`, `[Ignore`, `[Skip`, `t.Skip`, `noqa`, `type: ignore`, `pragma: no cover`, `istanbul ignore`, `c8 ignore`, `@ts-ignore`, `@ts-expect-error`, `@ts-nocheck` or `eslint-disable` (verified); a changed coverage threshold (`fail_under`, `--cov-fail-under`, `coverageThreshold`, `minimum_coverage`) and a test function removed from a test file that stays (hint: confirm it did not go down or was not dropped) |

Line checks (rows 13 and 14) skip docs, lockfiles and generated files: a runbook that quotes
`DROP TABLE` is not a change to data. In test files row 13 is only a hint, because a fixture string does not
touch real data but a script under `tests/` can. Row 14 reads them. The scan pins the diff format (prefixes, no external diff and consistent Git path quoting) and reads it byte for byte, splitting only on newlines, so neither user git config nor a
form feed, a lone carriage return or a Unicode line separator can hide a line. A header it cannot
read fails the scan.

The scan is a router, not a scanner of record (CONTRACT section 8): zero signals means no known
signal, never that the change is safe, and the rows of fast-lane Step 2 are still read.

## Scan beside a foreign edit

`risk_scan.py` exits 3 again because of someone else's tracked edit that must stay in the worktree:

1. Never commit, revert or stash that edit.
2. Open a fresh worktree at the task's WIP commit with a detached HEAD:
   `git worktree add --detach <path> <WIP sha>` (git refuses a second worktree of a branch in use).
3. Scan there: `python3 -I "$SKILLS_DIR/fast-lane/scripts/risk_scan.py" --base "refs/remotes/origin/<base>" --repo <path>`.
4. Remove that worktree after the scan.
5. The task and the foreign edit share a file: stop and ask the owner.
