#!/usr/bin/env python3
"""Run one user journey (format in client-sim/references/journeys.md) against a distributed build.

Usage: run_journey.py <journey.json> --out <evidence-dir> [--all] [--headed]
Exit 0 when every step passed, 1 when a step failed, 2 on bad input.
Default: stops at the first failing step (later steps usually depend on earlier ones).
--all: runs the whole journey to the end and reports EVERY failing step, as the finish-line loop
needs (fix all failures of a round together). A step marked "stop_on_fail": true still stops the
run (for example a login whose failure makes every later step meaningless).
Always writes report.json with a screenshot per executed step (web steps).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

ENV_RE = re.compile(r"\$\{ENV:([A-Z0-9_]+)\}")
SECRETS = set()


def resolve(value):
    if not isinstance(value, str):
        return value

    def sub(m):
        name = m.group(1)
        if name not in os.environ:
            raise KeyError(f"environment variable not set: {name}")
        v = os.environ[name]
        if v:
            SECRETS.add(v)
        return v
    return ENV_RE.sub(sub, value)


def mask(text):
    text = str(text)
    for s in SECRETS:
        text = text.replace(s, "***")
    return text


def locate(page, target):
    if target.startswith("role="):
        m = re.fullmatch(r"role=([a-z]+)(?:\[name=(.+)\])?", target)
        if not m:
            raise ValueError(f"bad role target: {target}")
        return page.get_by_role(m.group(1), name=m.group(2)) if m.group(2) else page.get_by_role(m.group(1))
    for prefix, fn in (("text=", page.get_by_text), ("label=", page.get_by_label),
                       ("placeholder=", page.get_by_placeholder)):
        if target.startswith(prefix):
            return fn(target[len(prefix):])
    return page.locator(target)


def http_step(step):
    url = resolve(step["url"])
    req = urllib.request.Request(url, method=step.get("method", "GET"))
    body = None
    if "json" in step:
        body = json.dumps(step["json"]).encode()
        req.add_header("Content-Type", "application/json")
    for name, value in (step.get("headers") or {}).items():  # values may use ${ENV:NAME}; masked in the report
        req.add_header(name, resolve(value))
    try:
        with urllib.request.urlopen(req, data=body, timeout=step.get("timeout_ms", 15000) / 1000) as r:
            status, text = r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode("utf-8", "replace")
    if status != step.get("status", 200):
        raise AssertionError(f"status {status} != {step.get('status', 200)}")
    if "body_contains" in step and step["body_contains"] not in text:
        raise AssertionError(f"body does not contain {step['body_contains']!r}")


def run_step(cmd_step):
    cmd = [resolve(c) for c in cmd_step["cmd"]]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=cmd_step.get("timeout_ms", 60000) / 1000)
    if p.returncode != cmd_step.get("exit", 0):
        raise AssertionError(f"exit {p.returncode} != {cmd_step.get('exit', 0)}; stderr: {p.stderr[-300:]}")
    if "stdout_contains" in cmd_step and cmd_step["stdout_contains"] not in p.stdout:
        raise AssertionError(f"stdout does not contain {cmd_step['stdout_contains']!r}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("journey")
    ap.add_argument("--out", required=True)
    ap.add_argument("--all", action="store_true", help="run every step and report every failure")
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args(argv)
    try:
        j = json.load(open(a.journey, encoding="utf-8"))
        steps = j["steps"]
    except (OSError, ValueError, KeyError) as e:
        print(f"bad journey: {e}", file=sys.stderr)
        return 2
    known = {"goto", "click", "fill", "press", "upload", "expect_text", "expect_absent", "expect_url",
             "http", "run"}
    if not isinstance(steps, list) or not steps:
        print("bad journey: 'steps' must be a non-empty list", file=sys.stderr)
        return 2
    bad = [f"step {n}: {s.get('do') if isinstance(s, dict) else s!r}" for n, s in enumerate(steps, 1)
           if not isinstance(s, dict) or s.get("do") not in known]
    if bad:
        print(f"bad journey: unknown step kind ({'; '.join(bad)}); see references/journeys.md", file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)
    needs_browser = any(s["do"] not in ("http", "run") for s in steps)
    report = {"journey": j.get("name", a.journey), "role": j.get("role"), "steps": [],
              "console_errors": [], "failed_requests": [], "result": "pass"}

    pw = browser = page = None
    try:
        base = resolve(j.get("base_url", ""))
        if needs_browser:
            try:
                from playwright.sync_api import sync_playwright, expect
            except ImportError:
                print("setup: web steps need Python Playwright (pip install playwright && playwright install chromium)")
                return 2
            pw = sync_playwright().start()
            if j.get("cdp"):
                browser = pw.chromium.connect_over_cdp(j["cdp"])
                ctx = browser.contexts[0] if browser.contexts else browser.new_context()
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
            else:
                browser = pw.chromium.launch(headless=not a.headed)
                page = browser.new_page()
            page.on("console", lambda m: m.type == "error" and report["console_errors"].append(mask(m.text)))
            page.on("requestfailed", lambda r: report["failed_requests"].append(mask(f"FAILED {r.url}")))
            page.on("response", lambda r: r.status >= 400 and report["failed_requests"].append(mask(f"{r.status} {r.url}")))

        for n, step in enumerate(steps, 1):
            t0 = time.time()
            entry = {"n": n, "do": step["do"], "status": "pass"}
            try:
                d = step["do"]
                timeout = step.get("timeout_ms", 10000)
                if d == "goto":
                    url = resolve(step["url"])
                    page.goto(url if re.match(r"https?://", url) else base.rstrip("/") + "/" + url.lstrip("/"))
                    page.wait_for_load_state("networkidle")
                elif d == "click":
                    locate(page, step["target"]).first.click(timeout=timeout)
                elif d == "fill":
                    locate(page, step["target"]).first.fill(resolve(step["value"]), timeout=timeout)
                elif d == "press":
                    locate(page, step["target"]).first.press(step["key"], timeout=timeout)
                elif d == "upload":
                    locate(page, step["target"]).first.set_input_files(step["file"], timeout=timeout)
                elif d == "expect_text":
                    expect(page.get_by_text(step["text"]).first).to_be_visible(timeout=timeout)
                elif d == "expect_absent":
                    expect(page.get_by_text(step["text"])).to_have_count(0, timeout=timeout)
                elif d == "expect_url":
                    if step["contains"] not in page.url:
                        raise AssertionError(f"url {page.url} does not contain {step['contains']}")
                elif d == "http":
                    http_step(step)
                elif d == "run":
                    run_step(step)
                else:
                    raise ValueError(f"unknown step: {d}")
                if "expect" in step and d in ("goto", "click"):
                    expect(page.get_by_text(step["expect"]).first).to_be_visible(timeout=timeout)
            except Exception as e:  # report every failure kind the same way
                entry["status"] = "fail"
                entry["error"] = mask(e)[:500]
                report["result"] = "fail"
            entry["seconds"] = round(time.time() - t0, 2)
            if page is not None:
                shot = os.path.join(a.out, f"{n:02d}-{step['do']}.png")
                try:
                    page.screenshot(path=shot, full_page=True)
                    entry["screenshot"] = shot
                except Exception as e:
                    entry["screenshot_error"] = mask(e)[:200]
            report["steps"].append(entry)
            if entry["status"] == "fail" and (not a.all or step.get("stop_on_fail")):
                if a.all:
                    report["stopped_at"] = n
                break
    except KeyError as e:
        report["result"] = "fail"
        report["steps"].append({"n": 0, "do": "setup", "status": "fail", "error": str(e)})
    finally:
        if browser is not None and not j.get("cdp"):
            browser.close()
        if pw is not None:
            pw.stop()

    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    failed = [s for s in report["steps"] if s["status"] == "fail"]
    if report["console_errors"]:
        print(f"console errors: {len(report['console_errors'])} (see report.json)")
    if failed:
        for s in failed:
            print(f"FAIL step {s['n']} ({s['do']}): {s.get('error', '')}")
        ran = len(report["steps"])
        stop = f", stopped at step {report['stopped_at']} (stop_on_fail)" if "stopped_at" in report else ""
        print(f"RESULT fail {len(failed)} of {ran} steps{stop}")
        return 1
    print(f"RESULT pass {len(report['steps'])} steps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
