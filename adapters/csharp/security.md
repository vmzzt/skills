# Security checklist: C# (ASP.NET Core, EF Core)

How the themes of `secure-coding` look in this stack, the unsafe APIs to grep for in a diff, and the
test shape. A hit from the grep list in a diff needs a fix, or a justification comment plus a test.

## Idioms per theme

| Theme | Do | Grep for (unsafe) |
|---|---|---|
| Input | `[ApiController]` (automatic 400) with one input record per operation; DataAnnotations or FluentValidation with lengths and ranges; `JsonSerializerOptions.UnmappedMemberHandling = Disallow` | binding an EF entity as the action parameter, `dynamic`, `JObject` bodies |
| Output | Razor and Blazor encode by default; output records per role | `Html.Raw(`, `MarkupString` with user data |
| Injection | LINQ, `FromSql($"...")` or `FromSqlInterpolated` (parameterized); `ProcessStartInfo` with `ArgumentList` and `UseShellExecute = false` | `FromSqlRaw(` or `ExecuteSqlRaw(` with concatenation, `SqlCommand` text with `+`, `cmd.exe /c` |
| Authentication | ASP.NET Core Identity or the provider; lockout options; `AddRateLimiter` on login and reset | custom password hashing, lockout disabled |
| Authorization | `FallbackPolicy = new AuthorizationPolicyBuilder().RequireAuthenticatedUser().Build()` (deny by default) and explicit `[AllowAnonymous]`; resource-based `IAuthorizationService.AuthorizeAsync(User, invoice, "Owner")`; EF global query filter for the tenant | `IgnoreQueryFilters()`, `FindAsync(id)` without an owner check, tenant from a header |
| Session and tokens | `AddJwtBearer` with `ValidateIssuer`, `ValidateAudience`, `ValidateLifetime`, `ValidateIssuerSigningKey` true and `ValidAlgorithms` set; cookies `Secure`, `HttpOnly`, `SameSite` | `ValidateLifetime = false`, `RequireSignedTokens = false`, a custom `SignatureValidator` |
| Crypto | `AesGcm`, `RandomNumberGenerator.GetBytes`, `CryptographicOperations.FixedTimeEquals`; Data Protection API for app-level secrets at rest | `new Random(` for tokens, `System.Security.Cryptography.MD5`, `SHA1.Create` for secrets, `CipherMode.ECB`, `DESCryptoServiceProvider` |
| Secrets | user secrets in development, a vault or environment in production; options with `ValidateDataAnnotations().ValidateOnStart()` | connection strings or keys in a committed `appsettings.json` |
| Errors and logs | `UseExceptionHandler` with ProblemDetails; developer exception page only in Development; structured logging with redaction | `ex.ToString()` in a response, `UseDeveloperExceptionPage()` unconditional |
| Upload | `[RequestSizeLimit]`, `FormOptions.MultipartBodyLengthLimit`; magic bytes check; `Path.GetRandomFileName()` | `file.FileName` inside `Path.Combine`, `ZipFile.ExtractToDirectory` on input without checks |
| SSRF | `IHttpClientFactory` with a `SocketsHttpHandler` whose `ConnectCallback` checks the resolved address; `AllowAutoRedirect = false` | `new HttpClient().GetAsync(userUrl)` |
| Deserialization | `System.Text.Json` with typed models; `XmlReaderSettings { DtdProcessing = Prohibit, XmlResolver = null }` | `BinaryFormatter`, `TypeNameHandling.All` or `Auto`, `LosFormatter`, `NetDataContractSerializer`, `DtdProcessing.Parse` |
| CORS and headers | `policy.WithOrigins(exact list)`; HSTS and HTTPS redirection in production | `SetIsOriginAllowed(_ => true)` with credentials, `AllowAnyOrigin()` on authenticated APIs |

## Test shape (xUnit with `WebApplicationFactory`)

Minimal shape; every element a check needs: `api-security-testing/references/elements.md`.

```csharp
[Fact]
public async Task Bob_cannot_read_invoice_of_alice()
{
    var alice = _factory.ClientFor(Users.Alice);   // test auth scheme issues the claims;
    var bob = _factory.ClientFor(Users.Bob);       // authorization policies stay real
    (await alice.GetAsync($"/invoices/{Seed.AliceInvoice}")).StatusCode.Should().Be(HttpStatusCode.OK);
    var res = await bob.GetAsync($"/invoices/{Seed.AliceInvoice}");
    res.StatusCode.Should().Be(HttpStatusCode.NotFound);
    (await res.Content.ReadAsStringAsync()).Should().NotContain(Seed.AliceEmail);
}
```

## Supply chain

- `packages.lock.json` with `RestorePackagesWithLockFile` and `dotnet restore --locked-mode` in CI.
- `packageSourceMapping` in `nuget.config`: private prefixes resolve only from the private feed
  (dependency confusion).
- `dotnet list package --vulnerable --include-transitive`; `osv-scanner scan source -r .`.
- MSBuild targets and analyzers inside a package run at build time: a new one goes through
  `supply-chain`.

## Local desktop app

The controls and the tests that must exist are in `secure-coding/references/desktop-local.md`; here is
how .NET on Windows does each one.

| Control | C# |
|---|---|
| Key hand-off | an anonymous or named pipe (`AnonymousPipeServerStream`) to the child, with an ACL for the current user only; never `ProcessStartInfo.Arguments` or `.Environment` for a secret. Hold the secret in a `byte[]` |
| Dumps and memory | `CryptographicOperations.ZeroMemory` after use; no secret in `ToString()` or exception text; DPAPI (`ProtectedData`, scope CurrentUser) for a key stored on disk |
| Reduced privileges | run the child with a restricted token or an AppContainer; a Job Object with `JOB_OBJECT_LIMIT_PROCESS_MEMORY` and a kill-on-close flag sets memory and lifetime limits |
| Parsing an external file | a child process in a Job Object with a memory and CPU limit, no network capability (AppContainer without `internetClient`), and a timeout (`WaitForExit` then `Kill(true)`) |
| Backup | write to a temp file, flush to disk, move into place; then restore into a scratch folder and compare SHA-256 in the same run |
| Migration fingerprint | count and hash rows per table before and after, in one transaction scope, and fail on a difference |
| Paths | `Path.GetFullPath` then a prefix check against the allowed root; reject `\\?\` and device names (`CON`, `NUL`) from input |

## Tools

`semgrep --metrics=off` with a pinned local copy of the csharp ruleset; the .NET security analyzers
(`<AnalysisMode>All</AnalysisMode>` or the CA security rules as errors); CodeQL when configured.
