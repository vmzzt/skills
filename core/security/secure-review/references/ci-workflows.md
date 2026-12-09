# CI workflows: audit against injection and runner abuse

CI runs third-party code with the project's credentials. A written rule nobody checks protects
nothing. Applies to any repository with workflow files (the examples use GitHub Actions syntax; the
same rules map to other CI systems).

## 1. Inventory (per repository)

1. Workflows: per file, triggers, runner selection, `permissions`, secrets used, steps that run repo
   code (install, test, build, scripts).
2. Runners: list registered self-hosted runners and their labels; resolve runner labels that come
   from variables or expressions (static tools do not see them).
3. Who has write access: every collaborator with push can run code on every runner a workflow of
   the repo reaches, including through a new workflow on their own branch.

## 2. Mechanical pass

1. zizmor (security: template injection, dangerous triggers, excessive permissions, credentials
   persisted by checkout, unpinned actions, cache poisoning, writes to the environment file,
   self-hosted runner reachable by PRs) and actionlint (correctness), versions and commands in
   `references/tools.md`. They are rule sets, not proofs: zero findings is not a pass.
2. A PR that changes any file under `.github/` gets a human read of each changed file after the
   scan, and the report lists `read by hand: <file>` for each one; the rules W1 to W11 below are
   checked in that read.

## 3. Rules the tools do not know

| # | Rule | How to check | Why |
|---|---|---|---|
| W1 | No runner reachable from a pull request on a machine that holds production secrets | cross runner labels with triggers; which machine is behind each label | a PR job runs the workflow from the PR branch; a condition on the default branch does not protect |
| W2 | Self-hosted runners are ephemeral: one container per job, no host home, no container socket, isolated network | runner setup docs and host config | a persistent runner leaks state to the next job |
| W3 | Production deploys only from the official deploy workflow, with gate, artifact check, smoke and rollback | search for deploy commands, `ssh`, `scp` outside it | a side path skips the proofs |
| W4 | `pull_request_target` and `workflow_run` only with a repository guard (in an `if:`) and a SHA guard; a privileged trigger (`pull_request_target`, `workflow_run`, `issue_comment`) never checks out or fetches the PR code (`head.sha`, `head.ref`, `head_ref`, `merge_commit_sha`, `head.repo`, `refs/pull/`, `gh pr checkout`), also through an `env:` variable that carries it; a computed checkout `ref:` other than the base ref, or `git fetch`/`checkout` of a shell variable, is Critical until proven otherwise; a guard joined with `||` is no guard: Critical; the guard counts only on the job it is on, and only as `head.repo.full_name == github.repository` or `head.repo.fork == false` (`fork == true` selects forks); applying the PR diff or patch (`gh pr diff`, `patch_url`, `.patch`, `git apply`, `git am`, `patch`) or unpacking its archive (`/archive/<head.sha>`, `gh api .../tarball`) under a privileged trigger is Critical, with or without a guard | require head repository equal to the base repository, branch filter, SHA contained in the default branch; run untrusted code in a `pull_request` job with a read-only token and no secrets, pass results by artifact | the classic fork vector ("pwn request") |
| W5 | Third-party controlled fields never inside `run:` or the `script:` of `actions/github-script`, in any position of the expression (`format()`, `toJSON()`, `join()`, `||`, bracket access): issue, pull request, comment, review, review comment and discussion title or body; head ref, head label, head repo default branch; commit messages and authors; pages; release name, body and tag; label name; workflow_run head branch, commit and display title; `client_payload`; `inputs`; the whole event (`toJSON(github.event)`). A comparison (`inputs.x == 'true'`) gives true or false, never the text. The same text after a step wrote it to `GITHUB_OUTPUT` (`steps.<id>.outputs.*`, `needs.<job>.outputs.*`), inside an action input that runs as a script (`script:`, `inlineScript:`, `run:`, `command:`), and an env variable that holds it run as code (`eval "$X"`, `echo "$X" \| bash`, `bash -c "$X"`) | titles, bodies, head ref, comments pass through `env:`, quoted in shell, read from `process.env` in scripts | command or code injection on the runner |
| W6 | Read-only token at the top; write only in the job that needs it, with a comment why | read each `permissions` block | a broad token becomes a write to the repo |
| W7 | Checkout without persisted credentials when the job runs repo code | checkout options | a malicious dependency reads the token from the git config |
| W8 | Every action and reusable workflow pinned by full commit SHA; every `docker://` image by `@sha256:` digest; every downloaded tool with version and hash | `uses:` lines; download steps | tags move; releases can be replaced |
| W9 | Dependency-bot and fork jobs never on self-hosted runners | runner expression tests the actor and the head repository | new dependency code runs on our machine only after review |
| W10 | No `continue-on-error`, no skipped test to pass, no `\|\| true` on a security step | grep | hidden failure |
| W11 | Agents are never runners and never receive deploy secrets | agent sandbox config | agent egress may be inspected; the secret leaves the machine |

## 4. Workflows that call an AI agent

When a step runs a model or coding agent:

| Vector | Signal |
|---|---|
| Env var intermediary | an `env:` value from the event context that the prompt reads |
| Direct expression | event context expression inside the prompt or system prompt field |
| Fetch in prompt | the prompt tells the agent to read issue, PR or API content |
| PR target plus checkout | privileged trigger that checks out the PR head |
| Logs into prompt | CI logs, build output or dispatch inputs passed to the agent |
| Subshell in tool allowlist | allowed commands that expand `$()` |
| Eval of agent output | `eval`, `exec` or `$()` over a step output |
| Dangerous sandbox | full access, any-bash, auto-approve flags |
| Wildcard allowlist | "any user" allowed to trigger the agent |

Each one is reported starting from the attacker's action ("opens an issue with ...") to the
capability reached (token scope, secret, runner host).

## 5. Triage

Every finding is either **exploitable** (who triggers, what runs, where, what it reaches) or
**mitigated** (the guard that closes the path, with file:line). A suppression without the reason next
to it is a finding. Severity: Critical when a production secret or repo write is reachable by a
non-owner; Important for hardening that reduces reach (W6 to W8); Optional for hygiene.

Fixes to workflow files go in a small PR per repository. Fixes on the machine (remove a runner,
isolate, rotate a secret) belong to the owner: open an item with the options, the recommended one
first, and the command that proves it was done.
