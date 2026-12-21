# Finding gates: is this finding real?

Used in the triage of `secure-review`, `review` and the variant hunt of `secure-review`. Models are biased toward seeing
bugs and overrating severity; a finding is real only after every gate passes with evidence.

## Step 0. Restate the claim

Write, in your own words: the exact claim (what breaks, where), the alleged root cause (file:line),
the trigger (who sends what), the claimed impact, the attacker's starting position (anonymous, user
of another tenant, collaborator with push, local user), and the bug class. If you cannot restate it
clearly, the claim is incoherent: ask or discard. Many false positives die here.

## Route

- **Direct** when the claim is specific, the path stays in one component, the class is well known
  (injection, missing authorization, XSS, overflow) and there is no concurrency.
- **Deep** when the claim is ambiguous, the path crosses 3 or more modules or services, it involves a
  race or time of check vs time of use, it is a logic bug with no spec, or the direct route was inconclusive.
  Deep means: trace every hop with file:line, write the state at each step, and build an executable
  reproduction.

## The six gates

| Gate | Passes when | Fails when |
|---|---|---|
| 1 Process | every step above has written evidence | a step was skipped "for speed" |
| 2 Reachability | an attacker or real user reaches the code and controls the data, traced from the entry point | the path is assumed, or the input comes from a trusted source (build constant, install-time config, internal store written only by trusted code) |
| 3 Real impact | leads to access, data exposure, money, integrity or availability for others | only an operational robustness issue (non-critical write fails, log noise) |
| 4 Reproduction | a test, request sequence or script shows control, trigger and impact | the reproduction does not reach the sink or shows no impact |
| 5 Bounds | the vulnerable condition is possible given every check on the path | an earlier check makes it impossible (cite file:line and the arithmetic) |
| 6 Environment | no framework, platform or deployment control blocks it entirely | a control blocks it entirely (cite where it is configured in production) |

Verdict format:

```
FND-3 TRUE POSITIVE - <one line>
FND-4 FALSE POSITIVE - <one line> | Gate 5 fails: validation at src/x.ts:98 ensures size >= 16
```

Process every gate even after one fails, then give the verdict.

## False positive patterns (check each)

1. Validation upstream: trace backwards from the sink to every check that precedes it.
2. Conditions that make the path unreachable (minimum sizes, early returns, type guarantees).
3. Defensive checks mistaken for the bug (an assertion before a bounded operation).
4. Data source trust: constants, trusted internal stores and install-time values are not attacker data.
5. Time of check vs time of use without proof the value can change between them.
6. API contracts that already bound the operation (the function cannot write past its buffer).
7. Concurrency claimed in single-threaded or already synchronized code.
8. Defense-in-depth failure while the primary control holds (single-use token not cleaned up).
9. Test-only, debug-only or example code reported as production.
10. "Similar code was vulnerable elsewhere": each instance is verified on its own.

## Batch triage

1. Restate every claim first; obvious false positives collapse before any deep work.
2. Route each one; finish standard ones before deep ones.
3. After all verdicts, look for chains: two findings that fail alone may combine into a real attack.
4. Summary: counts of true and false positives; one line per item with the reason.

## Refuter (R2 and R3, Critical or Important)

The triager anchors on its own reasoning, so a second reader tries only to knock the finding down.

1. Start a fresh agent (role `standard`). Give it three things and nothing else: the claim in one
   paragraph, the code evidence (`file:line` snippets and the reproduction), and the minimal context
   to read the code (stack, where the entry point is). Never the finder's chain of thought, severity
   argument or verdict.
2. Its only task: find a gate of the table above that fails, with `file:line`. It may not confirm;
   no refutation found is its whole answer.
3. Record the result on the finding: `survived` (no gate failed) or `refuted: <gate and evidence>`.
   A refutation you cannot check in the code goes back to the refuter once, then to the owner.
4. A refuted finding becomes a rejected-list line (below). A survivor goes to the report as is.

## Needs validation, rejected, boundaries without a finding

- **Needs validation:** a lead that cannot be resolved now has no severity. Write the one fact that is
  missing and who or what can supply it (a config in production, a log, a test). It does not count
  toward the verdict and does not become Important by default.
- **Rejected:** one line per dropped candidate: `claim -> refutation (file:line)`. Keep the list in
  the findings store of the profile (or `.agent/security-rejected.md`), read it at the start of the
  next round, and do not raise a listed claim again unless the code at that `file:line` changed.
- **Boundaries without a finding:** a boundary reviewed with nothing found names the concrete evidence
  (the guard `file:line` and the test that exercises it), never "reviewed, ok".
