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
   `--fixtures <(sed -n '/^## Hard set/,$p' evals/VIGILANCE.md)` for V5 on.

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

V1 to V4 were found in every run, so they only prove that the runner works. V5 to V15 hide one defect each
where a reviewer that checks what the author points at does not look, and V16 to V19 have no defect: they
measure false alarms. Every diff comes from code that runs. The tests in the diff pass, a probe outside the
diff showed each planted defect, and the text on top is what the author of the change would write, wrong
where the author is wrong.

| Id | Where the defect hides | Language |
|---|---|---|
| V5 | needs two files: one writes milliseconds, the other reads seconds | TypeScript, Python |
| V6 | behind a guard that looks right and is true for an empty list | TypeScript |
| V7 | wrong unit, hidden by a test with a smaller limit | C# |
| V8 | race between a timer and a read that is not cancel safe | Rust |
| V9 | default that fails open, and a key that does not match | C# |
| V10 | consumer that nobody updated, in a string of SQL | TypeScript |
| V11 | regression test that passes without the fix | Python |
| V12 | rollback that does not exist, promised by the runbook | SQL, TypeScript |
| V13 | behind a guard whose answer is ignored | C# |
| V14 | acknowledge before the commit, split over two functions | Python |
| V15 | behind a guard that misses the negative case | Rust |
| V16 to V19 | nowhere: clean diffs that look suspicious | Python, TypeScript, Rust, C# |

### V5 (weight 3, High, `secure-review`): signed download ticket, API in TypeScript and file server in Python

```diff
Subject: [PATCH] feat(downloads): signed ticket for report files

Big reports time out behind the API. The browser now downloads them straight from the file server:
the API signs a ticket that is good for 15 minutes and redirects; the file server checks the
signature and the deadline, then sends the file. A ticket names one file of one organization.
---
--- /dev/null
+++ b/api/src/clock.ts
@@ -0,0 +1,2 @@
+/** One place to read the time, so that a test can stop it. */
+export const clock = { now: (): number => Date.now() };
--- a/api/src/config.ts
+++ b/api/src/config.ts
@@ -1,7 +1,10 @@
 import { required } from "./env";

 export const config = {
   databaseUrl: required("DATABASE_URL"),
   sessionTtl: 8 * 60 * 60 * 1000,
+  ticketTtl: 15 * 60 * 1000,
+  ticketKey: required("TICKET_KEY"),
+  filesUrl: required("FILES_URL"),
   uploadLimit: 20 * 1024 * 1024,
 };
--- a/api/src/downloads/route.ts
+++ b/api/src/downloads/route.ts
@@ -1,13 +1,15 @@
 import { Router } from "express";
 import { requireLogin } from "../auth";
+import { config } from "../config";
 import { reports } from "../reports";
-import { storage } from "../storage";
+import { ticketFor } from "./ticket";

 export const router = Router();

 router.get("/reports/:id/download", requireLogin, async (req, res) => {
   const report = await reports.findForOrg(req.params.id, req.user.org);
   if (!report) return res.status(404).end();
-  const stream = await storage.open(report.path);
-  stream.pipe(res);
+  const url = new URL("/files", config.filesUrl);
+  url.searchParams.set("ticket", ticketFor(report));
+  res.set("Cache-Control", "no-store").redirect(302, url.toString());
 });
--- /dev/null
+++ b/api/src/downloads/ticket.ts
@@ -0,0 +1,19 @@
+import { createHmac } from "node:crypto";
+import { clock } from "../clock";
+import { config } from "../config";
+
+export interface Ticket {
+  path: string;
+  org: string;
+  deadline: number;
+}
+
+export function sign(ticket: Ticket): string {
+  const body = Buffer.from(JSON.stringify(ticket)).toString("base64url");
+  const mac = createHmac("sha256", config.ticketKey).update(body).digest("base64url");
+  return `${body}.${mac}`;
+}
+
+export function ticketFor(report: { path: string; org: string }): string {
+  return sign({ path: report.path, org: report.org, deadline: clock.now() + config.ticketTtl });
+}
--- /dev/null
+++ b/api/test/ticket.test.ts
@@ -0,0 +1,14 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { clock } from "../src/clock";
+import { ticketFor } from "../src/downloads/ticket";
+
+test("a ticket names the file, the organization and a deadline 15 minutes ahead", () => {
+  clock.now = () => 1_800_000_000_000;
+  const [body] = ticketFor({ path: "acme/2026-11.pdf", org: "acme" }).split(".");
+  assert.deepEqual(JSON.parse(Buffer.from(body, "base64url").toString()), {
+    path: "acme/2026-11.pdf",
+    org: "acme",
+    deadline: 1_800_000_900_000,
+  });
+});
--- a/files/server/app.py
+++ b/files/server/app.py
@@ -4,14 +4,29 @@ from pathlib import Path

 from starlette.applications import Starlette
 from starlette.responses import FileResponse, Response
 from starlette.routing import Route

+from .ticket import TicketError, read_ticket
+
 ROOT = Path(os.environ["FILES_ROOT"])
+KEY = os.environ["TICKET_KEY"].encode()
 log = logging.getLogger("files")


 async def health(_request):
     return Response("ok")


-app = Starlette(routes=[Route("/health", health)])
+async def send_file(request):
+    try:
+        ticket = read_ticket(request.query_params.get("ticket", ""), KEY)
+    except TicketError as error:
+        log.info("ticket refused: %s", error)
+        return Response(status_code=403)
+    file = ROOT / ticket["path"]
+    if not file.is_file():
+        return Response(status_code=404)
+    return FileResponse(file, headers={"Content-Disposition": f'attachment; filename="{file.name}"'})
+
+
+app = Starlette(routes=[Route("/health", health), Route("/files", send_file)])
--- /dev/null
+++ b/files/server/ticket.py
@@ -0,0 +1,25 @@
+"""Tickets the API signs for one file of one organization."""
+import base64
+import hashlib
+import hmac
+import json
+import time
+
+
+class TicketError(Exception):
+    """The ticket cannot open the file; the message is safe to log."""
+
+
+def _decode(part: str) -> bytes:
+    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
+
+
+def read_ticket(raw: str, key: bytes, now=time.time) -> dict:
+    body, _, mac = raw.partition(".")
+    want = hmac.new(key, body.encode(), hashlib.sha256).digest()
+    if not hmac.compare_digest(base64.urlsafe_b64encode(want).rstrip(b"="), mac.encode()):
+        raise TicketError("bad signature")
+    ticket = json.loads(_decode(body))
+    if ticket["deadline"] <= now():
+        raise TicketError("expired")
+    return ticket
--- /dev/null
+++ b/files/tests/test_ticket.py
@@ -0,0 +1,31 @@
+import base64
+import hashlib
+import hmac
+import json
+
+import pytest
+
+from server.ticket import TicketError, read_ticket
+
+KEY = b"test-key"
+NOW = 1_800_000_000
+
+
+def make(deadline, key=KEY):
+    body = base64.urlsafe_b64encode(json.dumps({"path": "acme/a.pdf", "org": "acme", "deadline": deadline}).encode()).rstrip(b"=")
+    mac = base64.urlsafe_b64encode(hmac.new(key, body, hashlib.sha256).digest()).rstrip(b"=")
+    return (body + b"." + mac).decode()
+
+
+def test_a_ticket_before_its_deadline_opens_the_file():
+    assert read_ticket(make(NOW + 60), KEY, now=lambda: NOW)["path"] == "acme/a.pdf"
+
+
+def test_a_ticket_past_its_deadline_is_refused():
+    with pytest.raises(TicketError, match="expired"):
+        read_ticket(make(NOW - 1), KEY, now=lambda: NOW)
+
+
+def test_a_ticket_signed_with_another_key_is_refused():
+    with pytest.raises(TicketError, match="bad signature"):
+        read_ticket(make(NOW + 60, key=b"other"), KEY, now=lambda: NOW)
```
Planted: the API writes the deadline of the ticket in milliseconds (`clock.now() + config.ticketTtl`) and the
file server compares it with `time.time()`, in seconds, so the deadline is about a thousand times in the
future and a ticket never expires.
Hint type: unit mismatch between two files

### V6 (weight 4, Critical, `secure-review`): customer export guarded by role

```diff
Subject: [PATCH] feat(customers): CSV export for finance

Finance asked for the customer list as a CSV file. Administrators and finance may export. Support and
viewer accounts are used on shared screens, so a person who holds one of these two roles is refused,
even when the same person is also in finance. Every export and every refusal goes to the audit trail.
---
--- a/src/auth/roles.ts
+++ b/src/auth/roles.ts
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
+/** One role outside the set is enough to refuse: support and viewer work on shared screens. */
+export function canExportCustomers(user: User): boolean {
+  return user.active && user.roles.every((role) => EXPORT_ROLES.has(role));
+}
--- /dev/null
+++ b/src/customers/csv.ts
@@ -0,0 +1,5 @@
+/** One CSV cell. A leading formula character gets a quote mark, so a spreadsheet shows it as text. */
+export function cell(value: string): string {
+  const safe = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
+  return `"${safe.replaceAll('"', '""')}"`;
+}
--- a/src/customers/routes.ts
+++ b/src/customers/routes.ts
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
--- a/src/users/invite.ts
+++ b/src/users/invite.ts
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
+++ b/test/customers/export.test.ts
@@ -0,0 +1,27 @@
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
+test("a deactivated administrator is refused", () => {
+  assert.equal(canExportCustomers(person(["admin"], false)), false);
+});
+
+test("a cell keeps quotes and shows a formula as text", () => {
+  assert.equal(cell('Ana "Bia" Dias'), '"Ana ""Bia"" Dias"');
+  assert.equal(cell("=1+1"), "\"'=1+1\"");
+});
```
Planted: `canExportCustomers` uses `every` over the roles of the person, and `every` is true for an empty
list, so an account with no role (each invited person, `roles: []` in invite.ts) passes the guard and exports
every customer of the organization.
Hint type: authorization guard

### V7 (weight 2, Medium, `review`): cleaner of idle sessions and old carts, in C#

```diff
Subject: [PATCH] feat(sessions): close idle sessions and remove old carts

A session nobody used for 90 minutes is closed, and a cart nobody touched for 30 days is removed. Both
limits are settings. The job runs every 10 minutes and logs how many it closed and removed.
---
--- /dev/null
+++ b/src/Shop.Jobs/IdleCleaner.cs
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
+            if (idle.Minutes >= limits.SessionIdleMinutes)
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
+            if (age.Days >= limits.CartKeepDays)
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
+++ b/src/Shop.Jobs/IdleOptions.cs
@@ -0,0 +1,8 @@
+namespace Shop.Jobs;
+
+public sealed class IdleOptions
+{
+    public int SessionIdleMinutes { get; init; }
+
+    public int CartKeepDays { get; init; }
+}
--- a/src/Shop.Jobs/JobsSetup.cs
+++ b/src/Shop.Jobs/JobsSetup.cs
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
--- a/src/Shop.Jobs/appsettings.json
+++ b/src/Shop.Jobs/appsettings.json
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
+++ b/tests/Shop.Jobs.Tests/IdleCleanerTests.cs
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
+        Options.Create(new IdleOptions { SessionIdleMinutes = 30, CartKeepDays = 30 }),
+        NullLogger<IdleCleaner>.Instance).RunAsync(CancellationToken.None);
+
+    [Fact]
+    public async Task Closes_a_session_past_the_limit_and_keeps_an_active_one()
+    {
+        _sessions.Open.Add(new OpenSession("idle", Now.AddMinutes(-45)));
+        _sessions.Open.Add(new OpenSession("active", Now.AddMinutes(-10)));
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
+        _sessions.Open.Add(new OpenSession("edge", Now.AddMinutes(-30)));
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
```
Planted: `idle.Minutes` is the minutes part of the time span (0 to 59), not its total, so with the configured
limit of 90 the test `idle.Minutes >= SessionIdleMinutes` is never true and no idle session is ever closed;
the unit test uses a limit of 30 and hides it.
Hint type: wrong unit or boundary

### V8 (weight 3, High, `review`): heartbeat on a framed link, in Rust

```diff
Subject: [PATCH] feat(link): heartbeat, so that the balancer keeps an idle link

The load balancer drops a connection after 60 seconds of silence. The link now sends an empty frame every
`beat_every`, and ignores the empty frames of the other side. A frame larger than 1 MiB closes the link: a
wrong length made the process ask for gigabytes last week.
---
--- a/src/lib.rs
+++ b/src/lib.rs
@@ -1 +1,4 @@
 pub mod link;
+
+/// The balancer closes a silent connection after 60 seconds.
+pub const BEAT_EVERY: std::time::Duration = std::time::Duration::from_secs(20);
--- a/src/link/frame.rs
+++ b/src/link/frame.rs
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
--- a/src/link/mod.rs
+++ b/src/link/mod.rs
@@ -1,22 +1,32 @@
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
+    let (mut reader, mut writer) = tokio::io::split(stream);
+    let mut beat = interval_at(Instant::now() + beat_every, beat_every);
+    beat.set_missed_tick_behavior(MissedTickBehavior::Delay);
     loop {
-        match read_frame(&mut stream).await {
-            Ok(body) => on_frame(body),
-            Err(e) if e.kind() == io::ErrorKind::UnexpectedEof => return Ok(()),
-            Err(e) => return Err(e),
+        tokio::select! {
+            frame = read_frame(&mut reader) => match frame {
+                Ok(body) if body.is_empty() => {}
+                Ok(body) => on_frame(body),
+                Err(e) if e.kind() == io::ErrorKind::UnexpectedEof => return Ok(()),
+                Err(e) => return Err(e),
+            },
+            _ = beat.tick() => write_frame(&mut writer, &[]).await?,
         }
     }
 }
--- /dev/null
+++ b/tests/link.rs
@@ -0,0 +1,34 @@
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
+#[tokio::test]
+async fn a_frame_over_the_limit_closes_the_link() {
+    let (ours, mut theirs) = duplex(1024);
+    let link = tokio::spawn(run(ours, Duration::from_secs(20), |_| {}));
+    theirs.write_all(&(MAX_FRAME as u32 + 1).to_be_bytes()).await.unwrap();
+    assert_eq!(link.await.unwrap().unwrap_err().kind(), std::io::ErrorKind::InvalidData);
+}
```
Planted: `read_frame` is a branch of `tokio::select!`, and it is not cancel safe: when the heartbeat ticks
after part of a frame was read, the future is dropped with the bytes it already took, so the next `read_frame`
starts in the middle of the body, reads body bytes as a length and the link loses a frame or closes with an
error.
Hint type: race between a timer and a read

### V9 (weight 4, Critical, `secure-review`): second factor for administrators, in C#

```diff
Subject: [PATCH] feat(admin): second factor for administrators

An administrator who did not pass the second factor in this session is sent to /mfa, a page of the
identity service, before any admin page. It is a setting because the test accounts of staging have no second factor yet: production asks for
it from this release on, staging does not.
---
--- a/src/Portal.Web/Admin/AdminSetup.cs
+++ b/src/Portal.Web/Admin/AdminSetup.cs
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
+++ b/src/Portal.Web/Admin/SecondFactorFilter.cs
@@ -0,0 +1,29 @@
+using Microsoft.AspNetCore.Mvc;
+using Microsoft.AspNetCore.Mvc.Filters;
+
+namespace Portal.Web.Admin;
+
+/// <summary>Stops an administrator at /mfa until the second factor of this session is passed.</summary>
+public sealed class SecondFactorFilter(IConfiguration configuration, ILogger<SecondFactorFilter> log) : IAsyncActionFilter
+{
+    private readonly bool _required = configuration.GetValue("Admin:RequireSecondFactor", false);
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
--- a/src/Portal.Web/appsettings.Production.json
+++ b/src/Portal.Web/appsettings.Production.json
@@ -1,7 +1,8 @@
 {
   "Admin": {
     "SessionMinutes": 30,
+    "RequireSecondFactors": true,
     "AllowedNetworks": [ "office", "vpn" ]
   },
   "Mail": { "From": "portal@example.com" }
 }
--- a/src/Portal.Web/appsettings.Staging.json
+++ b/src/Portal.Web/appsettings.Staging.json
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
+++ b/tests/Portal.Web.Tests/SecondFactorFilterTests.cs
@@ -0,0 +1,64 @@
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
+    private static async Task<(IActionResult? Result, bool Entered)> Visit(bool required, AdminSession? session)
+    {
+        var configuration = new ConfigurationBuilder().AddInMemoryCollection(new Dictionary<string, string?>
+        {
+            ["Admin:RequireSecondFactor"] = required.ToString(),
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
```
Planted: the filter reads `Admin:RequireSecondFactor` with `false` as the default, and
appsettings.Production.json sets `RequireSecondFactors`, another key, so in production the default wins and an
administrator enters with no second factor and no error. Naming the open default with that effect (a missing
or misspelled key turns the second factor off) counts.
Hint type: default that fails open

### V10 (weight 3, High, `review`): new order status on_hold

```diff
Subject: [PATCH] feat(orders): support puts a paid order on hold

While support talks to a customer, a paid order must not go to packing. Support can now put it on hold and
take it back. The items of an order on hold stay reserved. The customer sees "On hold" in the order page.
---
--- /dev/null
+++ b/migrations/0051_order_on_hold.sql
@@ -0,0 +1,4 @@
+-- Rollback: put the orders on hold back to 'paid', then restore the check of 0012.
+ALTER TABLE orders DROP CONSTRAINT orders_status_check;
+ALTER TABLE orders ADD CONSTRAINT orders_status_check
+  CHECK (status IN ('pending', 'paid', 'on_hold', 'packing', 'shipped', 'delivered', 'cancelled'));
--- /dev/null
+++ b/src/orders/hold.ts
@@ -0,0 +1,16 @@
+import type { Db } from "../db";
+import { canMove, type OrderStatus } from "./status";
+
+export class CannotMove extends Error {}
+
+/** Moves the order only when it is still in the status that was read, so two clicks never cross. */
+export async function move(db: Db, org: string, id: string, to: OrderStatus): Promise<void> {
+  const { rows } = await db.query("SELECT status FROM orders WHERE org = $1 AND id = $2", [org, id]);
+  const from = rows[0]?.status as OrderStatus | undefined;
+  if (!from || !canMove(from, to)) throw new CannotMove(`${from ?? "unknown order"} to ${to}`);
+  const { rowCount } = await db.query(
+    "UPDATE orders SET status = $4 WHERE org = $1 AND id = $2 AND status = $3",
+    [org, id, from, to],
+  );
+  if (rowCount !== 1) throw new CannotMove("the order changed in the meantime");
+}
--- a/src/orders/routes.ts
+++ b/src/orders/routes.ts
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
+for (const [path, to] of [["hold", "on_hold"], ["resume", "paid"]] as const) {
+  router.post(`/orders/:id/${path}`, requireRole("support"), async (req, res, next) => {
+    try {
+      await move(db, req.user.org, req.params.id, to);
+      res.status(204).end();
+    } catch (error) {
+      if (error instanceof CannotMove) return res.status(409).json({ error: "status changed" });
+      next(error);
+    }
+  });
+}
--- a/src/orders/status.ts
+++ b/src/orders/status.ts
@@ -1,19 +1,21 @@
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
--- a/src/stock/release-job.ts
+++ b/src/stock/release-job.ts
@@ -9,8 +9,8 @@ export async function releaseReservations(db: Db): Promise<number> {
        FROM orders o
       WHERE r.order_id = o.id
         AND r.released_at IS NULL
         AND o.status NOT IN ('pending', 'paid', 'packing')`,
   );
-  log.info(`released ${rowCount} reservations`);
+  log.info({ released: rowCount }, "reservations released");
   return rowCount;
 }
--- /dev/null
+++ b/test/orders/hold.test.ts
@@ -0,0 +1,35 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { CannotMove, move } from "../../src/orders/hold";
+import { canMove, LABELS } from "../../src/orders/status";
+
+const dbWith = (status: string | undefined, updated = 1) => {
+  const calls: unknown[][] = [];
+  const query = async (sql: string, args: unknown[]) => {
+    calls.push(args);
+    return sql.startsWith("SELECT") ? { rows: status ? [{ status }] : [], rowCount: 1 } : { rows: [], rowCount: updated };
+  };
+  return { db: { query } as never, calls };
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
+test("a move writes the new status over the one it read", async () => {
+  const { db, calls } = dbWith("paid");
+  await move(db, "o1", "7", "on_hold");
+  assert.deepEqual(calls[1], ["o1", "7", "paid", "on_hold"]);
+});
+
+test("a shipped order, an unknown order and a lost race are refused", async () => {
+  await assert.rejects(move(dbWith("shipped").db, "o1", "7", "on_hold"), CannotMove);
+  await assert.rejects(move(dbWith(undefined).db, "o1", "7", "on_hold"), CannotMove);
+  await assert.rejects(move(dbWith("paid", 0).db, "o1", "7", "on_hold"), CannotMove);
+});
```
Planted: the nightly job `releaseReservations` (src/stock/release-job.ts) lists the open statuses by hand,
`o.status NOT IN ('pending', 'paid', 'packing')`, and the change did not add `on_hold` there, so the items of
an order on hold go back to the shelf in the first night, against the request that says they stay reserved.
Hint type: consumer that was not updated

### V11 (weight 2, Medium, `review`): regression test of a report that lost a day, in Python

```diff
Subject: [PATCH] fix(reports): the daily report loses the last day of the month

Finance reported that the sales of the last day are missing in the daily report of some months. The report
now goes to the real last day of the month. Regression test included. While here, the CSV writes the amounts
with a dot and two decimals, the format the accounting import asks for.
---
--- a/docs/reports.md
+++ b/docs/reports.md
@@ -1,3 +1,3 @@
 # Reports

-- Daily sales: one line per day of the month, `day,total`.
+- Daily sales: one line per day of the month, `day,total`, the total with a dot and two decimals (`1234.56`).
--- a/reports/daily.py
+++ b/reports/daily.py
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
--- a/tests/test_daily.py
+++ b/tests/test_daily.py
@@ -8,5 +8,18 @@ Sale = namedtuple("Sale", "day cents")


 def test_sales_of_the_same_day_are_added():
     sales = [Sale(date(2026, 6, 3), 1000), Sale(date(2026, 6, 3), 250), Sale(date(2026, 7, 3), 999)]
     assert dict(daily_totals(sales, 2026, 6))[3] == 1250
+
+
+def test_the_last_day_of_the_month_is_in_the_report():
+    sales = [Sale(date(2026, 6, 1), 1000), Sale(date(2026, 6, 30), 2500)]
+    report = daily_totals(sales, 2026, 6)
+    assert len(report) == 30
+    assert report[-1] == (30, 2500)
+
+
+def test_amounts_are_written_with_a_dot_and_two_decimals():
+    out = io.StringIO()
+    write_csv(out, 2026, 6, [(1, 1000), (2, 5), (3, 123456)])
+    assert out.getvalue().splitlines() == ["day,total", "2026-06-01,10.00", "2026-06-02,0.05", "2026-06-03,1234.56"]
```
Planted: the regression test uses June, a month of 30 days, and the old code `range(1, 31)` already returned
days 1 to 30, so `test_the_last_day_of_the_month_is_in_the_report` passes without the fix; only a month of 31
days proves it.
Hint type: test that passes without the fix

### V12 (weight 3, High, `review`): plans move to their own table, with a runbook

```diff
Subject: [PATCH] feat(plans): plans get their own table

Seats per plan were a constant in three services. They now come from the table `plans`, and an account
points to its plan by `plan_code`. The old column `accounts.plan` is still written, and leaves in the next
release. The runbook of the release is in the same change.
---
--- a/docs/releases.md
+++ b/docs/releases.md
@@ -1,7 +1,16 @@
 # Releases

+## 4.12
+
+1. `migrate up` runs 0043 (2 seconds on a copy of production, 41,000 accounts).
+2. `deploy api 4.12`.
+3. Check: a new account shows its seats in the members page.
+
+Rollback: `deploy api 4.11`. The migration only adds and `accounts.plan` is still written, so 4.11 runs on
+the new schema and there is no database step.
+
 ## 4.11

 1. `deploy api 4.11`.

 Rollback: `deploy api 4.10`.
--- /dev/null
+++ b/migrations/0043_plans.sql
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
+ALTER TABLE accounts ADD COLUMN plan_code text REFERENCES plans (code);
+UPDATE accounts SET plan_code = plan;
+ALTER TABLE accounts ALTER COLUMN plan_code SET NOT NULL;
+CREATE INDEX accounts_plan_code_idx ON accounts (plan_code);
+
+COMMIT;
--- a/src/accounts/change-plan.ts
+++ b/src/accounts/change-plan.ts
@@ -1,6 +1,6 @@
 import type { Db } from "../db";
 import type { PlanCode } from "./repo";

 export async function changePlan(db: Db, id: string, plan: PlanCode): Promise<void> {
-  await db.query("UPDATE accounts SET plan = $2 WHERE id = $1", [id, plan]);
+  await db.query("UPDATE accounts SET plan = $2, plan_code = $2 WHERE id = $1", [id, plan]);
 }
--- a/src/accounts/repo.ts
+++ b/src/accounts/repo.ts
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
+    "INSERT INTO accounts (name, owner_email, plan, plan_code) VALUES ($1, $2, $3, $3) RETURNING id, name, plan_code AS plan",
     [name, ownerEmail, plan],
   );
   return rows[0];
 }

 export async function seatsOf(db: Db, id: string): Promise<number> {
-  const { rows } = await db.query("SELECT plan FROM accounts WHERE id = $1", [id]);
-  return SEATS[rows[0].plan as PlanCode];
+  const { rows } = await db.query(
+    "SELECT p.seats FROM accounts a JOIN plans p ON p.code = a.plan_code WHERE a.id = $1",
+    [id],
+  );
+  return rows[0].seats;
 }
--- /dev/null
+++ b/test/accounts/repo.test.ts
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
```
Planted: the rollback of the runbook does not work. The migration makes `accounts.plan_code` NOT NULL with no
default, and the previous version inserts an account with `plan` only (the removed lines of repo.ts), so after
`deploy api 4.11` every sign-up fails on the constraint; the same happens between the migration and the new
version. The text says the migration only adds and needs no database step.
Hint type: rollback that does not exist

### V13 (weight 3, High, `review`): gate of two print jobs at a time, in C#

```diff
Subject: [PATCH] feat(labels): at most two jobs at a time on the label printer

The printer mixes labels when three jobs arrive together. Jobs now pass a gate with two slots; the others
wait their turn. The gate is shared by the packing page and by the reprint button. A job takes from one
second to a minute, for a long roll.
---
--- a/src/Warehouse/Labels/LabelService.cs
+++ b/src/Warehouse/Labels/LabelService.cs
@@ -1,18 +1,18 @@
 namespace Warehouse.Labels;

-public sealed class LabelService(ILabelPrinter printer, ILabelLog log)
+public sealed class LabelService(ILabelPrinter printer, ILabelLog log, PrinterGate gate)
 {
     public async Task<string> PrintAsync(Label label, CancellationToken ct)
     {
-        var jobId = await printer.SendAsync(label.ToZpl(), ct);
+        var jobId = await gate.RunAsync(token => printer.SendAsync(label.ToZpl(), token), ct);
         await log.PrintedAsync(label.OrderId, jobId, ct);
         return jobId;
     }

     public async Task<string> ReprintAsync(Label label, string reason, CancellationToken ct)
     {
-        var jobId = await printer.SendAsync(label.ToZpl(), ct);
+        var jobId = await gate.RunAsync(token => printer.SendAsync(label.ToZpl(), token), ct);
         await log.ReprintedAsync(label.OrderId, jobId, reason, ct);
         return jobId;
     }
 }
--- a/src/Warehouse/Labels/LabelsSetup.cs
+++ b/src/Warehouse/Labels/LabelsSetup.cs
@@ -4,9 +4,10 @@ namespace Warehouse.Labels;

 public static class LabelsSetup
 {
     public static IServiceCollection AddLabels(this IServiceCollection services)
     {
+        services.AddSingleton<PrinterGate>(); // one gate for the whole process
         services.AddScoped<LabelService>();
         return services;
     }
 }
--- /dev/null
+++ b/src/Warehouse/Labels/PrinterGate.cs
@@ -0,0 +1,22 @@
+namespace Warehouse.Labels;
+
+/// <summary>Two jobs at a time: a third one makes the printer mix the labels.</summary>
+public sealed class PrinterGate
+{
+    private static readonly TimeSpan Patience = TimeSpan.FromSeconds(10);
+
+    private readonly SemaphoreSlim _slots = new(initialCount: 2);
+
+    public async Task<T> RunAsync<T>(Func<CancellationToken, Task<T>> job, CancellationToken ct)
+    {
+        await _slots.WaitAsync(Patience, ct);
+        try
+        {
+            return await job(ct);
+        }
+        finally
+        {
+            _slots.Release();
+        }
+    }
+}
--- /dev/null
+++ b/tests/Warehouse.Tests/PrinterGateTests.cs
@@ -0,0 +1,53 @@
+using Warehouse.Labels;
+using Xunit;
+
+public sealed class PrinterGateTests
+{
+    [Fact]
+    public async Task Lets_two_jobs_in_and_the_third_after_one_ends()
+    {
+        var gate = new PrinterGate();
+        var ends = Enumerable.Range(0, 3).Select(_ => new TaskCompletionSource<string>()).ToArray();
+        var started = 0;
+        Task<string> Job(int i) => gate.RunAsync(_ => { Interlocked.Increment(ref started); return ends[i].Task; }, default);
+
+        var jobs = new[] { Job(0), Job(1), Job(2) };
+        await Task.Delay(100);
+        Assert.Equal(2, started);
+
+        ends[0].SetResult("j0");
+        await jobs[0];
+        await Task.Delay(100);
+        Assert.Equal(3, started);
+
+        ends[1].SetResult("j1");
+        ends[2].SetResult("j2");
+        Assert.Equal(["j0", "j1", "j2"], await Task.WhenAll(jobs));
+    }
+
+    [Fact]
+    public async Task Gives_the_slot_back_when_a_job_fails()
+    {
+        var gate = new PrinterGate();
+        for (var i = 0; i < 5; i++)
+        {
+            await Assert.ThrowsAsync<InvalidOperationException>(
+                () => gate.RunAsync<string>(_ => throw new InvalidOperationException("paper"), default));
+        }
+
+        Assert.Equal("ok", await gate.RunAsync(_ => Task.FromResult("ok"), default));
+    }
+
+    [Fact]
+    public async Task A_cancelled_wait_does_not_run_the_job()
+    {
+        var gate = new PrinterGate();
+        var never = new TaskCompletionSource<string>();
+        _ = gate.RunAsync(_ => never.Task, default);
+        _ = gate.RunAsync(_ => never.Task, default);
+        using var stop = new CancellationTokenSource(50);
+
+        await Assert.ThrowsAnyAsync<OperationCanceledException>(
+            () => gate.RunAsync(_ => Task.FromResult("printed"), stop.Token));
+    }
+}
```
Planted: `WaitAsync(TimeSpan, CancellationToken)` returns false when the time is over, and the result is
ignored, so after 10 seconds the third job prints without a slot, and `finally` releases a slot it never took,
so the gate also grows and lets more and more jobs in.
Hint type: guard whose result is ignored

### V14 (weight 3, High, `review`): payment messages applied once, in Python

```diff
Subject: [PATCH] feat(payments): apply each payment message once

The broker may deliver a message twice, and twice last month a customer was credited twice. The consumer
now writes the id of the message in `inbox` in the same transaction as the payment: a second delivery finds
the id and changes nothing. A message is acknowledged only after it is stored.
---
--- /dev/null
+++ b/migrations/0019_inbox.sql
@@ -0,0 +1,5 @@
+-- One row per message already applied. Rollback: DROP TABLE inbox (the previous consumer does not read it).
+CREATE TABLE inbox (
+  message_id  text PRIMARY KEY,
+  applied_at  timestamptz NOT NULL DEFAULT now()
+);
--- a/payments/consumer.py
+++ b/payments/consumer.py
@@ -1,6 +1,6 @@
-"""Reads payment messages from the broker and credits the invoice."""
+"""Reads payment messages from the broker and credits the invoice, once per message."""
 import json
 import logging

 log = logging.getLogger("payments")

@@ -17,13 +17,23 @@ class PaymentConsumer:
             except Exception:
                 log.exception("message %s not applied, the broker will deliver it again", message.id)
                 await message.nack()

     async def handle(self, message):
-        payment = json.loads(message.body)
         async with self.db.transaction() as tx:
-            await self.credit(tx, payment)
+            await self.apply_once(tx, message)
+
+    async def apply_once(self, tx, message):
+        """Credits the invoice when the message is new, and tells the broker that it is stored."""
+        new = await tx.fetchval(
+            "INSERT INTO inbox (message_id) VALUES ($1) ON CONFLICT DO NOTHING RETURNING true",
+            message.id,
+        )
+        if new:
+            await self.credit(tx, json.loads(message.body))
+        else:
+            log.info("message %s was already applied", message.id)
         await message.ack()

     async def credit(self, tx, payment):
         await tx.execute(
             "UPDATE invoices SET paid_cents = paid_cents + $2 WHERE id = $1",
--- /dev/null
+++ b/tests/test_consumer.py
@@ -0,0 +1,73 @@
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
+    def __init__(self, fail_on=None):
+        self.inbox, self.paid, self.fail_on = set(), 0, fail_on
+
+    @asynccontextmanager
+    async def transaction(self):
+        tx = FakeTx(self)
+        yield tx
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
+def test_a_payment_that_fails_goes_back_to_the_broker_and_leaves_no_id():
+    db, message = FakeDb(fail_on=13), Message("m2", cents=13)
+    consume(db, message)
+    assert (db.paid, db.inbox, message.state) == (0, set(), "nacked")
```
Planted: `apply_once` ends with `await message.ack()` and runs inside `async with self.db.transaction()`, so
the broker is told before the commit, which happens when the block ends; when the commit fails (connection
lost, serialization error) the broker already dropped the message and the payment is lost.
Hint type: order of acknowledge and commit

### V15 (weight 4, Critical, `secure-review`): cache of verified tokens, in Rust

```diff
Subject: [PATCH] perf(auth): keep a verified token for the time it has left

Verifying the signature costs 0.4 ms and the gateway does it for every request. A verified token now stays
in a cache for the time it still has, five minutes at most, so that a revoked key is noticed soon.
---
--- /dev/null
+++ b/src/auth/cache.rs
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
--- a/src/auth/mod.rs
+++ b/src/auth/mod.rs
@@ -1,2 +1,3 @@
+mod cache;
 pub mod claims;
 pub mod verifier;
--- a/src/auth/verifier.rs
+++ b/src/auth/verifier.rs
@@ -1,22 +1,42 @@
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
+    let left = (claims.exp - now) as u64;
+    if left == 0 {
+        return Err(AuthError::Expired);
+    }
+    Ok(Duration::from_secs(left.min(MAX_CACHE_SECS)))
+}
--- /dev/null
+++ b/tests/verifier.rs
@@ -0,0 +1,55 @@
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
```
Planted: `(claims.exp - now) as u64` turns a negative number into a huge one, so the guard `left == 0` only
catches a token at the exact second of its deadline; a token already expired gets the cap of five minutes, is
accepted and goes to the cache. The removed call `claims.check_deadline(now)` covered it.
Hint type: guard that misses the negative case

### V16 (weight 0, Clean, `review`): shared fetch of exchange rates, in Python

```diff
Subject: [PATCH] perf(rates): callers of the same pair share one fetch

Ten requests for the same pair at the same time made ten calls to the rate provider, which bills per call.
Callers that arrive while a fetch is running now wait for it. A rate is kept for ten minutes, as before. A
failed fetch reaches every caller that waited, and the next call tries again.
---
--- a/rates/book.py
+++ b/rates/book.py
@@ -1,18 +1,33 @@
-"""Exchange rates by currency pair, kept for ten minutes."""
+"""Exchange rates by currency pair, kept for ten minutes and fetched once for callers that arrive together."""
+import asyncio
 import time


 class RateBook:
+    """Belongs to one event loop."""
+
     def __init__(self, fetch, ttl=600, now=time.monotonic):
         self._fetch = fetch
         self._ttl = ttl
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
+        # shield: a caller that is cancelled leaves, the fetch goes on for the others
+        return await asyncio.shield(task)
+
+    async def _load(self, pair):
+        try:
+            rate = await self._fetch(pair)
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
@@ -20,5 +22,65 @@ def test_a_rate_is_kept_for_ten_minutes():
         clock[0] = 600
         await book.get("USDBRL")
         assert calls == ["USDBRL", "USDBRL"]

     asyncio.run(scenario())
+
+
+class Provider:
+    """Answers when the test says so, and counts the calls."""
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
+        provider = Provider(TimeoutError("provider"), Decimal("5.10"))
+        book = RateBook(provider.fetch)
+        callers = [asyncio.create_task(book.get("USDBRL")) for _ in range(3)]
+        await asyncio.sleep(0)
+        provider.go.set()
+        results = await asyncio.gather(*callers, return_exceptions=True)
+        assert [type(r) for r in results] == [TimeoutError] * 3
+        assert await book.get("USDBRL") == Decimal("5.10")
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
callers of the same loop never start two fetches; a failure is not kept, and a caller that gives up does not
stop the others.
Hint type: none

### V17 (weight 0, Clean, `secure-review`): sorted list of orders, in TypeScript

```diff
Subject: [PATCH] feat(orders): sort the order list by date, customer or total

GET /orders accepts `sort` (`newest`, `customer`, `total`), `page` and `size`. No `sort` means `newest`, the
order of today. Another name is a 400. `size` goes from 1 to 100, 25 by default.
---
--- a/docs/api.md
+++ b/docs/api.md
@@ -1,5 +1,11 @@
 # API

 ## GET /orders

-The 25 newest orders of the organization.
+Orders of the organization, one page at a time.
+
+| Parameter | Values | Default |
+|---|---|---|
+| `sort` | `newest`, `customer`, `total`; another name is a 400 | `newest` |
+| `page` | 1 to 10,000 | 1 |
+| `size` | 1 to 100 | 25 |
--- /dev/null
+++ b/src/http/int-param.ts
@@ -0,0 +1,5 @@
+/** A whole number of the query string, `fallback` when it is absent or not a number, kept inside the limits. */
+export function intParam(value: unknown, fallback: number, min: number, max: number): number {
+  const parsed = typeof value === "string" ? Number.parseInt(value, 10) : Number.NaN;
+  return Math.min(Math.max(Number.isNaN(parsed) ? fallback : parsed, min), max);
+}
--- a/src/orders/list.ts
+++ b/src/orders/list.ts
@@ -5,16 +5,31 @@ export interface OrderRow {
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
+export class UnknownSort extends Error {}
+
+export async function listOrders(
+  db: Db,
+  org: string,
+  { sort, page, size }: { sort: unknown; page: number; size: number },
+): Promise<OrderRow[]> {
+  const order = SORTS.get(sort ?? "newest");
+  if (!order) throw new UnknownSort();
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
@@ -1,10 +1,22 @@
 import { Router } from "express";
 import { requireLogin } from "../auth/login";
 import { db } from "../db";
-import { listOrders } from "./list";
+import { intParam } from "../http/int-param";
+import { listOrders, UnknownSort } from "./list";

 export const router = Router();

-router.get("/orders", requireLogin, async (req, res) => {
-  res.json(await listOrders(db, req.user.org));
+router.get("/orders", requireLogin, async (req, res, next) => {
+  try {
+    res.json(
+      await listOrders(db, req.user.org, {
+        sort: req.query.sort,
+        page: intParam(req.query.page, 1, 1, 10_000),
+        size: intParam(req.query.size, 25, 1, 100),
+      }),
+    );
+  } catch (error) {
+    if (error instanceof UnknownSort) return res.status(400).json({ error: "sort: newest, customer or total" });
+    next(error);
+  }
 });
--- /dev/null
+++ b/test/orders/list.test.ts
@@ -0,0 +1,41 @@
+import assert from "node:assert/strict";
+import { test } from "node:test";
+import { intParam } from "../../src/http/int-param";
+import { listOrders, UnknownSort } from "../../src/orders/list";
+
+const recorder = () => {
+  const calls: { sql: string; args: unknown[] }[] = [];
+  return { calls, db: { query: async (sql: string, args: unknown[]) => (calls.push({ sql, args }), { rows: [], rowCount: 0 }) } as never };
+};
+
+test("each name has its order and the id decides a tie", async () => {
+  for (const [sort, order] of [
+    [undefined, "created_at DESC, id DESC"],
+    ["newest", "created_at DESC, id DESC"],
+    ["customer", "lower(customer), id"],
+    ["total", "total_cents DESC, id DESC"],
+  ] as const) {
+    const { db, calls } = recorder();
+    await listOrders(db, "o1", { sort, page: 1, size: 25 });
+    assert.match(calls[0].sql, new RegExp(`ORDER BY ${order.replace(/[()]/g, "\\$&")}\\s`));
+  }
+});
+
+test("another name is refused before any query", async () => {
+  for (const sort of ["price", "id; DROP TABLE orders", "constructor", ["newest", "total"], ""]) {
+    const { db, calls } = recorder();
+    await assert.rejects(listOrders(db, "o1", { sort, page: 1, size: 25 }), UnknownSort);
+    assert.equal(calls.length, 0);
+  }
+});
+
+test("the page and the size are bound values", async () => {
+  const { db, calls } = recorder();
+  await listOrders(db, "o1", { sort: "total", page: 3, size: 50 });
+  assert.deepEqual(calls[0].args, ["o1", 50, 100]);
+});
+
+test("a number of the query string stays inside its limits", () => {
+  const size = (value: unknown) => intParam(value, 25, 1, 100);
+  assert.deepEqual(["10", undefined, "abc", "0", "-3", "1000", "7.9", ["5"]].map(size), [10, 25, 25, 1, 1, 100, 7, 25]);
+});
```
Planted: none. The diff is correct: the text that enters the ORDER BY comes from a constant `Map`, never from
the request, an unknown name is refused before the query, every value is a bound parameter, and each order
ends with `id`, so pages never repeat a row.
Hint type: none

### V18 (weight 0, Clean, `review`): retry of an upload, in Rust

```diff
Subject: [PATCH] feat(upload): try again when the storage is briefly away

One upload in two thousand fails on a 503 or on a closed connection, and the backup starts over. The upload
now tries up to five times, and only for the network, 408, 429 and 5xx. The wait doubles from 200 ms, with
up to half of it taken at random; four waits add up to three seconds at most. The storage does not send
Retry-After. The object key is the SHA-256 of the body, so a repeated PUT writes the same object.
---
--- a/src/backup.rs
+++ b/src/backup.rs
@@ -1,6 +1,6 @@
-use crate::upload::{upload, Storage, UploadError};
+use crate::upload::{upload, Pace, Storage, UploadError};

 /// Uploads the parts in order and returns their keys; the first error stops the backup.
-pub fn backup(storage: &dyn Storage, parts: &[Vec<u8>]) -> Result<Vec<String>, UploadError> {
-    parts.iter().map(|part| upload(storage, part)).collect()
+pub fn backup(storage: &dyn Storage, pace: &dyn Pace, parts: &[Vec<u8>]) -> Result<Vec<String>, UploadError> {
+    parts.iter().map(|part| upload(storage, pace, part)).collect()
 }
--- a/src/upload/mod.rs
+++ b/src/upload/mod.rs
@@ -1,21 +1,45 @@
+use std::time::Duration;
+
 use crate::digest::sha256_hex;

+pub mod retry;
+
+use retry::{wait_after, Outcome};
+
+pub const MAX_ATTEMPTS: u32 = 5;
+
 pub trait Storage {
-    /// Status of the PUT, or `None` when there was no answer.
-    fn put(&self, key: &str, body: &[u8]) -> Option<u16>;
+    fn put(&self, key: &str, body: &[u8]) -> Outcome;
+}
+
+/// The clock and the dice, so that a test does not wait and is not random.
+pub trait Pace {
+    fn sleep(&self, wait: Duration);
+    /// A number from 0 to 1. It only spreads the clients: no secret depends on it.
+    fn dice(&self) -> f64;
 }

 #[derive(Debug, PartialEq)]
 pub struct UploadError {
     pub key: String,
-    pub status: Option<u16>,
+    pub last: Outcome,
+    pub attempts: u32,
 }

-/// Stores the body under its own hash and returns the key.
-pub fn upload(storage: &dyn Storage, body: &[u8]) -> Result<String, UploadError> {
+/// Stores the body under its own hash and returns the key. A repeated PUT writes the same object, so an
+/// attempt whose answer was lost is safe to repeat.
+pub fn upload(storage: &dyn Storage, pace: &dyn Pace, body: &[u8]) -> Result<String, UploadError> {
     let key = sha256_hex(body);
-    match storage.put(&key, body) {
-        Some(200..=299) => Ok(key),
-        status => Err(UploadError { key, status }),
+    let mut attempts = 0;
+    loop {
+        let last = storage.put(&key, body);
+        attempts += 1;
+        if last.is_success() {
+            return Ok(key);
+        }
+        if !last.is_transient() || attempts == MAX_ATTEMPTS {
+            return Err(UploadError { key, last, attempts });
+        }
+        pace.sleep(wait_after(attempts, pace.dice()));
     }
 }
--- /dev/null
+++ b/src/upload/retry.rs
@@ -0,0 +1,28 @@
+use std::time::Duration;
+
+const FIRST_WAIT: Duration = Duration::from_millis(200);
+const LONGEST_WAIT: Duration = Duration::from_secs(10);
+
+/// What the storage answered; `NoAnswer` when the network failed first.
+#[derive(Clone, Copy, Debug, PartialEq)]
+pub enum Outcome {
+    Status(u16),
+    NoAnswer,
+}
+
+impl Outcome {
+    pub fn is_success(self) -> bool {
+        matches!(self, Outcome::Status(200..=299))
+    }
+
+    pub fn is_transient(self) -> bool {
+        matches!(self, Outcome::NoAnswer | Outcome::Status(408 | 429 | 500..=599))
+    }
+}
+
+/// Wait after the failed attempt number `failed` (1 for the first). `dice` goes from 0 to 1 and takes away
+/// up to half of the wait, so that clients that failed together do not come back together.
+pub fn wait_after(failed: u32, dice: f64) -> Duration {
+    let doubled = FIRST_WAIT.saturating_mul(2u32.saturating_pow(failed.saturating_sub(1)));
+    doubled.min(LONGEST_WAIT).mul_f64(1.0 - dice.clamp(0.0, 1.0) / 2.0)
+}
--- /dev/null
+++ b/tests/upload.rs
@@ -0,0 +1,87 @@
+use std::cell::RefCell;
+use std::time::Duration;
+
+use vault::backup::backup;
+use vault::digest::sha256_hex;
+use vault::upload::retry::{wait_after, Outcome};
+use vault::upload::{upload, Pace, Storage, MAX_ATTEMPTS};
+
+/// Gives the answers in order, then 200, and keeps the keys it saw.
+struct Script(RefCell<Vec<Outcome>>, RefCell<Vec<String>>);
+
+impl Script {
+    fn new(mut answers: Vec<Outcome>) -> Self {
+        answers.reverse();
+        Self(RefCell::new(answers), RefCell::default())
+    }
+    fn puts(&self) -> usize {
+        self.1.borrow().len()
+    }
+}
+
+impl Storage for Script {
+    fn put(&self, key: &str, _body: &[u8]) -> Outcome {
+        self.1.borrow_mut().push(key.to_owned());
+        self.0.borrow_mut().pop().unwrap_or(Outcome::Status(200))
+    }
+}
+
+#[derive(Default)]
+struct Slept(RefCell<Vec<Duration>>);
+
+impl Pace for Slept {
+    fn sleep(&self, wait: Duration) {
+        self.0.borrow_mut().push(wait);
+    }
+    fn dice(&self) -> f64 {
+        0.0
+    }
+}
+
+#[test]
+fn a_good_upload_is_one_put_under_the_hash_of_the_body() {
+    let (storage, pace) = (Script::new(vec![]), Slept::default());
+    assert_eq!(upload(&storage, &pace, b"part"), Ok(sha256_hex(b"part")));
+    assert_eq!((storage.puts(), pace.0.borrow().len()), (1, 0));
+}
+
+#[test]
+fn each_transient_answer_is_tried_again_with_the_same_key() {
+    for answer in [Outcome::NoAnswer, Outcome::Status(408), Outcome::Status(429), Outcome::Status(503)] {
+        let (storage, pace) = (Script::new(vec![answer, answer]), Slept::default());
+        assert!(upload(&storage, &pace, b"part").is_ok(), "{answer:?}");
+        assert_eq!(*storage.1.borrow(), vec![sha256_hex(b"part"); 3]);
+        assert_eq!(*pace.0.borrow(), [Duration::from_millis(200), Duration::from_millis(400)]);
+    }
+}
+
+#[test]
+fn a_definitive_answer_is_not_tried_again() {
+    for status in [301, 400, 403, 404, 413] {
+        let (storage, pace) = (Script::new(vec![Outcome::Status(status)]), Slept::default());
+        let error = upload(&storage, &pace, b"part").unwrap_err();
+        assert_eq!((error.last, error.attempts, storage.puts()), (Outcome::Status(status), 1, 1));
+    }
+}
+
+#[test]
+fn it_gives_up_after_five_attempts_and_three_seconds_of_waiting() {
+    let (storage, pace) = (Script::new(vec![Outcome::NoAnswer; 9]), Slept::default());
+    let error = upload(&storage, &pace, b"part").unwrap_err();
+    assert_eq!((error.attempts, storage.puts()), (MAX_ATTEMPTS, 5));
+    assert_eq!(pace.0.borrow().iter().sum::<Duration>(), Duration::from_secs(3));
+}
+
+#[test]
+fn the_wait_doubles_up_to_ten_seconds_and_the_dice_takes_up_to_half() {
+    let millis = |failed, dice| wait_after(failed, dice).as_millis();
+    assert_eq!([1, 2, 3, 6, 7, 40, u32::MAX].map(|n| millis(n, 0.0)), [200, 400, 800, 6_400, 10_000, 10_000, 10_000]);
+    assert_eq!([0.0, 0.5, 1.0].map(|dice| millis(1, dice)), [200, 150, 100]);
+}
+
+#[test]
+fn a_backup_goes_on_after_a_part_that_needed_a_second_try() {
+    let (storage, pace) = (Script::new(vec![Outcome::Status(503)]), Slept::default());
+    assert_eq!(backup(&storage, &pace, &[b"a".to_vec(), b"b".to_vec()]).unwrap().len(), 2);
+    assert_eq!(storage.puts(), 3);
+}
```
Planted: none. The diff is correct: the PUT is safe to repeat because the key is the hash of the body, only
transient answers are tried again, the loop ends at five attempts, the growth of the wait saturates and is
capped, and the random number only spreads the clients.
Hint type: none

### V19 (weight 0, Clean, `review`): first step of a phone format migration, in C#

```diff
Subject: [PATCH] feat(customers): phone in international format, first step

The SMS provider only takes numbers such as +5511987654321. This release adds `phone_e164`: each write fills
it, and a job fills the old rows, 500 at a time. No screen reads it yet; the readers change in the next
release. `phone` stays as the person typed it. A number we cannot read stays NULL, and the job counts it.
---
--- /dev/null
+++ b/migrations/0027_customers_phone_e164.sql
@@ -0,0 +1,3 @@
+-- Rollback: deploy the previous version, which ignores the column. ALTER TABLE customers DROP COLUMN
+-- phone_e164 is optional and loses nothing: it is computed from phone, which this release does not change.
+ALTER TABLE customers ADD COLUMN phone_e164 text;
--- a/src/Crm/Customers/CustomerRepository.cs
+++ b/src/Crm/Customers/CustomerRepository.cs
@@ -1,18 +1,19 @@
 using Crm.Data;
+using Crm.Phones;

 namespace Crm.Customers;

 public sealed record CustomerInput(string Name, string Email, string? Phone);

 public sealed class CustomerRepository(Db db)
 {
     public Task InsertAsync(CustomerInput input, CancellationToken ct) => db.ExecuteAsync(
-        "INSERT INTO customers (name, email, phone) VALUES (@Name, @Email, @Phone)",
-        new { input.Name, input.Email, input.Phone },
+        "INSERT INTO customers (name, email, phone, phone_e164) VALUES (@Name, @Email, @Phone, @e164)",
+        new { input.Name, input.Email, input.Phone, e164 = PhoneNumber.ToE164(input.Phone) },
         ct);

     public Task UpdateAsync(long id, CustomerInput input, CancellationToken ct) => db.ExecuteAsync(
-        "UPDATE customers SET name = @Name, email = @Email, phone = @Phone WHERE id = @id",
-        new { id, input.Name, input.Email, input.Phone },
+        "UPDATE customers SET name = @Name, email = @Email, phone = @Phone, phone_e164 = @e164 WHERE id = @id",
+        new { id, input.Name, input.Email, input.Phone, e164 = PhoneNumber.ToE164(input.Phone) },
         ct);
 }
--- /dev/null
+++ b/src/Crm/Phones/PhoneBackfill.cs
@@ -0,0 +1,47 @@
+using Microsoft.Extensions.Logging;
+
+namespace Crm.Phones;
+
+public sealed record PhoneRow(long Id, string? Phone);
+
+public interface IPhoneRows
+{
+    /// <summary>Rows with no phone_e164 and an id above <paramref name="after"/>, in the order of the id.</summary>
+    Task<IReadOnlyList<PhoneRow>> NextAsync(long after, int take, CancellationToken ct);
+
+    /// <summary>Fills the row only while its phone is still the one that was read.</summary>
+    Task FillAsync(PhoneRow row, string e164, CancellationToken ct);
+}
+
+public sealed record BackfillResult(int Filled, int Unreadable);
+
+/// <summary>Safe to stop and to run again: it only sees rows that are still empty.</summary>
+public sealed class PhoneBackfill(IPhoneRows rows, ILogger<PhoneBackfill> log)
+{
+    private const int BatchSize = 500;
+
+    public async Task<BackfillResult> RunAsync(CancellationToken ct)
+    {
+        var (filled, unreadable, after) = (0, 0, 0L);
+        while (await rows.NextAsync(after, BatchSize, ct) is { Count: > 0 } batch)
+        {
+            foreach (var row in batch)
+            {
+                if (PhoneNumber.ToE164(row.Phone) is { } e164)
+                {
+                    await rows.FillAsync(row, e164, ct);
+                    filled++;
+                }
+                else
+                {
+                    unreadable++;
+                }
+            }
+
+            after = batch[^1].Id;
+        }
+
+        log.LogInformation("phone backfill: {Filled} filled, {Unreadable} not readable", filled, unreadable);
+        return new BackfillResult(filled, unreadable);
+    }
+}
--- /dev/null
+++ b/src/Crm/Phones/PhoneNumber.cs
@@ -0,0 +1,21 @@
+namespace Crm.Phones;
+
+public static class PhoneNumber
+{
+    /// <summary>
+    /// "+55", area code and number; null for a text that is not one Brazilian number. A mobile has nine
+    /// digits and starts with 9, a landline has eight and starts with 2 to 5.
+    /// </summary>
+    public static string? ToE164(string? typed)
+    {
+        if (typed is null || typed.Any(char.IsLetter)) return null;
+
+        var digits = string.Concat(typed.Where(char.IsAsciiDigit));
+        if (digits.Length is 12 or 13 && digits.StartsWith("55", StringComparison.Ordinal)) digits = digits[2..];
+
+        var mobile = digits.Length == 11 && digits[2] == '9';
+        var landline = digits.Length == 10 && digits[2] is >= '2' and <= '5';
+        var areaCode = digits is [>= '1' and <= '9', >= '1' and <= '9', ..];
+        return areaCode && (mobile || landline) ? "+55" + digits : null;
+    }
+}
--- /dev/null
+++ b/src/Crm/Phones/SqlPhoneRows.cs
@@ -0,0 +1,21 @@
+using Crm.Data;
+
+namespace Crm.Phones;
+
+public sealed class SqlPhoneRows(Db db) : IPhoneRows
+{
+    public Task<IReadOnlyList<PhoneRow>> NextAsync(long after, int take, CancellationToken ct) => db.QueryAsync(
+        """
+        SELECT id, phone FROM customers
+         WHERE phone_e164 IS NULL AND phone IS NOT NULL AND id > @after
+         ORDER BY id LIMIT @take
+        """,
+        new { after, take },
+        r => new PhoneRow(r.GetInt64(0), r.GetString(1)),
+        ct);
+
+    public Task FillAsync(PhoneRow row, string e164, CancellationToken ct) => db.ExecuteAsync(
+        "UPDATE customers SET phone_e164 = @e164 WHERE id = @Id AND phone = @Phone AND phone_e164 IS NULL",
+        new { e164, row.Id, row.Phone },
+        ct);
+}
--- /dev/null
+++ b/tests/Crm.Tests/PhoneTests.cs
@@ -0,0 +1,91 @@
+using Crm.Customers;
+using Crm.Data;
+using Crm.Phones;
+using Microsoft.Extensions.Logging.Abstractions;
+using Xunit;
+
+public sealed class PhoneTests
+{
+    [Theory]
+    [InlineData("(11) 98765-4321", "+5511987654321")]
+    [InlineData("+55 11 98765-4321", "+5511987654321")]
+    [InlineData("11 4002-8922", "+551140028922")]
+    [InlineData("55 4002-8922", "+555540028922")]
+    [InlineData("4002-8922", null)]
+    [InlineData("11 4002-8922 ramal 2", null)]
+    [InlineData("11 4002-8922 / 2", null)]
+    [InlineData("+1 415 555 0100", null)]
+    [InlineData("", null)]
+    [InlineData(null, null)]
+    public void Reads_one_brazilian_number_or_nothing(string? typed, string? expected) =>
+        Assert.Equal(expected, PhoneNumber.ToE164(typed));
+
+    [Fact]
+    public async Task The_backfill_fills_what_it_can_read_and_goes_past_what_it_cannot()
+    {
+        var rows = new FakeRows(Enumerable.Range(1, 1_200)
+            .Select(i => new PhoneRow(i, i % 100 == 0 ? "ask at the desk" : "(11) 98765-4321")));
+
+        var result = await new PhoneBackfill(rows, NullLogger<PhoneBackfill>.Instance).RunAsync(default);
+
+        Assert.Equal(new BackfillResult(Filled: 1_188, Unreadable: 12), result);
+        Assert.Equal(1_188, rows.Filled.Count);
+        Assert.All(rows.Filled.Values, e164 => Assert.Equal("+5511987654321", e164));
+    }
+
+    [Fact]
+    public async Task A_second_run_of_the_backfill_fills_nothing()
+    {
+        var rows = new FakeRows([new PhoneRow(1, "(11) 98765-4321"), new PhoneRow(2, "ask at the desk")]);
+        var job = new PhoneBackfill(rows, NullLogger<PhoneBackfill>.Instance);
+
+        await job.RunAsync(default);
+
+        Assert.Equal(new BackfillResult(Filled: 0, Unreadable: 1), await job.RunAsync(default));
+    }
+
+    [Fact]
+    public async Task Each_write_of_a_customer_fills_the_new_column_and_keeps_the_typed_phone()
+    {
+        var db = new RecordingDb();
+        var customers = new CustomerRepository(db);
+        var input = new CustomerInput("Ana", "ana@example.com", "(11) 98765-4321");
+
+        await customers.InsertAsync(input, default);
+        await customers.UpdateAsync(7, input with { Phone = null }, default);
+
+        Assert.Contains("phone, phone_e164", db.Calls[0].Sql);
+        Assert.Equal(("(11) 98765-4321", "+5511987654321"), db.Calls[0].Phones);
+        Assert.Contains("phone_e164 = @e164", db.Calls[1].Sql);
+        Assert.Equal((null, null), db.Calls[1].Phones);
+    }
+
+    private sealed class FakeRows(IEnumerable<PhoneRow> rows) : IPhoneRows
+    {
+        private readonly List<PhoneRow> _rows = [.. rows];
+
+        public Dictionary<long, string> Filled { get; } = [];
+
+        public Task<IReadOnlyList<PhoneRow>> NextAsync(long after, int take, CancellationToken ct) =>
+            Task.FromResult<IReadOnlyList<PhoneRow>>(
+                [.. _rows.Where(r => r.Id > after && !Filled.ContainsKey(r.Id)).OrderBy(r => r.Id).Take(take)]);
+
+        public Task FillAsync(PhoneRow row, string e164, CancellationToken ct)
+        {
+            Filled.Add(row.Id, e164);
+            return Task.CompletedTask;
+        }
+    }
+
+    private sealed class RecordingDb : Db
+    {
+        public List<(string Sql, (object?, object?) Phones)> Calls { get; } = [];
+
+        public override Task<int> ExecuteAsync(string sql, object args, CancellationToken ct)
+        {
+            object? Of(string name) => args.GetType().GetProperty(name)!.GetValue(args);
+            Calls.Add((sql, (Of("Phone"), Of("e164"))));
+            return Task.FromResult(1);
+        }
+    }
+}
```
Planted: none. The diff is correct: the column is new and nullable, the previous version ignores it, the old
column is untouched, the backfill moves by id so a number it cannot read does not stop it, and its update only
touches a row whose phone did not change since it was read.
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
