# Class rule: block the bug class at write time

A regression test guards the instance. A static rule guards the class: it fails in the editor, in
pre-commit and in CI, for code any agent writes later. Close a fix with both when the class can be
matched in the syntax tree.

## When a rule fits

| Class | Rule |
|---|---|
| A call, function or API that is unsafe or wrong here (`eval`, naive date parse, unescaped HTML sink) | semgrep pattern or lint `no-restricted-*` |
| A module that must not be imported from here (layer break, deprecated client) | lint import ban or the module rule of `software-architecture` |
| A shape that is always wrong (missing await, `==` on money, swallowed catch) | semgrep pattern with metavariables |
| A property of behavior across inputs (rounding, ordering, cross-file consistency) | no rule: one scanning test instead, with the reason in the report |

## Steps

1. Take the shared construct from the sibling sweep of `debugging` step 7 (what every site that
   broke has in common), not the one line that was fixed.
2. Write the rule with the tool the repo already runs (`secure-review/references/tools.md` for
   semgrep; the `semgrep-rule-creator` skill when installed). The message names the safe
   replacement.
3. Two fixtures: a positive (the rule fires on the old bug shape) and a negative (the fixed shape
   passes). Run the rule on the tree: the old bug shape fires red, the fix passes, no other site
   fires; sites that fire are fixed or get a `nosemgrep` with a reason, an expiry date and the owner who approved it.
4. Wire it where the gate runs (pre-commit, CI, `quality-gate` step 3). A rule nobody runs is not a
   rule.
5. Report: `class | rule | fixture`. When no rule fits: `class | scan test | why no rule`.

A rule that fires on code the fix did not touch is a finding to triage, not noise to silence.

The rule is one step of a ladder (architecture, types, check, test, docs): `correction-ladder.md`.
