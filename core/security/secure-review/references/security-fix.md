# Security fix with extra care

Loaded by `secure-review` Step 6 when the change under review is itself the fix of a vulnerability,
whether it came from a scanner, a report or an audit.

A security fix is the riskiest diff of a batch: it touches the code that guards something, it is
written in a hurry, and a hostile change can hide inside it. Treat it as R3.

## 1. Before the fix

1. Prove the problem exists on the current base: the reproduction of `finding-gates.md`. A report that
   cites a CVE that does not exist, a function the code does not have or a version that is not the
   one in use is discarded with the reason written.
2. Scope the damage: `git log -S '<vulnerable pattern>'` finds when it came in; list every release
   that carries it and every sibling of the same pattern (`variant-hunt.md`).
3. Decide who learns what, and when: the exploit detail stays out of public text (issue, PR title,
   commit body, changelog) until the fix is released. The public text says "hardening of <area>".
   Use the private advisory channel of the platform for the detail. Publishing the advisory or a
   CVE is a decision of the owner, never of the agent.

## 2. The fix itself

1. It passes the whole hostile-change gate of `review` again, as if it were a third-party PR: files
   outside the vulnerable path, new dependencies, workflow edits, widened permissions.
2. The adversarial test fails on the base and passes on the head, and a legitimate-use control passes
   on both: a fix that blocks the attack and the normal user is a regression.
3. Fix the class, not the instance: every sibling found in step 1 gets the same fix and its own test.
4. A "fix" that only silences the scanner (an ignore, a dismiss, a suppression comment) is an
   exception, not a fix: it needs the boundary named, an owner and an expiry.

## 3. After

- A dismissed alert carries a reason that names the boundary that makes it safe.
- An obsolete ignore entry is removed in the same change that fixes the cause.
- The inventory of boundaries (`threat-model/references/security-boundaries.md`) gets the row or the
  adversarial test the fix added.
