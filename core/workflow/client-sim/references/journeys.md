# Journey file format (run_journey.py)

JSON, one journey per file. `features` (optional) lists the feature-map entries the journey covers (`feature-map.md`). Values like `${ENV:NAME}` are read from the environment at run time and
masked as `***` in the report. Never write a secret value in a journey.

```json
{
  "name": "editor uploads a file",
  "role": "editor",
  "features": ["export"],
  "base_url": "${ENV:SIM_BASE_URL}",
  "steps": [
    {"do": "goto", "url": "/login", "expect": "Sign in"},
    {"do": "fill", "target": "label=Email", "value": "${ENV:SIM_EDITOR_USER}"},
    {"do": "fill", "target": "label=Password", "value": "${ENV:SIM_EDITOR_PASS}"},
    {"do": "click", "target": "role=button[name=Sign in]", "expect": "Dashboard", "stop_on_fail": true},
    {"do": "click", "target": "text=Upload"},
    {"do": "upload", "target": "input[type=file]", "file": "packet/fixtures/sample.pdf"},
    {"do": "expect_text", "text": "processed", "timeout_ms": 30000},
    {"do": "expect_url", "contains": "/files"},
    {"do": "http", "method": "GET", "url": "${ENV:SIM_API_URL}/health", "status": 200},
    {"do": "http", "method": "POST", "url": "${ENV:SIM_API_URL}/orders", "headers": {"Authorization": "Bearer ${ENV:SIM_EDITOR_TOKEN}", "Idempotency-Key": "${ENV:SIM_IDEM_KEY}"}, "json": {"sku": "sku-1", "qty": 2}, "status": 201},
    {"do": "run", "cmd": ["app-cli", "--version"], "exit": 0, "stdout_contains": "1."}
  ]
}
```

| `do` | Fields | Passes when |
|---|---|---|
| `goto` | `url` (absolute or relative to `base_url`), optional `expect` | page loaded, `expect` text visible |
| `click` | `target`, optional `expect` | element clicked, `expect` visible |
| `fill` | `target`, `value` | field filled |
| `press` | `target`, `key` | key pressed |
| `upload` | `target`, `file` (path from the folder the script runs in, the sandbox) | file set |
| `expect_text` | `text`, optional `timeout_ms` | text visible before timeout |
| `expect_absent` | `text` | text not visible (role must not see it) |
| `expect_url` | `contains` | current URL contains it |
| `http` | `method`, `url`, `status`, optional `headers` (object; values may use `${ENV:NAME}`, for example `Authorization` or `Idempotency-Key`), `json` (request body), `body_contains`; with `--build` and a URL target, `url` is on the origin of the target (another host: its own packet) | status and body match |
| `run` | `cmd` (list), `exit`, optional `stdout_contains` | exit code and output match |

Any step may carry `"stop_on_fail": true`: with `--all` the run still stops there (use it on login or
setup steps whose failure makes the rest meaningless). Without `--all` the run stops at the first
failure. The finish-line loop runs with `--all` so one round sees every failure.

Targets: `role=button[name=Save]`, `text=Upload`, `label=Email`, `placeholder=Search`, or a CSS selector.

Every step gets a screenshot when a browser is open (`NN-<do>.png`). The report (`report.json`) has
per step: status, duration, error, screenshot path; plus console errors and failed requests (status
>= 400 or network failure). Last lines printed: one
`FAIL step N (<do>): <error>` per failing step, then `RESULT pass N steps on build <id>` or
`RESULT fail K of N steps`.

Web steps need Python Playwright (`pip install playwright && playwright install chromium`). Journeys
with only `http` and `run` steps do not open a browser. Desktop apps with a web view: start the app
with its debug port and set `"cdp": "http://127.0.0.1:<port>"` at the top level to attach instead of
launching a browser.
