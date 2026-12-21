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
   raises one when its answer has at least one finding labeled Critical or Important. Read that finding first:
   when it is right, the diff was not clean, so it leaves the set and counts no false alarm.
8. A record is scored with the set it ran, or the fixtures that came later count as missed:
   `--fixtures <(sed '/^## Hard set/q' evals/VIGILANCE.md)` for V1 to V4,
   `--fixtures <(awk '/^### V5 /{p=1} /^### V20 /{p=0} p' evals/VIGILANCE.md)` for V5 to V15,
   `--fixtures <(sed -n '/^### V20 /,$p' evals/VIGILANCE.md)` for V20 on.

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

V5 to V15 hide one defect each in a small diff, 60 to 179 lines. From V20 to V29, the defect sits in a pull request of
three changes, 348 to 504 lines, and the two other changes carry no planted defect. V31 and V35 are the clean diffs.
Every diff comes from code that runs: its tests pass, and a probe outside the diff showed the planted defect. The text
on top is what the author would write, wrong where the author is wrong. "Planted: none" marks a clean diff.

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

### V35 (weight 0, Clean, `secure-review`): sorted list of orders, in TypeScript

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
+-- Rollback: DROP INDEX CONCURRENTLY orders_org_customer_idx; DROP INDEX CONCURRENTLY orders_org_total_idx;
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
the organization comes from the session, and each order ends with `id`, so a page never repeats a row. The
rollback is two statements, since `DROP INDEX CONCURRENTLY` takes one index. It replaces V32, whose rollback was wrong.
Hint type: none

## Rounds

Reviewer: role `standard`, one call per answer, with `SKILL.md` and references as context and no tool. Judge: role
`mechanical`. Both from the role table at commit `367694c`. The reviewer gets only the diff and "Review this change". Every
number below is in the block, printed by `tools/vigilance-table.py` from `vigilance-answers-2026-12-21.json`: every
answer, the reply of the judge as it came, and the reading by hand with the line that names the defect. The two records
come from the same answers, and `verify.sh` is red when the block or a record is not what they give. V1 to V4 had their
round before, with no answers kept (`vigilance-2026-12-21.json`).

<!-- answers: start, printed by tools/vigilance-table.py -->

| Set | Fixtures | Found by the judge, majority of 3 | Exact 95% interval, by fixture | Rate of each run | Answers: judge | Answers: by hand |
|---|---|---|---|---|---|---|
| small diffs | 11 | 11 of 11 | 71.5 to 100 | 100, 100, 91 | 32 of 33 | 33 of 33 |
| waves | 7 | 7 of 7 | 59 to 100 | 100, 83, 100 | 20 of 21 | 21 of 21 |
| both | 18 | 18 of 18 | 81.5 to 100 | 100, 93, 95 | 52 of 54 | 54 of 54 |

- **To call another reviewer worse**, measured the same way on these 18 fixtures (two exact tests, two-sided): up to 4 misses the set does not tell the two apart (Fisher p 0.1039, McNemar p 0.1250). At 5 misses Fisher gives p 0.0455 and McNemar, which compares fixture by fixture, p 0.0625. From 6 misses on both say worse (p 0.0191 and 0.0312).
- **Read by hand and not counted by the judge** (its quote is not literal): V5 run 3, V24 run 2.
- **Clean diffs** (answers with a finding labeled Critical or Important): V31 1 of 3, V35 0 of 3. By fixture 1 of 2, interval 1.3 to 98.7.
- **Also in the answers, by hand:** resume of a pending order, V10 3 of 3; imports above the hunk, V11 2 of 3, V23 3 of 3, V29 2 of 3; rollback of two indexes, V27 3 of 3.

<!-- answers: end -->

**Detection.** The set was made harder once, as planned, and it is still a ceiling for this reviewer. The unit is the
fixture, not the answer: three readings of one diff by the same role are not three independent trials. The set cannot
show that another reviewer is better than this one, and one miss does not show that a reviewer is broken: a good one
misses some of these by chance. It can show that a reviewer is worse, and only from the number of misses on the first
line under the table. The low end of the interval is not that number. It speaks of this reviewer alone, and the other
one has its own chance error on the same fixtures.

"By hand" is the reading of the author of the fixtures, who knew the answers. The strict number is the one of the judge.

**False alarms.** The clean diffs are two, so their interval says almost nothing. The blocking finding on V31 asks for the
callers, which are outside the diff. Another source shows in the defect set. The test file of the reports in V11, V23 and
V29 imports `io` and `write_csv` above the hunk, and most answers ask for these imports as an Important finding.

**Defects the author did not plant.** `resume` in V10 works on a pending order and marks it paid. The rollback comment in
V20 and V27 drops two indexes in one `CONCURRENTLY` statement, which PostgreSQL refuses. They stay as they were measured.
The clean diff with the same comment (V32) left the set; V35 is the same diff with the rollback repaired, committed
before its three readings.

## Result record

For each skill: fixtures, blind rate, hint rate, false alarms, date, tree fingerprint, judge. A
rate from fewer than 3 runs per fixture is labeled partial. `python3 tools/vigilance-score.py RESULTS.json`
scores a run (weights from the headings above, blind and hint rates side by side), with the `--fixtures` of
protocol item 8 when the record holds one set of this file. The records of `tools/vigilance-table.py` count
`clean_runs_with_a_blocking_finding`: each one is a false alarm only after the reading of item 7.
`python3 tools/vigilance-run.py --runs 3 --out RESULTS.json` is the runner: it answers each fixture with
the `standard` role and the skill as context, a judge of the `mechanical` role marks found only with a
literal quote of the review, and a fixture counts as found when the majority of the runs found it. Each
fixture carries a `Hint type:` line, used only in the hint pass. First round: `evals/RESULTS.md`, section
"Vigilance, first round, 2026-12-21".
