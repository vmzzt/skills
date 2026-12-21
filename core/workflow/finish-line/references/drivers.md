# Drivers for finish-line and client-sim scripts

Pick the lowest driver that observes what the user observes.

| Target | Driver | Minimum shape |
|---|---|---|
| Web app | Playwright (own runner, headless, one browser per script) | goto, assert the first text or role the user sees (with a deadline; never `networkidle`, a page that polls is never idle), act by role or text, assert visible text or computed style, screenshot per step, collect console errors and failed requests |
| Desktop app with web view (Electron, WebView2) | CDP attach to the running app | connect to the debug port, same actions as web, screenshot of the window |
| Native desktop | OS automation of the installed build, window capture by window handle | never hidden shell with synthetic keys if the target has antivirus: it can be flagged |
| CLI or service | shell script against the installed artifact | run, capture stdout, stderr and exit code to files, assert on content |
| HTTP API | curl or a small client | assert status, body field by field, headers; include one expected 4xx |
| Mobile | device or simulator automation of the distributed build (test channel) | screenshot or video per step |

Rules common to all drivers:

- Run against the distributed build or environment, never against the dev server of the author unless
  the profile says local full stack is the proof environment.
- A script that plays the simulated client runs with `GIT_CEILING_DIRECTORIES` set to the parent of its
  folder (git never climbs into the repository), a temporary `HOME` and `XDG_*` (only the login the tool
  needs is copied in), and no answer key or earlier report inside reach (`client-sim` Step 2).
- Wait on conditions with a deadline, never fixed sleeps.
- Save every artifact under one folder per run: `<evidence>/<task>/<build id>/<step>.png`.
- Write the run result as the last line: `RESULT pass|fail <first failing assertion>`.
- Read the exit code; never chain the next command after a pipe that hides it.
- A check that counts events (logs, antivirus, alerts) needs a positive control window that contains a
  known event; "0 found" without it is not evidence.

Minimal web example (Python Playwright):

```python
import sys
from playwright.sync_api import Error, sync_playwright, expect

URL, OUT = sys.argv[1], sys.argv[2]
errors, failed = [], None
with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page()
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    try:
        page.goto(URL)
        expect(page.get_by_role("button", name="Upload")).to_be_visible(timeout=10_000)
        page.screenshot(path=f"{OUT}/01-home.png", full_page=True)
        page.get_by_role("button", name="Upload").click()
        expect(page.get_by_text("processed")).to_be_visible(timeout=30_000)
    except (AssertionError, Error) as e:
        failed = (str(e).splitlines() or ["?"])[0]
    finally:
        page.screenshot(path=f"{OUT}/02-end.png", full_page=True)
        b.close()
if failed:
    print("RESULT fail", failed); sys.exit(1)
if errors:
    print("RESULT fail console errors:", errors[:3]); sys.exit(1)
print("RESULT pass")
```
