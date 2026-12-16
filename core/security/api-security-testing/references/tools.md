# Tools: api-security-testing

Passive and API scans come from OWASP ZAP. Authorization checks (BOLA, BFLA, mass assignment) are
tests in the project's own suite, with a positive control: the allowed actor succeeds and the other
actor is denied. There is no in-house probe runner.

| Job | Tool | Version checked 2026-12-09 |
|---|---|---|
| Passive scan of a running web app | ZAP baseline scan (Docker) | ZAP 2.17.1, image `ghcr.io/zaproxy/zaproxy:stable` |
| Passive scan driven by an OpenAPI document | ZAP API scan with `-S` (Docker) | same |
| Authorization per route and actor | the test framework of the project (adapter) | |

## Fast lane (local)

A change to authentication, authorization or a new route is slow lane. In the fast lane, run the
authorization tests that already cover the route you touched:

```bash
# the area test command of the adapter, filtered to the route's test file
```

## Slow lane (CI gate, against an environment you own)

```bash
docker run --rm -v "$(pwd)":/zap/wrk/:rw -t ghcr.io/zaproxy/zaproxy:stable \
  zap-baseline.py -t https://staging.example.test -r zap-baseline.html
docker run --rm -v "$(pwd)":/zap/wrk/:rw -t ghcr.io/zaproxy/zaproxy:stable \
  zap-api-scan.py -t https://staging.example.test/openapi.json -f openapi -S -r zap-api.html
```

`-S` (safe mode) is required: without it the API scan imports the document and runs an ACTIVE scan,
which sends attack payloads and writes data. A command without `-S` is not the passive gate.

Pin the image by digest in CI. Never point a scan at an environment you do not own.

## Active scan (separate flow, never the default)

Only with the owner's written authorization naming the target and the window, on a disposable
environment that nobody else uses, with its data restorable: the same API scan command without
`-S`. The authorization is linked in the report; without it, the active scan is `not covered: no
written authorization`.

## Reading the result

- Exit codes: 0 no warnings or failures, 1 at least one FAIL, 2 at least one WARN and no FAIL, 3 any
  other failure. A rules file (`-c`) promotes rules to FAIL or ignores them, each line with a reason.
- An authorization test passes only when its positive control passes in the same run.

## Only a human decides

- Which environment may be scanned, and when; an active scan (no `-S`) needs it in writing.
- Ignoring a ZAP rule; every ignore line has a reason and an owner.

## Sources (checked 2026-12-09)

- https://www.zaproxy.org/docs/docker/baseline-scan/
- https://www.zaproxy.org/docs/docker/api-scan/
- https://owasp.org/API-Security/
