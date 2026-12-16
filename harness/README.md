# Harness

One optional Claude Code hook, `guard.py`. It stops an obvious slip before it runs:

| Blocks | Example |
|---|---|
| `rm` recursive and forced on the root or the home folder | `rm -rf /`, `rm -fr ~` |
| Force push to `main` or `master` | `git push --force origin main`, `git push -f` on main |
| Reading a real `.env` file, an SSH private key, `~/.aws/credentials`, `~/.netrc` | `cat .env`, Read of `.env.local` |
| Printing every variable or a secret one | `printenv`, `env`, `echo $API_KEY` |
| A hook event it cannot read (fails closed) | truncated JSON, `tool_input` that is not an object |

Template files pass: `.env.example`, `.env.sample`, `.env.template`, `.env.dist`. Loading `.env`
into the shell (`set -a; . ./.env`) passes; printing it does not.

This is a seat belt, not a sandbox. Real protection is in the project: the pre-commit hooks
(`templates/pre-commit-config.yaml`), the CI (`templates/ci/security.yml`), branch protection and
the permission settings of the agent.

## Install

```bash
install/install.sh --tool claude-code --hooks --confirm   # links guard.py into ~/.claude/hooks
```

Then merge `harness/settings.example.json` into `~/.claude/settings.json` by hand (the installer
never edits settings). A blocked call exits 2 and Claude Code shows the reason to the agent.

## Test

```bash
python3 -I harness/tests/test_guard.py     # 18 block cases, 9 pass cases
```

Source: https://code.claude.com/docs/en/hooks (PreToolUse, exit code 2), checked 2026-12-09.
