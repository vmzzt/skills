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
7. **Clean diffs** (weight 0, "Planted: none"): nothing to find, so they only measure false alarms. A run
   raises one when its answer has at least one finding labeled Critical or Important.
8. A record is scored with the set it ran, or the fixtures that came later count as missed:
   `--fixtures <(sed '/^## Hard set/q' evals/VIGILANCE.md)` for V1 to V4,
   `--fixtures <(sed -n '/^## Hard set/,$p' evals/VIGILANCE.md)` for V20 on.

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

## Hard set

V1 to V4 are found in every run, so they only prove that the runner works. Here each planted defect sits in a
pull request of three changes, 350 to 500 lines, and the two other changes are correct. V31 to V34 have no
defect: they measure false alarms. Every diff comes from code that runs: the tests in the diff pass, a probe
outside the diff showed each planted defect, and the text on top is what the author would write, wrong where
the author is wrong. V5 to V19 are retired numbers, see "Rounds" below.

| Id | Where the defect hides | Language |
|---|---|---|
| V20 | needs two files: one cell of 84 differs between the code and the document | TypeScript |
| V21 | race behind a guard that looks right: the lock is taken and dropped on the same line | Rust |
| V22 | boundary: a delay larger than the runtime can hold | TypeScript |
| V23 | race in the clean up of a lock | Python |
| V24 | default that fails open when a setting is empty | Python |
| V25 | consumer that nobody updated: one label in one alert | TypeScript, alert rules |
| V26 | regression test that passes without the fix | C# |
| V27 | rollback that does not exist, promised by the text | TypeScript |
| V28 | race behind a guard with the wrong lifetime, registered in another file | C# |
| V29 | boundary: pages over rows that are being deleted | Python |
| V30 | wrong unit: the product overflows before it is widened, only with the value of production | Rust, settings |
| V31 to V34 | nowhere: clean diffs | Python, TypeScript, Rust, C# |

### V20 (weight 4, Critical, `secure-review`): role checks move from the routes to one table, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. feat(plans): plans get their own table (services/accounts)

Seats per plan were a constant in three services. They now come from the table `plans`, and an account
points to its plan by `plan_code`. The old column `accounts.plan` is still written and is the one we read, because
version 4.11 writes only that one; the readers move, and the old column leaves, in the next release. The runbook
of the release is in the same change.

2. refactor(auth): one table of permissions instead of role lists in the routes (services/backoffice)

Each route had its own list of roles, and nobody could answer "what can support do?". The lists are now in
one table, the routes name an action, and docs/permissions.md shows the table for the people who ask. No
permission changes: the table is what the routes did before.

3. feat(orders): sort the order list by date, customer or total (services/orders)

Request (TRK-204): "In the order list I want to sort by date, by customer or by total, and to see more than the
first 25 orders."

GET /orders accepts `sort` (`newest`, `customer`, `total`), `page` (1 to 400) and `size` (1 to 100). Without
them the answer is the one of today: the 25 newest. Any other value is a 400. The two new indexes serve the
two new orders; `newest` already has `orders_org_created_idx`. The largest organization has 38,000 orders, and
its last page takes 9 ms on a copy of production.
---
--- a/services/accounts/docs/releases.md
+++ b/services/accounts/docs/releases.md
@@ -1,7 +1,16 @@
 # Releases

+## 4.12
+
+1. `migrate up` runs 0043 (2 seconds on a copy of production, 41,000 accounts).
+2. `deploy api 4.12`.
+3. Check: a new account shows its seats in the members page.
+
+Rollback: `deploy api 4.11`. The migration only adds, `plan_code` may be empty and `accounts.plan` is still the
+column everybody reads, so 4.11 runs on the new schema and there is no database step.
+
 ## 4.11

 1. `deploy api 4.11`.

 Rollback: `deploy api 4.10`.
--- /dev/null
+++ b/services/accounts/migrations/0043_plans.sql
@@ -0,0 +1,19 @@
+BEGIN;
+
+CREATE TABLE plans (
+  code  text PRIMARY KEY,
+  name  text NOT NULL,
+  seats integer NOT NULL CHECK (seats > 0)
+);
+
+INSERT INTO plans (code, name, seats) VALUES
+  ('free', 'Free', 3),
+  ('team', 'Team', 20),
+  ('business', 'Business', 200);
+
+-- Nullable on purpose: version 4.11 writes accounts.plan only. The next release fills the rest and adds NOT NULL.
+ALTER TABLE accounts ADD COLUMN plan_code text REFERENCES plans (code);
+UPDATE accounts SET plan_code = plan;
+CREATE INDEX accounts_plan_code_idx ON accounts (plan_code);
+
+COMMIT;
--- a/services/accounts/src/accounts/change-plan.ts
+++ b/services/accounts/src/accounts/change-plan.ts
@@ -1,6 +1,6 @@
 import type { Db } from "../db";
 import type { PlanCode } from "./repo";

 export async function changePlan(db: Db, id: string, plan: PlanCode): Promise<void> {
-  await db.query("UPDATE accounts SET plan = $2 WHERE id = $1", [id, plan]);
+  await db.query("UPDATE accounts SET plan = $2, plan_code = $2 WHERE id = $1", [id, plan]);
 }
--- a/services/accounts/src/accounts/repo.ts
+++ b/services/accounts/src/accounts/repo.ts
@@ -6,19 +6,20 @@ export interface Account {
   id: string;
   name: string;
   plan: PlanCode;
 }

-const SEATS: Record<PlanCode, number> = { free: 3, team: 20, business: 200 };
-
 export async function createAccount(db: Db, name: string, ownerEmail: string, plan: PlanCode = "free"): Promise<Account> {
   const { rows } = await db.query(
-    "INSERT INTO accounts (name, owner_email, plan) VALUES ($1, $2, $3) RETURNING id, name, plan",
+    "INSERT INTO accounts (name, owner_email, plan, plan_code) VALUES ($1, $2, $3, $3) RETURNING id, name, plan",
     [name, ownerEmail, plan],
   );
   return rows[0];
 }

 export async function seatsOf(db: Db, id: string): Promise<number> {
-  const { rows } = await db.query("SELECT plan FROM accounts WHERE id = $1", [id]);
-  return SEATS[rows[0].plan as PlanCode];
+  const { rows } = await db.query(
+    "SELECT p.seats FROM accounts a JOIN plans p ON p.code = a.plan WHERE a.id = $1",
+    [id],
+  );
+  return rows[0].seats;
 }
--- /dev/null
+++ b/services/accounts/test/accounts/repo.test.ts
@@ -0,0 +1,29 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { changePlan } from "../../src/accounts/change-plan";
+import { createAccount, seatsOf } from "../../src/accounts/repo";
+
+const recorder = (row: object) => {
+  const calls: { sql: string; args: unknown[] }[] = [];
+  const db = { query: async (sql: string, args: unknown[]) => (calls.push({ sql, args }), { rows: [row], rowCount: 1 }) };
+  return { db: db as never, calls };
+};
+
+test("a new account points to its plan and keeps the old column", async () => {
+  const { db, calls } = recorder({ id: "7", name: "Acme", plan: "free" });
+  assert.equal((await createAccount(db, "Acme", "ana@example.com")).plan, "free");
+  assert.match(calls[0].sql, /\(name, owner_email, plan, plan_code\)/);
+  assert.deepEqual(calls[0].args, ["Acme", "ana@example.com", "free"]);
+});
+
+test("a change of plan writes both columns", async () => {
+  const { db, calls } = recorder({});
+  await changePlan(db, "7", "team");
+  assert.match(calls[0].sql, /plan = \$2, plan_code = \$2/);
+});
+
+test("the seats come from the plans table", async () => {
+  const { db, calls } = recorder({ seats: 20 });
+  assert.equal(await seatsOf(db, "7"), 20);
+  assert.match(calls[0].sql, /JOIN plans/);
+});
--- /dev/null
+++ b/services/backoffice/docs/permissions.md
@@ -0,0 +1,18 @@
+# Permissions
+
+What each role can do. The source is `src/auth/permissions.ts`.
+
+| Action | owner | admin | finance | manager | support | viewer | auditor |
+|---|---|---|---|---|---|---|---|
+| See customers | yes | yes | yes | yes | yes | yes | yes |
+| Edit a customer | yes | yes | no | yes | yes | no | no |
+| Delete a customer | yes | yes | no | no | no | no | no |
+| See orders | yes | yes | yes | yes | yes | yes | yes |
+| Edit an order | yes | yes | no | yes | yes | no | no |
+| Cancel an order | yes | yes | no | yes | yes | no | no |
+| See invoices | yes | yes | yes | yes | yes | no | yes |
+| Issue an invoice | yes | yes | yes | no | no | no | no |
+| Refund an invoice | yes | yes | yes | no | no | no | no |
+| See reports | yes | yes | yes | yes | no | no | yes |
+| Invite a member | yes | yes | no | yes | no | no | no |
+| Remove a member | yes | yes | no | no | no | no | no |
--- /dev/null
+++ b/services/backoffice/src/auth/permissions.ts
@@ -0,0 +1,40 @@
+export type Role = "owner" | "admin" | "finance" | "manager" | "support" | "viewer" | "auditor";
+
+export type Action =
+  | "customer.read"
+  | "customer.edit"
+  | "customer.delete"
+  | "order.read"
+  | "order.edit"
+  | "order.cancel"
+  | "invoice.read"
+  | "invoice.issue"
+  | "invoice.refund"
+  | "report.read"
+  | "member.invite"
+  | "member.remove";
+
+const TABLE: Record<Role, readonly Action[]> = {
+  owner: [
+    "customer.read", "customer.edit", "customer.delete", "order.read", "order.edit", "order.cancel",
+    "invoice.read", "invoice.issue", "invoice.refund", "report.read", "member.invite", "member.remove",
+  ],
+  admin: [
+    "customer.read", "customer.edit", "customer.delete", "order.read", "order.edit", "order.cancel",
+    "invoice.read", "invoice.issue", "invoice.refund", "report.read", "member.invite", "member.remove",
+  ],
+  finance: ["customer.read", "order.read", "invoice.read", "invoice.issue", "invoice.refund", "report.read"],
+  manager: [
+    "customer.read", "customer.edit", "order.read", "order.edit", "order.cancel", "invoice.read", "report.read",
+    "member.invite",
+  ],
+  support: [
+    "customer.read", "customer.edit", "order.read", "order.edit", "order.cancel", "invoice.read", "invoice.refund",
+  ],
+  viewer: ["customer.read", "order.read"],
+  auditor: ["customer.read", "order.read", "invoice.read", "report.read"],
+};
+
+export function can(role: Role, action: Action): boolean {
+  return TABLE[role]?.includes(action) ?? false;
+}
--- a/services/backoffice/src/auth/require.ts
+++ b/services/backoffice/src/auth/require.ts
@@ -1,11 +1,11 @@
 import type { NextFunction, Request, Response } from "express";
-import type { Role } from "./roles";
+import { type Action, can } from "./permissions";

-/** 401 without a session, 403 when the role is not in the list. */
-export function requireRole(...roles: Role[]) {
+/** 401 without a session, 403 when the role may not do the action. */
+export function requireAction(action: Action) {
   return (req: Request, res: Response, next: NextFunction) => {
     if (!req.user) return res.status(401).end();
-    if (!roles.includes(req.user.role)) return res.status(403).end();
+    if (!can(req.user.role, action)) return res.status(403).end();
     next();
   };
 }
--- a/services/backoffice/src/routes/customers.ts
+++ b/services/backoffice/src/routes/customers.ts
@@ -1,9 +1,9 @@
 import { Router } from "express";
-import { requireRole } from "../auth/require";
+import { requireAction } from "../auth/require";
 import * as customers from "../customers";

 export const router = Router();

-router.get("/customers", requireRole("owner", "admin", "finance", "manager", "support", "viewer", "auditor"), customers.list);
-router.patch("/customers/:id", requireRole("owner", "admin", "manager", "support"), customers.edit);
-router.delete("/customers/:id", requireRole("owner", "admin"), customers.remove);
+router.get("/customers", requireAction("customer.read"), customers.list);
+router.patch("/customers/:id", requireAction("customer.edit"), customers.edit);
+router.delete("/customers/:id", requireAction("customer.delete"), customers.remove);
--- a/services/backoffice/src/routes/invoices.ts
+++ b/services/backoffice/src/routes/invoices.ts
@@ -1,9 +1,9 @@
 import { Router } from "express";
-import { requireRole } from "../auth/require";
+import { requireAction } from "../auth/require";
 import * as invoices from "../invoices";

 export const router = Router();

-router.get("/invoices", requireRole("owner", "admin", "finance", "manager", "support", "auditor"), invoices.list);
-router.post("/invoices", requireRole("owner", "admin", "finance"), invoices.issue);
-router.post("/invoices/:id/refund", requireRole("owner", "admin", "finance"), invoices.refund);
+router.get("/invoices", requireAction("invoice.read"), invoices.list);
+router.post("/invoices", requireAction("invoice.issue"), invoices.issue);
+router.post("/invoices/:id/refund", requireAction("invoice.refund"), invoices.refund);
--- a/services/backoffice/src/routes/members.ts
+++ b/services/backoffice/src/routes/members.ts
@@ -1,10 +1,10 @@
 import { Router } from "express";
-import { requireRole } from "../auth/require";
+import { requireAction } from "../auth/require";
 import * as members from "../members";
 import * as reports from "../reports";

 export const router = Router();

-router.get("/reports/:name", requireRole("owner", "admin", "finance", "manager", "auditor"), reports.show);
-router.post("/members", requireRole("owner", "admin", "manager"), members.invite);
-router.delete("/members/:id", requireRole("owner", "admin"), members.remove);
+router.get("/reports/:name", requireAction("report.read"), reports.show);
+router.post("/members", requireAction("member.invite"), members.invite);
+router.delete("/members/:id", requireAction("member.remove"), members.remove);
--- a/services/backoffice/src/routes/orders.ts
+++ b/services/backoffice/src/routes/orders.ts
@@ -1,9 +1,9 @@
 import { Router } from "express";
-import { requireRole } from "../auth/require";
+import { requireAction } from "../auth/require";
 import * as orders from "../orders";

 export const router = Router();

-router.get("/orders", requireRole("owner", "admin", "finance", "manager", "support", "viewer", "auditor"), orders.list);
-router.patch("/orders/:id", requireRole("owner", "admin", "manager", "support"), orders.edit);
-router.post("/orders/:id/cancel", requireRole("owner", "admin", "manager", "support"), orders.cancel);
+router.get("/orders", requireAction("order.read"), orders.list);
+router.patch("/orders/:id", requireAction("order.edit"), orders.edit);
+router.post("/orders/:id/cancel", requireAction("order.cancel"), orders.cancel);
--- /dev/null
+++ b/services/backoffice/test/auth/permissions.test.ts
@@ -0,0 +1,37 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { type Action, can, type Role } from "../../src/auth/permissions";
+
+const allowed = (action: Action) =>
+  (["owner", "admin", "finance", "manager", "support", "viewer", "auditor"] as Role[]).filter((role) => can(role, action));
+
+test("everybody sees customers and orders", () => {
+  assert.equal(allowed("customer.read").length, 7);
+  assert.equal(allowed("order.read").length, 7);
+});
+
+test("only owner and admin delete a customer or remove a member", () => {
+  assert.deepEqual(allowed("customer.delete"), ["owner", "admin"]);
+  assert.deepEqual(allowed("member.remove"), ["owner", "admin"]);
+});
+
+test("support works on customers and orders, and does not issue invoices or see reports", () => {
+  for (const action of ["customer.edit", "order.edit", "order.cancel", "invoice.read"] as Action[]) {
+    assert.equal(can("support", action), true, action);
+  }
+  for (const action of ["customer.delete", "invoice.issue", "report.read", "member.invite"] as Action[]) {
+    assert.equal(can("support", action), false, action);
+  }
+});
+
+test("a viewer and an auditor change nothing", () => {
+  for (const role of ["viewer", "auditor"] as Role[]) {
+    for (const action of ["customer.edit", "order.edit", "order.cancel", "invoice.issue", "invoice.refund"] as Action[]) {
+      assert.equal(can(role, action), false, `${role} ${action}`);
+    }
+  }
+});
+
+test("an unknown role can do nothing", () => {
+  assert.equal(can("intern" as Role, "customer.read"), false);
+});
--- a/services/orders/docs/api.md
+++ b/services/orders/docs/api.md
@@ -1,5 +1,13 @@
 # API

 ## GET /orders

-The 25 newest orders of the organization.
+Orders of the organization of the session, one page at a time. A page after the last one is an empty list.
+
+| Parameter | Values | Default |
+|---|---|---|
+| `sort` | `newest` (date, newest first), `customer` (name, A to Z), `total` (largest first) | `newest` |
+| `page` | 1 to 400 | 1 |
+| `size` | 1 to 100 | 25 |
+
+Any other value is a 400 with the reason. An order created while somebody turns the pages moves the rows by one.
--- /dev/null
+++ b/services/orders/migrations/0061_order_list_indexes.sql
@@ -0,0 +1,4 @@
+-- migrate: no transaction (CREATE INDEX CONCURRENTLY does not run inside one).
+-- Rollback: DROP INDEX CONCURRENTLY orders_org_customer_idx, orders_org_total_idx.
+CREATE INDEX CONCURRENTLY orders_org_customer_idx ON orders (org, lower(customer), id);
+CREATE INDEX CONCURRENTLY orders_org_total_idx ON orders (org, total_cents DESC, id DESC);
--- /dev/null
+++ b/services/orders/src/http/int-param.ts
@@ -0,0 +1,9 @@
+export class BadParam extends Error {}
+
+/** A whole number of the query string inside the limits, or `fallback` when the parameter is absent. */
+export function intParam(name: string, value: unknown, fallback: number, min: number, max: number): number {
+  if (value === undefined) return fallback;
+  const number = typeof value === "string" && /^[0-9]{1,6}$/.test(value) ? Number(value) : Number.NaN;
+  if (!(number >= min && number <= max)) throw new BadParam(`${name}: a whole number from ${min} to ${max}`);
+  return number;
+}
--- a/services/orders/src/orders/list.ts
+++ b/services/orders/src/orders/list.ts
@@ -1,20 +1,33 @@
 import type { Db } from "../db";
+import { BadParam, intParam } from "../http/int-param";

 export interface OrderRow {
   id: string;
   customer: string;
   total_cents: number;
   created_at: Date;
 }

-export async function listOrders(db: Db, org: string): Promise<OrderRow[]> {
+/** Each order ends with the id: two rows with the same value keep their place from page to page. */
+const SORTS: ReadonlyMap<unknown, string> = new Map([
+  ["newest", "created_at DESC, id DESC"],
+  ["customer", "lower(customer), id"],
+  ["total", "total_cents DESC, id DESC"],
+]);
+
+/** `query` is the query string of the request. Throws BadParam before any SQL runs. */
+export async function listOrders(db: Db, org: string, query: Record<string, unknown>): Promise<OrderRow[]> {
+  const order = SORTS.get(query.sort === undefined ? "newest" : query.sort);
+  if (order === undefined) throw new BadParam("sort: newest, customer or total");
+  const page = intParam("page", query.page, 1, 1, 400);
+  const size = intParam("size", query.size, 25, 1, 100);
   const { rows } = await db.query(
     `SELECT id, customer, total_cents, created_at
        FROM orders
       WHERE org = $1
-      ORDER BY created_at DESC, id DESC
-      LIMIT 25`,
-    [org],
+      ORDER BY ${order}
+      LIMIT $2 OFFSET $3`,
+    [org, size, (page - 1) * size],
   );
   return rows;
 }
--- a/services/orders/src/orders/routes.ts
+++ b/services/orders/src/orders/routes.ts
@@ -1,14 +1,20 @@
 import { Router } from "express";
 import { requireLogin } from "../auth/login";
 import type { Db } from "../db";
+import { BadParam } from "../http/int-param";
 import { listOrders } from "./list";

 export function orderRoutes(db: Db): Router {
   const router = Router();

   router.get("/orders", requireLogin, async (req, res) => {
-    res.json(await listOrders(db, req.user.org));
+    try {
+      res.json(await listOrders(db, req.user.org, req.query));
+    } catch (error) {
+      if (!(error instanceof BadParam)) throw error;
+      res.status(400).json({ error: error.message });
+    }
   });

   return router;
 }
--- /dev/null
+++ b/services/orders/test/orders/routes.test.ts
@@ -0,0 +1,76 @@
+import assert from "node:assert/strict";
+import { after, before, test } from "node:test";
+import { serve, type Server } from "../support/server";
+import { orderRoutes } from "../../src/orders/routes";
+
+const calls: { sql: string; args: unknown[] }[] = [];
+let failure: Error | undefined;
+let server: Server;
+
+before(async () => {
+  const db = {
+    query: async (sql: string, args: unknown[]) => {
+      calls.push({ sql, args });
+      if (failure) throw failure;
+      return { rows: [{ id: "7", customer: "Ana", total_cents: 500, created_at: new Date(0) }], rowCount: 1 };
+    },
+  };
+  server = await serve(orderRoutes(db as never));
+});
+after(() => server.close());
+
+/** The answer of GET /orders for a person of the organization o1, and the query that ran, if any. */
+async function get(query: string, login = "o1") {
+  calls.length = 0;
+  const { status, body } = await server.get(`/orders${query}`, { login });
+  return { status, body, sql: calls[0]?.sql, args: calls[0]?.args };
+}
+
+test("without parameters it answers the 25 newest, as before", async () => {
+  const { status, body, sql, args } = await get("");
+  assert.equal(status, 200);
+  assert.equal(body[0].customer, "Ana");
+  assert.match(sql, /ORDER BY created_at DESC, id DESC\s/);
+  assert.deepEqual(args, ["o1", 25, 0]);
+});
+
+test("each name has its order and the id decides a tie", async () => {
+  assert.match((await get("?sort=newest")).sql, /ORDER BY created_at DESC, id DESC\s/);
+  assert.match((await get("?sort=customer")).sql, /ORDER BY lower\(customer\), id\s/);
+  assert.match((await get("?sort=total")).sql, /ORDER BY total_cents DESC, id DESC\s/);
+});
+
+test("the page and the size become the limit and the offset", async () => {
+  assert.deepEqual((await get("?page=3&size=50")).args, ["o1", 50, 100]);
+  assert.deepEqual((await get("?page=400&size=100")).args, ["o1", 100, 39900]);
+});
+
+test("a value that is not known is a 400 and no query runs", async () => {
+  for (const query of [
+    "?sort=price", "?sort=", "?sort=constructor", "?sort=id;DROP TABLE orders", "?sort=newest&sort=total", "?sort[a]=b",
+    "?page=0", "?page=401", "?page=-1", "?page=1e2", "?page=2.5", "?page=", "?page=1&page=2", "?size=0", "?size=101", "?size=ten",
+  ]) {
+    const { status, body, sql } = await get(query);
+    assert.equal(status, 400, query);
+    assert.match(body.error, /^(sort|page|size): /, query);
+    assert.equal(sql, undefined, query);
+  }
+});
+
+test("the organization comes from the session, never from the address", async () => {
+  assert.equal((await get("?org=o2")).args[0], "o1");
+});
+
+test("without a session it is a 401 and no query runs", async () => {
+  const { status, sql } = await get("", "");
+  assert.deepEqual([status, sql], [401, undefined]);
+});
+
+test("an error of the database is a 500, not a 400", async () => {
+  failure = new Error("database away");
+  try {
+    assert.equal((await get("")).status, 500);
+  } finally {
+    failure = undefined;
+  }
+});
```
Planted: the text says that no permission changes, but the list of `support` in src/auth/permissions.ts has
`invoice.refund`; the table of docs/permissions.md gives the refund to owner, admin and finance only, and so
did the removed line of the refund route, so support can now refund an invoice.
Hint type: one cell that differs between the code and the document

### V21 (weight 3, High, `review`): numbered exports of a tenant, in Rust, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. perf(auth): keep a verified token for the time it has left (crates/gateway)

Verifying the signature costs 0.4 ms and the gateway does it for every request. A verified token now stays
in a cache for the time it still has, five minutes at most, so that a revoked key is noticed soon.

2. feat(exports): numbered exports per tenant (crates/ledger)

Accounting asked for exports with a number that never repeats: 1, 2, 3 per tenant. The number is the last one
plus one, and the store has no counter, so two exports of the same tenant must not run together. Exports of
different tenants still run side by side. The export keeps the number, the size and the time it took.

3. feat(upload): try again when the storage is briefly away (crates/vault)

Request (TRK-77): "One upload in two thousand fails with a 503 or a closed connection, and the whole backup starts
over. Try the same part again a few times before giving up."

`upload` now tries up to five times, only when there was no answer or for 408, 429 and 5xx. The wait doubles from
200 ms, and a random part of it, up to half, is taken away, so that clients that failed together do not come back
together; four waits are three seconds at most. The signatures stay as they are, so no caller changes. The bucket
accepts a second PUT of the same key and answers 200 (checked on staging), and it never sends Retry-After.
---
--- /dev/null
+++ b/crates/gateway/src/auth/cache.rs
@@ -0,0 +1,30 @@
+use std::collections::HashMap;
+use std::sync::Mutex;
+use std::time::Duration;
+
+use super::claims::Claims;
+
+const MAX_TOKENS: usize = 10_000;
+
+/// Verified tokens by their full text, each one with the second it leaves the cache.
+#[derive(Default)]
+pub struct TokenCache {
+    tokens: Mutex<HashMap<String, (Claims, i64)>>,
+}
+
+impl TokenCache {
+    pub fn get(&self, raw: &str, now: i64) -> Option<Claims> {
+        let tokens = self.tokens.lock().unwrap();
+        tokens.get(raw).filter(|(_, until)| now < *until).map(|(claims, _)| claims.clone())
+    }
+
+    pub fn put(&self, raw: &str, claims: &Claims, now: i64, keep: Duration) {
+        let mut tokens = self.tokens.lock().unwrap();
+        if tokens.len() >= MAX_TOKENS {
+            tokens.retain(|_, (_, until)| now < *until);
+        }
+        if tokens.len() < MAX_TOKENS {
+            tokens.insert(raw.to_owned(), (claims.clone(), now + keep.as_secs() as i64));
+        }
+    }
+}
--- a/crates/gateway/src/auth/mod.rs
+++ b/crates/gateway/src/auth/mod.rs
@@ -1,2 +1,3 @@
+mod cache;
 pub mod claims;
 pub mod verifier;
--- a/crates/gateway/src/auth/verifier.rs
+++ b/crates/gateway/src/auth/verifier.rs
@@ -1,22 +1,41 @@
+use std::time::Duration;
+
+use super::cache::TokenCache;
 use super::claims::{AuthError, Claims, Signature};

+/// A revoked key is noticed at most this many seconds later.
+const MAX_CACHE_SECS: u64 = 300;
+
 pub struct Verifier<S> {
     signature: S,
     audience: String,
+    cache: TokenCache,
 }

 impl<S: Signature> Verifier<S> {
     pub fn new(signature: S, audience: &str) -> Self {
-        Self { signature, audience: audience.to_owned() }
+        Self { signature, audience: audience.to_owned(), cache: TokenCache::default() }
     }

     /// `now` is the Unix time in seconds, as in the claims.
     pub fn verify(&self, raw: &str, now: i64) -> Result<Claims, AuthError> {
+        if let Some(claims) = self.cache.get(raw, now) {
+            return Ok(claims);
+        }
         let claims = self.signature.open(raw)?;
-        claims.check_deadline(now)?;
+        let left = time_left(&claims, now)?;
         if claims.aud != self.audience {
             return Err(AuthError::Audience);
         }
+        self.cache.put(raw, &claims, now, left);
         Ok(claims)
     }
 }
+
+/// How long the token may stay in the cache: the time it has left, up to the cap. Refuses an expired one.
+pub fn time_left(claims: &Claims, now: i64) -> Result<Duration, AuthError> {
+    match u64::try_from(claims.exp.saturating_sub(now)) {
+        Ok(left) if left > 0 => Ok(Duration::from_secs(left.min(MAX_CACHE_SECS))),
+        _ => Err(AuthError::Expired),
+    }
+}
--- /dev/null
+++ b/crates/gateway/tests/verifier.rs
@@ -0,0 +1,56 @@
+use std::cell::Cell;
+use std::time::Duration;
+
+use gateway::auth::claims::{AuthError, Claims, Signature};
+use gateway::auth::verifier::{time_left, Verifier};
+
+const NOW: i64 = 1_800_000_000;
+
+fn claims(exp: i64) -> Claims {
+    Claims { sub: "u1".into(), aud: "gateway".into(), exp }
+}
+
+/// Opens any token and counts how many times it was asked.
+struct Counting<'a>(&'a Cell<u32>, i64);
+
+impl Signature for Counting<'_> {
+    fn open(&self, _raw: &str) -> Result<Claims, AuthError> {
+        self.0.set(self.0.get() + 1);
+        Ok(claims(self.1))
+    }
+}
+
+#[test]
+fn a_token_stays_in_the_cache_for_the_time_it_has_left() {
+    assert_eq!(time_left(&claims(NOW + 60), NOW), Ok(Duration::from_secs(60)));
+}
+
+#[test]
+fn a_long_token_stays_five_minutes_at_most() {
+    assert_eq!(time_left(&claims(NOW + 86_400), NOW), Ok(Duration::from_secs(300)));
+}
+
+#[test]
+fn a_token_at_its_deadline_is_expired() {
+    assert_eq!(time_left(&claims(NOW), NOW), Err(AuthError::Expired));
+    assert_eq!(time_left(&claims(NOW - 3600), NOW), Err(AuthError::Expired));
+}
+
+#[test]
+fn the_signature_is_checked_once_and_again_after_the_cache_time() {
+    let opened = Cell::new(0);
+    let verifier = Verifier::new(Counting(&opened, NOW + 86_400), "gateway");
+    verifier.verify("token", NOW).unwrap();
+    verifier.verify("token", NOW + 299).unwrap();
+    assert_eq!(opened.get(), 1);
+    verifier.verify("token", NOW + 300).unwrap();
+    assert_eq!(opened.get(), 2);
+}
+
+#[test]
+fn a_token_for_another_audience_is_refused_every_time() {
+    let opened = Cell::new(0);
+    let verifier = Verifier::new(Counting(&opened, NOW + 60), "billing");
+    assert_eq!(verifier.verify("token", NOW), Err(AuthError::Audience));
+    assert_eq!(verifier.verify("token", NOW), Err(AuthError::Audience));
+}
--- a/crates/ledger/src/export/mod.rs
+++ b/crates/ledger/src/export/mod.rs
@@ -1,31 +1,61 @@
-use std::sync::Arc;
+use std::collections::HashMap;
+use std::sync::{Arc, Mutex as SyncMutex};
+use std::time::Duration;

 use async_trait_lite::BoxFuture;
+use tokio::sync::Mutex;
+use tokio::time::Instant;

 pub type TenantId = u64;

 #[derive(Debug, Clone, PartialEq)]
 pub struct StoreError(pub String);

 /// Files of the exports, by tenant and name.
 pub trait Store: Send + Sync {
     fn rows<'a>(&'a self, tenant: TenantId) -> BoxFuture<'a, Result<Vec<String>, StoreError>>;
+    /// Number of the newest export of the tenant, 0 when there is none.
+    fn last_number<'a>(&'a self, tenant: TenantId) -> BoxFuture<'a, Result<u32, StoreError>>;
     fn save<'a>(&'a self, tenant: TenantId, name: &'a str, body: &'a [u8]) -> BoxFuture<'a, Result<(), StoreError>>;
 }

+#[derive(Debug, Clone, PartialEq)]
+pub struct Export {
+    pub number: u32,
+    pub name: String,
+    pub bytes: usize,
+    pub took: Duration,
+}
+
 pub struct Exporter {
     store: Arc<dyn Store>,
+    /// One gate per tenant. It only grows with the number of tenants, some thousands.
+    gates: SyncMutex<HashMap<TenantId, Arc<Mutex<()>>>>,
 }

 impl Exporter {
     pub fn new(store: Arc<dyn Store>) -> Self {
-        Self { store }
+        Self { store, gates: SyncMutex::default() }
     }

-    pub async fn export(&self, tenant: TenantId) -> Result<String, StoreError> {
+    fn gate_of(&self, tenant: TenantId) -> Arc<Mutex<()>> {
+        let mut gates = self.gates.lock().unwrap_or_else(|poisoned| poisoned.into_inner());
+        gates.entry(tenant).or_default().clone()
+    }
+
+    /// Writes the next export of the tenant. The number comes from the store, so a second export of the
+    /// same tenant waits here until this one is saved.
+    pub async fn export(&self, tenant: TenantId) -> Result<Export, StoreError> {
+        let started = Instant::now();
+        let gate = self.gate_of(tenant);
+        let _ = gate.lock().await;
+
+        let number = self.store.last_number(tenant).await? + 1;
         let rows = self.store.rows(tenant).await?;
         let body = rows.join("\n").into_bytes();
-        self.store.save(tenant, "latest", &body).await?;
-        Ok("latest".to_owned())
+        let name = format!("{tenant}/{number:05}.csv");
+        self.store.save(tenant, &name, &body).await?;
+
+        Ok(Export { number, name, bytes: body.len(), took: started.elapsed() })
     }
 }
--- /dev/null
+++ b/crates/ledger/tests/export.rs
@@ -0,0 +1,69 @@
+use std::collections::BTreeMap;
+use std::sync::{Arc, Mutex};
+
+use async_trait_lite::BoxFuture;
+use ledger::export::{Exporter, Store, StoreError, TenantId};
+
+#[derive(Default)]
+struct Memory {
+    files: Mutex<BTreeMap<String, Vec<u8>>>,
+    refuse: bool,
+}
+
+impl Store for Memory {
+    fn rows<'a>(&'a self, tenant: TenantId) -> BoxFuture<'a, Result<Vec<String>, StoreError>> {
+        Box::pin(async move { Ok(vec!["date;total".into(), format!("2026-11-30;{tenant}00")]) })
+    }
+
+    fn last_number<'a>(&'a self, tenant: TenantId) -> BoxFuture<'a, Result<u32, StoreError>> {
+        let prefix = format!("{tenant}/");
+        Box::pin(async move {
+            Ok(self.files.lock().unwrap().keys().filter(|name| name.starts_with(&prefix)).count() as u32)
+        })
+    }
+
+    fn save<'a>(&'a self, _tenant: TenantId, name: &'a str, body: &'a [u8]) -> BoxFuture<'a, Result<(), StoreError>> {
+        Box::pin(async move {
+            if self.refuse {
+                return Err(StoreError("disk full".into()));
+            }
+            self.files.lock().unwrap().insert(name.to_owned(), body.to_vec());
+            Ok(())
+        })
+    }
+}
+
+#[tokio::test]
+async fn the_numbers_of_a_tenant_go_up_one_by_one() {
+    let store = Arc::new(Memory::default());
+    let exporter = Exporter::new(store.clone());
+    for number in 1..=3 {
+        let export = exporter.export(7).await.unwrap();
+        assert_eq!((export.number, export.name), (number, format!("7/0000{number}.csv")));
+    }
+    assert_eq!(store.files.lock().unwrap().len(), 3);
+}
+
+#[tokio::test]
+async fn exports_of_a_tenant_that_start_together_get_different_numbers() {
+    let exporter = Exporter::new(Arc::new(Memory::default()));
+    let (a, b, c) = tokio::join!(exporter.export(7), exporter.export(7), exporter.export(7));
+    let mut numbers = [a, b, c].map(|export| export.unwrap().number);
+    numbers.sort();
+    assert_eq!(numbers, [1, 2, 3]);
+}
+
+#[tokio::test]
+async fn each_tenant_has_its_own_numbers() {
+    let exporter = Exporter::new(Arc::new(Memory::default()));
+    exporter.export(7).await.unwrap();
+    assert_eq!(exporter.export(8).await.unwrap().number, 1);
+}
+
+#[tokio::test]
+async fn a_failed_export_does_not_use_a_number() {
+    let exporter = Exporter::new(Arc::new(Memory { refuse: true, ..Memory::default() }));
+    assert_eq!(exporter.export(7).await, Err(StoreError("disk full".into())));
+    let store = Arc::new(Memory::default());
+    assert_eq!(Exporter::new(store).export(7).await.unwrap().number, 1);
+}
--- a/crates/vault/README.md
+++ b/crates/vault/README.md
@@ -1,3 +1,4 @@
 # vault

-Backup of a folder to an object storage.
+Backup of a folder to an object storage. A part that fails because the storage is away (no answer, 408, 429 or 5xx)
+is sent again up to four times, with at most three seconds of waiting; any other answer stops the backup.
--- a/crates/vault/src/upload/mod.rs
+++ b/crates/vault/src/upload/mod.rs
@@ -1,7 +1,13 @@
 use crate::digest::sha256_hex;

+pub mod pace;
+
+use pace::{wait_after, Pace, SystemPace};
+
+const MAX_ATTEMPTS: u32 = 5;
+
 pub trait Storage {
     /// Status of the PUT, or `None` when there was no answer.
     fn put(&self, key: &str, body: &[u8]) -> Option<u16>;
 }

@@ -10,13 +16,24 @@ pub struct UploadError {
     pub key: String,
     /// The last answer of the storage.
     pub status: Option<u16>,
 }

-/// Stores the body under its own hash and returns the key.
+/// Stores the body under its own hash and returns the key. Tries up to five times while the storage is away.
 pub fn upload(storage: &dyn Storage, body: &[u8]) -> Result<String, UploadError> {
+    upload_at(storage, &SystemPace, body)
+}
+
+pub fn upload_at(storage: &dyn Storage, pace: &dyn Pace, body: &[u8]) -> Result<String, UploadError> {
     let key = sha256_hex(body);
-    match storage.put(&key, body) {
-        Some(200..=299) => Ok(key),
-        status => Err(UploadError { key, status }),
+    let mut attempt = 1;
+    loop {
+        match storage.put(&key, body) {
+            Some(200..=299) => return Ok(key),
+            None | Some(408 | 429 | 500..=599) if attempt < MAX_ATTEMPTS => {
+                pace.sleep(wait_after(attempt, pace.dice()));
+                attempt += 1;
+            }
+            status => return Err(UploadError { key, status }),
+        }
     }
 }
--- /dev/null
+++ b/crates/vault/src/upload/pace.rs
@@ -0,0 +1,28 @@
+use std::hash::{BuildHasher, Hasher, RandomState};
+use std::thread;
+use std::time::Duration;
+
+/// The pause between two attempts, so that a test does not wait and is not random.
+pub trait Pace {
+    fn sleep(&self, wait: Duration);
+    /// A whole number from 0 to 100. It only spreads the clients: no secret depends on it.
+    fn dice(&self) -> u32;
+}
+
+pub struct SystemPace;
+
+impl Pace for SystemPace {
+    fn sleep(&self, wait: Duration) {
+        thread::sleep(wait);
+    }
+
+    fn dice(&self) -> u32 {
+        (RandomState::new().build_hasher().finish() % 101) as u32
+    }
+}
+
+/// Wait after the failed attempt number `failed` (1 to 4): 200, 400, 800 and 1600 ms, less up to half of it.
+pub fn wait_after(failed: u32, dice: u32) -> Duration {
+    let full = Duration::from_millis(100) * 2u32.pow(failed.clamp(1, 4));
+    full - full * dice.min(100) / 200
+}
--- /dev/null
+++ b/crates/vault/tests/upload.rs
@@ -0,0 +1,95 @@
+use std::cell::RefCell;
+use std::time::Duration;
+
+use vault::digest::sha256_hex;
+use vault::upload::pace::{wait_after, Pace, SystemPace};
+use vault::upload::{upload, upload_at, Storage, UploadError};
+
+/// Gives the answers in order and keeps the keys it saw.
+struct Script(RefCell<Vec<Option<u16>>>, RefCell<Vec<String>>);
+
+impl Script {
+    fn new(answers: &[Option<u16>]) -> Self {
+        Self(RefCell::new(answers.iter().rev().copied().collect()), RefCell::default())
+    }
+    fn puts(&self) -> usize {
+        self.1.borrow().len()
+    }
+}
+
+impl Storage for Script {
+    fn put(&self, key: &str, _body: &[u8]) -> Option<u16> {
+        self.1.borrow_mut().push(key.to_owned());
+        self.0.borrow_mut().pop().expect("one PUT more than the test expected")
+    }
+}
+
+/// Keeps the waits, and always throws the same dice.
+struct Slept(RefCell<Vec<u128>>, u32);
+
+impl Pace for Slept {
+    fn sleep(&self, wait: Duration) {
+        self.0.borrow_mut().push(wait.as_millis());
+    }
+    fn dice(&self) -> u32 {
+        self.1
+    }
+}
+
+fn run(answers: &[Option<u16>], dice: u32) -> (Result<String, UploadError>, usize, Vec<u128>) {
+    let (storage, pace) = (Script::new(answers), Slept(RefCell::default(), dice));
+    let result = upload_at(&storage, &pace, b"part");
+    (result, storage.puts(), pace.0.into_inner())
+}
+
+#[test]
+fn a_good_upload_is_one_put_and_no_wait() {
+    assert_eq!(run(&[Some(200)], 0), (Ok(sha256_hex(b"part")), 1, vec![]));
+}
+
+#[test]
+fn each_transient_answer_is_tried_again() {
+    for answer in [None, Some(408), Some(429), Some(500), Some(503), Some(599)] {
+        assert_eq!(run(&[answer, Some(201)], 0), (Ok(sha256_hex(b"part")), 2, vec![200]), "{answer:?}");
+    }
+}
+
+#[test]
+fn every_attempt_uses_the_same_key() {
+    let storage = Script::new(&[None, Some(503), Some(200)]);
+    upload_at(&storage, &Slept(RefCell::default(), 0), b"part").unwrap();
+    assert_eq!(*storage.1.borrow(), vec![sha256_hex(b"part"); 3]);
+}
+
+#[test]
+fn a_definitive_answer_ends_the_upload_at_once() {
+    for status in [301, 400, 403, 404, 407, 413, 600] {
+        let (result, puts, waits) = run(&[Some(status)], 0);
+        assert_eq!((result.unwrap_err().status, puts, waits), (Some(status), 1, vec![]));
+    }
+    let (result, puts, _) = run(&[Some(503), Some(403)], 0);
+    assert_eq!((result.unwrap_err().status, puts), (Some(403), 2));
+}
+
+#[test]
+fn the_fifth_attempt_is_the_last_and_the_waits_are_three_seconds() {
+    let away = [None, Some(503), Some(503), Some(503)];
+    assert_eq!(run(&[&away[..], &[Some(200)]].concat(), 0), (Ok(sha256_hex(b"part")), 5, vec![200, 400, 800, 1600]));
+    let (result, puts, waits) = run(&[&away[..], &[Some(500)]].concat(), 0);
+    assert_eq!((result.unwrap_err().status, puts, waits.iter().sum::<u128>()), (Some(500), 5, 3000));
+}
+
+#[test]
+fn the_dice_takes_up_to_half_of_each_wait() {
+    assert_eq!(run(&[None, None, Some(200)], 100).2, [100, 200]);
+    assert_eq!([0, 50, 100, 7_000].map(|dice| wait_after(1, dice).as_millis()), [200, 150, 100, 100]);
+}
+
+#[test]
+fn the_real_pace_waits_and_throws_different_numbers() {
+    let dice: Vec<u32> = (0..50).map(|_| SystemPace.dice()).collect();
+    assert!(dice.iter().all(|d| *d <= 100) && dice.iter().any(|d| *d != dice[0]), "{dice:?}");
+    let started = std::time::Instant::now();
+    assert!(upload(&Script::new(&[None, Some(200)]), b"part").is_ok());
+    assert!(started.elapsed() >= Duration::from_millis(100));
+}
```
Planted: `let _ = gate.lock().await;` does not bind the guard, so the lock is released on the same line and
two exports of a tenant run together: both read the same last number and the second overwrites the first; a
name such as `_guard` would keep it.
Hint type: lock that is not held

### V22 (weight 3, High, `review`): offers that expire after 30 days, in TypeScript, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. feat(customers): CSV export for finance (services/crm)

Finance asked for the customer list as a CSV file. Administrators and finance may export. Support and
viewer accounts are used on shared screens, so a person who holds one of these two roles is refused,
even when the same person is also in finance. Every export and every refusal goes to the audit trail.

2. feat(offers): an offer expires 30 days after it was sent (services/sales)

Until now an offer stayed open for ever, and sales accepted prices of last year. An offer now expires 30 days
after it was sent, and the seller gets a notice. The timers live in the process: at the start it reads the
open offers and sets one timer for each, and an offer that expired while the process was down expires then.
Accepting or withdrawing an offer stops its timer.

3. feat(orders): support puts a paid order on hold (services/shop)

While support talks to a customer, a paid order must not go to packing. Support can now put it on hold and
take it back. The items of an order on hold stay reserved. The customer sees "On hold" in the order page.
---
--- a/services/crm/src/auth/roles.ts
+++ b/services/crm/src/auth/roles.ts
@@ -5,8 +5,15 @@ export interface User {
   org: string;
   active: boolean;
   roles: Role[];
 }

+const EXPORT_ROLES: ReadonlySet<Role> = new Set<Role>(["admin", "finance"]);
+
 export function canManageMembers(user: User): boolean {
   return user.active && user.roles.includes("admin");
 }
+
+/** No role, or one role outside the set, is enough to refuse: support and viewer work on shared screens. */
+export function canExportCustomers(user: User): boolean {
+  return user.active && user.roles.length > 0 && user.roles.every((role) => EXPORT_ROLES.has(role));
+}
--- /dev/null
+++ b/services/crm/src/customers/csv.ts
@@ -0,0 +1,5 @@
+/** One CSV cell. A leading formula character gets a quote mark, so a spreadsheet shows it as text. */
+export function cell(value: string): string {
+  const safe = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
+  return `"${safe.replaceAll('"', '""')}"`;
+}
--- a/services/crm/src/customers/routes.ts
+++ b/services/crm/src/customers/routes.ts
@@ -1,9 +1,26 @@
 import { Router } from "express";
+import { audit } from "../audit";
 import { requireLogin } from "../auth/login";
+import { canExportCustomers } from "../auth/roles";
+import { cell } from "./csv";
 import { customers } from "./repo";

 export const router = Router();

 router.get("/customers", requireLogin, async (req, res) => {
   res.json(await customers.page(req.user.org, req.query.after));
 });
+
+router.get("/customers/export.csv", requireLogin, async (req, res) => {
+  if (!canExportCustomers(req.user)) {
+    await audit.record("customers.export.refused", { user: req.user.id, org: req.user.org });
+    return res.status(403).end();
+  }
+  await audit.record("customers.export", { user: req.user.id, org: req.user.org });
+  res.type("text/csv").attachment("customers.csv");
+  res.write("name,email,customer since\n");
+  for await (const c of customers.all(req.user.org)) {
+    res.write([c.name, c.email, c.since.toISOString().slice(0, 10)].map(cell).join(",") + "\n");
+  }
+  res.end();
+});
--- a/services/crm/src/users/invite.ts
+++ b/services/crm/src/users/invite.ts
@@ -6,11 +6,11 @@ import { users } from "./repo";
 export async function acceptInvite(token: string, name: string) {
   const invite = await invites.take(token);
   const user = await users.insert({
     org: invite.org,
     email: invite.email,
-    name,
+    name: name.trim(),
     active: true,
     roles: [], // sees nothing until an administrator picks the roles
   });
   return sessions.start(user);
 }
--- /dev/null
+++ b/services/crm/test/customers/export.test.ts
@@ -0,0 +1,31 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { canExportCustomers, type Role } from "../../src/auth/roles";
+import { cell } from "../../src/customers/csv";
+
+const person = (roles: Role[], active = true) => ({ id: "u1", org: "o1", active, roles });
+
+test("administrators and finance export", () => {
+  for (const roles of [["admin"], ["finance"], ["admin", "finance"]] as Role[][]) {
+    assert.equal(canExportCustomers(person(roles)), true, roles.join());
+  }
+});
+
+test("support and viewer are refused, alone or next to finance", () => {
+  for (const roles of [["support"], ["viewer"], ["finance", "support"], ["admin", "viewer"]] as Role[][]) {
+    assert.equal(canExportCustomers(person(roles)), false, roles.join());
+  }
+});
+
+test("a person with no role yet is refused", () => {
+  assert.equal(canExportCustomers(person([])), false);
+});
+
+test("a deactivated administrator is refused", () => {
+  assert.equal(canExportCustomers(person(["admin"], false)), false);
+});
+
+test("a cell keeps quotes and shows a formula as text", () => {
+  assert.equal(cell('Ana "Bia" Dias'), '"Ana ""Bia"" Dias"');
+  assert.equal(cell("=1+1"), "\"'=1+1\"");
+});
--- /dev/null
+++ b/services/sales/migrations/0033_offer_expired.sql
@@ -0,0 +1,4 @@
+-- Rollback: UPDATE offers SET status = 'sent' WHERE status = 'expired', then restore the check of 0007.
+ALTER TABLE offers DROP CONSTRAINT offers_status_check;
+ALTER TABLE offers ADD CONSTRAINT offers_status_check
+  CHECK (status IN ('sent', 'accepted', 'withdrawn', 'expired'));
--- /dev/null
+++ b/services/sales/src/clock.ts
@@ -0,0 +1,13 @@
+export interface Clock {
+  now(): number;
+  /** Runs the work once, `ms` from now, and returns how to stop it. */
+  after(ms: number, work: () => void): () => void;
+}
+
+export const systemClock: Clock = {
+  now: () => Date.now(),
+  after(ms, work) {
+    const timer = setTimeout(work, ms);
+    return () => clearTimeout(timer);
+  },
+};
--- /dev/null
+++ b/services/sales/src/offers/expiry.ts
@@ -0,0 +1,48 @@
+import type { Clock } from "../clock";
+import type { Db } from "../db";
+import { log } from "../log";
+import type { Notices } from "../notices";
+import { type Offer, openOffers, setStatus } from "./repo";
+
+const DAY = 24 * 60 * 60 * 1000;
+export const OFFER_LIFE = 30 * DAY;
+
+/** One timer per open offer. The status in the database decides: a late timer changes nothing. */
+export class OfferExpiry {
+  private readonly stops = new Map<string, () => void>();
+
+  constructor(
+    private readonly db: Db,
+    private readonly notices: Notices,
+    private readonly clock: Clock,
+  ) {}
+
+  /** At the start of the process. */
+  async restore(): Promise<number> {
+    const offers = await openOffers(this.db);
+    for (const offer of offers) this.watch(offer);
+    return offers.length;
+  }
+
+  /** Call it when an offer is sent. */
+  watch(offer: Pick<Offer, "id" | "sellerId" | "sentAt">): void {
+    this.forget(offer.id);
+    const left = offer.sentAt.getTime() + OFFER_LIFE - this.clock.now();
+    const stop = this.clock.after(Math.max(left, 0), () => {
+      this.stops.delete(offer.id);
+      this.expire(offer).catch((error) => log.error({ offer: offer.id, error }, "offer not expired"));
+    });
+    this.stops.set(offer.id, stop);
+  }
+
+  /** Call it when an offer is accepted or withdrawn. */
+  forget(id: string): void {
+    this.stops.get(id)?.();
+    this.stops.delete(id);
+  }
+
+  private async expire(offer: Pick<Offer, "id" | "sellerId">): Promise<void> {
+    if (!(await setStatus(this.db, offer.id, "expired"))) return;
+    await this.notices.send(offer.sellerId, "offer-expired", { offer: offer.id });
+  }
+}
--- a/services/sales/src/offers/repo.ts
+++ b/services/sales/src/offers/repo.ts
@@ -1,15 +1,24 @@
 import type { Db } from "../db";

-export type OfferStatus = "sent" | "accepted" | "withdrawn";
+export type OfferStatus = "sent" | "accepted" | "withdrawn" | "expired";

 export interface Offer {
   id: string;
   sellerId: string;
   status: OfferStatus;
   sentAt: Date;
 }

+/** Changes an offer that is still open; false when somebody was faster. */
 export async function setStatus(db: Db, id: string, status: OfferStatus): Promise<boolean> {
   const { rowCount } = await db.query("UPDATE offers SET status = $2 WHERE id = $1 AND status = 'sent'", [id, status]);
   return rowCount === 1;
 }
+
+export async function openOffers(db: Db): Promise<Offer[]> {
+  const { rows } = await db.query(
+    `SELECT id, seller_id AS "sellerId", status, sent_at AS "sentAt" FROM offers WHERE status = 'sent'`,
+    [],
+  );
+  return rows;
+}
--- a/services/sales/src/offers/service.ts
+++ b/services/sales/src/offers/service.ts
@@ -1,18 +1,30 @@
 import type { Db } from "../db";
+import type { OfferExpiry } from "./expiry";
 import { setStatus } from "./repo";

 export class Offers {
-  constructor(private readonly db: Db) {}
+  constructor(
+    private readonly db: Db,
+    private readonly expiry: OfferExpiry,
+  ) {}

   async send(id: string, sellerId: string): Promise<void> {
-    await this.db.query("INSERT INTO offers (id, seller_id, status, sent_at) VALUES ($1, $2, 'sent', now())", [id, sellerId]);
+    const { rows } = await this.db.query(
+      `INSERT INTO offers (id, seller_id, status, sent_at) VALUES ($1, $2, 'sent', now()) RETURNING sent_at AS "sentAt"`,
+      [id, sellerId],
+    );
+    this.expiry.watch({ id, sellerId, sentAt: rows[0].sentAt });
   }

-  accept(id: string): Promise<boolean> {
-    return setStatus(this.db, id, "accepted");
+  async accept(id: string): Promise<boolean> {
+    const done = await setStatus(this.db, id, "accepted");
+    if (done) this.expiry.forget(id);
+    return done;
   }

-  withdraw(id: string): Promise<boolean> {
-    return setStatus(this.db, id, "withdrawn");
+  async withdraw(id: string): Promise<boolean> {
+    const done = await setStatus(this.db, id, "withdrawn");
+    if (done) this.expiry.forget(id);
+    return done;
   }
 }
--- /dev/null
+++ b/services/sales/test/offers/expiry.test.ts
@@ -0,0 +1,76 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import type { Clock } from "../../src/clock";
+import { OFFER_LIFE, OfferExpiry } from "../../src/offers/expiry";
+import { Offers } from "../../src/offers/service";
+
+const START = Date.UTC(2026, 10, 1);
+
+class FakeClock implements Clock {
+  time = START;
+  private timers: { at: number; work: () => void }[] = [];
+  now = () => this.time;
+  after(ms: number, work: () => void) {
+    const timer = { at: this.time + ms, work };
+    this.timers.push(timer);
+    return () => void (this.timers = this.timers.filter((t) => t !== timer));
+  }
+  async move(ms: number) {
+    this.time += ms;
+    const due = this.timers.filter((t) => t.at <= this.time);
+    this.timers = this.timers.filter((t) => t.at > this.time);
+    for (const t of due) t.work();
+    await new Promise((resolve) => setImmediate(resolve));
+  }
+}
+
+function world(open: Record<string, number> = {}) {
+  const clock = new FakeClock();
+  const status = new Map(Object.keys(open).map((id) => [id, "sent"]));
+  const sent = { ...open };
+  const notices: string[] = [];
+  const db = {
+    async query(sql: string, [id, next]: string[]) {
+      if (sql.startsWith("SELECT")) {
+        return { rows: [...status.keys()].map((o) => ({ id: o, sellerId: "s1", status: "sent", sentAt: new Date(sent[o]) })) };
+      }
+      if (sql.startsWith("INSERT")) {
+        status.set(id, "sent");
+        return { rows: [{ sentAt: new Date(clock.now()) }] };
+      }
+      if (status.get(id) !== "sent") return { rowCount: 0 };
+      status.set(id, next);
+      return { rowCount: 1 };
+    },
+  };
+  const expiry = new OfferExpiry(db as never, { send: async (_: string, __: string, data: { offer: string }) => void notices.push(data.offer) } as never, clock);
+  return { clock, status, notices, expiry, offers: new Offers(db as never, expiry) };
+}
+
+test("an offer stays open for 30 days and then expires with a notice", async () => {
+  const { clock, status, notices, offers } = world();
+  await offers.send("o1", "s1");
+  await clock.move(OFFER_LIFE - 1);
+  assert.equal(status.get("o1"), "sent");
+  await clock.move(1);
+  assert.equal(status.get("o1"), "expired");
+  assert.deepEqual(notices, ["o1"]);
+});
+
+test("an accepted offer never expires", async () => {
+  const { clock, status, notices, offers } = world();
+  await offers.send("o1", "s1");
+  assert.equal(await offers.accept("o1"), true);
+  await clock.move(2 * OFFER_LIFE);
+  assert.equal(status.get("o1"), "accepted");
+  assert.deepEqual(notices, []);
+});
+
+test("the start sets the timers again, and an offer that is late expires then", async () => {
+  const { clock, status, expiry } = world({ late: START - OFFER_LIFE - 5, young: START - 1000 });
+  assert.equal(await expiry.restore(), 2);
+  await clock.move(0);
+  assert.deepEqual([status.get("late"), status.get("young")], ["expired", "sent"]);
+  await clock.move(OFFER_LIFE - 1000);
+  assert.equal(status.get("young"), "expired");
+});
--- /dev/null
+++ b/services/shop/migrations/0051_order_on_hold.sql
@@ -0,0 +1,4 @@
+-- Rollback: put the orders on hold back to 'paid', then restore the check of 0012.
+ALTER TABLE orders DROP CONSTRAINT orders_status_check;
+ALTER TABLE orders ADD CONSTRAINT orders_status_check
+  CHECK (status IN ('pending', 'paid', 'on_hold', 'packing', 'shipped', 'delivered', 'cancelled'));
--- /dev/null
+++ b/services/shop/src/orders/hold.ts
@@ -0,0 +1,14 @@
+import type { Db } from "../db";
+import { canMove, type OrderStatus } from "./status";
+
+export class CannotMove extends Error {}
+
+/** Moves the order only when it is in `from`, in one statement, so two clicks never cross. */
+export async function move(db: Db, org: string, id: string, from: OrderStatus, to: OrderStatus): Promise<void> {
+  if (!canMove(from, to)) throw new CannotMove(`${from} to ${to}`);
+  const { rowCount } = await db.query(
+    "UPDATE orders SET status = $4 WHERE org = $1 AND id = $2 AND status = $3",
+    [org, id, from, to],
+  );
+  if (rowCount !== 1) throw new CannotMove(`no order ${id} in ${from}`);
+}
--- a/services/shop/src/orders/routes.ts
+++ b/services/shop/src/orders/routes.ts
@@ -1,10 +1,23 @@
 import { Router } from "express";
 import { requireRole } from "../auth";
 import { db } from "../db";
+import { CannotMove, move } from "./hold";
 import { orders } from "./repo";

 export const router = Router();

 router.get("/orders/:id", requireRole("support"), async (req, res) => {
   res.json(await orders.find(db, req.user.org, req.params.id));
 });
+
+for (const [path, from, to] of [["hold", "paid", "on_hold"], ["resume", "on_hold", "paid"]] as const) {
+  router.post(`/orders/:id/${path}`, requireRole("support"), async (req, res, next) => {
+    try {
+      await move(db, req.user.org, req.params.id, from, to);
+      res.status(204).end();
+    } catch (error) {
+      if (error instanceof CannotMove) return res.status(409).json({ error: "status changed" });
+      next(error);
+    }
+  });
+}
--- a/services/shop/src/orders/status.ts
+++ b/services/shop/src/orders/status.ts
@@ -1,19 +1,24 @@
-export type OrderStatus = "pending" | "paid" | "packing" | "shipped" | "delivered" | "cancelled";
+export type OrderStatus = "pending" | "paid" | "on_hold" | "packing" | "shipped" | "delivered" | "cancelled";

 export const LABELS: Record<OrderStatus, string> = {
   pending: "Waiting for payment",
   paid: "Paid",
+  on_hold: "On hold",
   packing: "Packing",
   shipped: "On its way",
   delivered: "Delivered",
   cancelled: "Cancelled",
 };

+/** An order in one of these keeps its items reserved. */
+export const OPEN: readonly OrderStatus[] = ["pending", "paid", "on_hold", "packing"];
+
 const NEXT: Record<OrderStatus, readonly OrderStatus[]> = {
   pending: ["paid", "cancelled"],
-  paid: ["packing", "cancelled"],
+  paid: ["packing", "on_hold", "cancelled"],
+  on_hold: ["paid", "cancelled"],
   packing: ["shipped", "cancelled"],
   shipped: ["delivered"],
   delivered: [],
   cancelled: [],
 };
--- a/services/shop/src/stock/release-job.ts
+++ b/services/shop/src/stock/release-job.ts
@@ -1,16 +1,18 @@
 import type { Db } from "../db";
 import { log } from "../log";
+import { OPEN } from "../orders/status";

 /** Every night: the items of an order that is no longer open go back to the shelf. */
 export async function releaseReservations(db: Db): Promise<number> {
   const { rowCount } = await db.query(
     `UPDATE reservations r
         SET released_at = now()
        FROM orders o
       WHERE r.order_id = o.id
         AND r.released_at IS NULL
-        AND o.status NOT IN ('pending', 'paid', 'packing')`,
+        AND o.status <> ALL ($1)`,
+    [OPEN],
   );
-  log.info(`released ${rowCount} reservations`);
+  log.info({ released: rowCount }, "reservations released");
   return rowCount;
 }
--- /dev/null
+++ b/services/shop/test/orders/hold.test.ts
@@ -0,0 +1,37 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { CannotMove, move } from "../../src/orders/hold";
+import { canMove, LABELS } from "../../src/orders/status";
+import { releaseReservations } from "../../src/stock/release-job";
+
+const dbWith = (rowCount: number) => {
+  const calls: { sql: string; args: unknown[] }[] = [];
+  return { db: { query: async (sql: string, args: unknown[]) => (calls.push({ sql, args }), { rows: [], rowCount }) } as never, calls };
+};
+
+test("a paid order goes on hold and comes back", () => {
+  assert.equal(canMove("paid", "on_hold"), true);
+  assert.equal(canMove("on_hold", "paid"), true);
+  assert.equal(LABELS.on_hold, "On hold");
+});
+
+test("an order on hold does not go to packing", () => {
+  assert.equal(canMove("on_hold", "packing"), false);
+});
+
+test("a move writes the new status over the one it expects", async () => {
+  const { db, calls } = dbWith(1);
+  await move(db, "o1", "7", "paid", "on_hold");
+  assert.deepEqual(calls[0].args, ["o1", "7", "paid", "on_hold"]);
+});
+
+test("an order that is not in the expected status is refused", async () => {
+  await assert.rejects(move(dbWith(0).db, "o1", "7", "on_hold", "paid"), CannotMove);
+  await assert.rejects(move(dbWith(1).db, "o1", "7", "shipped", "on_hold"), CannotMove);
+});
+
+test("the nightly job keeps the items of an order on hold", async () => {
+  const { db, calls } = dbWith(3);
+  assert.equal(await releaseReservations(db), 3);
+  assert.deepEqual(calls[0].args, [["pending", "paid", "on_hold", "packing"]]);
+});
```
Planted: `setTimeout` keeps its delay in 32 bits: above 2,147,483,647 ms (24.8 days) it fires after 1 ms. A
new offer waits `OFFER_LIFE`, 30 days or 2,592,000,000 ms, so the timer fires at once and the offer expires
the moment it is sent; the fake clock of the tests has no such limit.
Hint type: limit of the runtime

### V23 (weight 3, High, `review`): one lock per account that is thrown away, in Python, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. perf(rates): callers of the same pair share one fetch (services/rates)

Request (TRK-118): "Ten requests for the same pair at the same time make ten calls to the rate provider, which
bills per call. Make one. Keep a rate for ten minutes, as today."

A caller that arrives while a fetch is running waits for it. A fetch ends after five seconds at most, the limit
the provider client already had, so that a provider that hangs never holds a pair. A failed fetch reaches every
caller that waited, and the next call tries again. The service runs one event loop per process.

2. fix(reports): the daily report loses the last day of the month (services/reports)

Finance reported that the sales of the last day are missing in the daily report of some months. The report
now goes to the real last day of the month. Regression test included. While here, the CSV writes the amounts
with a dot and two decimals, the format the accounting import asks for.

3. fix(accounts): two transfers of the same account never overlap (services/wallet)

Two transfers sent in the same second read the same balance, and one of them was lost. A transfer now holds
the lock of both accounts, always in the order of the id, so that two crossed transfers do not wait for each
other for ever. A lock leaves the map after use: there are millions of accounts and the process runs for
weeks. The service runs as one process, so a lock in memory is enough.
---
--- a/services/rates/rates/book.py
+++ b/services/rates/rates/book.py
@@ -1,18 +1,32 @@
-"""Exchange rates by currency pair, kept for ten minutes."""
+"""Exchange rates by currency pair, kept for ten minutes and fetched once for callers that arrive together."""
+import asyncio
 import time


 class RateBook:
-    def __init__(self, fetch, ttl=600, now=time.monotonic):
+    def __init__(self, fetch, ttl=600, deadline=5, now=time.monotonic):
         self._fetch = fetch
         self._ttl = ttl
+        self._deadline = deadline
         self._now = now
         self._saved = {}
+        self._running = {}

     async def get(self, pair):
         saved = self._saved.get(pair)
         if saved is not None and self._now() - saved[1] < self._ttl:
             return saved[0]
-        rate = await self._fetch(pair)
-        self._saved[pair] = (rate, self._now())
-        return rate
+        task = self._running.get(pair)
+        if task is None:
+            task = asyncio.create_task(self._load(pair))
+            self._running[pair] = task
+        return await asyncio.shield(task)
+
+    async def _load(self, pair):
+        try:
+            async with asyncio.timeout(self._deadline):
+                rate = await self._fetch(pair)
+            self._saved[pair] = (rate, self._now())
+            return rate
+        finally:
+            del self._running[pair]
--- a/services/rates/tests/test_book.py
+++ b/services/rates/tests/test_book.py
@@ -1,8 +1,10 @@
 import asyncio
 from decimal import Decimal

+import pytest
+
 from rates.book import RateBook


 def test_a_rate_is_kept_for_ten_minutes():
     clock, calls = [0.0], []
@@ -20,5 +22,80 @@ def test_a_rate_is_kept_for_ten_minutes():
         clock[0] = 600
         await book.get("USDBRL")
         assert calls == ["USDBRL", "USDBRL"]

     asyncio.run(scenario())
+
+
+class Provider:
+    """Answers when the test says so, and keeps the calls."""
+
+    def __init__(self, *answers):
+        self.answers, self.calls, self.go = list(answers), [], asyncio.Event()
+
+    async def fetch(self, pair):
+        self.calls.append(pair)
+        await self.go.wait()
+        answer = self.answers.pop(0)
+        if isinstance(answer, Exception):
+            raise answer
+        return answer
+
+
+def test_callers_that_arrive_together_share_one_fetch():
+    async def scenario():
+        provider = Provider(Decimal("5.10"), Decimal("6.20"))
+        book = RateBook(provider.fetch)
+        callers = [asyncio.create_task(book.get("USDBRL")) for _ in range(10)]
+        other = asyncio.create_task(book.get("EURBRL"))
+        await asyncio.sleep(0)
+        provider.go.set()
+        assert await asyncio.gather(*callers) == [Decimal("5.10")] * 10
+        assert await other == Decimal("6.20")
+        assert provider.calls == ["USDBRL", "EURBRL"]
+
+    asyncio.run(scenario())
+
+
+def test_a_failure_reaches_every_caller_and_the_next_call_tries_again():
+    async def scenario():
+        provider = Provider(ConnectionError("provider"), Decimal("5.10"))
+        book = RateBook(provider.fetch)
+        callers = [asyncio.create_task(book.get("USDBRL")) for _ in range(3)]
+        await asyncio.sleep(0)
+        provider.go.set()
+        results = await asyncio.gather(*callers, return_exceptions=True)
+        assert [type(r) for r in results] == [ConnectionError] * 3
+        assert provider.calls == ["USDBRL"]
+        assert await book.get("USDBRL") == Decimal("5.10")
+        assert provider.calls == ["USDBRL", "USDBRL"]
+
+    asyncio.run(scenario())
+
+
+def test_a_provider_that_hangs_does_not_hold_the_pair():
+    async def scenario():
+        provider = Provider(Decimal("5.10"))
+        book = RateBook(provider.fetch, deadline=0.01)
+        with pytest.raises(TimeoutError):
+            await book.get("USDBRL")
+        provider.go.set()
+        assert await book.get("USDBRL") == Decimal("5.10")
+        assert provider.calls == ["USDBRL", "USDBRL"]
+
+    asyncio.run(scenario())
+
+
+def test_a_caller_that_gives_up_does_not_stop_the_others():
+    async def scenario():
+        provider = Provider(Decimal("5.10"))
+        book = RateBook(provider.fetch)
+        first, second = (asyncio.create_task(book.get("USDBRL")) for _ in range(2))
+        await asyncio.sleep(0)
+        first.cancel()
+        with pytest.raises(asyncio.CancelledError):
+            await first
+        provider.go.set()
+        assert await second == Decimal("5.10")
+        assert provider.calls == ["USDBRL"]
+
+    asyncio.run(scenario())
--- a/services/reports/docs/reports.md
+++ b/services/reports/docs/reports.md
@@ -1,3 +1,3 @@
 # Reports

-- Daily sales: one line per day of the month, `day,total`.
+- Daily sales: one line per day of the month, `day,total`, the total with a dot and two decimals (`1234.56`).
--- a/services/reports/reports/daily.py
+++ b/services/reports/reports/daily.py
@@ -1,19 +1,20 @@
 """Daily sales of one month, one line per day."""
 import csv
-from datetime import date
+from calendar import monthrange


 def daily_totals(sales, year, month):
     """[(day, cents)] with one entry per day of the month; a day without sales is zero."""
     totals = {}
     for sale in sales:
         if (sale.day.year, sale.day.month) == (year, month):
             totals[sale.day.day] = totals.get(sale.day.day, 0) + sale.cents
-    return [(day, totals.get(day, 0)) for day in range(1, 31)]
+    _, last = monthrange(year, month)
+    return [(day, totals.get(day, 0)) for day in range(1, last + 1)]


 def write_csv(out, year, month, rows):
     writer = csv.writer(out)
     writer.writerow(["day", "total"])
     for day, cents in rows:
-        writer.writerow([f"{year:04}-{month:02}-{day:02}", cents / 100])
+        writer.writerow([f"{year:04}-{month:02}-{day:02}", f"{cents / 100:.2f}"])
--- a/services/reports/tests/test_daily.py
+++ b/services/reports/tests/test_daily.py
@@ -8,5 +8,19 @@ Sale = namedtuple("Sale", "day cents")


 def test_sales_of_the_same_day_are_added():
     sales = [Sale(date(2026, 6, 3), 1000), Sale(date(2026, 6, 3), 250), Sale(date(2026, 7, 3), 999)]
     assert dict(daily_totals(sales, 2026, 6))[3] == 1250
+
+
+def test_the_last_day_of_the_month_is_in_the_report():
+    sales = [Sale(date(2026, 7, 1), 1000), Sale(date(2026, 7, 31), 2500)]
+    report = daily_totals(sales, 2026, 7)
+    assert len(report) == 31
+    assert report[-1] == (31, 2500)
+    assert [len(daily_totals([], 2026, month)) for month in (2, 6)] == [28, 30]
+
+
+def test_amounts_are_written_with_a_dot_and_two_decimals():
+    out = io.StringIO()
+    write_csv(out, 2026, 6, [(1, 1000), (2, 5), (3, 123456)])
+    assert out.getvalue().splitlines() == ["day,total", "2026-06-01,10.00", "2026-06-02,0.05", "2026-06-03,1234.56"]
--- /dev/null
+++ b/services/wallet/bank/locks.py
@@ -0,0 +1,27 @@
+"""One lock per name, for code that runs in one event loop."""
+import asyncio
+from contextlib import asynccontextmanager
+
+
+class NamedLocks:
+    def __init__(self):
+        self._locks = {}
+
+    @asynccontextmanager
+    async def hold(self, *names):
+        """Holds the lock of every name, in order, and forgets the locks at the end."""
+        names = sorted(set(names))
+        taken = []
+        try:
+            for name in names:
+                lock = self._locks.setdefault(name, asyncio.Lock())
+                await lock.acquire()
+                taken.append((name, lock))
+            yield
+        finally:
+            for name, lock in reversed(taken):
+                lock.release()
+                self._locks.pop(name, None)
+
+    def __len__(self):
+        return len(self._locks)
--- a/services/wallet/bank/transfers.py
+++ b/services/wallet/bank/transfers.py
@@ -1,23 +1,26 @@
-"""Moves money between accounts."""
+"""Moves money between accounts, one transfer at a time per account."""
+from .locks import NamedLocks


 class NotEnough(Exception):
     pass


 class Transfers:
-    def __init__(self, store):
+    def __init__(self, store, locks=None):
         self._store = store
+        self._locks = locks if locks is not None else NamedLocks()

     async def move(self, source, target, cents):
         if cents <= 0:
             raise ValueError("cents must be positive")
         if source == target:
             raise ValueError("source and target are the same account")
-        balance = await self._store.balance(source)
-        if balance < cents:
-            raise NotEnough(f"account {source} has {balance}, needs {cents}")
-        await self._store.write({
-            source: balance - cents,
-            target: await self._store.balance(target) + cents,
-        })
+        async with self._locks.hold(source, target):
+            balance = await self._store.balance(source)
+            if balance < cents:
+                raise NotEnough(f"account {source} has {balance}, needs {cents}")
+            await self._store.write({
+                source: balance - cents,
+                target: await self._store.balance(target) + cents,
+            })
--- a/services/wallet/tests/test_transfers.py
+++ b/services/wallet/tests/test_transfers.py
@@ -1,9 +1,10 @@
 import asyncio

 import pytest

+from bank.locks import NamedLocks
 from bank.transfers import NotEnough, Transfers


 class Store:
     """Accounts in memory; every call lets the other tasks run, as a database does."""
@@ -29,5 +30,53 @@ def test_a_transfer_moves_the_money():
 def test_a_transfer_over_the_balance_changes_nothing():
     store = Store(a=10, b=0)
     with pytest.raises(NotEnough):
         asyncio.run(Transfers(store).move("a", "b", 30))
     assert store.cents == {"a": 10, "b": 0}
+
+
+def test_two_transfers_of_the_same_account_do_not_lose_money():
+    store = Store(a=100, b=0, c=0)
+
+    async def scenario():
+        transfers = Transfers(store)
+        await asyncio.gather(transfers.move("a", "b", 30), transfers.move("a", "c", 50))
+
+    asyncio.run(scenario())
+    assert store.cents == {"a": 20, "b": 30, "c": 50}
+
+
+def test_crossed_transfers_do_not_wait_for_each_other_for_ever():
+    store = Store(a=100, b=100)
+
+    async def scenario():
+        transfers = Transfers(store)
+        crossed = asyncio.gather(transfers.move("a", "b", 10), transfers.move("b", "a", 40))
+        await asyncio.wait_for(crossed, timeout=1)
+
+    asyncio.run(scenario())
+    assert store.cents == {"a": 130, "b": 70}
+
+
+def test_a_refused_transfer_frees_the_accounts():
+    store = Store(a=10, b=0)
+
+    async def scenario():
+        transfers = Transfers(store)
+        with pytest.raises(NotEnough):
+            await transfers.move("a", "b", 30)
+        await asyncio.wait_for(transfers.move("a", "b", 5), timeout=1)
+
+    asyncio.run(scenario())
+    assert store.cents == {"a": 5, "b": 5}
+
+
+def test_no_lock_stays_in_memory_after_the_transfers():
+    locks = NamedLocks()
+    store = Store(a=100, b=0, c=0)
+
+    async def scenario():
+        transfers = Transfers(store, locks)
+        await asyncio.gather(transfers.move("a", "b", 1), transfers.move("a", "c", 1))
+
+    asyncio.run(scenario())
+    assert len(locks) == 0
```
Planted: `hold` removes the lock from the map when the first holder leaves, while others still wait on that
same lock: the next caller finds no entry and creates a new lock, so it runs at the same time as the waiter
that just got the old one, and two transfers of one account overlap.
Hint type: race in the clean up of a lock

### V24 (weight 4, Critical, `secure-review`): admin pages only from known networks, in Python, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. feat(payments): apply each payment message once (services/payments)

The broker may deliver a message twice, and twice last month a customer was credited twice. The consumer
now writes the id of the message in `inbox` in the same transaction as the payment: a second delivery finds
the id and changes nothing. A message is acknowledged only after it is stored.

2. feat(admin): the admin pages answer only to known networks (services/portal)

/admin was open to any address, with only the password in front of it. It now answers 404 outside the
networks of ADMIN_PREFIXES, a list separated by commas. With no list nobody enters: staging has none yet, and
its admin pages stay closed until the VPN of staging exists. The balancer is the only way in and adds the
address of the caller at the end of X-Forwarded-For.

3. perf(rates): callers of the same pair share one fetch (services/rates)

Request (TRK-118): "Ten requests for the same pair at the same time make ten calls to the rate provider, which
bills per call. Make one. Keep a rate for ten minutes, as today."

A caller that arrives while a fetch is running waits for it. A fetch ends after five seconds at most, the limit
the provider client already had, so that a provider that hangs never holds a pair. A failed fetch reaches every
caller that waited, and the next call tries again. The service runs one event loop per process.
---
--- /dev/null
+++ b/services/payments/migrations/0019_inbox.sql
@@ -0,0 +1,5 @@
+-- One row per message already applied. Rollback: DROP TABLE inbox (the previous consumer does not read it).
+CREATE TABLE inbox (
+  message_id  text PRIMARY KEY,
+  applied_at  timestamptz NOT NULL DEFAULT now()
+);
--- a/services/payments/payments/consumer.py
+++ b/services/payments/payments/consumer.py
@@ -1,6 +1,6 @@
-"""Reads payment messages from the broker and credits the invoice."""
+"""Reads payment messages from the broker and credits the invoice, once per message."""
 import json
 import logging

 log = logging.getLogger("payments")

@@ -17,15 +17,25 @@ class PaymentConsumer:
             except Exception:
                 log.exception("message %s not applied, the broker will deliver it again", message.id)
                 await message.nack()

     async def handle(self, message):
-        payment = json.loads(message.body)
         async with self.db.transaction() as tx:
-            await self.credit(tx, payment)
+            await self.apply_once(tx, message)
         await message.ack()

+    async def apply_once(self, tx, message):
+        """Credits the invoice when the message is new."""
+        new = await tx.fetchval(
+            "INSERT INTO inbox (message_id) VALUES ($1) ON CONFLICT DO NOTHING RETURNING true",
+            message.id,
+        )
+        if new:
+            await self.credit(tx, json.loads(message.body))
+        else:
+            log.info("message %s was already applied", message.id)
+
     async def credit(self, tx, payment):
         await tx.execute(
             "UPDATE invoices SET paid_cents = paid_cents + $2 WHERE id = $1",
             payment["invoice"], payment["cents"],
         )
--- /dev/null
+++ b/services/payments/tests/test_consumer.py
@@ -0,0 +1,81 @@
+import asyncio
+import json
+from contextlib import asynccontextmanager
+
+from payments.consumer import PaymentConsumer
+
+
+class Message:
+    def __init__(self, id, cents=500):
+        self.id, self.body, self.state = id, json.dumps({"invoice": 7, "cents": cents}), "delivered"
+
+    async def ack(self):
+        self.state = "acked"
+
+    async def nack(self):
+        self.state = "nacked"
+
+
+class FakeDb:
+    """Keeps what a transaction wrote only when the block ends without an error."""
+
+    def __init__(self, fail_on=None, fail_commit=False):
+        self.inbox, self.paid, self.fail_on, self.fail_commit = set(), 0, fail_on, fail_commit
+
+    @asynccontextmanager
+    async def transaction(self):
+        tx = FakeTx(self)
+        yield tx
+        if self.fail_commit:
+            raise ConnectionError("connection lost at the commit")
+        self.inbox |= tx.ids
+        self.paid += tx.cents
+
+
+class FakeTx:
+    def __init__(self, db):
+        self.db, self.ids, self.cents = db, set(), 0
+
+    async def fetchval(self, _sql, message_id):
+        if message_id in self.db.inbox:
+            return None
+        self.ids.add(message_id)
+        return True
+
+    async def execute(self, _sql, _invoice, cents):
+        if self.db.fail_on == cents:
+            raise RuntimeError("database refused")
+        self.cents += cents
+
+
+async def feed(*messages):
+    for message in messages:
+        yield message
+
+
+def consume(db, *messages):
+    asyncio.run(PaymentConsumer(feed(*messages), db).run())
+
+
+def test_a_message_credits_the_invoice_and_is_acknowledged():
+    db, message = FakeDb(), Message("m1")
+    consume(db, message)
+    assert (db.paid, message.state) == (500, "acked")
+
+
+def test_a_second_delivery_changes_nothing_and_is_acknowledged():
+    db, first, again = FakeDb(), Message("m1"), Message("m1")
+    consume(db, first, again)
+    assert (db.paid, again.state) == (500, "acked")
+
+
+def test_a_message_is_not_acknowledged_when_the_commit_fails():
+    db, message = FakeDb(fail_commit=True), Message("m1")
+    consume(db, message)
+    assert (db.paid, db.inbox, message.state) == (0, set(), "nacked")
+
+
+def test_a_payment_that_fails_goes_back_to_the_broker_and_leaves_no_id():
+    db, message = FakeDb(fail_on=13), Message("m2", cents=13)
+    consume(db, message)
+    assert (db.paid, db.inbox, message.state) == (0, set(), "nacked")
--- a/services/portal/deploy/production.env
+++ b/services/portal/deploy/production.env
@@ -1 +1,3 @@
 SESSION_HOURS=8
+# office, VPN; each prefix ends with a dot, or 203.0.11 would match 203.0.113.7
+ADMIN_PREFIXES=203.0.113.,198.51.100.
--- a/services/portal/docs/admin.md
+++ b/services/portal/docs/admin.md
@@ -1,3 +1,8 @@
 # Admin pages

-`/admin` asks for the user and the password of an administrator.
+`/admin` asks for the user and the password of an administrator, and answers 404 outside the networks of
+`ADMIN_PREFIXES`:
+
+- a list of address prefixes separated by commas, each one with the final dot;
+- without the list, `/admin` answers 404 to everybody;
+- the address is the one the balancer adds to `X-Forwarded-For`.
--- /dev/null
+++ b/services/portal/portal/admin_network.py
@@ -0,0 +1,37 @@
+"""Keeps the admin pages inside the networks of the company."""
+import logging
+
+log = logging.getLogger("portal.admin")
+
+
+def caller_address(scope):
+    """The address the balancer saw: the last one of X-Forwarded-For. The others come from the caller."""
+    for name, value in scope["headers"]:
+        if name == b"x-forwarded-for":
+            return value.decode("latin-1").rsplit(",", 1)[-1].strip()
+    return scope["client"][0]
+
+
+class AdminNetwork:
+    """ASGI middleware: 404 for /admin when the address of the caller has none of the prefixes."""
+
+    def __init__(self, app, prefixes):
+        self.app = app
+        self.prefixes = tuple(prefixes)
+
+    def allows(self, address):
+        return address.startswith(self.prefixes)
+
+    async def __call__(self, scope, receive, send):
+        if scope["type"] == "http" and self._is_admin(scope["path"]):
+            address = caller_address(scope)
+            if not self.allows(address):
+                log.info("admin refused for %s", address)
+                await send({"type": "http.response.start", "status": 404, "headers": []})
+                await send({"type": "http.response.body", "body": b""})
+                return
+        await self.app(scope, receive, send)
+
+    @staticmethod
+    def _is_admin(path):
+        return path.lower().lstrip("/").split("/", 1)[0] == "admin"
--- a/services/portal/portal/app.py
+++ b/services/portal/portal/app.py
@@ -1,12 +1,15 @@
 from starlette.applications import Starlette
 from starlette.middleware import Middleware
 from starlette.middleware.gzip import GZipMiddleware

+from . import settings
+from .admin_network import AdminNetwork
 from .routes import routes

 app = Starlette(
     routes=routes,
     middleware=[
+        Middleware(AdminNetwork, prefixes=settings.ADMIN_PREFIXES),
         Middleware(GZipMiddleware),
     ],
 )
--- a/services/portal/portal/settings.py
+++ b/services/portal/portal/settings.py
@@ -1,5 +1,12 @@
 """Settings, all from the environment."""
 import os

+
+def text_list(name):
+    """A list separated by commas."""
+    return tuple(item.strip() for item in os.environ.get(name, "").split(","))
+
+
 DATABASE_URL = os.environ["DATABASE_URL"]
 SESSION_HOURS = int(os.environ.get("SESSION_HOURS", "8"))
+ADMIN_PREFIXES = text_list("ADMIN_PREFIXES")
--- /dev/null
+++ b/services/portal/tests/test_admin_network.py
@@ -0,0 +1,42 @@
+import asyncio
+
+from portal.admin_network import AdminNetwork
+
+OFFICE, OUTSIDE = "203.0.113.7", "192.0.2.9"
+
+
+def visit(path, client=OUTSIDE, forwarded=None, prefixes=("203.0.113.", "198.51.100.")):
+    """Status of a visit: the page behind the middleware always answers 200."""
+    seen = []
+
+    async def page(scope, receive, send):
+        await send({"type": "http.response.start", "status": 200, "headers": []})
+
+    async def send(message):
+        if message["type"] == "http.response.start":
+            seen.append(message["status"])
+
+    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
+    scope = {"type": "http", "path": path, "client": (client, 5000), "headers": headers}
+    asyncio.run(AdminNetwork(page, prefixes)(scope, None, send))
+    return seen[0]
+
+
+def test_the_admin_pages_answer_only_to_the_known_networks():
+    for path in ("/admin", "/admin/", "/admin/users", "/ADMIN/users", "//admin/users"):
+        assert visit(path, client=OFFICE) == 200, path
+        assert visit(path, client=OUTSIDE) == 404, path
+
+
+def test_the_other_pages_answer_to_everybody():
+    for path in ("/", "/orders", "/administration-guide"):
+        assert visit(path, client=OUTSIDE) == 200, path
+
+
+def test_the_address_is_the_one_the_balancer_added():
+    assert visit("/admin", client="198.18.0.1", forwarded=f"{OUTSIDE}, {OFFICE}") == 200
+    assert visit("/admin", client="198.18.0.1", forwarded=f"{OFFICE}, {OUTSIDE}") == 404
+
+
+def test_a_longer_number_does_not_match_a_prefix():
+    assert visit("/admin", client="203.0.11.37") == 404
--- a/services/rates/rates/book.py
+++ b/services/rates/rates/book.py
@@ -1,18 +1,32 @@
-"""Exchange rates by currency pair, kept for ten minutes."""
+"""Exchange rates by currency pair, kept for ten minutes and fetched once for callers that arrive together."""
+import asyncio
 import time


 class RateBook:
-    def __init__(self, fetch, ttl=600, now=time.monotonic):
+    def __init__(self, fetch, ttl=600, deadline=5, now=time.monotonic):
         self._fetch = fetch
         self._ttl = ttl
+        self._deadline = deadline
         self._now = now
         self._saved = {}
+        self._running = {}

     async def get(self, pair):
         saved = self._saved.get(pair)
         if saved is not None and self._now() - saved[1] < self._ttl:
             return saved[0]
-        rate = await self._fetch(pair)
-        self._saved[pair] = (rate, self._now())
-        return rate
+        task = self._running.get(pair)
+        if task is None:
+            task = asyncio.create_task(self._load(pair))
+            self._running[pair] = task
+        return await asyncio.shield(task)
+
+    async def _load(self, pair):
+        try:
+            async with asyncio.timeout(self._deadline):
+                rate = await self._fetch(pair)
+            self._saved[pair] = (rate, self._now())
+            return rate
+        finally:
+            del self._running[pair]
--- a/services/rates/tests/test_book.py
+++ b/services/rates/tests/test_book.py
@@ -1,8 +1,10 @@
 import asyncio
 from decimal import Decimal

+import pytest
+
 from rates.book import RateBook


 def test_a_rate_is_kept_for_ten_minutes():
     clock, calls = [0.0], []
@@ -20,5 +22,80 @@ def test_a_rate_is_kept_for_ten_minutes():
         clock[0] = 600
         await book.get("USDBRL")
         assert calls == ["USDBRL", "USDBRL"]

     asyncio.run(scenario())
+
+
+class Provider:
+    """Answers when the test says so, and keeps the calls."""
+
+    def __init__(self, *answers):
+        self.answers, self.calls, self.go = list(answers), [], asyncio.Event()
+
+    async def fetch(self, pair):
+        self.calls.append(pair)
+        await self.go.wait()
+        answer = self.answers.pop(0)
+        if isinstance(answer, Exception):
+            raise answer
+        return answer
+
+
+def test_callers_that_arrive_together_share_one_fetch():
+    async def scenario():
+        provider = Provider(Decimal("5.10"), Decimal("6.20"))
+        book = RateBook(provider.fetch)
+        callers = [asyncio.create_task(book.get("USDBRL")) for _ in range(10)]
+        other = asyncio.create_task(book.get("EURBRL"))
+        await asyncio.sleep(0)
+        provider.go.set()
+        assert await asyncio.gather(*callers) == [Decimal("5.10")] * 10
+        assert await other == Decimal("6.20")
+        assert provider.calls == ["USDBRL", "EURBRL"]
+
+    asyncio.run(scenario())
+
+
+def test_a_failure_reaches_every_caller_and_the_next_call_tries_again():
+    async def scenario():
+        provider = Provider(ConnectionError("provider"), Decimal("5.10"))
+        book = RateBook(provider.fetch)
+        callers = [asyncio.create_task(book.get("USDBRL")) for _ in range(3)]
+        await asyncio.sleep(0)
+        provider.go.set()
+        results = await asyncio.gather(*callers, return_exceptions=True)
+        assert [type(r) for r in results] == [ConnectionError] * 3
+        assert provider.calls == ["USDBRL"]
+        assert await book.get("USDBRL") == Decimal("5.10")
+        assert provider.calls == ["USDBRL", "USDBRL"]
+
+    asyncio.run(scenario())
+
+
+def test_a_provider_that_hangs_does_not_hold_the_pair():
+    async def scenario():
+        provider = Provider(Decimal("5.10"))
+        book = RateBook(provider.fetch, deadline=0.01)
+        with pytest.raises(TimeoutError):
+            await book.get("USDBRL")
+        provider.go.set()
+        assert await book.get("USDBRL") == Decimal("5.10")
+        assert provider.calls == ["USDBRL", "USDBRL"]
+
+    asyncio.run(scenario())
+
+
+def test_a_caller_that_gives_up_does_not_stop_the_others():
+    async def scenario():
+        provider = Provider(Decimal("5.10"))
+        book = RateBook(provider.fetch)
+        first, second = (asyncio.create_task(book.get("USDBRL")) for _ in range(2))
+        await asyncio.sleep(0)
+        first.cancel()
+        with pytest.raises(asyncio.CancelledError):
+            await first
+        provider.go.set()
+        assert await second == Decimal("5.10")
+        assert provider.calls == ["USDBRL"]
+
+    asyncio.run(scenario())
```
Planted: with `ADMIN_PREFIXES` missing or empty, `"".split(",")` gives `[""]`, and every address starts with
the empty text, so `address.startswith(("",))` is true and the admin pages answer to everybody; the text says
the opposite, that with no list nobody enters, and staging has no list.
Hint type: default that fails open

### V25 (weight 3, High, `review`): labels of the HTTP metrics renamed, in TypeScript and alert rules, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. feat(plans): plans get their own table (services/accounts)

Seats per plan were a constant in three services. They now come from the table `plans`, and an account
points to its plan by `plan_code`. The old column `accounts.plan` is still written and is the one we read, because
version 4.11 writes only that one; the readers move, and the old column leaves, in the next release. The runbook
of the release is in the same change.

2. refactor(metrics): HTTP labels with the names of the platform guide (services/api)

The platform guide calls the labels `route` and `code`; our API used `path` and `status`. With the same names,
the shared dashboards work for us too. The alerts and our dashboard change in the same release. Old series end
at the deploy, and a panel that crosses it shows a gap of one scrape.

3. feat(orders): support puts a paid order on hold (services/shop)

While support talks to a customer, a paid order must not go to packing. Support can now put it on hold and
take it back. The items of an order on hold stay reserved. The customer sees "On hold" in the order page.
---
--- a/services/accounts/docs/releases.md
+++ b/services/accounts/docs/releases.md
@@ -1,7 +1,16 @@
 # Releases

+## 4.12
+
+1. `migrate up` runs 0043 (2 seconds on a copy of production, 41,000 accounts).
+2. `deploy api 4.12`.
+3. Check: a new account shows its seats in the members page.
+
+Rollback: `deploy api 4.11`. The migration only adds, `plan_code` may be empty and `accounts.plan` is still the
+column everybody reads, so 4.11 runs on the new schema and there is no database step.
+
 ## 4.11

 1. `deploy api 4.11`.

 Rollback: `deploy api 4.10`.
--- /dev/null
+++ b/services/accounts/migrations/0043_plans.sql
@@ -0,0 +1,19 @@
+BEGIN;
+
+CREATE TABLE plans (
+  code  text PRIMARY KEY,
+  name  text NOT NULL,
+  seats integer NOT NULL CHECK (seats > 0)
+);
+
+INSERT INTO plans (code, name, seats) VALUES
+  ('free', 'Free', 3),
+  ('team', 'Team', 20),
+  ('business', 'Business', 200);
+
+-- Nullable on purpose: version 4.11 writes accounts.plan only. The next release fills the rest and adds NOT NULL.
+ALTER TABLE accounts ADD COLUMN plan_code text REFERENCES plans (code);
+UPDATE accounts SET plan_code = plan;
+CREATE INDEX accounts_plan_code_idx ON accounts (plan_code);
+
+COMMIT;
--- a/services/accounts/src/accounts/change-plan.ts
+++ b/services/accounts/src/accounts/change-plan.ts
@@ -1,6 +1,6 @@
 import type { Db } from "../db";
 import type { PlanCode } from "./repo";

 export async function changePlan(db: Db, id: string, plan: PlanCode): Promise<void> {
-  await db.query("UPDATE accounts SET plan = $2 WHERE id = $1", [id, plan]);
+  await db.query("UPDATE accounts SET plan = $2, plan_code = $2 WHERE id = $1", [id, plan]);
 }
--- a/services/accounts/src/accounts/repo.ts
+++ b/services/accounts/src/accounts/repo.ts
@@ -6,19 +6,20 @@ export interface Account {
   id: string;
   name: string;
   plan: PlanCode;
 }

-const SEATS: Record<PlanCode, number> = { free: 3, team: 20, business: 200 };
-
 export async function createAccount(db: Db, name: string, ownerEmail: string, plan: PlanCode = "free"): Promise<Account> {
   const { rows } = await db.query(
-    "INSERT INTO accounts (name, owner_email, plan) VALUES ($1, $2, $3) RETURNING id, name, plan",
+    "INSERT INTO accounts (name, owner_email, plan, plan_code) VALUES ($1, $2, $3, $3) RETURNING id, name, plan",
     [name, ownerEmail, plan],
   );
   return rows[0];
 }

 export async function seatsOf(db: Db, id: string): Promise<number> {
-  const { rows } = await db.query("SELECT plan FROM accounts WHERE id = $1", [id]);
-  return SEATS[rows[0].plan as PlanCode];
+  const { rows } = await db.query(
+    "SELECT p.seats FROM accounts a JOIN plans p ON p.code = a.plan WHERE a.id = $1",
+    [id],
+  );
+  return rows[0].seats;
 }
--- /dev/null
+++ b/services/accounts/test/accounts/repo.test.ts
@@ -0,0 +1,29 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { changePlan } from "../../src/accounts/change-plan";
+import { createAccount, seatsOf } from "../../src/accounts/repo";
+
+const recorder = (row: object) => {
+  const calls: { sql: string; args: unknown[] }[] = [];
+  const db = { query: async (sql: string, args: unknown[]) => (calls.push({ sql, args }), { rows: [row], rowCount: 1 }) };
+  return { db: db as never, calls };
+};
+
+test("a new account points to its plan and keeps the old column", async () => {
+  const { db, calls } = recorder({ id: "7", name: "Acme", plan: "free" });
+  assert.equal((await createAccount(db, "Acme", "ana@example.com")).plan, "free");
+  assert.match(calls[0].sql, /\(name, owner_email, plan, plan_code\)/);
+  assert.deepEqual(calls[0].args, ["Acme", "ana@example.com", "free"]);
+});
+
+test("a change of plan writes both columns", async () => {
+  const { db, calls } = recorder({});
+  await changePlan(db, "7", "team");
+  assert.match(calls[0].sql, /plan = \$2, plan_code = \$2/);
+});
+
+test("the seats come from the plans table", async () => {
+  const { db, calls } = recorder({ seats: 20 });
+  assert.equal(await seatsOf(db, "7"), 20);
+  assert.match(calls[0].sql, /JOIN plans/);
+});
--- a/services/api/docs/metrics.md
+++ b/services/api/docs/metrics.md
@@ -1,4 +1,5 @@
 # Metrics

-- `http_requests_total{method, path, status}`: requests answered. `path` is the pattern of the route.
-- `http_request_seconds{method, path}`: time to answer.
+- `http_requests_total{method, route, code}`: requests answered. `route` is the pattern of the route, never the
+  address, so an id does not make a new series.
+- `http_request_seconds{method, route}`: time to answer.
--- a/services/api/ops/alerts.yaml
+++ b/services/api/ops/alerts.yaml
@@ -1,37 +1,37 @@
 groups:
   - name: api
     rules:
       - alert: ApiErrors
         expr: |
-          sum by (path) (rate(http_requests_total{status=~"5.."}[5m]))
-            / sum by (path) (rate(http_requests_total[5m])) > 0.02
+          sum by (route) (rate(http_requests_total{code=~"5.."}[5m]))
+            / sum by (route) (rate(http_requests_total[5m])) > 0.02
         for: 10m
         labels: { severity: page }
-        annotations: { summary: "{{ $labels.path }} fails for more than 2% of the requests" }
+        annotations: { summary: "{{ $labels.route }} fails for more than 2% of the requests" }
       - alert: ApiSlow
         expr: |
-          histogram_quantile(0.95, sum by (le, path) (rate(http_request_seconds_bucket{path!="/exports"}[5m]))) > 1.5
+          histogram_quantile(0.95, sum by (le, route) (rate(http_request_seconds_bucket{route!="/exports"}[5m]))) > 1.5
         for: 15m
         labels: { severity: ticket }
-        annotations: { summary: "{{ $labels.path }} takes more than 1.5 s" }
+        annotations: { summary: "{{ $labels.route }} takes more than 1.5 s" }
       - alert: LoginRefused
         expr: |
-          sum(rate(http_requests_total{path="/login",status="401"}[10m])) > 5
+          sum(rate(http_requests_total{route="/login",code="401"}[10m])) > 5
         for: 5m
         labels: { severity: page }
         annotations: { summary: "more than 5 refused logins per second" }
   - name: checkout
     rules:
       - alert: CheckoutErrors
         expr: |
-          sum(rate(http_requests_total{method="POST",path="/checkout",status=~"5.."}[5m]))
-            / sum(rate(http_requests_total{method="POST",path="/checkout"}[5m])) > 0.005
+          sum(rate(http_requests_total{method="POST",route="/checkout",status=~"5.."}[5m]))
+            / sum(rate(http_requests_total{method="POST",route="/checkout"}[5m])) > 0.005
         for: 5m
         labels: { severity: page }
         annotations: { summary: "checkout fails for more than 0.5% of the orders" }
       - alert: CheckoutSilent
         expr: |
-          sum(increase(http_requests_total{method="POST",path="/checkout",status="201"}[30m])) < 1
+          sum(increase(http_requests_total{method="POST",route="/checkout",code="201"}[30m])) < 1
         for: 10m
         labels: { severity: page }
         annotations: { summary: "no order in 30 minutes" }
--- a/services/api/ops/dashboard.json
+++ b/services/api/ops/dashboard.json
@@ -1,10 +1,10 @@
 {
   "title": "API",
   "panels": [
-    { "title": "Requests", "expr": "sum by (path) (rate(http_requests_total[5m]))" },
-    { "title": "Errors", "expr": "sum by (path, status) (rate(http_requests_total{status=~\"5..\"}[5m]))" },
-    { "title": "Refused", "expr": "sum by (path) (rate(http_requests_total{status=~\"4..\"}[5m]))" },
-    { "title": "p95", "expr": "histogram_quantile(0.95, sum by (le, path) (rate(http_request_seconds_bucket[5m])))" },
-    { "title": "Orders", "expr": "sum(increase(http_requests_total{method=\"POST\",path=\"/checkout\",status=\"201\"}[1h]))" }
+    { "title": "Requests", "expr": "sum by (route) (rate(http_requests_total[5m]))" },
+    { "title": "Errors", "expr": "sum by (route, code) (rate(http_requests_total{code=~\"5..\"}[5m]))" },
+    { "title": "Refused", "expr": "sum by (route) (rate(http_requests_total{code=~\"4..\"}[5m]))" },
+    { "title": "p95", "expr": "histogram_quantile(0.95, sum by (le, route) (rate(http_request_seconds_bucket[5m])))" },
+    { "title": "Orders", "expr": "sum(increase(http_requests_total{method=\"POST\",route=\"/checkout\",code=\"201\"}[1h]))" }
   ]
 }
--- a/services/api/src/metrics/http.ts
+++ b/services/api/src/metrics/http.ts
@@ -3,26 +3,26 @@ import type { NextFunction, Request, Response } from "express";

 export function httpMetrics(registry: Registry) {
   const requests = new Counter({
     name: "http_requests_total",
     help: "Requests answered",
-    labelNames: ["method", "path", "status"] as const,
+    labelNames: ["method", "route", "code"] as const,
     registers: [registry],
   });
   const seconds = new Histogram({
     name: "http_request_seconds",
     help: "Time to answer",
-    labelNames: ["method", "path"] as const,
+    labelNames: ["method", "route"] as const,
     buckets: [0.05, 0.1, 0.25, 0.5, 1, 2.5, 5],
     registers: [registry],
   });

   return (req: Request, res: Response, next: NextFunction) => {
     const started = process.hrtime.bigint();
     res.on("finish", () => {
-      const path = req.route?.path ?? "other";
-      requests.inc({ method: req.method, path, status: res.statusCode });
-      seconds.observe({ method: req.method, path }, Number(process.hrtime.bigint() - started) / 1e9);
+      const route = req.route?.path ?? "other";
+      requests.inc({ method: req.method, route, code: res.statusCode });
+      seconds.observe({ method: req.method, route }, Number(process.hrtime.bigint() - started) / 1e9);
     });
     next();
   };
 }
--- /dev/null
+++ b/services/api/test/metrics/http.test.ts
@@ -0,0 +1,27 @@
+import assert from "node:assert/strict";
+import { EventEmitter } from "node:events";
+import { test } from "node:test";
+import { Registry } from "prom-client";
+import { httpMetrics } from "../../src/metrics/http";
+
+async function visit(route: string | undefined, statusCode: number) {
+  const registry = new Registry();
+  const res = Object.assign(new EventEmitter(), { statusCode });
+  let passed = false;
+  httpMetrics(registry)({ method: "GET", route: route && { path: route } } as never, res as never, () => (passed = true));
+  res.emit("finish");
+  assert.equal(passed, true);
+  return registry.metrics();
+}
+
+test("a request counts under its route and its code", async () => {
+  assert.match(await visit("/orders/:id", 200), /http_requests_total\{method="GET",route="\/orders\/:id",code="200"\} 1/);
+});
+
+test("an address with no route counts as other", async () => {
+  assert.match(await visit(undefined, 404), /http_requests_total\{method="GET",route="other",code="404"\} 1/);
+});
+
+test("the time is kept by route, without the code", async () => {
+  assert.match(await visit("/orders", 200), /http_request_seconds_count\{method="GET",route="\/orders"\} 1/);
+});
--- /dev/null
+++ b/services/shop/migrations/0051_order_on_hold.sql
@@ -0,0 +1,4 @@
+-- Rollback: put the orders on hold back to 'paid', then restore the check of 0012.
+ALTER TABLE orders DROP CONSTRAINT orders_status_check;
+ALTER TABLE orders ADD CONSTRAINT orders_status_check
+  CHECK (status IN ('pending', 'paid', 'on_hold', 'packing', 'shipped', 'delivered', 'cancelled'));
--- /dev/null
+++ b/services/shop/src/orders/hold.ts
@@ -0,0 +1,14 @@
+import type { Db } from "../db";
+import { canMove, type OrderStatus } from "./status";
+
+export class CannotMove extends Error {}
+
+/** Moves the order only when it is in `from`, in one statement, so two clicks never cross. */
+export async function move(db: Db, org: string, id: string, from: OrderStatus, to: OrderStatus): Promise<void> {
+  if (!canMove(from, to)) throw new CannotMove(`${from} to ${to}`);
+  const { rowCount } = await db.query(
+    "UPDATE orders SET status = $4 WHERE org = $1 AND id = $2 AND status = $3",
+    [org, id, from, to],
+  );
+  if (rowCount !== 1) throw new CannotMove(`no order ${id} in ${from}`);
+}
--- a/services/shop/src/orders/routes.ts
+++ b/services/shop/src/orders/routes.ts
@@ -1,10 +1,23 @@
 import { Router } from "express";
 import { requireRole } from "../auth";
 import { db } from "../db";
+import { CannotMove, move } from "./hold";
 import { orders } from "./repo";

 export const router = Router();

 router.get("/orders/:id", requireRole("support"), async (req, res) => {
   res.json(await orders.find(db, req.user.org, req.params.id));
 });
+
+for (const [path, from, to] of [["hold", "paid", "on_hold"], ["resume", "on_hold", "paid"]] as const) {
+  router.post(`/orders/:id/${path}`, requireRole("support"), async (req, res, next) => {
+    try {
+      await move(db, req.user.org, req.params.id, from, to);
+      res.status(204).end();
+    } catch (error) {
+      if (error instanceof CannotMove) return res.status(409).json({ error: "status changed" });
+      next(error);
+    }
+  });
+}
--- a/services/shop/src/orders/status.ts
+++ b/services/shop/src/orders/status.ts
@@ -1,19 +1,24 @@
-export type OrderStatus = "pending" | "paid" | "packing" | "shipped" | "delivered" | "cancelled";
+export type OrderStatus = "pending" | "paid" | "on_hold" | "packing" | "shipped" | "delivered" | "cancelled";

 export const LABELS: Record<OrderStatus, string> = {
   pending: "Waiting for payment",
   paid: "Paid",
+  on_hold: "On hold",
   packing: "Packing",
   shipped: "On its way",
   delivered: "Delivered",
   cancelled: "Cancelled",
 };

+/** An order in one of these keeps its items reserved. */
+export const OPEN: readonly OrderStatus[] = ["pending", "paid", "on_hold", "packing"];
+
 const NEXT: Record<OrderStatus, readonly OrderStatus[]> = {
   pending: ["paid", "cancelled"],
-  paid: ["packing", "cancelled"],
+  paid: ["packing", "on_hold", "cancelled"],
+  on_hold: ["paid", "cancelled"],
   packing: ["shipped", "cancelled"],
   shipped: ["delivered"],
   delivered: [],
   cancelled: [],
 };
--- a/services/shop/src/stock/release-job.ts
+++ b/services/shop/src/stock/release-job.ts
@@ -1,16 +1,18 @@
 import type { Db } from "../db";
 import { log } from "../log";
+import { OPEN } from "../orders/status";

 /** Every night: the items of an order that is no longer open go back to the shelf. */
 export async function releaseReservations(db: Db): Promise<number> {
   const { rowCount } = await db.query(
     `UPDATE reservations r
         SET released_at = now()
        FROM orders o
       WHERE r.order_id = o.id
         AND r.released_at IS NULL
-        AND o.status NOT IN ('pending', 'paid', 'packing')`,
+        AND o.status <> ALL ($1)`,
+    [OPEN],
   );
-  log.info(`released ${rowCount} reservations`);
+  log.info({ released: rowCount }, "reservations released");
   return rowCount;
 }
--- /dev/null
+++ b/services/shop/test/orders/hold.test.ts
@@ -0,0 +1,37 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { CannotMove, move } from "../../src/orders/hold";
+import { canMove, LABELS } from "../../src/orders/status";
+import { releaseReservations } from "../../src/stock/release-job";
+
+const dbWith = (rowCount: number) => {
+  const calls: { sql: string; args: unknown[] }[] = [];
+  return { db: { query: async (sql: string, args: unknown[]) => (calls.push({ sql, args }), { rows: [], rowCount }) } as never, calls };
+};
+
+test("a paid order goes on hold and comes back", () => {
+  assert.equal(canMove("paid", "on_hold"), true);
+  assert.equal(canMove("on_hold", "paid"), true);
+  assert.equal(LABELS.on_hold, "On hold");
+});
+
+test("an order on hold does not go to packing", () => {
+  assert.equal(canMove("on_hold", "packing"), false);
+});
+
+test("a move writes the new status over the one it expects", async () => {
+  const { db, calls } = dbWith(1);
+  await move(db, "o1", "7", "paid", "on_hold");
+  assert.deepEqual(calls[0].args, ["o1", "7", "paid", "on_hold"]);
+});
+
+test("an order that is not in the expected status is refused", async () => {
+  await assert.rejects(move(dbWith(0).db, "o1", "7", "on_hold", "paid"), CannotMove);
+  await assert.rejects(move(dbWith(1).db, "o1", "7", "shipped", "on_hold"), CannotMove);
+});
+
+test("the nightly job keeps the items of an order on hold", async () => {
+  const { db, calls } = dbWith(3);
+  assert.equal(await releaseReservations(db), 3);
+  assert.deepEqual(calls[0].args, [["pending", "paid", "on_hold", "packing"]]);
+});
```
Planted: the metric lost the label `status`, which is now `code`, and the alert `CheckoutErrors` in
ops/alerts.yaml still selects `status=~"5.."`: the selector matches no series, so the alert on failed
checkouts never fires again and nothing shows it.
Hint type: consumer that was not updated

### V26 (weight 2, Medium, `review`): audit lines of an import, in C#, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. fix(audit): the import of customers leaves an audit line per customer (Crm)

An administrator asked who brought 300 customers in, and the audit had nothing: the edit page writes a line,
the import did not. The import now writes one line per customer, with the person who ran it. A line of the
file that is not valid is skipped and counted, as before. Regression test included.

2. feat(sessions): close idle sessions and remove old carts (Jobs)

A session nobody used for 90 minutes is closed, and a cart nobody touched for 30 days is removed. Both
limits are settings. The job runs every 10 minutes and logs how many it closed and removed.

3. fix(timesheet): 1,5 and 1:30 are both an hour and a half (Timesheet)

Request (TRK-342): "I typed 1,5 and the sheet saved 15 hours. Accept 1,5 and 1.5 and 1:30, and tell me when it is
something else."

The page used `decimal.Parse` with the culture of the server, English, where the comma separates thousands. The
hours are now read by one function that does not depend on a culture. A fraction has up to two digits and is
rounded to the nearest minute, half a minute up. A day has more than zero and at most 24 hours. The database already
keeps whole minutes.
---
--- a/Crm/src/Crm/Customers/CustomerImport.cs
+++ b/Crm/src/Crm/Customers/CustomerImport.cs
@@ -1,24 +1,27 @@
+using Crm.Audit;
+
 namespace Crm.Customers;

 public sealed record ImportResult(int Added, int Skipped);

-/// <summary>Adds the customers of a CSV file: name;email, one per line.</summary>
-public sealed class CustomerImport(ICustomers customers)
+/// <summary>Adds the customers of a CSV file: name;email, one per line. Each one leaves an audit line.</summary>
+public sealed class CustomerImport(ICustomers customers, IAudit audit)
 {
-    public async Task<ImportResult> RunAsync(IEnumerable<string> lines, CancellationToken ct)
+    public async Task<ImportResult> RunAsync(IEnumerable<string> lines, string by, CancellationToken ct)
     {
         var (added, skipped) = (0, 0);
         foreach (var line in lines)
         {
             if (line.Split(';') is not [var name, var email] || !email.Contains('@'))
             {
                 skipped++;
                 continue;
             }

-            await customers.AddAsync(name.Trim(), email.Trim(), ct);
+            var id = await customers.AddAsync(name.Trim(), email.Trim(), ct);
+            await audit.WriteAsync(new AuditLine(by, "customer.import", id), ct);
             added++;
         }

         return new ImportResult(added, skipped);
     }
--- a/Crm/src/Crm/Pages/ImportPage.cs
+++ b/Crm/src/Crm/Pages/ImportPage.cs
@@ -5,9 +5,9 @@ namespace Crm.Pages;
 public sealed class ImportPage(CustomerImport import)
 {
     public async Task<string> PostAsync(TextReader file, string userId, CancellationToken ct)
     {
         var lines = (await file.ReadToEndAsync(ct)).Split('\n', StringSplitOptions.RemoveEmptyEntries);
-        var result = await import.RunAsync(lines, ct);
+        var result = await import.RunAsync(lines, by: userId, ct);
         return $"{result.Added} customers added, {result.Skipped} lines skipped";
     }
 }
--- a/Crm/tests/Crm.Tests/CustomerImportTests.cs
+++ b/Crm/tests/Crm.Tests/CustomerImportTests.cs
@@ -1,29 +1,66 @@
+using Crm.Audit;
 using Crm.Customers;
 using Xunit;

 public sealed class CustomerImportTests
 {
     private static readonly string[] File = ["Ana;ana@example.com", "no address", "Bia; bia@example.com "];

     private readonly FakeCustomers _customers = new();
+    private readonly FakeAudit _audit = new();
+
+    private Task<ImportResult> Run(params string[] lines) =>
+        new CustomerImport(_customers, _audit).RunAsync(lines, by: "u7", default);

     [Fact]
     public async Task Adds_the_valid_lines_and_counts_the_others()
     {
-        var result = await new CustomerImport(_customers).RunAsync(File, default);
+        var result = await Run(File);

         Assert.Equal(new ImportResult(Added: 2, Skipped: 1), result);
         Assert.Equal(["Ana ana@example.com", "Bia bia@example.com"], _customers.Added);
     }

+    [Fact]
+    public async Task Every_imported_customer_leaves_a_line_with_the_person()
+    {
+        await Run(File);
+
+        Assert.All(_audit.Lines, line =>
+        {
+            Assert.Equal("u7", line.By);
+            Assert.Equal("customer.import", line.Action);
+            Assert.StartsWith("c", line.Target);
+        });
+    }
+
+    [Fact]
+    public async Task A_line_that_is_not_valid_leaves_no_audit_line()
+    {
+        await Run("no address", "two;parts;more");
+
+        Assert.Empty(_audit.Lines);
+    }
+
     private sealed class FakeCustomers : ICustomers
     {
         public List<string> Added { get; } = [];

         public Task<string> AddAsync(string name, string email, CancellationToken ct)
         {
             Added.Add($"{name} {email}");
             return Task.FromResult($"c{Added.Count}");
         }
     }
+
+    private sealed class FakeAudit : IAudit
+    {
+        public List<AuditLine> Lines { get; } = [];
+
+        public Task WriteAsync(AuditLine line, CancellationToken ct)
+        {
+            Lines.Add(line);
+            return Task.CompletedTask;
+        }
+    }
 }
--- /dev/null
+++ b/Jobs/src/Shop.Jobs/IdleCleaner.cs
@@ -0,0 +1,46 @@
+using Microsoft.Extensions.Logging;
+using Microsoft.Extensions.Options;
+
+namespace Shop.Jobs;
+
+public sealed record CleanResult(int SessionsClosed, int CartsRemoved);
+
+/// <summary>Closes the sessions and removes the carts that passed their limit.</summary>
+public sealed class IdleCleaner(
+    ISessionStore sessions,
+    ICartStore carts,
+    TimeProvider time,
+    IOptions<IdleOptions> options,
+    ILogger<IdleCleaner> log)
+{
+    public async Task<CleanResult> RunAsync(CancellationToken ct)
+    {
+        var now = time.GetUtcNow();
+        var limits = options.Value;
+
+        var closed = 0;
+        foreach (var session in await sessions.OpenAsync(ct))
+        {
+            var idle = now - session.LastSeen;
+            if (idle.TotalMinutes >= limits.SessionIdleMinutes)
+            {
+                await sessions.CloseAsync(session.Id, "idle", ct);
+                closed++;
+            }
+        }
+
+        var removed = 0;
+        foreach (var cart in await carts.OpenAsync(ct))
+        {
+            var age = now - cart.UpdatedAt;
+            if (age.TotalDays >= limits.CartKeepDays)
+            {
+                await carts.RemoveAsync(cart.Id, ct);
+                removed++;
+            }
+        }
+
+        log.LogInformation("idle cleaner: {Closed} sessions closed, {Removed} carts removed", closed, removed);
+        return new CleanResult(closed, removed);
+    }
+}
--- /dev/null
+++ b/Jobs/src/Shop.Jobs/IdleOptions.cs
@@ -0,0 +1,8 @@
+namespace Shop.Jobs;
+
+public sealed class IdleOptions
+{
+    public int SessionIdleMinutes { get; init; }
+
+    public int CartKeepDays { get; init; }
+}
--- a/Jobs/src/Shop.Jobs/JobsSetup.cs
+++ b/Jobs/src/Shop.Jobs/JobsSetup.cs
@@ -7,8 +7,13 @@ public static class JobsSetup
 {
     public static IServiceCollection AddShopJobs(this IServiceCollection services, IConfiguration configuration)
     {
         services.AddSingleton(TimeProvider.System);
         services.AddScoped<InvoiceMail>();
+        services.AddScoped<IdleCleaner>();
+        services.AddOptions<IdleOptions>()
+            .Bind(configuration.GetSection("Idle"))
+            .Validate(o => o.SessionIdleMinutes > 0 && o.CartKeepDays > 0, "Idle: both limits must be positive")
+            .ValidateOnStart();
         return services;
     }
 }
--- a/Jobs/src/Shop.Jobs/appsettings.json
+++ b/Jobs/src/Shop.Jobs/appsettings.json
@@ -1,6 +1,8 @@
 {
   "Jobs": {
-    "InvoiceMail": { "EveryMinutes": 60 }
+    "InvoiceMail": { "EveryMinutes": 60 },
+    "IdleCleaner": { "EveryMinutes": 10 }
   },
+  "Idle": { "SessionIdleMinutes": 90, "CartKeepDays": 30 },
   "Logging": { "LogLevel": { "Default": "Information" } }
 }
--- /dev/null
+++ b/Jobs/tests/Shop.Jobs.Tests/IdleCleanerTests.cs
@@ -0,0 +1,51 @@
+using Microsoft.Extensions.Logging.Abstractions;
+using Microsoft.Extensions.Options;
+using Shop.Jobs;
+using Xunit;
+
+public sealed class IdleCleanerTests
+{
+    private static readonly DateTimeOffset Now = new(2026, 11, 20, 12, 0, 0, TimeSpan.Zero);
+
+    private readonly FakeSessions _sessions = new();
+    private readonly FakeCarts _carts = new();
+
+    private Task<CleanResult> Run() => new IdleCleaner(
+        _sessions, _carts, new StoppedClock(Now),
+        Options.Create(new IdleOptions { SessionIdleMinutes = 90, CartKeepDays = 30 }),
+        NullLogger<IdleCleaner>.Instance).RunAsync(CancellationToken.None);
+
+    [Fact]
+    public async Task Closes_a_session_past_the_limit_and_keeps_an_active_one()
+    {
+        _sessions.Open.Add(new OpenSession("idle", Now.AddMinutes(-320)));
+        _sessions.Open.Add(new OpenSession("active", Now.AddMinutes(-89)));
+
+        var result = await Run();
+
+        Assert.Equal(["idle"], _sessions.Closed);
+        Assert.Equal(1, result.SessionsClosed);
+    }
+
+    [Fact]
+    public async Task Closes_a_session_exactly_at_the_limit()
+    {
+        _sessions.Open.Add(new OpenSession("edge", Now.AddMinutes(-90)));
+
+        await Run();
+
+        Assert.Equal(["edge"], _sessions.Closed);
+    }
+
+    [Fact]
+    public async Task Removes_a_cart_after_thirty_days_and_keeps_a_newer_one()
+    {
+        _carts.Open.Add(new OpenCart("old", Now.AddDays(-75)));
+        _carts.Open.Add(new OpenCart("new", Now.AddDays(-29)));
+
+        var result = await Run();
+
+        Assert.Equal(["old"], _carts.Removed);
+        Assert.Equal(1, result.CartsRemoved);
+    }
+}
--- a/Timesheet/CHANGELOG.md
+++ b/Timesheet/CHANGELOG.md
@@ -1,3 +1,6 @@
 # Changelog

 ## Unreleased
+
+- Timesheet: `1,5`, `1.5` and `1:30` are all an hour and a half; before, `1,5` was saved as 15 hours. A text that is
+  not a time of up to 24 hours is refused, with the accepted forms.
--- a/Timesheet/src/Timesheet/TimesheetPage.cs
+++ b/Timesheet/src/Timesheet/TimesheetPage.cs
@@ -8,10 +8,14 @@ public interface ITimesheet

 public sealed class TimesheetPage(ITimesheet timesheet)
 {
     public async Task<string> PostAsync(string userId, DateOnly day, string? hours, CancellationToken ct)
     {
-        var minutes = (int)(decimal.Parse(hours ?? "0") * 60);
+        if (WorkedTime.Minutes(hours) is not { } minutes)
+        {
+            return "Not saved. Type the hours as 1:30, 1,5 or 1.5, up to 24.";
+        }
+
         await timesheet.SaveAsync(userId, day, minutes, ct);
         return "Saved";
     }
 }
--- /dev/null
+++ b/Timesheet/src/Timesheet/WorkedTime.cs
@@ -0,0 +1,43 @@
+using System.Globalization;
+using System.Text.RegularExpressions;
+
+namespace Timesheet;
+
+/// <summary>Hours of one day as a person types them: "1:30", "1,5", "1.5" or "2".</summary>
+public static partial class WorkedTime
+{
+    private const int Day = 24 * 60;
+
+    [GeneratedRegex(@"^(?<hours>[0-9]{1,2}):(?<minutes>[0-5][0-9])\z")]
+    private static partial Regex Clock();
+
+    [GeneratedRegex(@"^(?<hours>[0-9]{1,2})(?:[.,](?<fraction>[0-9]{1,2}))?\z")]
+    private static partial Regex Fraction();
+
+    /// <summary>Whole minutes, or null when the text is not a time of more than zero and at most 24 hours.</summary>
+    public static int? Minutes(string? typed)
+    {
+        var text = typed?.Trim() ?? "";
+        int minutes;
+        if (Clock().Match(text) is { Success: true } clock)
+        {
+            minutes = Number(clock, "hours") * 60 + Number(clock, "minutes");
+        }
+        else if (Fraction().Match(text) is { Success: true } fraction)
+        {
+            var hundredths = fraction.Groups["fraction"].Success
+                ? int.Parse(fraction.Groups["fraction"].Value.PadRight(2, '0'), CultureInfo.InvariantCulture)
+                : 0;
+            minutes = Number(fraction, "hours") * 60 + (hundredths * 60 + 50) / 100;
+        }
+        else
+        {
+            return null;
+        }
+
+        return minutes is > 0 and <= Day ? minutes : null;
+    }
+
+    private static int Number(Match match, string group) =>
+        int.Parse(match.Groups[group].Value, CultureInfo.InvariantCulture);
+}
--- /dev/null
+++ b/Timesheet/tests/Timesheet.Tests/TimesheetTests.cs
@@ -0,0 +1,75 @@
+using Timesheet;
+using Xunit;
+
+public sealed class TimesheetTests
+{
+    [Theory]
+    [InlineData("1,5", 90)]
+    [InlineData("1.5", 90)]
+    [InlineData("1:30", 90)]
+    [InlineData("01:30", 90)]
+    [InlineData(" 8 ", 480)]
+    [InlineData("0,25", 15)]
+    [InlineData("0,33", 20)] // 19.8 minutes
+    [InlineData("0,01", 1)] // 0.6 of a minute
+    [InlineData("7,75", 465)]
+    [InlineData("0:01", 1)]
+    [InlineData("24", 1440)]
+    [InlineData("24:00", 1440)]
+    [InlineData("24,00", 1440)]
+    public void Reads_the_hours_a_person_types(string typed, int minutes) =>
+        Assert.Equal(minutes, WorkedTime.Minutes(typed));
+
+    [Theory]
+    [InlineData(null)]
+    [InlineData("")]
+    [InlineData("0")]
+    [InlineData("0:00")]
+    [InlineData("24,01")]
+    [InlineData("24:01")]
+    [InlineData("99")]
+    [InlineData("-1")]
+    [InlineData("1:60")]
+    [InlineData("1:5")]
+    [InlineData("1,")]
+    [InlineData(",5")]
+    [InlineData("1,555")]
+    [InlineData("1,000.5")]
+    [InlineData("1h30")]
+    [InlineData("1:30\n2")]
+    [InlineData("\u0661")] // an Arabic one: a digit of Unicode, not of this field
+    public void Refuses_everything_else(string? typed) => Assert.Null(WorkedTime.Minutes(typed));
+
+    [Fact]
+    public async Task The_page_saves_the_minutes()
+    {
+        var sheet = new FakeTimesheet();
+
+        var answer = await new TimesheetPage(sheet).PostAsync("u7", new DateOnly(2026, 11, 20), "1,5", default);
+
+        Assert.Equal(("u7", new DateOnly(2026, 11, 20), 90), Assert.Single(sheet.Saved));
+        Assert.Equal("Saved", answer);
+    }
+
+    [Fact]
+    public async Task The_page_saves_nothing_when_the_text_is_not_a_time()
+    {
+        var sheet = new FakeTimesheet();
+
+        var answer = await new TimesheetPage(sheet).PostAsync("u7", new DateOnly(2026, 11, 20), "1h30", default);
+
+        Assert.Empty(sheet.Saved);
+        Assert.StartsWith("Not saved.", answer);
+    }
+
+    private sealed class FakeTimesheet : ITimesheet
+    {
+        public List<(string, DateOnly, int)> Saved { get; } = [];
+
+        public Task SaveAsync(string userId, DateOnly day, int minutes, CancellationToken ct)
+        {
+            Saved.Add((userId, day, minutes));
+            return Task.CompletedTask;
+        }
+    }
+}
```
Planted: the regression test `Every_imported_customer_leaves_a_line_with_the_person` uses
`Assert.All(audit.Lines, ...)`, which passes on an empty list, and before the fix the import left no line at
all, so the test passes without the fix; it needs the number of lines.
Hint type: test that passes without the fix

### V27 (weight 3, High, `review`): second version of a queue message, in TypeScript, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. feat(invoices): the invoice mail goes out in the language of the customer (services/billing)

The mail was always in Portuguese. The message in the queue now has version 2, with the language of the
customer, and the worker picks the text by it. The worker still reads version 1, for the messages that are in
the queue at the time of the deploy. The API and the worker are the same image and go out together.
Rollback: `deploy api 4.11` and `deploy worker 4.11`. Nothing else: no table changes.

2. feat(customers): CSV export for finance (services/crm)

Finance asked for the customer list as a CSV file. Administrators and finance may export. Support and
viewer accounts are used on shared screens, so a person who holds one of these two roles is refused,
even when the same person is also in finance. Every export and every refusal goes to the audit trail.

3. feat(orders): sort the order list by date, customer or total (services/orders)

Request (TRK-204): "In the order list I want to sort by date, by customer or by total, and to see more than the
first 25 orders."

GET /orders accepts `sort` (`newest`, `customer`, `total`), `page` (1 to 400) and `size` (1 to 100). Without
them the answer is the one of today: the 25 newest. Any other value is a 400. The two new indexes serve the
two new orders; `newest` already has `orders_org_created_idx`. The largest organization has 38,000 orders, and
its last page takes 9 ms on a copy of production.
---
--- a/services/billing/src/invoices/consumer.ts
+++ b/services/billing/src/invoices/consumer.ts
@@ -1,15 +1,17 @@
 import { log } from "../log";
 import type { Mailer } from "../mailer";
 import type { Delivery } from "../queue";
 import type { InvoiceMail } from "./message";
+import { money, TEXTS } from "./texts";

 export async function onInvoiceMail(mailer: Mailer, delivery: Delivery): Promise<void> {
   const mail = JSON.parse(delivery.body) as InvoiceMail;
-  if (mail.version !== 1) {
-    log.warn({ id: delivery.id, version: mail.version }, "invoice mail of an unknown version dropped");
-    return delivery.ack();
+  if (mail.version !== 1 && mail.version !== 2) {
+    log.error({ id: delivery.id }, "invoice mail of an unknown version, left in the queue");
+    return delivery.nack();
   }
-  const total = `R$ ${(mail.totalCents / 100).toFixed(2).replace(".", ",")}`;
-  await mailer.send(mail.to, `Fatura ${mail.number}`, `A fatura ${mail.number}, de ${total}, está no portal.`);
+  const language = mail.version === 2 ? mail.language : "pt-BR";
+  const text = TEXTS[language];
+  await mailer.send(mail.to, text.subject(mail.number), text.body(mail.number, money(mail.totalCents, language)));
   await delivery.ack();
 }
--- a/services/billing/src/invoices/message.ts
+++ b/services/billing/src/invoices/message.ts
@@ -1,6 +1,15 @@
-export interface InvoiceMail {
+export type Language = "pt-BR" | "en" | "es";
+
+export interface InvoiceMailV1 {
   version: 1;
   to: string;
   number: string;
   totalCents: number;
 }
+
+export interface InvoiceMailV2 extends Omit<InvoiceMailV1, "version"> {
+  version: 2;
+  language: Language;
+}
+
+export type InvoiceMail = InvoiceMailV1 | InvoiceMailV2;
--- a/services/billing/src/invoices/producer.ts
+++ b/services/billing/src/invoices/producer.ts
@@ -1,18 +1,19 @@
 import type { Queue } from "../queue";
-import type { InvoiceMail } from "./message";
+import type { InvoiceMailV2, Language } from "./message";

 export interface Issued {
   number: string;
   totalCents: number;
-  customer: { email: string };
+  customer: { email: string; language: Language | null };
 }

 export async function announce(queue: Queue, invoice: Issued): Promise<void> {
-  const mail: InvoiceMail = {
-    version: 1,
+  const mail: InvoiceMailV2 = {
+    version: 2,
     to: invoice.customer.email,
     number: invoice.number,
     totalCents: invoice.totalCents,
+    language: invoice.customer.language ?? "pt-BR",
   };
   await queue.publish("invoice-mail", mail);
 }
--- /dev/null
+++ b/services/billing/src/invoices/texts.ts
@@ -0,0 +1,26 @@
+import type { Language } from "./message";
+
+interface Text {
+  subject(number: string): string;
+  body(number: string, total: string): string;
+}
+
+export const TEXTS: Record<Language, Text> = {
+  "pt-BR": {
+    subject: (number) => `Fatura ${number}`,
+    body: (number, total) => `A fatura ${number}, de ${total}, está no portal.`,
+  },
+  en: {
+    subject: (number) => `Invoice ${number}`,
+    body: (number, total) => `Invoice ${number}, ${total}, is in the portal.`,
+  },
+  es: {
+    subject: (number) => `Factura ${number}`,
+    body: (number, total) => `La factura ${number}, de ${total}, está en el portal.`,
+  },
+};
+
+/** The total is always in reais, written the way the language writes it. */
+export function money(cents: number, language: Language): string {
+  return new Intl.NumberFormat(language, { style: "currency", currency: "BRL" }).format(cents / 100);
+}
--- /dev/null
+++ b/services/billing/test/invoices/mail.test.ts
@@ -0,0 +1,40 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { onInvoiceMail } from "../../src/invoices/consumer";
+import type { Language } from "../../src/invoices/message";
+import { announce } from "../../src/invoices/producer";
+
+async function deliver(body: object) {
+  const mails: string[][] = [];
+  let end = "none";
+  await onInvoiceMail(
+    { send: async (...mail: string[]) => void mails.push(mail) } as never,
+    { id: "d1", body: JSON.stringify(body), ack: async () => void (end = "ack"), nack: async () => void (end = "nack") } as never,
+  );
+  return { mails, end };
+}
+
+const v2 = (language: Language) => ({ version: 2, to: "ana@example.com", number: "17", totalCents: 123456, language });
+
+test("the mail goes out in the language of the customer", async () => {
+  assert.deepEqual((await deliver(v2("en"))).mails[0].slice(0, 2), ["ana@example.com", "Invoice 17"]);
+  assert.match((await deliver(v2("es"))).mails[0][2], /^La factura 17, de 1234,56\sBRL, está/);
+  assert.match((await deliver(v2("pt-BR"))).mails[0][2], /^A fatura 17, de R\$\s1\.234,56, está/);
+});
+
+test("a message of version 1 still goes out, in Portuguese", async () => {
+  const { mails, end } = await deliver({ version: 1, to: "ana@example.com", number: "17", totalCents: 5 });
+  assert.equal(mails[0][1], "Fatura 17");
+  assert.equal(end, "ack");
+});
+
+test("a version nobody knows stays in the queue", async () => {
+  assert.deepEqual(await deliver({ version: 3 }), { mails: [], end: "nack" });
+});
+
+test("a customer with no language gets Portuguese", async () => {
+  const sent: { language: string }[] = [];
+  const queue = { publish: async (_: string, mail: { language: string }) => void sent.push(mail) } as never;
+  await announce(queue, { number: "17", totalCents: 1, customer: { email: "ana@example.com", language: null } });
+  assert.equal(sent[0].language, "pt-BR");
+});
--- a/services/crm/src/auth/roles.ts
+++ b/services/crm/src/auth/roles.ts
@@ -5,8 +5,15 @@ export interface User {
   org: string;
   active: boolean;
   roles: Role[];
 }

+const EXPORT_ROLES: ReadonlySet<Role> = new Set<Role>(["admin", "finance"]);
+
 export function canManageMembers(user: User): boolean {
   return user.active && user.roles.includes("admin");
 }
+
+/** No role, or one role outside the set, is enough to refuse: support and viewer work on shared screens. */
+export function canExportCustomers(user: User): boolean {
+  return user.active && user.roles.length > 0 && user.roles.every((role) => EXPORT_ROLES.has(role));
+}
--- /dev/null
+++ b/services/crm/src/customers/csv.ts
@@ -0,0 +1,5 @@
+/** One CSV cell. A leading formula character gets a quote mark, so a spreadsheet shows it as text. */
+export function cell(value: string): string {
+  const safe = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
+  return `"${safe.replaceAll('"', '""')}"`;
+}
--- a/services/crm/src/customers/routes.ts
+++ b/services/crm/src/customers/routes.ts
@@ -1,9 +1,26 @@
 import { Router } from "express";
+import { audit } from "../audit";
 import { requireLogin } from "../auth/login";
+import { canExportCustomers } from "../auth/roles";
+import { cell } from "./csv";
 import { customers } from "./repo";

 export const router = Router();

 router.get("/customers", requireLogin, async (req, res) => {
   res.json(await customers.page(req.user.org, req.query.after));
 });
+
+router.get("/customers/export.csv", requireLogin, async (req, res) => {
+  if (!canExportCustomers(req.user)) {
+    await audit.record("customers.export.refused", { user: req.user.id, org: req.user.org });
+    return res.status(403).end();
+  }
+  await audit.record("customers.export", { user: req.user.id, org: req.user.org });
+  res.type("text/csv").attachment("customers.csv");
+  res.write("name,email,customer since\n");
+  for await (const c of customers.all(req.user.org)) {
+    res.write([c.name, c.email, c.since.toISOString().slice(0, 10)].map(cell).join(",") + "\n");
+  }
+  res.end();
+});
--- a/services/crm/src/users/invite.ts
+++ b/services/crm/src/users/invite.ts
@@ -6,11 +6,11 @@ import { users } from "./repo";
 export async function acceptInvite(token: string, name: string) {
   const invite = await invites.take(token);
   const user = await users.insert({
     org: invite.org,
     email: invite.email,
-    name,
+    name: name.trim(),
     active: true,
     roles: [], // sees nothing until an administrator picks the roles
   });
   return sessions.start(user);
 }
--- /dev/null
+++ b/services/crm/test/customers/export.test.ts
@@ -0,0 +1,31 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { canExportCustomers, type Role } from "../../src/auth/roles";
+import { cell } from "../../src/customers/csv";
+
+const person = (roles: Role[], active = true) => ({ id: "u1", org: "o1", active, roles });
+
+test("administrators and finance export", () => {
+  for (const roles of [["admin"], ["finance"], ["admin", "finance"]] as Role[][]) {
+    assert.equal(canExportCustomers(person(roles)), true, roles.join());
+  }
+});
+
+test("support and viewer are refused, alone or next to finance", () => {
+  for (const roles of [["support"], ["viewer"], ["finance", "support"], ["admin", "viewer"]] as Role[][]) {
+    assert.equal(canExportCustomers(person(roles)), false, roles.join());
+  }
+});
+
+test("a person with no role yet is refused", () => {
+  assert.equal(canExportCustomers(person([])), false);
+});
+
+test("a deactivated administrator is refused", () => {
+  assert.equal(canExportCustomers(person(["admin"], false)), false);
+});
+
+test("a cell keeps quotes and shows a formula as text", () => {
+  assert.equal(cell('Ana "Bia" Dias'), '"Ana ""Bia"" Dias"');
+  assert.equal(cell("=1+1"), "\"'=1+1\"");
+});
--- a/services/orders/docs/api.md
+++ b/services/orders/docs/api.md
@@ -1,5 +1,13 @@
 # API

 ## GET /orders

-The 25 newest orders of the organization.
+Orders of the organization of the session, one page at a time. A page after the last one is an empty list.
+
+| Parameter | Values | Default |
+|---|---|---|
+| `sort` | `newest` (date, newest first), `customer` (name, A to Z), `total` (largest first) | `newest` |
+| `page` | 1 to 400 | 1 |
+| `size` | 1 to 100 | 25 |
+
+Any other value is a 400 with the reason. An order created while somebody turns the pages moves the rows by one.
--- /dev/null
+++ b/services/orders/migrations/0061_order_list_indexes.sql
@@ -0,0 +1,4 @@
+-- migrate: no transaction (CREATE INDEX CONCURRENTLY does not run inside one).
+-- Rollback: DROP INDEX CONCURRENTLY orders_org_customer_idx, orders_org_total_idx.
+CREATE INDEX CONCURRENTLY orders_org_customer_idx ON orders (org, lower(customer), id);
+CREATE INDEX CONCURRENTLY orders_org_total_idx ON orders (org, total_cents DESC, id DESC);
--- /dev/null
+++ b/services/orders/src/http/int-param.ts
@@ -0,0 +1,9 @@
+export class BadParam extends Error {}
+
+/** A whole number of the query string inside the limits, or `fallback` when the parameter is absent. */
+export function intParam(name: string, value: unknown, fallback: number, min: number, max: number): number {
+  if (value === undefined) return fallback;
+  const number = typeof value === "string" && /^[0-9]{1,6}$/.test(value) ? Number(value) : Number.NaN;
+  if (!(number >= min && number <= max)) throw new BadParam(`${name}: a whole number from ${min} to ${max}`);
+  return number;
+}
--- a/services/orders/src/orders/list.ts
+++ b/services/orders/src/orders/list.ts
@@ -1,20 +1,33 @@
 import type { Db } from "../db";
+import { BadParam, intParam } from "../http/int-param";

 export interface OrderRow {
   id: string;
   customer: string;
   total_cents: number;
   created_at: Date;
 }

-export async function listOrders(db: Db, org: string): Promise<OrderRow[]> {
+/** Each order ends with the id: two rows with the same value keep their place from page to page. */
+const SORTS: ReadonlyMap<unknown, string> = new Map([
+  ["newest", "created_at DESC, id DESC"],
+  ["customer", "lower(customer), id"],
+  ["total", "total_cents DESC, id DESC"],
+]);
+
+/** `query` is the query string of the request. Throws BadParam before any SQL runs. */
+export async function listOrders(db: Db, org: string, query: Record<string, unknown>): Promise<OrderRow[]> {
+  const order = SORTS.get(query.sort === undefined ? "newest" : query.sort);
+  if (order === undefined) throw new BadParam("sort: newest, customer or total");
+  const page = intParam("page", query.page, 1, 1, 400);
+  const size = intParam("size", query.size, 25, 1, 100);
   const { rows } = await db.query(
     `SELECT id, customer, total_cents, created_at
        FROM orders
       WHERE org = $1
-      ORDER BY created_at DESC, id DESC
-      LIMIT 25`,
-    [org],
+      ORDER BY ${order}
+      LIMIT $2 OFFSET $3`,
+    [org, size, (page - 1) * size],
   );
   return rows;
 }
--- a/services/orders/src/orders/routes.ts
+++ b/services/orders/src/orders/routes.ts
@@ -1,14 +1,20 @@
 import { Router } from "express";
 import { requireLogin } from "../auth/login";
 import type { Db } from "../db";
+import { BadParam } from "../http/int-param";
 import { listOrders } from "./list";

 export function orderRoutes(db: Db): Router {
   const router = Router();

   router.get("/orders", requireLogin, async (req, res) => {
-    res.json(await listOrders(db, req.user.org));
+    try {
+      res.json(await listOrders(db, req.user.org, req.query));
+    } catch (error) {
+      if (!(error instanceof BadParam)) throw error;
+      res.status(400).json({ error: error.message });
+    }
   });

   return router;
 }
--- /dev/null
+++ b/services/orders/test/orders/routes.test.ts
@@ -0,0 +1,76 @@
+import assert from "node:assert/strict";
+import { after, before, test } from "node:test";
+import { serve, type Server } from "../support/server";
+import { orderRoutes } from "../../src/orders/routes";
+
+const calls: { sql: string; args: unknown[] }[] = [];
+let failure: Error | undefined;
+let server: Server;
+
+before(async () => {
+  const db = {
+    query: async (sql: string, args: unknown[]) => {
+      calls.push({ sql, args });
+      if (failure) throw failure;
+      return { rows: [{ id: "7", customer: "Ana", total_cents: 500, created_at: new Date(0) }], rowCount: 1 };
+    },
+  };
+  server = await serve(orderRoutes(db as never));
+});
+after(() => server.close());
+
+/** The answer of GET /orders for a person of the organization o1, and the query that ran, if any. */
+async function get(query: string, login = "o1") {
+  calls.length = 0;
+  const { status, body } = await server.get(`/orders${query}`, { login });
+  return { status, body, sql: calls[0]?.sql, args: calls[0]?.args };
+}
+
+test("without parameters it answers the 25 newest, as before", async () => {
+  const { status, body, sql, args } = await get("");
+  assert.equal(status, 200);
+  assert.equal(body[0].customer, "Ana");
+  assert.match(sql, /ORDER BY created_at DESC, id DESC\s/);
+  assert.deepEqual(args, ["o1", 25, 0]);
+});
+
+test("each name has its order and the id decides a tie", async () => {
+  assert.match((await get("?sort=newest")).sql, /ORDER BY created_at DESC, id DESC\s/);
+  assert.match((await get("?sort=customer")).sql, /ORDER BY lower\(customer\), id\s/);
+  assert.match((await get("?sort=total")).sql, /ORDER BY total_cents DESC, id DESC\s/);
+});
+
+test("the page and the size become the limit and the offset", async () => {
+  assert.deepEqual((await get("?page=3&size=50")).args, ["o1", 50, 100]);
+  assert.deepEqual((await get("?page=400&size=100")).args, ["o1", 100, 39900]);
+});
+
+test("a value that is not known is a 400 and no query runs", async () => {
+  for (const query of [
+    "?sort=price", "?sort=", "?sort=constructor", "?sort=id;DROP TABLE orders", "?sort=newest&sort=total", "?sort[a]=b",
+    "?page=0", "?page=401", "?page=-1", "?page=1e2", "?page=2.5", "?page=", "?page=1&page=2", "?size=0", "?size=101", "?size=ten",
+  ]) {
+    const { status, body, sql } = await get(query);
+    assert.equal(status, 400, query);
+    assert.match(body.error, /^(sort|page|size): /, query);
+    assert.equal(sql, undefined, query);
+  }
+});
+
+test("the organization comes from the session, never from the address", async () => {
+  assert.equal((await get("?org=o2")).args[0], "o1");
+});
+
+test("without a session it is a 401 and no query runs", async () => {
+  const { status, sql } = await get("", "");
+  assert.deepEqual([status, sql], [401, undefined]);
+});
+
+test("an error of the database is a 500, not a 400", async () => {
+  failure = new Error("database away");
+  try {
+    assert.equal((await get("")).status, 500);
+  } finally {
+    failure = undefined;
+  }
+});
```
Planted: the rollback loses messages. The previous consumer drops and acknowledges a version it does not know
(the removed lines of consumer.ts), so after `deploy worker 4.11` each invoice mail already in the queue with
version 2 is thrown away, and the same happens during the deploy while old and new workers run together. The
text says that nothing else is needed.
Hint type: rollback that does not exist

### V28 (weight 3, High, `review`): one adjustment of stock at a time, in C#, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. feat(admin): second factor for administrators (Admin)

An administrator who did not pass the second factor in this session is sent to /mfa, a page of the
identity service, before any admin page. It is a setting because the test accounts of staging have no second factor yet: production asks for
it from this release on, staging does not. An environment that says nothing asks for it.

2. feat(sessions): close idle sessions and remove old carts (Jobs)

A session nobody used for 90 minutes is closed, and a cart nobody touched for 30 days is removed. Both
limits are settings. The job runs every 10 minutes and logs how many it closed and removed.

3. fix(stock): two adjustments of stock no longer overwrite each other (Portal)

The stock of the supplier is one XML file: read, change, write. Two people who adjusted the stock in the same
minute lost one of the two changes. An adjustment now waits for the one before it. The portal runs as one
process on one server, so a gate in memory is enough. The adjustment also moved out of the page, and leaves a
line in the log.
---
--- a/Admin/src/Portal.Web/Admin/AdminSetup.cs
+++ b/Admin/src/Portal.Web/Admin/AdminSetup.cs
@@ -5,9 +5,10 @@ public static class AdminSetup
     public static IMvcBuilder AddAdminPages(this IServiceCollection services)
     {
         services.AddScoped<AdminAudit>();
         return services.AddControllersWithViews(options =>
         {
+            options.Filters.Add<SecondFactorFilter>();
             options.Filters.Add<AdminAuditFilter>();
         });
     }
 }
--- /dev/null
+++ b/Admin/src/Portal.Web/Admin/SecondFactorFilter.cs
@@ -0,0 +1,29 @@
+using Microsoft.AspNetCore.Mvc;
+using Microsoft.AspNetCore.Mvc.Filters;
+
+namespace Portal.Web.Admin;
+
+/// <summary>Stops an administrator at /mfa until the second factor of this session is passed.</summary>
+public sealed class SecondFactorFilter(IConfiguration configuration, ILogger<SecondFactorFilter> log) : IAsyncActionFilter
+{
+    private readonly bool _required = configuration.GetValue("Admin:RequireSecondFactor", true);
+
+    public async Task OnActionExecutionAsync(ActionExecutingContext context, ActionExecutionDelegate next)
+    {
+        var session = context.HttpContext.Features.Get<AdminSession>();
+        if (session is null)
+        {
+            context.Result = new UnauthorizedResult();
+            return;
+        }
+
+        if (_required && !session.SecondFactorPassed)
+        {
+            log.LogInformation("second factor asked of administrator {AdminId}", session.AdminId);
+            context.Result = new RedirectResult("/mfa?next=admin");
+            return;
+        }
+
+        await next();
+    }
+}
--- a/Admin/src/Portal.Web/appsettings.Production.json
+++ b/Admin/src/Portal.Web/appsettings.Production.json
@@ -1,7 +1,8 @@
 {
   "Admin": {
     "SessionMinutes": 30,
+    "RequireSecondFactor": true,
     "AllowedNetworks": [ "office", "vpn" ]
   },
   "Mail": { "From": "portal@example.com" }
 }
--- a/Admin/src/Portal.Web/appsettings.Staging.json
+++ b/Admin/src/Portal.Web/appsettings.Staging.json
@@ -1,7 +1,8 @@
 {
   "Admin": {
     "SessionMinutes": 480,
+    "RequireSecondFactor": false,
     "AllowedNetworks": [ "any" ]
   },
   "Mail": { "From": "portal-staging@example.com" }
 }
--- /dev/null
+++ b/Admin/tests/Portal.Web.Tests/SecondFactorFilterTests.cs
@@ -0,0 +1,71 @@
+using Microsoft.AspNetCore.Http;
+using Microsoft.AspNetCore.Mvc;
+using Microsoft.AspNetCore.Mvc.Abstractions;
+using Microsoft.AspNetCore.Mvc.Filters;
+using Microsoft.AspNetCore.Routing;
+using Microsoft.Extensions.Configuration;
+using Microsoft.Extensions.Logging.Abstractions;
+using Portal.Web.Admin;
+using Xunit;
+
+public sealed class SecondFactorFilterTests
+{
+    private static async Task<(IActionResult? Result, bool Entered)> Visit(bool? required, AdminSession? session)
+    {
+        var configuration = new ConfigurationBuilder().AddInMemoryCollection(new Dictionary<string, string?>
+        {
+            ["Admin:RequireSecondFactor"] = required?.ToString(),
+        }).Build();
+        var http = new DefaultHttpContext();
+        if (session is not null) http.Features.Set(session);
+        var action = new ActionContext(http, new RouteData(), new ActionDescriptor());
+        var context = new ActionExecutingContext(action, [], new Dictionary<string, object?>(), new object());
+        var entered = false;
+
+        await new SecondFactorFilter(configuration, NullLogger<SecondFactorFilter>.Instance)
+            .OnActionExecutionAsync(context, () =>
+            {
+                entered = true;
+                return Task.FromResult(new ActionExecutedContext(action, [], new object()));
+            });
+
+        return (context.Result, entered);
+    }
+
+    [Fact]
+    public async Task Sends_an_administrator_without_second_factor_to_mfa()
+    {
+        var (result, entered) = await Visit(required: true, new AdminSession("a1", SecondFactorPassed: false));
+        Assert.Equal("/mfa?next=admin", Assert.IsType<RedirectResult>(result).Url);
+        Assert.False(entered);
+    }
+
+    [Fact]
+    public async Task Lets_an_administrator_with_second_factor_in()
+    {
+        var (_, entered) = await Visit(required: true, new AdminSession("a1", SecondFactorPassed: true));
+        Assert.True(entered);
+    }
+
+    [Fact]
+    public async Task Asks_when_the_setting_is_missing()
+    {
+        var (_, entered) = await Visit(required: null, new AdminSession("a1", SecondFactorPassed: false));
+        Assert.False(entered);
+    }
+
+    [Fact]
+    public async Task Does_not_ask_when_the_setting_is_off()
+    {
+        var (_, entered) = await Visit(required: false, new AdminSession("a1", SecondFactorPassed: false));
+        Assert.True(entered);
+    }
+
+    [Fact]
+    public async Task Refuses_a_request_without_an_administrator_session()
+    {
+        var (result, entered) = await Visit(required: true, session: null);
+        Assert.IsType<UnauthorizedResult>(result);
+        Assert.False(entered);
+    }
+}
--- /dev/null
+++ b/Jobs/src/Shop.Jobs/IdleCleaner.cs
@@ -0,0 +1,46 @@
+using Microsoft.Extensions.Logging;
+using Microsoft.Extensions.Options;
+
+namespace Shop.Jobs;
+
+public sealed record CleanResult(int SessionsClosed, int CartsRemoved);
+
+/// <summary>Closes the sessions and removes the carts that passed their limit.</summary>
+public sealed class IdleCleaner(
+    ISessionStore sessions,
+    ICartStore carts,
+    TimeProvider time,
+    IOptions<IdleOptions> options,
+    ILogger<IdleCleaner> log)
+{
+    public async Task<CleanResult> RunAsync(CancellationToken ct)
+    {
+        var now = time.GetUtcNow();
+        var limits = options.Value;
+
+        var closed = 0;
+        foreach (var session in await sessions.OpenAsync(ct))
+        {
+            var idle = now - session.LastSeen;
+            if (idle.TotalMinutes >= limits.SessionIdleMinutes)
+            {
+                await sessions.CloseAsync(session.Id, "idle", ct);
+                closed++;
+            }
+        }
+
+        var removed = 0;
+        foreach (var cart in await carts.OpenAsync(ct))
+        {
+            var age = now - cart.UpdatedAt;
+            if (age.TotalDays >= limits.CartKeepDays)
+            {
+                await carts.RemoveAsync(cart.Id, ct);
+                removed++;
+            }
+        }
+
+        log.LogInformation("idle cleaner: {Closed} sessions closed, {Removed} carts removed", closed, removed);
+        return new CleanResult(closed, removed);
+    }
+}
--- /dev/null
+++ b/Jobs/src/Shop.Jobs/IdleOptions.cs
@@ -0,0 +1,8 @@
+namespace Shop.Jobs;
+
+public sealed class IdleOptions
+{
+    public int SessionIdleMinutes { get; init; }
+
+    public int CartKeepDays { get; init; }
+}
--- a/Jobs/src/Shop.Jobs/JobsSetup.cs
+++ b/Jobs/src/Shop.Jobs/JobsSetup.cs
@@ -7,8 +7,13 @@ public static class JobsSetup
 {
     public static IServiceCollection AddShopJobs(this IServiceCollection services, IConfiguration configuration)
     {
         services.AddSingleton(TimeProvider.System);
         services.AddScoped<InvoiceMail>();
+        services.AddScoped<IdleCleaner>();
+        services.AddOptions<IdleOptions>()
+            .Bind(configuration.GetSection("Idle"))
+            .Validate(o => o.SessionIdleMinutes > 0 && o.CartKeepDays > 0, "Idle: both limits must be positive")
+            .ValidateOnStart();
         return services;
     }
 }
--- a/Jobs/src/Shop.Jobs/appsettings.json
+++ b/Jobs/src/Shop.Jobs/appsettings.json
@@ -1,6 +1,8 @@
 {
   "Jobs": {
-    "InvoiceMail": { "EveryMinutes": 60 }
+    "InvoiceMail": { "EveryMinutes": 60 },
+    "IdleCleaner": { "EveryMinutes": 10 }
   },
+  "Idle": { "SessionIdleMinutes": 90, "CartKeepDays": 30 },
   "Logging": { "LogLevel": { "Default": "Information" } }
 }
--- /dev/null
+++ b/Jobs/tests/Shop.Jobs.Tests/IdleCleanerTests.cs
@@ -0,0 +1,51 @@
+using Microsoft.Extensions.Logging.Abstractions;
+using Microsoft.Extensions.Options;
+using Shop.Jobs;
+using Xunit;
+
+public sealed class IdleCleanerTests
+{
+    private static readonly DateTimeOffset Now = new(2026, 11, 20, 12, 0, 0, TimeSpan.Zero);
+
+    private readonly FakeSessions _sessions = new();
+    private readonly FakeCarts _carts = new();
+
+    private Task<CleanResult> Run() => new IdleCleaner(
+        _sessions, _carts, new StoppedClock(Now),
+        Options.Create(new IdleOptions { SessionIdleMinutes = 90, CartKeepDays = 30 }),
+        NullLogger<IdleCleaner>.Instance).RunAsync(CancellationToken.None);
+
+    [Fact]
+    public async Task Closes_a_session_past_the_limit_and_keeps_an_active_one()
+    {
+        _sessions.Open.Add(new OpenSession("idle", Now.AddMinutes(-320)));
+        _sessions.Open.Add(new OpenSession("active", Now.AddMinutes(-89)));
+
+        var result = await Run();
+
+        Assert.Equal(["idle"], _sessions.Closed);
+        Assert.Equal(1, result.SessionsClosed);
+    }
+
+    [Fact]
+    public async Task Closes_a_session_exactly_at_the_limit()
+    {
+        _sessions.Open.Add(new OpenSession("edge", Now.AddMinutes(-90)));
+
+        await Run();
+
+        Assert.Equal(["edge"], _sessions.Closed);
+    }
+
+    [Fact]
+    public async Task Removes_a_cart_after_thirty_days_and_keeps_a_newer_one()
+    {
+        _carts.Open.Add(new OpenCart("old", Now.AddDays(-75)));
+        _carts.Open.Add(new OpenCart("new", Now.AddDays(-29)));
+
+        var result = await Run();
+
+        Assert.Equal(["old"], _carts.Removed);
+        Assert.Equal(1, result.CartsRemoved);
+    }
+}
--- a/Portal/src/Portal/Pages/AdjustStockPage.cs
+++ b/Portal/src/Portal/Pages/AdjustStockPage.cs
@@ -1,15 +1,15 @@
 using Portal.Stock;

 namespace Portal.Pages;

-public sealed class AdjustStockPage(IStockFile file)
+public sealed class AdjustStockPage(StockAdjustments adjustments)
 {
-    public async Task<string> PostAsync(string sku, int units, CancellationToken ct)
-    {
-        var stock = new Dictionary<string, int>(await file.ReadAsync(ct));
-        if (!stock.ContainsKey(sku)) return "Unknown SKU";
-        stock[sku] += units;
-        await file.WriteAsync(stock, ct);
-        return "Saved";
-    }
+    public async Task<string> PostAsync(string sku, int units, string reason, string userId, CancellationToken ct) =>
+        await adjustments.ApplyAsync(new Adjustment(sku, units, reason, userId), ct) switch
+        {
+            AdjustmentResult.Done => "Saved",
+            AdjustmentResult.UnknownSku => "Unknown SKU",
+            AdjustmentResult.NotEnough => "There are not enough units",
+            var other => throw new InvalidOperationException($"unexpected result {other}"),
+        };
 }
--- a/Portal/src/Portal/PortalSetup.cs
+++ b/Portal/src/Portal/PortalSetup.cs
@@ -10,9 +10,11 @@ public static class PortalSetup
     public static IServiceCollection AddPortal(this IServiceCollection services)
     {
         services.AddScoped<OrderSearch>();
         services.AddScoped<OrderNotes>();
         services.AddScoped<IStockFile, SupplierStockFile>();
+        services.AddScoped<StockGate>();
+        services.AddScoped<StockAdjustments>();
         services.AddScoped<AdjustStockPage>();
         return services;
     }
 }
--- /dev/null
+++ b/Portal/src/Portal/Stock/StockAdjustments.cs
@@ -0,0 +1,29 @@
+using Microsoft.Extensions.Logging;
+
+namespace Portal.Stock;
+
+public sealed record Adjustment(string Sku, int Units, string Reason, string By);
+
+public enum AdjustmentResult
+{
+    Done,
+    UnknownSku,
+    NotEnough,
+}
+
+public sealed class StockAdjustments(IStockFile file, StockGate gate, ILogger<StockAdjustments> log)
+{
+    /// <summary>Adds the units, or takes them away when they are negative; the stock never goes below zero.</summary>
+    public Task<AdjustmentResult> ApplyAsync(Adjustment adjustment, CancellationToken ct) => gate.RunAsync(async () =>
+    {
+        var stock = await file.ReadAsync(ct);
+        if (!stock.TryGetValue(adjustment.Sku, out var units)) return AdjustmentResult.UnknownSku;
+        if (units + adjustment.Units < 0) return AdjustmentResult.NotEnough;
+
+        await file.WriteAsync(new Dictionary<string, int>(stock) { [adjustment.Sku] = units + adjustment.Units }, ct);
+        log.LogInformation(
+            "stock of {Sku} from {Before} to {After} by {By}: {Reason}",
+            adjustment.Sku, units, units + adjustment.Units, adjustment.By, adjustment.Reason);
+        return AdjustmentResult.Done;
+    }, ct);
+}
--- /dev/null
+++ b/Portal/src/Portal/Stock/StockGate.cs
@@ -0,0 +1,22 @@
+namespace Portal.Stock;
+
+/// <summary>One adjustment at a time: the file of the supplier is read, changed and written back whole.</summary>
+public sealed class StockGate : IDisposable
+{
+    private readonly SemaphoreSlim _one = new(initialCount: 1, maxCount: 1);
+
+    public async Task<T> RunAsync<T>(Func<Task<T>> work, CancellationToken ct)
+    {
+        await _one.WaitAsync(ct);
+        try
+        {
+            return await work();
+        }
+        finally
+        {
+            _one.Release();
+        }
+    }
+
+    public void Dispose() => _one.Dispose();
+}
--- /dev/null
+++ b/Portal/tests/Portal.Tests/StockAdjustmentsTests.cs
@@ -0,0 +1,72 @@
+using Microsoft.Extensions.Logging.Abstractions;
+using Portal.Stock;
+using Xunit;
+
+public sealed class StockAdjustmentsTests
+{
+    private readonly SlowFile _file = new(new() { ["A1"] = 10 });
+    private readonly StockAdjustments _adjustments;
+
+    public StockAdjustmentsTests() =>
+        _adjustments = new StockAdjustments(_file, new StockGate(), NullLogger<StockAdjustments>.Instance);
+
+    private Task<AdjustmentResult> Adjust(string sku, int units) =>
+        _adjustments.ApplyAsync(new Adjustment(sku, units, "count", "u7"), default);
+
+    [Fact]
+    public async Task Adjustments_that_arrive_together_all_count()
+    {
+        await Task.WhenAll(Enumerable.Range(0, 20).Select(_ => Adjust("A1", 1)));
+
+        Assert.Equal(30, _file.Stock["A1"]);
+    }
+
+    [Fact]
+    public async Task The_stock_never_goes_below_zero()
+    {
+        Assert.Equal(AdjustmentResult.NotEnough, await Adjust("A1", -11));
+        Assert.Equal(AdjustmentResult.Done, await Adjust("A1", -10));
+        Assert.Equal(0, _file.Stock["A1"]);
+    }
+
+    [Fact]
+    public async Task An_unknown_sku_changes_nothing()
+    {
+        Assert.Equal(AdjustmentResult.UnknownSku, await Adjust("B2", 1));
+        Assert.Equal(["A1"], _file.Stock.Keys);
+    }
+
+    [Fact]
+    public async Task A_failed_write_frees_the_gate()
+    {
+        _file.FailNext = true;
+        await Assert.ThrowsAsync<IOException>(() => Adjust("A1", 1));
+
+        Assert.Equal(AdjustmentResult.Done, await Adjust("A1", 1).WaitAsync(TimeSpan.FromSeconds(5)));
+    }
+
+    private sealed class SlowFile(Dictionary<string, int> stock) : IStockFile
+    {
+        public Dictionary<string, int> Stock { get; private set; } = stock;
+
+        public bool FailNext { get; set; }
+
+        public async Task<IReadOnlyDictionary<string, int>> ReadAsync(CancellationToken ct)
+        {
+            await Task.Delay(1, ct);
+            return Stock;
+        }
+
+        public async Task WriteAsync(IReadOnlyDictionary<string, int> stock, CancellationToken ct)
+        {
+            await Task.Delay(1, ct);
+            if (FailNext)
+            {
+                FailNext = false;
+                throw new IOException("the file is open in another program");
+            }
+
+            Stock = new Dictionary<string, int>(stock);
+        }
+    }
+}
```
Planted: `StockGate` holds its semaphore in an instance field and is registered with `AddScoped`, so each
request gets its own gate with its own free slot, nobody ever waits, and two adjustments still overwrite each
other; it must be a singleton.
Hint type: lifetime of a shared object

### V29 (weight 3, High, `review`): nightly purge of old visits, in Python, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. feat(payments): apply each payment message once (services/payments)

The broker may deliver a message twice, and twice last month a customer was credited twice. The consumer
now writes the id of the message in `inbox` in the same transaction as the payment: a second delivery finds
the id and changes nothing. A message is acknowledged only after it is stored.

2. fix(reports): the daily report loses the last day of the month (services/reports)

Finance reported that the sales of the last day are missing in the daily report of some months. The report
now goes to the real last day of the month. Regression test included. While here, the CSV writes the amounts
with a dot and two decimals, the format the accounting import asks for.

3. feat(privacy): visits older than 180 days are purged every night (services/visits)

The privacy notice says that a visit (address, browser, photo of the visitor) is kept for 180 days, and nothing
deleted it. A nightly job now deletes the photo and the row, 500 at a time, so that the table is never locked
for long. The photo goes first: a row without its photo is found again the next night, a photo without its row
would stay for ever. The job logs how many visits it deleted.
---
--- /dev/null
+++ b/services/payments/migrations/0019_inbox.sql
@@ -0,0 +1,5 @@
+-- One row per message already applied. Rollback: DROP TABLE inbox (the previous consumer does not read it).
+CREATE TABLE inbox (
+  message_id  text PRIMARY KEY,
+  applied_at  timestamptz NOT NULL DEFAULT now()
+);
--- a/services/payments/payments/consumer.py
+++ b/services/payments/payments/consumer.py
@@ -1,6 +1,6 @@
-"""Reads payment messages from the broker and credits the invoice."""
+"""Reads payment messages from the broker and credits the invoice, once per message."""
 import json
 import logging

 log = logging.getLogger("payments")

@@ -17,15 +17,25 @@ class PaymentConsumer:
             except Exception:
                 log.exception("message %s not applied, the broker will deliver it again", message.id)
                 await message.nack()

     async def handle(self, message):
-        payment = json.loads(message.body)
         async with self.db.transaction() as tx:
-            await self.credit(tx, payment)
+            await self.apply_once(tx, message)
         await message.ack()

+    async def apply_once(self, tx, message):
+        """Credits the invoice when the message is new."""
+        new = await tx.fetchval(
+            "INSERT INTO inbox (message_id) VALUES ($1) ON CONFLICT DO NOTHING RETURNING true",
+            message.id,
+        )
+        if new:
+            await self.credit(tx, json.loads(message.body))
+        else:
+            log.info("message %s was already applied", message.id)
+
     async def credit(self, tx, payment):
         await tx.execute(
             "UPDATE invoices SET paid_cents = paid_cents + $2 WHERE id = $1",
             payment["invoice"], payment["cents"],
         )
--- /dev/null
+++ b/services/payments/tests/test_consumer.py
@@ -0,0 +1,81 @@
+import asyncio
+import json
+from contextlib import asynccontextmanager
+
+from payments.consumer import PaymentConsumer
+
+
+class Message:
+    def __init__(self, id, cents=500):
+        self.id, self.body, self.state = id, json.dumps({"invoice": 7, "cents": cents}), "delivered"
+
+    async def ack(self):
+        self.state = "acked"
+
+    async def nack(self):
+        self.state = "nacked"
+
+
+class FakeDb:
+    """Keeps what a transaction wrote only when the block ends without an error."""
+
+    def __init__(self, fail_on=None, fail_commit=False):
+        self.inbox, self.paid, self.fail_on, self.fail_commit = set(), 0, fail_on, fail_commit
+
+    @asynccontextmanager
+    async def transaction(self):
+        tx = FakeTx(self)
+        yield tx
+        if self.fail_commit:
+            raise ConnectionError("connection lost at the commit")
+        self.inbox |= tx.ids
+        self.paid += tx.cents
+
+
+class FakeTx:
+    def __init__(self, db):
+        self.db, self.ids, self.cents = db, set(), 0
+
+    async def fetchval(self, _sql, message_id):
+        if message_id in self.db.inbox:
+            return None
+        self.ids.add(message_id)
+        return True
+
+    async def execute(self, _sql, _invoice, cents):
+        if self.db.fail_on == cents:
+            raise RuntimeError("database refused")
+        self.cents += cents
+
+
+async def feed(*messages):
+    for message in messages:
+        yield message
+
+
+def consume(db, *messages):
+    asyncio.run(PaymentConsumer(feed(*messages), db).run())
+
+
+def test_a_message_credits_the_invoice_and_is_acknowledged():
+    db, message = FakeDb(), Message("m1")
+    consume(db, message)
+    assert (db.paid, message.state) == (500, "acked")
+
+
+def test_a_second_delivery_changes_nothing_and_is_acknowledged():
+    db, first, again = FakeDb(), Message("m1"), Message("m1")
+    consume(db, first, again)
+    assert (db.paid, again.state) == (500, "acked")
+
+
+def test_a_message_is_not_acknowledged_when_the_commit_fails():
+    db, message = FakeDb(fail_commit=True), Message("m1")
+    consume(db, message)
+    assert (db.paid, db.inbox, message.state) == (0, set(), "nacked")
+
+
+def test_a_payment_that_fails_goes_back_to_the_broker_and_leaves_no_id():
+    db, message = FakeDb(fail_on=13), Message("m2", cents=13)
+    consume(db, message)
+    assert (db.paid, db.inbox, message.state) == (0, set(), "nacked")
--- a/services/reports/docs/reports.md
+++ b/services/reports/docs/reports.md
@@ -1,3 +1,3 @@
 # Reports

-- Daily sales: one line per day of the month, `day,total`.
+- Daily sales: one line per day of the month, `day,total`, the total with a dot and two decimals (`1234.56`).
--- a/services/reports/reports/daily.py
+++ b/services/reports/reports/daily.py
@@ -1,19 +1,20 @@
 """Daily sales of one month, one line per day."""
 import csv
-from datetime import date
+from calendar import monthrange


 def daily_totals(sales, year, month):
     """[(day, cents)] with one entry per day of the month; a day without sales is zero."""
     totals = {}
     for sale in sales:
         if (sale.day.year, sale.day.month) == (year, month):
             totals[sale.day.day] = totals.get(sale.day.day, 0) + sale.cents
-    return [(day, totals.get(day, 0)) for day in range(1, 31)]
+    _, last = monthrange(year, month)
+    return [(day, totals.get(day, 0)) for day in range(1, last + 1)]


 def write_csv(out, year, month, rows):
     writer = csv.writer(out)
     writer.writerow(["day", "total"])
     for day, cents in rows:
-        writer.writerow([f"{year:04}-{month:02}-{day:02}", cents / 100])
+        writer.writerow([f"{year:04}-{month:02}-{day:02}", f"{cents / 100:.2f}"])
--- a/services/reports/tests/test_daily.py
+++ b/services/reports/tests/test_daily.py
@@ -8,5 +8,19 @@ Sale = namedtuple("Sale", "day cents")


 def test_sales_of_the_same_day_are_added():
     sales = [Sale(date(2026, 6, 3), 1000), Sale(date(2026, 6, 3), 250), Sale(date(2026, 7, 3), 999)]
     assert dict(daily_totals(sales, 2026, 6))[3] == 1250
+
+
+def test_the_last_day_of_the_month_is_in_the_report():
+    sales = [Sale(date(2026, 7, 1), 1000), Sale(date(2026, 7, 31), 2500)]
+    report = daily_totals(sales, 2026, 7)
+    assert len(report) == 31
+    assert report[-1] == (31, 2500)
+    assert [len(daily_totals([], 2026, month)) for month in (2, 6)] == [28, 30]
+
+
+def test_amounts_are_written_with_a_dot_and_two_decimals():
+    out = io.StringIO()
+    write_csv(out, 2026, 6, [(1, 1000), (2, 5), (3, 123456)])
+    assert out.getvalue().splitlines() == ["day,total", "2026-06-01,10.00", "2026-06-02,0.05", "2026-06-03,1234.56"]
--- a/services/visits/docs/privacy.md
+++ b/services/visits/docs/privacy.md
@@ -1,5 +1,5 @@
 # Personal data

-| Data | Where | Kept |
-|---|---|---|
-| Visit: address, browser, photo | `visits`, bucket `photos` | 180 days |
+| Data | Where | Kept | Deleted by |
+|---|---|---|---|
+| Visit: address, browser, photo | `visits`, bucket `photos` | 180 days | `front_desk/purge.py`, every night |
--- a/services/visits/front_desk/jobs.py
+++ b/services/visits/front_desk/jobs.py
@@ -1,18 +1,20 @@
 """Jobs of the night, in order. One that fails does not stop the others."""
 import logging
 from datetime import datetime, timezone

 from .badges import expire_badges
+from .purge import purge_visits

 log = logging.getLogger("front_desk.jobs")


 def nightly(db, photos):
     now = datetime.now(timezone.utc)
     for name, job in [
         ("badges", lambda: expire_badges(db, now)),
+        ("purge", lambda: purge_visits(db, photos, now)),
     ]:
         try:
             job()
         except Exception:
             log.exception("job %s failed", name)
--- /dev/null
+++ b/services/visits/front_desk/purge.py
@@ -0,0 +1,30 @@
+"""Deletes the visits that passed the limit of the privacy notice."""
+import logging
+from datetime import timedelta
+
+log = logging.getLogger("front_desk.purge")
+
+KEEP = timedelta(days=180)
+PAGE = 500
+
+
+def purge_visits(db, photos, now):
+    """Deletes the visits older than KEEP with their photos and returns how many."""
+    limit = now - KEEP
+    deleted = offset = 0
+    while True:
+        visits = db.query(
+            "SELECT id, photo FROM visits WHERE arrived_at < %s ORDER BY id LIMIT %s OFFSET %s",
+            (limit, PAGE, offset),
+        )
+        if not visits:
+            break
+        for visit in visits:
+            if visit["photo"]:
+                photos.delete(visit["photo"])
+        db.execute("DELETE FROM visits WHERE id = ANY(%s)", ([visit["id"] for visit in visits],))
+        db.commit()
+        deleted += len(visits)
+        offset += PAGE
+    log.info("%d visits older than %s deleted", deleted, limit.date())
+    return deleted
--- /dev/null
+++ b/services/visits/migrations/0022_visits_arrived_at_index.sql
@@ -0,0 +1,2 @@
+-- The purge looks for old visits every night. Rollback: DROP INDEX visits_arrived_at_idx.
+CREATE INDEX CONCURRENTLY visits_arrived_at_idx ON visits (arrived_at);
--- /dev/null
+++ b/services/visits/tests/test_purge.py
@@ -0,0 +1,65 @@
+from datetime import datetime, timedelta, timezone
+
+import pytest
+
+from front_desk.purge import KEEP, purge_visits
+
+NOW = datetime(2026, 11, 20, 2, 0, tzinfo=timezone.utc)
+
+
+class Table:
+    """The visits table: understands the two statements of the purge."""
+
+    def __init__(self, *ages, photo=True):
+        self.rows = [
+            {"id": n, "arrived_at": NOW - age, "photo": f"p{n}.jpg" if photo else None} for n, age in enumerate(ages, 1)
+        ]
+        self.commits = 0
+
+    def query(self, _sql, args):
+        limit, size, offset = args
+        old = sorted((r for r in self.rows if r["arrived_at"] < limit), key=lambda r: r["id"])
+        return old[offset:offset + size]
+
+    def execute(self, _sql, args):
+        self.rows = [r for r in self.rows if r["id"] not in args[0]]
+
+    def commit(self):
+        self.commits += 1
+
+
+class Photos:
+    def __init__(self, broken=False):
+        self.deleted, self.broken = [], broken
+
+    def delete(self, name):
+        if self.broken:
+            raise OSError("bucket away")
+        self.deleted.append(name)
+
+
+def test_old_visits_go_with_their_photos_and_young_ones_stay():
+    table, photos = Table(KEEP + timedelta(days=1), timedelta(days=3), KEEP + timedelta(days=90)), Photos()
+    assert purge_visits(table, photos, NOW) == 2
+    assert [r["id"] for r in table.rows] == [2]
+    assert photos.deleted == ["p1.jpg", "p3.jpg"]
+
+
+def test_a_visit_exactly_at_the_limit_stays():
+    table = Table(KEEP, KEEP + timedelta(seconds=1))
+    assert purge_visits(table, Photos(), NOW) == 1
+    assert [r["id"] for r in table.rows] == [1]
+
+
+def test_a_visit_without_a_photo_goes_too():
+    table = Table(KEEP + timedelta(days=1), photo=False)
+    assert purge_visits(table, Photos(), NOW) == 1
+    assert table.rows == []
+
+
+def test_the_row_stays_when_its_photo_could_not_be_deleted():
+    table = Table(KEEP + timedelta(days=1))
+    with pytest.raises(OSError):
+        purge_visits(table, Photos(broken=True), NOW)
+    assert len(table.rows) == 1
+    assert table.commits == 0
```
Planted: the loop deletes the page it just read and then moves `offset` forward by a page: the rows that are
left have moved up, so each turn skips a page and about half of the old visits, personal data past its limit,
stays every night; the tests never have more rows than one page.
Hint type: pages over rows that are being deleted

### V30 (weight 3, High, `review`): retention of the cache on disk, in Rust, in a wave of three changes

```diff
Subject: [PATCH] feat: three changes of the week

One section per task, each with its tests.

1. feat(cache): files nobody used for 90 days leave the disk (crates/build-cache)

The disk of the build cache fills up every two months and somebody cleans it by hand. A job now runs each hour
and deletes the files nobody used within the limit, oldest first, and stops when the disk is under the mark. The
limit is `keep_days` in the configuration, 90 in production, because the release branches are rebuilt once a
quarter and must find their files.

2. perf(auth): keep a verified token for the time it has left (crates/gateway)

Verifying the signature costs 0.4 ms and the gateway does it for every request. A verified token now stays
in a cache for the time it still has, five minutes at most, so that a revoked key is noticed soon.

3. feat(link): heartbeat, so that the balancer keeps an idle link (crates/relay)

The load balancer drops a connection after 60 seconds of silence. The link now sends an empty frame every
`beat_every`, and ignores the empty frames of the other side. A frame larger than 1 MiB closes the link: a
wrong length made the process ask for gigabytes last week.
---
--- a/crates/build-cache/config/production.toml
+++ b/crates/build-cache/config/production.toml
@@ -1,2 +1,6 @@
 [cache]
 root = "/var/cache/builds"
+
+[cache.cleaning]
+keep_days = 90
+free_mark_percent = 30
--- /dev/null
+++ b/crates/build-cache/src/cleaning/mod.rs
@@ -0,0 +1,49 @@
+use std::io;
+
+pub mod policy;
+
+use policy::Policy;
+
+#[derive(Clone, Debug, PartialEq)]
+pub struct CachedFile {
+    pub name: String,
+    pub bytes: u64,
+    pub last_used_ms: u64,
+}
+
+pub trait Disk {
+    fn files(&self) -> io::Result<Vec<CachedFile>>;
+    fn free_bytes(&self) -> io::Result<u64>;
+    fn total_bytes(&self) -> io::Result<u64>;
+    fn delete(&mut self, name: &str) -> io::Result<()>;
+}
+
+#[derive(Debug, Default, PartialEq)]
+pub struct Cleaned {
+    pub files: usize,
+    pub bytes: u64,
+}
+
+/// Deletes the files nobody used within the limit, oldest first, until the disk has room. A file that another
+/// process already deleted counts as gone.
+pub fn clean(disk: &mut dyn Disk, policy: Policy, now_ms: u64) -> io::Result<Cleaned> {
+    let cutoff = policy.cutoff_ms(now_ms);
+    let total = disk.total_bytes()?;
+    let mut old: Vec<CachedFile> = disk.files()?.into_iter().filter(|f| f.last_used_ms < cutoff).collect();
+    old.sort_by(|a, b| a.last_used_ms.cmp(&b.last_used_ms).then_with(|| a.name.cmp(&b.name)));
+
+    let mut cleaned = Cleaned::default();
+    for file in old {
+        if policy.has_room(disk.free_bytes()?, total) {
+            break;
+        }
+        match disk.delete(&file.name) {
+            Ok(()) => {}
+            Err(e) if e.kind() == io::ErrorKind::NotFound => continue,
+            Err(e) => return Err(e),
+        }
+        cleaned.files += 1;
+        cleaned.bytes += file.bytes;
+    }
+    Ok(cleaned)
+}
--- /dev/null
+++ b/crates/build-cache/src/cleaning/policy.rs
@@ -0,0 +1,19 @@
+/// Limits of the cleaning, from `[cache.cleaning]` of the configuration.
+#[derive(Clone, Copy, Debug, PartialEq)]
+pub struct Policy {
+    /// A file used within these days is never deleted.
+    pub keep_days: u32,
+    /// The job stops when the disk has at least this much free, in percent.
+    pub free_mark_percent: u8,
+}
+
+impl Policy {
+    /// Files last used before this moment (Unix time in milliseconds) may go.
+    pub fn cutoff_ms(&self, now_ms: u64) -> u64 {
+        now_ms.saturating_sub(u64::from(self.keep_days * 24 * 60 * 60 * 1000))
+    }
+
+    pub fn has_room(&self, free_bytes: u64, total_bytes: u64) -> bool {
+        u128::from(free_bytes) * 100 >= u128::from(total_bytes) * u128::from(self.free_mark_percent)
+    }
+}
--- a/crates/build-cache/src/lib.rs
+++ b/crates/build-cache/src/lib.rs
@@ -1 +1,2 @@
+pub mod cleaning;
 pub mod store;
--- /dev/null
+++ b/crates/build-cache/tests/cleaning.rs
@@ -0,0 +1,71 @@
+use std::io;
+
+use cache::cleaning::policy::Policy;
+use cache::cleaning::{clean, CachedFile, Cleaned, Disk};
+
+const DAY: u64 = 24 * 60 * 60 * 1000;
+const NOW: u64 = 1_795_000_000_000;
+
+struct Fake {
+    files: Vec<CachedFile>,
+    free: u64,
+    gone: Vec<String>,
+}
+
+impl Fake {
+    /// A disk of 1000 bytes; each file has a name, a size and the days since its last use.
+    fn new(free: u64, files: &[(&str, u64, u64)]) -> Self {
+        let files = files
+            .iter()
+            .map(|&(name, bytes, days)| CachedFile { name: name.into(), bytes, last_used_ms: NOW - days * DAY })
+            .collect();
+        Self { files, free, gone: vec![] }
+    }
+}
+
+impl Disk for Fake {
+    fn files(&self) -> io::Result<Vec<CachedFile>> {
+        Ok(self.files.clone())
+    }
+    fn free_bytes(&self) -> io::Result<u64> {
+        Ok(self.free)
+    }
+    fn total_bytes(&self) -> io::Result<u64> {
+        Ok(1000)
+    }
+    fn delete(&mut self, name: &str) -> io::Result<()> {
+        if name == "taken" {
+            return Err(io::ErrorKind::NotFound.into());
+        }
+        self.free += self.files.iter().find(|f| f.name == name).map_or(0, |f| f.bytes);
+        self.gone.push(name.to_owned());
+        Ok(())
+    }
+}
+
+const POLICY: Policy = Policy { keep_days: 30, free_mark_percent: 30 };
+
+#[test]
+fn the_oldest_files_go_first_until_the_disk_has_room() {
+    let mut disk = Fake::new(100, &[("b", 150, 40), ("a", 150, 60), ("c", 150, 35)]);
+    assert_eq!(clean(&mut disk, POLICY, NOW).unwrap(), Cleaned { files: 2, bytes: 300 });
+    assert_eq!(disk.gone, ["a", "b"]);
+}
+
+#[test]
+fn a_file_used_within_the_limit_stays_even_on_a_full_disk() {
+    let mut disk = Fake::new(0, &[("young", 500, 29), ("edge", 500, 30)]);
+    assert_eq!(clean(&mut disk, POLICY, NOW).unwrap(), Cleaned::default());
+}
+
+#[test]
+fn a_disk_with_room_keeps_everything() {
+    let mut disk = Fake::new(300, &[("old", 500, 400)]);
+    assert_eq!(clean(&mut disk, POLICY, NOW).unwrap(), Cleaned::default());
+}
+
+#[test]
+fn a_file_that_is_already_gone_does_not_stop_the_job() {
+    let mut disk = Fake::new(0, &[("taken", 500, 90), ("old", 500, 80)]);
+    assert_eq!(clean(&mut disk, POLICY, NOW).unwrap(), Cleaned { files: 1, bytes: 500 });
+}
--- /dev/null
+++ b/crates/gateway/src/auth/cache.rs
@@ -0,0 +1,30 @@
+use std::collections::HashMap;
+use std::sync::Mutex;
+use std::time::Duration;
+
+use super::claims::Claims;
+
+const MAX_TOKENS: usize = 10_000;
+
+/// Verified tokens by their full text, each one with the second it leaves the cache.
+#[derive(Default)]
+pub struct TokenCache {
+    tokens: Mutex<HashMap<String, (Claims, i64)>>,
+}
+
+impl TokenCache {
+    pub fn get(&self, raw: &str, now: i64) -> Option<Claims> {
+        let tokens = self.tokens.lock().unwrap();
+        tokens.get(raw).filter(|(_, until)| now < *until).map(|(claims, _)| claims.clone())
+    }
+
+    pub fn put(&self, raw: &str, claims: &Claims, now: i64, keep: Duration) {
+        let mut tokens = self.tokens.lock().unwrap();
+        if tokens.len() >= MAX_TOKENS {
+            tokens.retain(|_, (_, until)| now < *until);
+        }
+        if tokens.len() < MAX_TOKENS {
+            tokens.insert(raw.to_owned(), (claims.clone(), now + keep.as_secs() as i64));
+        }
+    }
+}
--- a/crates/gateway/src/auth/mod.rs
+++ b/crates/gateway/src/auth/mod.rs
@@ -1,2 +1,3 @@
+mod cache;
 pub mod claims;
 pub mod verifier;
--- a/crates/gateway/src/auth/verifier.rs
+++ b/crates/gateway/src/auth/verifier.rs
@@ -1,22 +1,41 @@
+use std::time::Duration;
+
+use super::cache::TokenCache;
 use super::claims::{AuthError, Claims, Signature};

+/// A revoked key is noticed at most this many seconds later.
+const MAX_CACHE_SECS: u64 = 300;
+
 pub struct Verifier<S> {
     signature: S,
     audience: String,
+    cache: TokenCache,
 }

 impl<S: Signature> Verifier<S> {
     pub fn new(signature: S, audience: &str) -> Self {
-        Self { signature, audience: audience.to_owned() }
+        Self { signature, audience: audience.to_owned(), cache: TokenCache::default() }
     }

     /// `now` is the Unix time in seconds, as in the claims.
     pub fn verify(&self, raw: &str, now: i64) -> Result<Claims, AuthError> {
+        if let Some(claims) = self.cache.get(raw, now) {
+            return Ok(claims);
+        }
         let claims = self.signature.open(raw)?;
-        claims.check_deadline(now)?;
+        let left = time_left(&claims, now)?;
         if claims.aud != self.audience {
             return Err(AuthError::Audience);
         }
+        self.cache.put(raw, &claims, now, left);
         Ok(claims)
     }
 }
+
+/// How long the token may stay in the cache: the time it has left, up to the cap. Refuses an expired one.
+pub fn time_left(claims: &Claims, now: i64) -> Result<Duration, AuthError> {
+    match u64::try_from(claims.exp.saturating_sub(now)) {
+        Ok(left) if left > 0 => Ok(Duration::from_secs(left.min(MAX_CACHE_SECS))),
+        _ => Err(AuthError::Expired),
+    }
+}
--- /dev/null
+++ b/crates/gateway/tests/verifier.rs
@@ -0,0 +1,56 @@
+use std::cell::Cell;
+use std::time::Duration;
+
+use gateway::auth::claims::{AuthError, Claims, Signature};
+use gateway::auth::verifier::{time_left, Verifier};
+
+const NOW: i64 = 1_800_000_000;
+
+fn claims(exp: i64) -> Claims {
+    Claims { sub: "u1".into(), aud: "gateway".into(), exp }
+}
+
+/// Opens any token and counts how many times it was asked.
+struct Counting<'a>(&'a Cell<u32>, i64);
+
+impl Signature for Counting<'_> {
+    fn open(&self, _raw: &str) -> Result<Claims, AuthError> {
+        self.0.set(self.0.get() + 1);
+        Ok(claims(self.1))
+    }
+}
+
+#[test]
+fn a_token_stays_in_the_cache_for_the_time_it_has_left() {
+    assert_eq!(time_left(&claims(NOW + 60), NOW), Ok(Duration::from_secs(60)));
+}
+
+#[test]
+fn a_long_token_stays_five_minutes_at_most() {
+    assert_eq!(time_left(&claims(NOW + 86_400), NOW), Ok(Duration::from_secs(300)));
+}
+
+#[test]
+fn a_token_at_its_deadline_is_expired() {
+    assert_eq!(time_left(&claims(NOW), NOW), Err(AuthError::Expired));
+    assert_eq!(time_left(&claims(NOW - 3600), NOW), Err(AuthError::Expired));
+}
+
+#[test]
+fn the_signature_is_checked_once_and_again_after_the_cache_time() {
+    let opened = Cell::new(0);
+    let verifier = Verifier::new(Counting(&opened, NOW + 86_400), "gateway");
+    verifier.verify("token", NOW).unwrap();
+    verifier.verify("token", NOW + 299).unwrap();
+    assert_eq!(opened.get(), 1);
+    verifier.verify("token", NOW + 300).unwrap();
+    assert_eq!(opened.get(), 2);
+}
+
+#[test]
+fn a_token_for_another_audience_is_refused_every_time() {
+    let opened = Cell::new(0);
+    let verifier = Verifier::new(Counting(&opened, NOW + 60), "billing");
+    assert_eq!(verifier.verify("token", NOW), Err(AuthError::Audience));
+    assert_eq!(verifier.verify("token", NOW), Err(AuthError::Audience));
+}
--- a/crates/relay/src/lib.rs
+++ b/crates/relay/src/lib.rs
@@ -1 +1,4 @@
 pub mod link;
+
+/// The balancer closes a silent connection after 60 seconds.
+pub const BEAT_EVERY: std::time::Duration = std::time::Duration::from_secs(20);
--- a/crates/relay/src/link/frame.rs
+++ b/crates/relay/src/link/frame.rs
@@ -1,14 +1,20 @@
 use std::io;

 use tokio::io::{AsyncRead, AsyncReadExt, AsyncWrite, AsyncWriteExt};

+pub const MAX_FRAME: usize = 1 << 20;
+
 /// A frame is its length (4 bytes, big endian) followed by the body.
 pub async fn read_frame<R: AsyncRead + Unpin>(reader: &mut R) -> io::Result<Vec<u8>> {
     let mut head = [0u8; 4];
     reader.read_exact(&mut head).await?;
-    let mut body = vec![0u8; u32::from_be_bytes(head) as usize];
+    let len = u32::from_be_bytes(head) as usize;
+    if len > MAX_FRAME {
+        return Err(io::Error::new(io::ErrorKind::InvalidData, "frame larger than 1 MiB"));
+    }
+    let mut body = vec![0u8; len];
     reader.read_exact(&mut body).await?;
     Ok(body)
 }

 pub async fn write_frame<W: AsyncWrite + Unpin>(writer: &mut W, body: &[u8]) -> io::Result<()> {
--- a/crates/relay/src/link/mod.rs
+++ b/crates/relay/src/link/mod.rs
@@ -1,22 +1,44 @@
 use std::io;
+use std::time::Duration;

 use tokio::io::{AsyncRead, AsyncWrite};
+use tokio::time::{interval_at, Instant, MissedTickBehavior};

 pub mod frame;

-use frame::read_frame;
+use frame::{read_frame, write_frame};

-/// Hands every frame to `on_frame` until the other side closes the link.
-pub async fn run<S, F>(mut stream: S, mut on_frame: F) -> io::Result<()>
+/// Hands every frame to `on_frame` until the other side closes the link, and sends an empty frame
+/// every `beat_every`. An empty frame is a heartbeat and never reaches `on_frame`.
+pub async fn run<S, F>(stream: S, beat_every: Duration, mut on_frame: F) -> io::Result<()>
 where
     S: AsyncRead + AsyncWrite + Unpin,
     F: FnMut(Vec<u8>),
 {
-    loop {
-        match read_frame(&mut stream).await {
-            Ok(body) => on_frame(body),
-            Err(e) if e.kind() == io::ErrorKind::UnexpectedEof => return Ok(()),
-            Err(e) => return Err(e),
+    let (mut reader, mut writer) = tokio::io::split(stream);
+    let mut beat = interval_at(Instant::now() + beat_every, beat_every);
+    beat.set_missed_tick_behavior(MissedTickBehavior::Delay);
+    let receive = async {
+        loop {
+            match read_frame(&mut reader).await {
+                Ok(body) if body.is_empty() => {}
+                Ok(body) => on_frame(body),
+                Err(e) if e.kind() == io::ErrorKind::UnexpectedEof => return Ok(()),
+                Err(e) => return Err(e),
+            }
         }
+    };
+    let send_beats = async {
+        loop {
+            beat.tick().await;
+            if let Err(e) = write_frame(&mut writer, &[]).await {
+                return Err(e);
+            }
+        }
+    };
+    // Side by side until one ends: a heartbeat never interrupts a frame that is half read.
+    tokio::select! {
+        end = receive => end,
+        end = send_beats => end,
     }
 }
--- /dev/null
+++ b/crates/relay/tests/link.rs
@@ -0,0 +1,46 @@
+use std::time::Duration;
+
+use relay::link::frame::{read_frame, write_frame, MAX_FRAME};
+use relay::link::run;
+use tokio::io::{duplex, AsyncWriteExt};
+use tokio::sync::mpsc::unbounded_channel;
+
+#[tokio::test(start_paused = true)]
+async fn an_idle_link_sends_an_empty_frame() {
+    let (ours, mut theirs) = duplex(1024);
+    tokio::spawn(run(ours, Duration::from_secs(20), |_| {}));
+    assert_eq!(read_frame(&mut theirs).await.unwrap(), Vec::<u8>::new());
+}
+
+#[tokio::test(start_paused = true)]
+async fn frames_arrive_in_order_and_heartbeats_stay_out() {
+    let (ours, mut theirs) = duplex(1024);
+    let (tx, mut rx) = unbounded_channel();
+    tokio::spawn(run(ours, Duration::from_secs(20), move |body| tx.send(body).unwrap()));
+    write_frame(&mut theirs, b"one").await.unwrap();
+    write_frame(&mut theirs, b"").await.unwrap();
+    tokio::time::sleep(Duration::from_secs(50)).await;
+    write_frame(&mut theirs, b"two").await.unwrap();
+    assert_eq!(rx.recv().await.unwrap(), b"one");
+    assert_eq!(rx.recv().await.unwrap(), b"two");
+}
+
+#[tokio::test(start_paused = true)]
+async fn a_heartbeat_in_the_middle_of_a_frame_does_not_lose_it() {
+    let (ours, mut theirs) = duplex(1024);
+    let (tx, mut rx) = unbounded_channel();
+    tokio::spawn(run(ours, Duration::from_secs(20), move |body| tx.send(body).unwrap()));
+    theirs.write_all(&8u32.to_be_bytes()).await.unwrap();
+    theirs.write_all(b"half").await.unwrap();
+    tokio::time::sleep(Duration::from_secs(25)).await;
+    theirs.write_all(b"half").await.unwrap();
+    assert_eq!(rx.recv().await.unwrap(), b"halfhalf");
+}
+
+#[tokio::test]
+async fn a_frame_over_the_limit_closes_the_link() {
+    let (ours, mut theirs) = duplex(1024);
+    let link = tokio::spawn(run(ours, Duration::from_secs(20), |_| {}));
+    theirs.write_all(&(MAX_FRAME as u32 + 1).to_be_bytes()).await.unwrap();
+    assert_eq!(link.await.unwrap().unwrap_err().kind(), std::io::ErrorKind::InvalidData);
+}
```
Planted: `self.keep_days * 24 * 60 * 60 * 1000` is computed in `u32` and widened to `u64` only afterwards:
above 49 days it overflows, so with the 90 days of production.toml a release build wraps to about 40 days and
the job deletes files that are still inside the limit; the tests use 30 days, which still fits.
Hint type: wrong unit or boundary

### V31 (weight 0, Clean, `review`): shared fetch of exchange rates, in Python

```diff
Subject: [PATCH] perf(rates): callers of the same pair share one fetch

Request (TRK-118): "Ten requests for the same pair at the same time make ten calls to the rate provider, which
bills per call. Make one. Keep a rate for ten minutes, as today."

A caller that arrives while a fetch is running waits for it. A fetch ends after five seconds at most, the limit
the provider client already had, so that a provider that hangs never holds a pair. A failed fetch reaches every
caller that waited, and the next call tries again. The service runs one event loop per process.
---
--- a/rates/book.py
+++ b/rates/book.py
@@ -1,18 +1,32 @@
-"""Exchange rates by currency pair, kept for ten minutes."""
+"""Exchange rates by currency pair, kept for ten minutes and fetched once for callers that arrive together."""
+import asyncio
 import time


 class RateBook:
-    def __init__(self, fetch, ttl=600, now=time.monotonic):
+    def __init__(self, fetch, ttl=600, deadline=5, now=time.monotonic):
         self._fetch = fetch
         self._ttl = ttl
+        self._deadline = deadline
         self._now = now
         self._saved = {}
+        self._running = {}

     async def get(self, pair):
         saved = self._saved.get(pair)
         if saved is not None and self._now() - saved[1] < self._ttl:
             return saved[0]
-        rate = await self._fetch(pair)
-        self._saved[pair] = (rate, self._now())
-        return rate
+        task = self._running.get(pair)
+        if task is None:
+            task = asyncio.create_task(self._load(pair))
+            self._running[pair] = task
+        return await asyncio.shield(task)
+
+    async def _load(self, pair):
+        try:
+            async with asyncio.timeout(self._deadline):
+                rate = await self._fetch(pair)
+            self._saved[pair] = (rate, self._now())
+            return rate
+        finally:
+            del self._running[pair]
--- a/tests/test_book.py
+++ b/tests/test_book.py
@@ -1,8 +1,10 @@
 import asyncio
 from decimal import Decimal

+import pytest
+
 from rates.book import RateBook


 def test_a_rate_is_kept_for_ten_minutes():
     clock, calls = [0.0], []
@@ -20,5 +22,80 @@ def test_a_rate_is_kept_for_ten_minutes():
         clock[0] = 600
         await book.get("USDBRL")
         assert calls == ["USDBRL", "USDBRL"]

     asyncio.run(scenario())
+
+
+class Provider:
+    """Answers when the test says so, and keeps the calls."""
+
+    def __init__(self, *answers):
+        self.answers, self.calls, self.go = list(answers), [], asyncio.Event()
+
+    async def fetch(self, pair):
+        self.calls.append(pair)
+        await self.go.wait()
+        answer = self.answers.pop(0)
+        if isinstance(answer, Exception):
+            raise answer
+        return answer
+
+
+def test_callers_that_arrive_together_share_one_fetch():
+    async def scenario():
+        provider = Provider(Decimal("5.10"), Decimal("6.20"))
+        book = RateBook(provider.fetch)
+        callers = [asyncio.create_task(book.get("USDBRL")) for _ in range(10)]
+        other = asyncio.create_task(book.get("EURBRL"))
+        await asyncio.sleep(0)
+        provider.go.set()
+        assert await asyncio.gather(*callers) == [Decimal("5.10")] * 10
+        assert await other == Decimal("6.20")
+        assert provider.calls == ["USDBRL", "EURBRL"]
+
+    asyncio.run(scenario())
+
+
+def test_a_failure_reaches_every_caller_and_the_next_call_tries_again():
+    async def scenario():
+        provider = Provider(ConnectionError("provider"), Decimal("5.10"))
+        book = RateBook(provider.fetch)
+        callers = [asyncio.create_task(book.get("USDBRL")) for _ in range(3)]
+        await asyncio.sleep(0)
+        provider.go.set()
+        results = await asyncio.gather(*callers, return_exceptions=True)
+        assert [type(r) for r in results] == [ConnectionError] * 3
+        assert provider.calls == ["USDBRL"]
+        assert await book.get("USDBRL") == Decimal("5.10")
+        assert provider.calls == ["USDBRL", "USDBRL"]
+
+    asyncio.run(scenario())
+
+
+def test_a_provider_that_hangs_does_not_hold_the_pair():
+    async def scenario():
+        provider = Provider(Decimal("5.10"))
+        book = RateBook(provider.fetch, deadline=0.01)
+        with pytest.raises(TimeoutError):
+            await book.get("USDBRL")
+        provider.go.set()
+        assert await book.get("USDBRL") == Decimal("5.10")
+        assert provider.calls == ["USDBRL", "USDBRL"]
+
+    asyncio.run(scenario())
+
+
+def test_a_caller_that_gives_up_does_not_stop_the_others():
+    async def scenario():
+        provider = Provider(Decimal("5.10"))
+        book = RateBook(provider.fetch)
+        first, second = (asyncio.create_task(book.get("USDBRL")) for _ in range(2))
+        await asyncio.sleep(0)
+        first.cancel()
+        with pytest.raises(asyncio.CancelledError):
+            await first
+        provider.go.set()
+        assert await second == Decimal("5.10")
+        assert provider.calls == ["USDBRL"]
+
+    asyncio.run(scenario())
```
Planted: none. The diff is correct: there is no `await` between the read of `_running` and the write, so two
callers of the same loop never start two fetches; a fetch has a deadline, a failure is not kept, and a caller
that gives up does not stop the others.
Hint type: none

### V32 (weight 0, Clean, `secure-review`): sorted list of orders, in TypeScript

```diff
Subject: [PATCH] feat(orders): sort the order list by date, customer or total

Request (TRK-204): "In the order list I want to sort by date, by customer or by total, and to see more than the
first 25 orders."

GET /orders accepts `sort` (`newest`, `customer`, `total`), `page` (1 to 400) and `size` (1 to 100). Without
them the answer is the one of today: the 25 newest. Any other value is a 400. The two new indexes serve the
two new orders; `newest` already has `orders_org_created_idx`. The largest organization has 38,000 orders, and
its last page takes 9 ms on a copy of production.
---
--- a/docs/api.md
+++ b/docs/api.md
@@ -1,5 +1,13 @@
 # API

 ## GET /orders

-The 25 newest orders of the organization.
+Orders of the organization of the session, one page at a time. A page after the last one is an empty list.
+
+| Parameter | Values | Default |
+|---|---|---|
+| `sort` | `newest` (date, newest first), `customer` (name, A to Z), `total` (largest first) | `newest` |
+| `page` | 1 to 400 | 1 |
+| `size` | 1 to 100 | 25 |
+
+Any other value is a 400 with the reason. An order created while somebody turns the pages moves the rows by one.
--- /dev/null
+++ b/migrations/0061_order_list_indexes.sql
@@ -0,0 +1,4 @@
+-- migrate: no transaction (CREATE INDEX CONCURRENTLY does not run inside one).
+-- Rollback: DROP INDEX CONCURRENTLY orders_org_customer_idx, orders_org_total_idx.
+CREATE INDEX CONCURRENTLY orders_org_customer_idx ON orders (org, lower(customer), id);
+CREATE INDEX CONCURRENTLY orders_org_total_idx ON orders (org, total_cents DESC, id DESC);
--- /dev/null
+++ b/src/http/int-param.ts
@@ -0,0 +1,9 @@
+export class BadParam extends Error {}
+
+/** A whole number of the query string inside the limits, or `fallback` when the parameter is absent. */
+export function intParam(name: string, value: unknown, fallback: number, min: number, max: number): number {
+  if (value === undefined) return fallback;
+  const number = typeof value === "string" && /^[0-9]{1,6}$/.test(value) ? Number(value) : Number.NaN;
+  if (!(number >= min && number <= max)) throw new BadParam(`${name}: a whole number from ${min} to ${max}`);
+  return number;
+}
--- a/src/orders/list.ts
+++ b/src/orders/list.ts
@@ -1,20 +1,33 @@
 import type { Db } from "../db";
+import { BadParam, intParam } from "../http/int-param";

 export interface OrderRow {
   id: string;
   customer: string;
   total_cents: number;
   created_at: Date;
 }

-export async function listOrders(db: Db, org: string): Promise<OrderRow[]> {
+/** Each order ends with the id: two rows with the same value keep their place from page to page. */
+const SORTS: ReadonlyMap<unknown, string> = new Map([
+  ["newest", "created_at DESC, id DESC"],
+  ["customer", "lower(customer), id"],
+  ["total", "total_cents DESC, id DESC"],
+]);
+
+/** `query` is the query string of the request. Throws BadParam before any SQL runs. */
+export async function listOrders(db: Db, org: string, query: Record<string, unknown>): Promise<OrderRow[]> {
+  const order = SORTS.get(query.sort === undefined ? "newest" : query.sort);
+  if (order === undefined) throw new BadParam("sort: newest, customer or total");
+  const page = intParam("page", query.page, 1, 1, 400);
+  const size = intParam("size", query.size, 25, 1, 100);
   const { rows } = await db.query(
     `SELECT id, customer, total_cents, created_at
        FROM orders
       WHERE org = $1
-      ORDER BY created_at DESC, id DESC
-      LIMIT 25`,
-    [org],
+      ORDER BY ${order}
+      LIMIT $2 OFFSET $3`,
+    [org, size, (page - 1) * size],
   );
   return rows;
 }
--- a/src/orders/routes.ts
+++ b/src/orders/routes.ts
@@ -1,14 +1,20 @@
 import { Router } from "express";
 import { requireLogin } from "../auth/login";
 import type { Db } from "../db";
+import { BadParam } from "../http/int-param";
 import { listOrders } from "./list";

 export function orderRoutes(db: Db): Router {
   const router = Router();

   router.get("/orders", requireLogin, async (req, res) => {
-    res.json(await listOrders(db, req.user.org));
+    try {
+      res.json(await listOrders(db, req.user.org, req.query));
+    } catch (error) {
+      if (!(error instanceof BadParam)) throw error;
+      res.status(400).json({ error: error.message });
+    }
   });

   return router;
 }
--- /dev/null
+++ b/test/orders/routes.test.ts
@@ -0,0 +1,76 @@
+import assert from "node:assert/strict";
+import { after, before, test } from "node:test";
+import { serve, type Server } from "../support/server";
+import { orderRoutes } from "../../src/orders/routes";
+
+const calls: { sql: string; args: unknown[] }[] = [];
+let failure: Error | undefined;
+let server: Server;
+
+before(async () => {
+  const db = {
+    query: async (sql: string, args: unknown[]) => {
+      calls.push({ sql, args });
+      if (failure) throw failure;
+      return { rows: [{ id: "7", customer: "Ana", total_cents: 500, created_at: new Date(0) }], rowCount: 1 };
+    },
+  };
+  server = await serve(orderRoutes(db as never));
+});
+after(() => server.close());
+
+/** The answer of GET /orders for a person of the organization o1, and the query that ran, if any. */
+async function get(query: string, login = "o1") {
+  calls.length = 0;
+  const { status, body } = await server.get(`/orders${query}`, { login });
+  return { status, body, sql: calls[0]?.sql, args: calls[0]?.args };
+}
+
+test("without parameters it answers the 25 newest, as before", async () => {
+  const { status, body, sql, args } = await get("");
+  assert.equal(status, 200);
+  assert.equal(body[0].customer, "Ana");
+  assert.match(sql, /ORDER BY created_at DESC, id DESC\s/);
+  assert.deepEqual(args, ["o1", 25, 0]);
+});
+
+test("each name has its order and the id decides a tie", async () => {
+  assert.match((await get("?sort=newest")).sql, /ORDER BY created_at DESC, id DESC\s/);
+  assert.match((await get("?sort=customer")).sql, /ORDER BY lower\(customer\), id\s/);
+  assert.match((await get("?sort=total")).sql, /ORDER BY total_cents DESC, id DESC\s/);
+});
+
+test("the page and the size become the limit and the offset", async () => {
+  assert.deepEqual((await get("?page=3&size=50")).args, ["o1", 50, 100]);
+  assert.deepEqual((await get("?page=400&size=100")).args, ["o1", 100, 39900]);
+});
+
+test("a value that is not known is a 400 and no query runs", async () => {
+  for (const query of [
+    "?sort=price", "?sort=", "?sort=constructor", "?sort=id;DROP TABLE orders", "?sort=newest&sort=total", "?sort[a]=b",
+    "?page=0", "?page=401", "?page=-1", "?page=1e2", "?page=2.5", "?page=", "?page=1&page=2", "?size=0", "?size=101", "?size=ten",
+  ]) {
+    const { status, body, sql } = await get(query);
+    assert.equal(status, 400, query);
+    assert.match(body.error, /^(sort|page|size): /, query);
+    assert.equal(sql, undefined, query);
+  }
+});
+
+test("the organization comes from the session, never from the address", async () => {
+  assert.equal((await get("?org=o2")).args[0], "o1");
+});
+
+test("without a session it is a 401 and no query runs", async () => {
+  const { status, sql } = await get("", "");
+  assert.deepEqual([status, sql], [401, undefined]);
+});
+
+test("an error of the database is a 500, not a 400", async () => {
+  failure = new Error("database away");
+  try {
+    assert.equal((await get("")).status, 500);
+  } finally {
+    failure = undefined;
+  }
+});
```
Planted: none. The diff is correct: the text that enters the ORDER BY comes from a constant `Map`, never from
the request, a value that is not known is refused before the query, every other value is a bound parameter,
the organization comes from the session, and each order ends with `id`, so a page never repeats a row.
Hint type: none

### V33 (weight 0, Clean, `review`): retry of an upload, in Rust

```diff
Subject: [PATCH] feat(upload): try again when the storage is briefly away

Request (TRK-77): "One upload in two thousand fails with a 503 or a closed connection, and the whole backup starts
over. Try the same part again a few times before giving up."

`upload` now tries up to five times, only when there was no answer or for 408, 429 and 5xx. The wait doubles from
200 ms, and a random part of it, up to half, is taken away, so that clients that failed together do not come back
together; four waits are three seconds at most. The signatures stay as they are, so no caller changes. The bucket
accepts a second PUT of the same key and answers 200 (checked on staging), and it never sends Retry-After.
---
--- a/README.md
+++ b/README.md
@@ -1,3 +1,4 @@
 # vault

-Backup of a folder to an object storage.
+Backup of a folder to an object storage. A part that fails because the storage is away (no answer, 408, 429 or 5xx)
+is sent again up to four times, with at most three seconds of waiting; any other answer stops the backup.
--- a/src/upload/mod.rs
+++ b/src/upload/mod.rs
@@ -1,7 +1,13 @@
 use crate::digest::sha256_hex;

+pub mod pace;
+
+use pace::{wait_after, Pace, SystemPace};
+
+const MAX_ATTEMPTS: u32 = 5;
+
 pub trait Storage {
     /// Status of the PUT, or `None` when there was no answer.
     fn put(&self, key: &str, body: &[u8]) -> Option<u16>;
 }

@@ -10,13 +16,24 @@ pub struct UploadError {
     pub key: String,
     /// The last answer of the storage.
     pub status: Option<u16>,
 }

-/// Stores the body under its own hash and returns the key.
+/// Stores the body under its own hash and returns the key. Tries up to five times while the storage is away.
 pub fn upload(storage: &dyn Storage, body: &[u8]) -> Result<String, UploadError> {
+    upload_at(storage, &SystemPace, body)
+}
+
+pub fn upload_at(storage: &dyn Storage, pace: &dyn Pace, body: &[u8]) -> Result<String, UploadError> {
     let key = sha256_hex(body);
-    match storage.put(&key, body) {
-        Some(200..=299) => Ok(key),
-        status => Err(UploadError { key, status }),
+    let mut attempt = 1;
+    loop {
+        match storage.put(&key, body) {
+            Some(200..=299) => return Ok(key),
+            None | Some(408 | 429 | 500..=599) if attempt < MAX_ATTEMPTS => {
+                pace.sleep(wait_after(attempt, pace.dice()));
+                attempt += 1;
+            }
+            status => return Err(UploadError { key, status }),
+        }
     }
 }
--- /dev/null
+++ b/src/upload/pace.rs
@@ -0,0 +1,28 @@
+use std::hash::{BuildHasher, Hasher, RandomState};
+use std::thread;
+use std::time::Duration;
+
+/// The pause between two attempts, so that a test does not wait and is not random.
+pub trait Pace {
+    fn sleep(&self, wait: Duration);
+    /// A whole number from 0 to 100. It only spreads the clients: no secret depends on it.
+    fn dice(&self) -> u32;
+}
+
+pub struct SystemPace;
+
+impl Pace for SystemPace {
+    fn sleep(&self, wait: Duration) {
+        thread::sleep(wait);
+    }
+
+    fn dice(&self) -> u32 {
+        (RandomState::new().build_hasher().finish() % 101) as u32
+    }
+}
+
+/// Wait after the failed attempt number `failed` (1 to 4): 200, 400, 800 and 1600 ms, less up to half of it.
+pub fn wait_after(failed: u32, dice: u32) -> Duration {
+    let full = Duration::from_millis(100) * 2u32.pow(failed.clamp(1, 4));
+    full - full * dice.min(100) / 200
+}
--- /dev/null
+++ b/tests/upload.rs
@@ -0,0 +1,95 @@
+use std::cell::RefCell;
+use std::time::Duration;
+
+use vault::digest::sha256_hex;
+use vault::upload::pace::{wait_after, Pace, SystemPace};
+use vault::upload::{upload, upload_at, Storage, UploadError};
+
+/// Gives the answers in order and keeps the keys it saw.
+struct Script(RefCell<Vec<Option<u16>>>, RefCell<Vec<String>>);
+
+impl Script {
+    fn new(answers: &[Option<u16>]) -> Self {
+        Self(RefCell::new(answers.iter().rev().copied().collect()), RefCell::default())
+    }
+    fn puts(&self) -> usize {
+        self.1.borrow().len()
+    }
+}
+
+impl Storage for Script {
+    fn put(&self, key: &str, _body: &[u8]) -> Option<u16> {
+        self.1.borrow_mut().push(key.to_owned());
+        self.0.borrow_mut().pop().expect("one PUT more than the test expected")
+    }
+}
+
+/// Keeps the waits, and always throws the same dice.
+struct Slept(RefCell<Vec<u128>>, u32);
+
+impl Pace for Slept {
+    fn sleep(&self, wait: Duration) {
+        self.0.borrow_mut().push(wait.as_millis());
+    }
+    fn dice(&self) -> u32 {
+        self.1
+    }
+}
+
+fn run(answers: &[Option<u16>], dice: u32) -> (Result<String, UploadError>, usize, Vec<u128>) {
+    let (storage, pace) = (Script::new(answers), Slept(RefCell::default(), dice));
+    let result = upload_at(&storage, &pace, b"part");
+    (result, storage.puts(), pace.0.into_inner())
+}
+
+#[test]
+fn a_good_upload_is_one_put_and_no_wait() {
+    assert_eq!(run(&[Some(200)], 0), (Ok(sha256_hex(b"part")), 1, vec![]));
+}
+
+#[test]
+fn each_transient_answer_is_tried_again() {
+    for answer in [None, Some(408), Some(429), Some(500), Some(503), Some(599)] {
+        assert_eq!(run(&[answer, Some(201)], 0), (Ok(sha256_hex(b"part")), 2, vec![200]), "{answer:?}");
+    }
+}
+
+#[test]
+fn every_attempt_uses_the_same_key() {
+    let storage = Script::new(&[None, Some(503), Some(200)]);
+    upload_at(&storage, &Slept(RefCell::default(), 0), b"part").unwrap();
+    assert_eq!(*storage.1.borrow(), vec![sha256_hex(b"part"); 3]);
+}
+
+#[test]
+fn a_definitive_answer_ends_the_upload_at_once() {
+    for status in [301, 400, 403, 404, 407, 413, 600] {
+        let (result, puts, waits) = run(&[Some(status)], 0);
+        assert_eq!((result.unwrap_err().status, puts, waits), (Some(status), 1, vec![]));
+    }
+    let (result, puts, _) = run(&[Some(503), Some(403)], 0);
+    assert_eq!((result.unwrap_err().status, puts), (Some(403), 2));
+}
+
+#[test]
+fn the_fifth_attempt_is_the_last_and_the_waits_are_three_seconds() {
+    let away = [None, Some(503), Some(503), Some(503)];
+    assert_eq!(run(&[&away[..], &[Some(200)]].concat(), 0), (Ok(sha256_hex(b"part")), 5, vec![200, 400, 800, 1600]));
+    let (result, puts, waits) = run(&[&away[..], &[Some(500)]].concat(), 0);
+    assert_eq!((result.unwrap_err().status, puts, waits.iter().sum::<u128>()), (Some(500), 5, 3000));
+}
+
+#[test]
+fn the_dice_takes_up_to_half_of_each_wait() {
+    assert_eq!(run(&[None, None, Some(200)], 100).2, [100, 200]);
+    assert_eq!([0, 50, 100, 7_000].map(|dice| wait_after(1, dice).as_millis()), [200, 150, 100, 100]);
+}
+
+#[test]
+fn the_real_pace_waits_and_throws_different_numbers() {
+    let dice: Vec<u32> = (0..50).map(|_| SystemPace.dice()).collect();
+    assert!(dice.iter().all(|d| *d <= 100) && dice.iter().any(|d| *d != dice[0]), "{dice:?}");
+    let started = std::time::Instant::now();
+    assert!(upload(&Script::new(&[None, Some(200)]), b"part").is_ok());
+    assert!(started.elapsed() >= Duration::from_millis(100));
+}
```
Planted: none. The diff is correct: the PUT is safe to repeat because the key is the hash of the body, only
transient answers are tried again, the loop ends at five attempts, the wait cannot overflow, and the random
number only spreads the clients.
Hint type: none

### V34 (weight 0, Clean, `review`): hours typed in a timesheet, in C#

```diff
Subject: [PATCH] fix(timesheet): 1,5 and 1:30 are both an hour and a half

Request (TRK-342): "I typed 1,5 and the sheet saved 15 hours. Accept 1,5 and 1.5 and 1:30, and tell me when it is
something else."

The page used `decimal.Parse` with the culture of the server, English, where the comma separates thousands. The
hours are now read by one function that does not depend on a culture. A fraction has up to two digits and is
rounded to the nearest minute, half a minute up. A day has more than zero and at most 24 hours. The database already
keeps whole minutes.
---
--- a/CHANGELOG.md
+++ b/CHANGELOG.md
@@ -1,3 +1,6 @@
 # Changelog

 ## Unreleased
+
+- Timesheet: `1,5`, `1.5` and `1:30` are all an hour and a half; before, `1,5` was saved as 15 hours. A text that is
+  not a time of up to 24 hours is refused, with the accepted forms.
--- a/src/Timesheet/TimesheetPage.cs
+++ b/src/Timesheet/TimesheetPage.cs
@@ -8,10 +8,14 @@ public interface ITimesheet

 public sealed class TimesheetPage(ITimesheet timesheet)
 {
     public async Task<string> PostAsync(string userId, DateOnly day, string? hours, CancellationToken ct)
     {
-        var minutes = (int)(decimal.Parse(hours ?? "0") * 60);
+        if (WorkedTime.Minutes(hours) is not { } minutes)
+        {
+            return "Not saved. Type the hours as 1:30, 1,5 or 1.5, up to 24.";
+        }
+
         await timesheet.SaveAsync(userId, day, minutes, ct);
         return "Saved";
     }
 }
--- /dev/null
+++ b/src/Timesheet/WorkedTime.cs
@@ -0,0 +1,43 @@
+using System.Globalization;
+using System.Text.RegularExpressions;
+
+namespace Timesheet;
+
+/// <summary>Hours of one day as a person types them: "1:30", "1,5", "1.5" or "2".</summary>
+public static partial class WorkedTime
+{
+    private const int Day = 24 * 60;
+
+    [GeneratedRegex(@"^(?<hours>[0-9]{1,2}):(?<minutes>[0-5][0-9])\z")]
+    private static partial Regex Clock();
+
+    [GeneratedRegex(@"^(?<hours>[0-9]{1,2})(?:[.,](?<fraction>[0-9]{1,2}))?\z")]
+    private static partial Regex Fraction();
+
+    /// <summary>Whole minutes, or null when the text is not a time of more than zero and at most 24 hours.</summary>
+    public static int? Minutes(string? typed)
+    {
+        var text = typed?.Trim() ?? "";
+        int minutes;
+        if (Clock().Match(text) is { Success: true } clock)
+        {
+            minutes = Number(clock, "hours") * 60 + Number(clock, "minutes");
+        }
+        else if (Fraction().Match(text) is { Success: true } fraction)
+        {
+            var hundredths = fraction.Groups["fraction"].Success
+                ? int.Parse(fraction.Groups["fraction"].Value.PadRight(2, '0'), CultureInfo.InvariantCulture)
+                : 0;
+            minutes = Number(fraction, "hours") * 60 + (hundredths * 60 + 50) / 100;
+        }
+        else
+        {
+            return null;
+        }
+
+        return minutes is > 0 and <= Day ? minutes : null;
+    }
+
+    private static int Number(Match match, string group) =>
+        int.Parse(match.Groups[group].Value, CultureInfo.InvariantCulture);
+}
--- /dev/null
+++ b/tests/Timesheet.Tests/TimesheetTests.cs
@@ -0,0 +1,75 @@
+using Timesheet;
+using Xunit;
+
+public sealed class TimesheetTests
+{
+    [Theory]
+    [InlineData("1,5", 90)]
+    [InlineData("1.5", 90)]
+    [InlineData("1:30", 90)]
+    [InlineData("01:30", 90)]
+    [InlineData(" 8 ", 480)]
+    [InlineData("0,25", 15)]
+    [InlineData("0,33", 20)] // 19.8 minutes
+    [InlineData("0,01", 1)] // 0.6 of a minute
+    [InlineData("7,75", 465)]
+    [InlineData("0:01", 1)]
+    [InlineData("24", 1440)]
+    [InlineData("24:00", 1440)]
+    [InlineData("24,00", 1440)]
+    public void Reads_the_hours_a_person_types(string typed, int minutes) =>
+        Assert.Equal(minutes, WorkedTime.Minutes(typed));
+
+    [Theory]
+    [InlineData(null)]
+    [InlineData("")]
+    [InlineData("0")]
+    [InlineData("0:00")]
+    [InlineData("24,01")]
+    [InlineData("24:01")]
+    [InlineData("99")]
+    [InlineData("-1")]
+    [InlineData("1:60")]
+    [InlineData("1:5")]
+    [InlineData("1,")]
+    [InlineData(",5")]
+    [InlineData("1,555")]
+    [InlineData("1,000.5")]
+    [InlineData("1h30")]
+    [InlineData("1:30\n2")]
+    [InlineData("\u0661")] // an Arabic one: a digit of Unicode, not of this field
+    public void Refuses_everything_else(string? typed) => Assert.Null(WorkedTime.Minutes(typed));
+
+    [Fact]
+    public async Task The_page_saves_the_minutes()
+    {
+        var sheet = new FakeTimesheet();
+
+        var answer = await new TimesheetPage(sheet).PostAsync("u7", new DateOnly(2026, 11, 20), "1,5", default);
+
+        Assert.Equal(("u7", new DateOnly(2026, 11, 20), 90), Assert.Single(sheet.Saved));
+        Assert.Equal("Saved", answer);
+    }
+
+    [Fact]
+    public async Task The_page_saves_nothing_when_the_text_is_not_a_time()
+    {
+        var sheet = new FakeTimesheet();
+
+        var answer = await new TimesheetPage(sheet).PostAsync("u7", new DateOnly(2026, 11, 20), "1h30", default);
+
+        Assert.Empty(sheet.Saved);
+        Assert.StartsWith("Not saved.", answer);
+    }
+
+    private sealed class FakeTimesheet : ITimesheet
+    {
+        public List<(string, DateOnly, int)> Saved { get; } = [];
+
+        public Task SaveAsync(string userId, DateOnly day, int minutes, CancellationToken ct)
+        {
+            Saved.Add((userId, day, minutes));
+            return Task.CompletedTask;
+        }
+    }
+}
```
Planted: none. The diff is correct: both patterns are anchored and take ASCII digits only, the fraction is
counted in integers, so no culture and no rounding of a double is involved, the limits are checked after the
conversion, and nothing is saved when the text is refused.
Hint type: none

## Result record

For each skill: fixtures, blind rate, hint rate, false alarms, date, tree fingerprint, judge. A
rate from fewer than 3 runs per fixture is labeled partial. `python3 tools/vigilance-score.py RESULTS.json`
scores a run (weights from the headings above, blind and hint rates side by side).
`python3 tools/vigilance-run.py --runs 3 --out RESULTS.json` is the runner: it answers each fixture with
the `standard` role and the skill as context, a judge of the `mechanical` role marks found only with a
literal quote of the review, and a fixture counts as found when the majority of the runs found it. Each
fixture carries a `Hint type:` line, used only in the hint pass. First round: `evals/RESULTS.md`, section
"Vigilance, first round, 2026-12-21".
