# Communication: TLS, CORS, headers, cookies

## TLS (ASVS 12.1.1, 12.1.2, 12.2.1, 12.3.2)

```bash
docker run --rm -t drwetter/testssl.sh:3.2 --quiet --severity MEDIUM https://staging.example.test
openssl s_client -connect staging.example.test:443 -tls1_2 </dev/null   # positive control: connects (a server with only TLS 1.3: -tls1_3)
for v in -tls1 -tls1_1; do openssl s_client -connect staging.example.test:443 $v -cipher 'DEFAULT:@SECLEVEL=0' </dev/null; done
# both must fail with a TLS alert sent by the server ("alert protocol version"); "no protocols available"
# means the CLIENT refused before asking the server: not covered
curl -sI https://staging.example.test | grep -i strict-transport-security
```

Pass: only TLS 1.2 and 1.3, no weak suites, valid chain for a publicly trusted name, HSTS with a
max-age of at least one year on every response. Internal service calls: TLS with verified
certificates too (12.3.1, 12.3.4); a client with verification off is a Critical finding.

## CORS (ASVS 3.4.2)

- The allowed origins are a fixed list in configuration, compared exactly (no `endsWith`, no regex
  without anchors, no reflection of the request `Origin`).
- `Access-Control-Allow-Credentials: true` never with `*` or a reflected origin.
- `null` origin refused (sandboxed frames and local files send it).
- Preflight cache (`Access-Control-Max-Age`) short; allowed methods and headers listed, not `*`.

## Response headers (ASVS 3.4.1, 3.4.3, 4.1.1, 13.4.6, 14.3.2)

| Header | Value | When |
|---|---|---|
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains` | every HTTPS response |
| `Content-Type` | exact type with charset | every response with a body |
| `X-Content-Type-Options` | `nosniff` | every response |
| `Content-Security-Policy` | no `unsafe-inline` or `unsafe-eval` for scripts; `frame-ancestors` set; `object-src 'none'` | HTML responses |
| `Cache-Control` | `no-store` | responses with personal or authenticated data |
| `Referrer-Policy` | `strict-origin-when-cross-origin` or stricter | HTML |
| `Server`, `X-Powered-By` | absent or without version | every response |

## Cookies (ASVS 3.3.1 to 3.3.4)

Session and auth cookies: `Secure`, `HttpOnly`, `SameSite=Lax` or `Strict` (`None` only with a CSRF
token and a reason), `__Host-` prefix (no `Domain`, `Path=/`), no sensitive data in the value besides
an opaque token. A cookie readable by script is an XSS away from session theft.

## Errors (ASVS 16.5.1)

Force an error (malformed JSON, wrong type, unknown route, a dependency down) and read the body: a
generic message and a correlation id; no stack trace, SQL, file path, framework name or version.

## Communication

| Item | Check | Pass |
|---|---|---|
| TLS | `testssl.sh` in a container, or the two `openssl s_client` runs above refused by the server, with the control connecting | TLS 1.2 or 1.3 only, valid chain, HSTS with max-age |
| CORS | black-box `cors` test | a foreign origin and `null` are not echoed; no `*` with credentials |
| Headers | black-box `headers` test | `nosniff`, a content type on every body, CSP on HTML, `no-store` on authenticated responses, no version banner |
| Cookies | black-box `cookies` test | session cookies `Secure`, `HttpOnly`, `SameSite`, `__Host-` prefix |
| Outbound | code read and test | TLS verification on every client; no `verify=False` or `rejectUnauthorized: false` |
