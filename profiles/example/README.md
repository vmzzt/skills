# Example profile: Acme Ledger (fictitious)

Acme Ledger is an invented company used to show how a real project plugs into the core. Nothing here
refers to a real organization; every domain is under `example.com` or `example.test`.

| File | What it shows |
|---|---|
| `profile.md` | A filled profile: gate commands, tracker by variable name, branch and PR rules, environments, owner OK points, house rules |
| `skills/acme-deliver/` | A thin house skill: it calls `deliver-task` by name and states only what Acme changes |
| `evals/acme-deliver/cases.md` | Trigger and behavior cases of the house skill |
| `walkthrough/` | One task (POST /orders with idempotency) through the cycle, with matrix, spec, plan, finish-line rounds and the real output of each script |

To try it on a scratch repository, from the clone of this repository (`--root` keeps every write
inside one throwaway folder, so the project must be inside it too):

```bash
h="$(mktemp -d)"; git init -q "$h/acme-ledger"
bash install/install.sh --root "$h" --project "$h/acme-ledger" --profile example --agents-md
ls -la "$h/acme-ledger/.agent" && head -20 "$h/acme-ledger/AGENTS.md"
```

To create your own profile, copy `profiles/_template/` and fill it; keep a profile that describes a
client's internal process outside any public repository.
