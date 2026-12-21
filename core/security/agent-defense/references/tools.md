# Tools: agent-defense

Instruction files (AGENTS.md, CLAUDE.md, SKILL.md, `.mcp.json`, agent config folders, editor tasks)
steer the agent. They are reviewed like code that runs. Detection uses mature tools plus one search for
invisible characters; there is no in-house scanner.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Prompt injection, tool poisoning and secrets in skills and MCP servers | Snyk Agent Scan (formerly mcp-scan) | exact version and hashes in a reviewed lock file (below); never `@latest` |
| Secrets in instruction files | gitleaks | v8.30.1 |
| Invisible or bidirectional Unicode | `perl` (below) | |
| Who must approve a change to these files | `CODEOWNERS` | |

## Install

```bash
pipx install uv          # Agent Scan runs through uvx
brew install gitleaks
```

## Fast lane (local)

```bash
# save as a file outside the repository and run it inside the repository: bash recipe.sh [<ref under review>]
# with a ref, nothing is checked out; with none, the checked-out branch plus its uncommitted and new files
set -uo pipefail
stop() { echo "not covered: $1"; exit 2; }
head_ref="${1:-HEAD}"
top="$(git rev-parse --show-toplevel)" && cd "$top" || stop "not inside a git repository"
# the trusted default branch of the remote, never a fixed name (it may be trunk, develop, ...)
base="$(git symbolic-ref -q --short refs/remotes/origin/HEAD)" \
  || base="origin/$(gh repo view --json defaultBranchRef -q .defaultBranchRef.name)"
git rev-parse -q --verify "$base^{commit}" >/dev/null || stop "no ref $base (git fetch origin)"
git rev-parse -q --verify "$head_ref^{commit}" >/dev/null || stop "no ref $head_ref (fetch it first)"
names() { git "$@" | tr '\0' '\n'; }   # -z: a name with an accent comes unquoted
changed="$(names diff -z --name-only --no-renames "$base...$head_ref")" || stop "git diff against $base failed"
if [ "$head_ref" = HEAD ]; then
  local_files="$(names diff -z --name-only --no-renames HEAD && names ls-files -z --others --exclude-standard)" || stop "git could not read the working tree"
  changed="$changed"$'\n'"$local_files"
fi
# the same files as the fast-lane risk scan (trigger T7): instructions, profile, agent and editor config
files="$(printf '%s\n' "$changed" | sort -u | grep -E '(^|/)(AGENTS|CLAUDE|GEMINI)\.md$|SKILL\.md$|^skills/|(^|/)\.mcp\.json$|^\.(claude|cursor|gemini|codex|vscode|devcontainer|agents?)/|^\.agent-guard\.json$|^scripts/agent_guard/|(^|/)prompts/|^\.github/(copilot-instructions\.md|instructions/|prompts/|agents/)')"; rc=$?
[ "$rc" -ne 0 ] || printf '%s\n' "$files"
echo "grep exit $rc"   # 0 instruction files listed, 1 none, 2 error
[ "$rc" -ne 1 ] || exit 0
[ "$rc" -eq 0 ] || stop "the list of files failed"
# one copy of each file as the ref has it, read by both checks
copy="$(mktemp -d)" || stop "no temporary folder"; trap 'rm -rf "$copy"' EXIT
while IFS= read -r f; do
  mkdir -p "$copy/$(dirname "$f")"
  if [ "$head_ref" != HEAD ]; then
    [ -n "$(git ls-tree "$head_ref" -- "$f")" ] || { echo "deleted: $f"; continue; }
    git show "$head_ref:$f" >"$copy/$f"
  elif [ -L "$f" ]; then readlink "$f" >"$copy/$f"
  elif [ -e "$f" ]; then cat <"$f" >"$copy/$f"
  else echo "deleted: $f"; continue
  fi || stop "cannot read $f"
  # invisible: <file>:<line> <count> (<first code points>); perl, because grep -P needs a UTF-8 locale and BSD grep has no -P
  F="$f" perl -MEncode=decode -ne '$_ = decode("UTF-8", $_); my @h = /([\p{Default_Ignorable_Code_Point}\p{Cf}])/g or next;
    printf "invisible: %s:%d %d (%s)\n", $ENV{F}, $., scalar @h, join " ", map { sprintf "U+%04X", ord } grep { defined } @h[0..7]' <"$copy/$f" || stop "perl failed on $f"
done <<<"$files"
gitleaks dir "$copy" --redact --no-banner --ignore-gitleaks-allow; rc=$?   # secrets in these files
[ "$rc" -le 1 ] || stop "gitleaks, exit $rc"
exit "$rc"
```

Someone else's PR: `git fetch origin pull/<N>/head:refs/review/<N>`, then `bash recipe.sh refs/review/<N>`.
Exit 0: the recipe finished; 1: gitleaks found a secret; 2: not covered.

"No changed instruction file" needs the ref under review named, no `not covered` line and `grep exit 1`.
A `not covered` line is never "nothing to do": fix the cause and run again. Any changed instruction
file, a deleted one included: slow lane. Read each `invisible:` line by hand: one U+FE0F or U+200D in a visible
emoji is explained in the PR; any other hit, or a run of them, is a block.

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

- Agent Scan lists each issue with the server or skill and the kind (prompt injection, tool poisoning,
  toxic flow, secret). Each is fixed or the source is removed.

## Only a human decides

- Whether a new instruction, MCP server or skill is trusted at all.
- Whether data may leave the machine for an online analysis.

## Sources (checked 2026-12-09)

- https://github.com/snyk/agent-scan
- https://github.com/gitleaks/gitleaks
- https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners
