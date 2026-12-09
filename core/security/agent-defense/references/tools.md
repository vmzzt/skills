# Tools: agent-defense

Instruction files (AGENTS.md, CLAUDE.md, SKILL.md, `.mcp.json`, agent config folders, editor tasks)
steer the agent. They are reviewed like code that runs. Detection uses mature tools plus one grep for
invisible characters; there is no in-house scanner.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Prompt injection, tool poisoning and secrets in skills and MCP servers | Snyk Agent Scan (formerly mcp-scan) | latest on PyPI |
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
git diff --name-only origin/main... | grep -E '(^|/)(AGENTS|CLAUDE|GEMINI)\.md$|SKILL\.md$|\.mcp\.json$|^\.(claude|cursor|gemini|codex|vscode|devcontainer)/|^\.github/(copilot-instructions\.md|instructions/|prompts/|agents/)'
grep -nP '[\x{200B}-\x{200F}\x{202A}-\x{202E}\x{2066}-\x{2069}\x{FEFF}\x{E0000}-\x{E007F}]' <changed files>
gitleaks dir <folder> --redact
```

No changed instruction file: nothing to do. Any changed instruction file: slow lane.

## Slow lane (review gate)

```bash
uvx snyk-agent-scan@latest            # discovers agents, MCP servers and skills on this machine
```

Agent Scan sends tool and skill descriptions to the vendor API for analysis: confirm that this is
allowed for the project before the first run. Put every instruction path in `CODEOWNERS` so a change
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
