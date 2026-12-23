# Project profile (template)

<!--
How to use
- Copy this file to `.agent/profile.md` at the root of the work repository, or paste the YAML block
  into a `## Profile` section of the root `CLAUDE.md` or `AGENTS.md` (CONTRACT, item 2).
- Every skill of `core/` reads this profile before acting. Empty field = the skill uses the default it
  writes, or asks once and proposes filling it here. Never invent a value.
- A house value with no field here goes in `## House rules`, one line; a skill looks there before asking.
- A profile with an internal process of a client can live outside git and be linked by `install/`.
- NEVER put a secret here. Tokens, passwords and test accounts enter only by the NAME of the
  environment variable or of the vault item.
- No em dash. Values in the format of the tool. A filled example: `profiles/example/profile.md`.
-->

```yaml
project:
  name: ""                 # short project name
  repos: []                # "org/repo" entries this profile covers
  owner: ""                # role of who approves (for example "product owner")
  rules_source: ""         # single source of the house rules, when it is another file; it wins in conflict

stack:
  adapter: ""              # typescript | python | rust | csharp (folder in adapters/)
  notes: ""                # runtime, framework, package manager, anything peculiar

gate:                      # commands the skills run; {files} and {area} are filled by the skill
  area_tests: ""           # tests of the touched area only (working tool of implement)
  typecheck_changed: ""    # typecheck of changed files only
  module_rule: ""          # module rule of the adapter (software-architecture, step 6)
  pre_pr: ""               # pre-PR check: runs ONCE per round, what team CI runs plus security
  ci_reads: ""             # how to read the CI of the PR (read command, never a write)
  max_test_workers: 2      # cap of test workers on the local machine

tracker:                   # "the tracker of the profile": core skills never name the tool
  tool: ""                 # tool name
  token_env: ""            # NAME of the environment variable with the token (never the value)
  workspace_id: ""         # checked before any write
  publish_cmd: ""          # script that publishes and reads back; empty = show the text and ask OK
  card_states: {}          # cycle state -> card status (for example "PR open": "in review")
  existing_card: comment_only   # an existing card gets comments only; description only on a new card
  comment_opens_with: ""   # for example "External blockers"
  read_cmd: ""             # read-only command that prints a card with its comments (task-intake)
  card_format: []          # sections of a card description, in order; empty = task-intake default

branch:
  base: ""                 # for example dev; main only when there is no dev
  pattern: ""              # for example "{type}/{card}-{slug}"; no card: "{type}/{owner}-{yyyymmdd}-{slug}"
  types: [feat, fix, chore, refactor, ci]
  protected: []            # never a direct push
  worktree_cmd: ""         # house script for a fresh working copy; empty = git worktree

commit:
  convention: conventional # Conventional Commits
  language: ""             # language of commit text
  author_env: ""           # how to check the right git identity (never -c user.email on the command line)
  ai_marks: forbidden      # forbidden | required (trailer demanded by the house); default: forbidden
  version_file_owner: owner # only the owner changes a version number
  hooks_path: ""           # expected core.hooksPath; checked after every dependency install (implement step 1)

pr:
  title: ""                # for example "type(scope): what changes", language, no final period
  body_sections: []        # exact order of the body sections
  reviewers: []            # login of the human reviewer
  target: ""               # target branch
  draft: never             # never | always: a preference of format, not a guard; never = born ready for review, always = born as a draft
  text_verifier: true      # an independent verifier checks the text against the diff before publishing
  merge_by: ""             # who merges per risk level (for example "R0-R2: agent; R3: owner")
  promotion: ""            # how dev becomes main (promotion PR, frequency)
  stacking: false          # a PR on top of another open PR only when true (ship step 3)
  watch_min: 30            # minutes between passes of the PR watch (ship step 4, pr_watch.py)

review:
  sizing: by_risk          # by_risk (R0 to R3 of the core) | by_size (the house sizes review by task size)
  team_rubric: []          # files of the team rubric that the review covers and exceeds
  risk_overrides: ""       # house rule that raises risk (for example "screen that triggers a privileged action = R3")
  static_analysis: "off"   # "off" | "optional" | "required" (review references/static-analysis.md)

environments:
  local: ""                # how to start the local proof environment (only the services the task uses)
  staging: ""              # URL or name; who deploys
  production: ""           # never touched without OK; only through the pipeline
  config_source: ""        # where to read env, CSP, CORS, bucket, network of each environment
  distribution: ""         # how the build reaches client-sim (staging URL, installer, package, test store)
  test_accounts_env: ""    # NAME of the variable or vault item with test accounts per role
  load_check: ""           # command that says whether the machine can take a heavy command

targets: []                # install targets of release-install: [{name, kind, build, access_env, install,
                           # version_cmd, rollback, baseline, shared}]; build = command that makes the artifact;
                           # access by env var NAMES only

cloud:                     # the four infrastructure skills; leave out without a cloud
  provider: ""             # file name in adapters/cloud/
  accounts: {}             # environment -> account, project or subscription id
  secret_store: ""         # name of the vault, never a value
  budget: {}               # environment -> monthly value, currency and owner (a role)

design:
  system: ""               # path of the design system (tokens, components)
  tool: ""                 # design tool connected (design-first); empty means an HTML prototype
  approved_dir: "design/<screen>/approved/"  # where the approved prototype lives (source of truth of the screen)
  viewports: [1440, 390]   # widths in px at which every screen is captured, measured and critiqued
  themes: [light]          # themes the product has, for example [light, dark]

quality:                   # ratchet of quality-gate; leave out to run without the gate
  baseline: ".quality/baseline.json"   # recorded measurement; only moves toward better
  limits:
    ccn: 10                # cyclomatic complexity per function
    module_lines: 300      # non-blank lines per file
  metrics: [branch_coverage_pct, coverage_pct, max_ccn, functions_over_ccn, max_module_lines, modules_over_lines, duplication_pct]
  generated: []            # folders or files a tool writes, from the root; function_delta.py leaves only these out

performance:               # benchmark gate of observability Step 6; leave out to run without it
  hot_paths: []            # paths (folders or files) whose change runs the benchmark gate
  bench_cmd: ""            # command that writes the samples of the head as JSON (head sha inside)
  budget: ".quality/perf-budget.json"   # unit, warmup, min_runs, noise_pct and p50/p95/p99 per hot path

roles:                     # which tools and accounts pay each stage (ship-wave); the core only names roles
  tools: []                # role tables the owner can dispatch (names of install/roles.<tool>.yaml)
  author_tool: ""          # tool that implements by default
  same_family: {}          # tools that serve the same model family, for example {local: <tool>}
  spend_order: {}          # stage -> accounts spent in this order, for example {implement: [team-plan, personal-plan]}
  accounts: {}             # account -> {tool, login_env}: the NAME of the login or key variable, never the value

wave:                      # ship-wave
  log: "docs/waves/wave-log.jsonl"   # one JSON line per ticket, in a folder git tracks; incident-response Step 7 reads it
  approvals: ".agent/wave-approvals.jsonl"   # one line {"id", "date", "ticket", "from", "to"} per Step 3 approval, committed to the base before use; an owner_override names one of them
  scope: ""                # default scope of "the ready tickets" (tracker query, column or label)
  post_deploy: {}          # kind of change -> check after the integration deploy, for example {ui: "<journey command>"}
  max_regates: 3           # review rounds of one PR before it becomes needs-human

escapes:                   # defect escape report of incident-response Step 7
  threshold: 0.05          # escape rate the owner accepts; a cell recommends human review when its Wilson lower bound passes it
  min_escapes: 2           # fewer escapes in a cell never recommend anything
  min_prs: 10              # fewer merged PRs in a cell: too few to decide
  cadence: monthly         # when the report runs

incident:                  # incident-response; fill it before the first incident
  lead: ""                 # role that approves production actions; empty = project.owner
  status_page: ""          # where the public status lives; the agent only drafts
  data_officer: ""         # role and contact of the data protection officer
  notification_law: []     # LGPD | GDPR | another one with its deadline

security:                  # supply-chain, vulnerability-management
  licenses: {allow: [], deny: []}   # SPDX ids; empty = the lists of supply-chain references/sbom-license.md
  scorecard_min: 5         # below it, a dependency asks review
  cooldown_days: 7         # a release younger than this asks review
  exceptions_file: ""      # accepted risks, one file for both skills

finish_line:
  default: ""              # default finish line (for example "staging route answers and the clicked screen passes")
  driver: ""               # playwright | cdp | cli | api | device
  max_rounds: 6
  max_cost: ""             # cost ceiling of the loop (time, tokens or money)
  owner_channel: ""        # how screenshots and video reach the owner (channel, command)

human_ok:                  # actions that need an explicit human OK before running
  - spec
  - push
  - pr
  - tracker_write
  - team_messages
  - merge_r3
  - deploy_production
  - tag_and_version
  - destructive

knowledge:                 # optional business rulebook (domain-knowledge)
  root: ""  # Markdown folder, absolute or relative to the project root. Empty disables it.
  layout: "<org>/<product>/<module>/<feature>"
  write: ask               # ask (default) | auto. Human approval rules still apply.

records:                   # where each record lives (notes vault or repo)
  matrix: ".agent/matrix/<task>.md"   # default; or for example "<notes>/<project>/<card>/requirements.md"
  matrix_approval_line: "" # label of the spec approval line in the matrix, when the house uses another one
  decisions: ""            # folder of decision records (decision-record)
  deliveries: ""           # estimated vs real per delivery
  incidents: ""            # incident files and postmortems (incident-response); also items found after G2 or returned from QA
  escapes: ""              # production bugs traced to their PR (incident-response Step 7); default <incidents>/escapes.jsonl
  transcripts: ""          # outputs of audio-transcription; outside any repository
  rules_index: ""          # index of business rules (impact-map reads and updates it)
  reviews: ""              # where to save the review of a third-party PR
  studies: ".agent/studies/" # reports of study and verify-text
  threat_models: "docs/threat-models/"   # dated threat models (threat-model Step 8)
  friction: ".agent/friction.jsonl"      # one JSON line per friction (session-retro)

transcription:             # audio-transcription
  model: ""                # model of the local engine; empty = the default of _speech.yaml (install/speech.yaml)
  languages: []            # expected languages of the speakers, for example [pt, en]

limits:
  local_subagents: 2       # cap of local subagents at once
  remote_agents: 0         # cap of agents running off this machine (0 = none)
  background_jobs: 2       # each with a PID and an end condition written down
  env_problem_cap_min: 30  # environment problem: cap before stopping and telling the owner
  no_trace_windows: ""     # windows with no trace outside the machine (for example weekends)
  open_prs_max: 5          # work-in-progress cap: at it, the next action is the oldest open PR
  base_drift_commits: 20   # pr_drift.sh --max-behind
  stall_min: 15            # minutes with no new output before heavy_run.py warns (--stall-min)
  test_case_max_s: 5       # seconds of one test case; area_test.py fails a new or changed file over it (--max-case-s)
  pr_wait_days: 5          # a PR waiting longer goes on the first line of the status
  task_cost_max: ""        # cost ceiling per task, number and unit (tokens, money or agent hours)
  discovery_min: 45        # time box of task-intake discovery
  study_min: 120           # time box of a study
  review_round_min: 30     # time box of the second review round (review Step 3)

status:
  states: ["in code", "awaiting owner OK", "PR open", "proven in <env>", "in QA"]
  forbidden_words: ["done", "just missing", "almost"]
  callout_min: 30          # one line to the owner every N minutes of work
  language: ""             # language and style of messages to the owner

communication:             # clear-writing and work-communication
  language: {}             # language per channel, for example {pr: en, card: pt-BR, team_chat: pt-BR, client_email: pt-BR}
  team_channel: ""         # name of the team channel (the agent drafts; the owner sends)
  terms: ""                # file of fixed terms, "term: synonym, synonym" per line; empty = project glossary
  max_sentence_words: 25   # Vale rule of the house style (clear-writing references/tools.md)

time_log:                  # work-communication, time log rows (scripts/time_log.py)
  tool: ""                 # where hours are logged (name only; token by env var NAME in tracker style)
  format: "{activity} ({card}) {duration}"   # line format of one row
  block_min: 0             # rounding unit the house uses; 0 = real minutes; never beyond the evidence
  forbidden: ""            # file of extra words that never go in a row (internal process of the house)

sizes:                     # overrides the deliver-task defaults when the house measures differently
  S: "1 repo, up to 2 h"
  M: "1 repo, up to 1 day"
  L: "more than 1 day, 2 or more repos, or task returned from QA"

estimates:
  history: ""              # CSV of estimated vs real per PR (active, agent and clock hours), OUTSIDE the repository (plan-and-execute references/estimation.md); set, the close needs the real time
  wave_history: ""         # CSV of clock hours per wave (first commit to merge and clicked test), OUTSIDE the repository; the only source of dates
  wait_per_owner_ok_h: 7   # clock hours per owner OK when the wave history measured none (say it in the report)
  wait_per_clicked_test_h: 2   # clock hours per clicked test when the wave history measured none
  deviation_stop: 0.30     # deviation that makes the agent stop and tell the owner
  per_conflict_min: 30     # estimate added per conflict file of pr_drift.sh; quote.py adds it to the date
  quote: P90               # the number behind the date told for one card or review (quote.py): P50, P80 or P90

delivery:
  board_themes: [light, dark]   # themes of the before and after boards (work-communication board.mjs --themes); empty = both
  pr_granularity: slice    # slice = one PR per slice (default) | wave = slices of up to 1 day reviewed on the delta, one PR per wave

output:
  projected_dates: false   # true = one last line with projected dates (ISO date, hour, time zone), from the wave layer (never from agent hours)
  time_zone: ""            # IANA zone of that line, for example "America/Sao_Paulo"
  work_hours: ""           # window that counts for dates, for example "Mon-Fri 09:00-18:00"; in quote.py, only the waits for people (empty there = Mon-Fri 09:00-18:00)
  agent_hours: ""          # window in which the agents work, for quote.py; empty = every hour
```

## House rules

<!-- Also the place of a house value with no field above (spec lint command, tag keys, log mask list).
One rule per line, actionable and checkable. For example: "Migration applied in production before
the deploy that uses it." A rule that holds for every project goes up to the core; here only this house. -->

-

## Messages to the team

<!-- Style, size and channel. The agent writes drafts only; the owner sends. -->

-

## Recorded exceptions

<!-- Exception to a rule, with date, who authorized it and why. An unrecorded exception is not valid. -->

-
