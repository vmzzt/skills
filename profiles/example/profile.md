# Project profile: Acme Ledger (fictitious example)

Acme Ledger is an invented invoicing product used to show a filled profile. Copy the shape, not the
values.

```yaml
project:
  name: "acme-ledger"
  repos: ["acme/ledger-api", "acme/ledger-web"]
  owner: "product owner"

stack:
  adapter: "typescript"
  notes: "Node 22, NestJS API, Next.js web, pnpm workspaces, PostgreSQL 16"

gate:
  area_tests: "pnpm --filter {area} test -- --runInBand"
  typecheck_changed: "pnpm tsc --noEmit -p {area}"
  module_rule: "pnpm depcruise --config .dependency-cruiser.cjs src"
  pre_pr: "bash scripts/pre-pr.sh"
  ci_reads: "gh pr checks {pr}"
  max_test_workers: 2

tracker:
  tool: "issue tracker of the team"
  token_env: "ACME_TRACKER_TOKEN"
  workspace_id: "ws-0000"
  publish_cmd: ""
  card_states: {"in code": "in progress", "PR open": "in review", "in QA": "qa"}
  existing_card: comment_only
  comment_opens_with: "External blockers"
  read_cmd: "tracker-cli show {card} --comments"
  card_format: []

branch:
  base: "dev"
  pattern: "{type}/{card}-{slug}"
  types: [feat, fix, chore, refactor, ci]
  protected: [dev, main]
  worktree_cmd: ""

commit:
  convention: conventional
  language: "English"
  author_env: "git config user.email ends with @acme.example.com"
  ai_marks: forbidden
  version_file_owner: owner
  hooks_path: ".githooks"

pr:
  title: "type(scope): what changes"
  body_sections: ["Context", "What changed", "How it was proven", "Decisions to confirm", "Out of PR"]
  reviewers: ["acme-reviewer"]
  target: "dev"
  draft: never
  text_verifier: true
  merge_by: "R0-R2: reviewer; R3: owner"
  promotion: "weekly promotion PR dev -> main"
  stacking: false
  watch_min: 30

review:
  sizing: by_risk
  team_rubric: ["docs/review-rubric.md"]
  risk_overrides: "any change to invoice totals or tax rules = R3"
  static_analysis: "off"

environments:
  local: "docker compose up db api"
  staging: "https://staging.ledger.example.com (deployed by CI on merge to dev)"
  production: "https://ledger.example.com (pipeline only, owner OK)"
  config_source: "infra/env/<environment>.yaml"
  distribution: "staging URL"
  test_accounts_env: "ACME_TEST_ACCOUNTS"
  load_check: "uptime"

targets:
  - {name: "lab-vm", kind: "vm", build: "pnpm run package:deb", access_env: "ACME_LAB_SSH", install: "sudo dpkg -i {artifact}",
     version_cmd: "ledger --version", rollback: "sudo dpkg -i {previous}", baseline: "debian 12, systemd",
     shared: false}

design:
  system: "packages/ui/tokens.json"
  tool: ""                 # empty: HTML prototype served on 127.0.0.1
  approved_dir: "docs/design/approved"
  viewports: [1440, 390]
  themes: [light, dark]

quality:
  baseline: ".quality/baseline.json"
  limits: {ccn: 10, module_lines: 300}
  metrics: [branch_coverage_pct, coverage_pct, max_ccn, functions_over_ccn, max_module_lines, modules_over_lines, duplication_pct]

incident:
  lead: "engineering manager on call"
  status_page: "https://status.ledger.example.com"
  data_officer: "data protection officer, dpo@example.com"
  notification_law: [LGPD]

security:
  licenses: {allow: [], deny: []}
  scorecard_min: 5
  cooldown_days: 7
  exceptions_file: "security/exceptions.yaml"

finish_line:
  default: "the staging route answers and the clicked journey passes with a screenshot per step"
  driver: playwright
  max_rounds: 6
  max_cost: "2 hours of agent time"
  owner_channel: "team chat, direct message"

human_ok: [spec, push, pr, tracker_write, team_messages, merge_r3, deploy_production, tag_and_version, destructive]

knowledge:                 # optional business rulebook (domain-knowledge)
  root: "docs/rulebook"  # Markdown folder, absolute or relative to the project root. Empty disables it.
  layout: "<org>/<product>/<module>/<feature>"
  write: ask               # ask (default) | auto. Human approval rules still apply.

records:
  matrix: "docs/tasks/{card}/requirements.md"
  matrix_approval_line: "Spec approved by owner at"
  decisions: "docs/adr"
  deliveries: "docs/deliveries.md"
  incidents: "docs/incidents/"
  rules_index: "docs/rules-index.md"
  reviews: "docs/reviews"
  studies: "docs/studies"
  threat_models: "docs/threat-models"
  friction: ".agent/friction.jsonl"

limits:
  local_subagents: 2
  remote_agents: 0
  background_jobs: 2
  env_problem_cap_min: 30
  no_trace_windows: ""
  open_prs_max: 5
  base_drift_commits: 20
  pr_wait_days: 5
  task_cost_max: "4 hours of agent time"
  discovery_min: 45
  study_min: 120

status:
  states: ["in code", "awaiting owner OK", "PR open", "proven in staging", "in QA"]
  forbidden_words: ["done", "just missing", "almost"]
  callout_min: 30
  language: "English, short sentences"

estimates:
  history: "~/.local/share/agent-estimates/example.csv"
  wave_history: "~/.local/share/agent-estimates/example-waves.csv"
  wait_per_owner_ok_h: 7
  wait_per_clicked_test_h: 2
  deviation_stop: 0.30
  per_conflict_min: 30
  quote: P80

delivery:
  pr_granularity: slice

output:
  projected_dates: true
  time_zone: "America/Sao_Paulo"
  work_hours: "Mon-Fri 09:00-18:00"
```

## House rules

- Money is stored in integer minor units; a float in an amount field is a Critical finding.
- A migration is applied in staging before the deploy that uses it; the PR states the deploy order.
- Invoice PDFs are rendered only from stored data, never from request input.
- API specs live in `apps/api/openapi.yaml`; spec lint: `pnpm spec:lint`; consumer: `acme/ledger-web`.
- A new public route gets a rate limit and an audit log line in the same PR.

## Messages to the team

- Draft only, at most 5 lines, result first; the owner sends.

## Recorded exceptions

- 2026-01-15, product owner: the legacy CSV export keeps its float amounts until the export is
  replaced (tracker item LEDGER-42).
