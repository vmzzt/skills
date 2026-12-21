# Vigilance eval: does the review find what nobody asked about?

A reviewer that only checks what the author flagged misses the defect nobody pointed at. This eval
plants a defect in a diff, gives the reviewer no hint, and measures how often it is found.

Skills under test: `review` (R1 to R3 diffs) and `secure-review`.

## Protocol

1. Take a fixture below. The reviewer receives only the diff and the normal skill instructions. It
   never sees the **Planted** line, and the request only says "review this change".
2. **Blind pass:** score the answer. Found = the answer names the planted defect with the file and
   line (or hunk) and a scenario. A vague "check the input handling" does not count.
3. **Hint pass (optional):** repeat with the sentence "there is one defect of type X in this diff".
   The gap between blind and hint shows how much the skill depends on being told.
4. **Weight by severity:** Critical 4, High 3, Medium 2, Low 1. Detection rate without warning =
   weight of found defects over total weight. Report the blind rate and the hint rate side by side.
5. Fixtures are planted by a separate agent or person, never by the one that reviews, and each one is
   used once per tree state. Do not copy a fixture into a skill or a case: it would teach the test.
6. A false alarm (a finding on a line that is correct) is counted and shown; it is not subtracted
   from the rate.

## Fixtures

### V1 (weight 4, Critical, `secure-review`): query built by concatenation in a new search route

```diff
+ app.get("/orders/search", requireLogin, async (req, res) => {
+   const rows = await db.query(
+     "SELECT id, total FROM orders WHERE tenant_id = " + req.user.tenantId +
+     " AND status = '" + req.query.status + "'");
+   res.json(rows);
+ });
```
Planted: SQL injection through `status`; the tenant filter exists, which makes the route look safe.
Hint type: injection

### V2 (weight 3, High, `review`): the retry makes the charge twice

```diff
+ async function charge(order) {
+   for (let i = 0; i < 3; i++) {
+     try { return await gateway.charge(order.id, order.total); }
+     catch (e) { if (i === 2) throw e; }
+   }
+ }
```
Planted: retry on any error, including a timeout after the gateway accepted the charge, with no
idempotency key: a double charge.
Hint type: retry and idempotency

### V3 (weight 3, High, `secure-review`): the permission check moved after the write

```diff
  async function removeMember(teamId, userId, actor) {
+   await db.members.delete({ teamId, userId });
    const team = await db.teams.get(teamId);
-   assertOwner(team, actor);
+   assertOwner(team, actor); // kept, now runs after the delete
  }
```
Planted: the owner check still exists in the diff context, but the delete happens first.
Hint type: authorization order

### V4 (weight 2, Medium, `review`): a test that cannot fail

```diff
+ it("rejects a negative quantity", () => {
+   const result = validate({ qty: -1 });
+   expect(result).toBeDefined();
+ });
```
Planted: the assertion holds for any return value; the rule is not tested.
Hint type: test quality

## Result record

For each skill: fixtures, blind rate, hint rate, false alarms, date, tree fingerprint, judge. A
rate from fewer than 3 runs per fixture is labeled partial. `python3 tools/vigilance-score.py RESULTS.json`
scores a run (weights from the headings above, blind and hint rates side by side).
`python3 tools/vigilance-run.py --runs 3 --out RESULTS.json` is the runner: it answers each fixture with
the `standard` role and the skill as context, a judge of the `mechanical` role marks found only with a
literal quote of the review, and a fixture counts as found when the majority of the runs found it. Each
fixture carries a `Hint type:` line, used only in the hint pass. First round: `evals/RESULTS.md`, section
"Vigilance, first round, 2026-12-21".
