# Tools: agent-defense

Instruction files (AGENTS.md, CLAUDE.md, SKILL.md, `.mcp.json`, agent config folders, editor tasks)
steer the agent. They are reviewed like code that runs. Detection uses mature tools; one helper lists the
files and their invisible characters and gives no verdict.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Prompt injection, tool poisoning and secrets in skills and MCP servers | Snyk Agent Scan (formerly mcp-scan) | exact version and hashes in a reviewed lock file (below); never `@latest` |
| Secrets in instruction files | gitleaks, run by `secure-review` | v8.30.1 |
| Changed instruction files, invisible or bidirectional Unicode | `scripts/instruction_files.py` (lists, no verdict) | |
| Who must approve a change to these files | `CODEOWNERS` | |

## Install

```bash
pipx install uv          # Agent Scan runs through uvx
brew install gitleaks
```

## Fast lane (local)

Runs inside the repository. It reads git objects only: no checkout, no scanner, nothing of the branch runs.

```bash
"$SKILLS_DIR/agent-defense/scripts/instruction_files.py"                 # the checked-out branch, its uncommitted and new files
git fetch origin pull/12/head:refs/review/12                             # someone else's PR (number 12), not checked out
"$SKILLS_DIR/agent-defense/scripts/instruction_files.py" refs/review/12
"$SKILLS_DIR/agent-defense/scripts/instruction_files.py" --all           # a repository opened cold: every instruction file
```

Exit 0: nothing to read; 1: an instruction file, a link out of the repository or a changed submodule; 2: `not covered`, never "nothing to do": fix the cause
and run again. "No changed instruction file" needs the ref under review named and exit 0. The default branch
comes from the remote (`--base` names another). Any file listed, a `deleted:` one included: slow lane.

Read each `invisible:` line by hand: one U+FE0F or U+200D in a visible emoji, or one U+FEFF as the first
character of a file, is not a hit; any other hit, or a run of them, is a block. A `symlink:` is read together with the files it points to.

Secrets in these files: the gitleaks line of `secure-review` Step 1, with its rule for third-party PRs.

## Slow lane (review gate)

```bash
# once, reviewed like a dependency (supply-chain): exact version, every hash, kept in the profile
echo "snyk-agent-scan==<exact version>" > agent-scan.in
uv pip compile --generate-hashes agent-scan.in -o agent-scan.txt
# each run: a throwaway environment, install only what the lock file pins with matching hashes
env_dir="$(mktemp -d)/agent-scan"      # throwaway, outside the repository
uv venv "$env_dir" && uv pip install --python "$env_dir" --require-hashes -r agent-scan.txt
"$env_dir/bin/snyk-agent-scan"         # discovers agents, MCP servers and skills on this machine
```

A hash mismatch or a missing lock file
is `not covered: agent-scan`, never a reason to fall back to `@latest`. A new version is a new lock
file, reviewed again. Agent Scan sends tool and skill descriptions to the vendor API for analysis:
confirm that this is allowed for the project before the first run; that consent does not replace the
version and hash check. Put every instruction path in `CODEOWNERS` so a change
needs a human owner.

A third-party clone: never `--ci` or `--dangerously-run-mcp-servers`, and never accept its consent prompt. Both
start the MCP servers the clone names; read its config files by hand instead.

## Reading the result

- Agent Scan lists each issue with the server or skill and the kind (prompt injection, tool poisoning,
  toxic flow, secret). Each is fixed or the source is removed.

## Only a human decides

- Whether a new instruction, MCP server or skill is trusted at all.
- Whether data may leave the machine for an online analysis.

## Sources (checked 2026-12-09)

- https://github.com/snyk/agent-scan
- https://github.com/gitleaks/gitleaks
- https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners
