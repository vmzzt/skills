# Tools: agent-defense

Instruction files (AGENTS.md, CLAUDE.md, SKILL.md, `.mcp.json`, agent config folders, editor tasks)
steer the agent. They are reviewed like code that runs. Detection uses mature tools plus one grep for
invisible characters; there is no in-house scanner.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Prompt injection, tool poisoning and secrets in skills and MCP servers | Snyk Agent Scan (formerly mcp-scan) | exact version and hashes in a reviewed lock file (below); never `@latest` |
| Secrets in instruction files | gitleaks | v8.30.1 |
| Invisible or bidirectional Unicode | `grep -P` (below) | |
| Who must approve a change to these files | `CODEOWNERS` | |

## Install

```bash
pipx install uv          # Agent Scan runs through uvx
brew install gitleaks
```

## Fast lane (local)

```bash
# run as a script (bash), not pasted in a shell: a "not covered" line stops it before any verdict
# the trusted default branch of the remote, never a fixed name (it may be trunk, develop, ...)
base="$(git symbolic-ref -q --short refs/remotes/origin/HEAD)" \
  || base="origin/$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name)"
git rev-parse -q --verify "$base^{commit}" >/dev/null || { echo "not covered: no ref $base (git fetch origin)"; exit 2; }
changed="$(git diff --name-only "$base"...)" || { echo "not covered: git diff against $base failed"; exit 2; }
# the same files as the fast-lane risk scan (trigger T7): instructions, profile, agent and editor config
printf '%s\n' "$changed" | grep -E '(^|/)(AGENTS|CLAUDE|GEMINI)\.md$|SKILL\.md$|^skills/|(^|/)\.mcp\.json$|^\.(claude|cursor|gemini|codex|vscode|devcontainer|agents?)/|^\.agent-guard\.json$|^scripts/agent_guard/|(^|/)prompts/|^\.github/(copilot-instructions\.md|instructions/|prompts/|agents/)'
echo "grep exit $?"   # 0 instruction files listed, 1 none, 2 error
grep -nP '[\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}\x{E0000}-\x{E007F}]' <changed files>
gitleaks dir <folder> --redact
```

"No changed instruction file" needs all three: the base ref resolved, `git diff` exit 0 and grep exit
1. Any `not covered` line (the script stops there, exit 2) or grep exit 2 is not covered, never
"nothing to do"; fix the ref and run again. Any changed instruction file: slow lane.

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

## Reading the result

- The grep prints file:line of each invisible character; any hit is removed or explained in the PR.
- Agent Scan lists each issue with the server or skill and the kind (prompt injection, tool poisoning,
  toxic flow, secret). Each is fixed or the source is removed.

## Only a human decides

- Whether a new instruction, MCP server or skill is trusted at all.
- Whether data may leave the machine for an online analysis.

## Sources (checked 2026-12-09)

- https://github.com/snyk/agent-scan
- https://github.com/gitleaks/gitleaks
- https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners
