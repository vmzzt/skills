#!/usr/bin/env python3
"""Run one user journey (format in client-sim/references/journeys.md) against a distributed build.

Usage: run_journey.py <journey.json> --out <evidence-dir> [--build build.txt] [--all] [--headed]
Exit 0 when every step passed, 1 when a step failed or the running build is not the one in build.txt,
2 on bad input.
--build: build.txt of the client-sim packet (target, build_id, version, one of probe_cmd or probe_url).
The probe is bound to the target before it runs: probe_cmd is an absolute path or a program on PATH,
never a file of the packet, and inside the target when the target is a folder; probe_url is on the
origin of a URL target; `run` steps on a folder target run programs inside it (else exit 2). Before
any step the probe must exit 0 and its one canonical version (`version` of a JSON object, one
`version:` line, or the one version of a one-line output) must equal `version`, else BUILD MISMATCH
and no step runs. A version names every build of it: the probe must also state build_id (a "build:"
line, "build_id" of a JSON object, or the one-line output), or build.txt gives artifact (the file the
target runs) and sha256 (its hash in the release-install receipt) and the file has that hash; else
BUILD NOT IDENTIFIED (exit 1). The probe runs again after the steps: another version or build is
BUILD CHANGED (exit 1).
report.json records target, build id and both observations. Without --build the report says
"build": "not identified" and the pass is not valid for G6.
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
import shlex
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request


class Once(argparse.Action):
    """An option given twice is a usage error, never a silent "the last one wins"."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, "_seen_" + self.dest, False):
            parser.error(f"{option_string} given more than once; pass one value")
        if isinstance(values, float) and (values != values or values in (float("inf"), float("-inf"))):
            parser.error(f"{option_string} must be a finite number, got {values}")
        setattr(namespace, "_seen_" + self.dest, True)
        setattr(namespace, self.dest, values)


class OnceParser(argparse.ArgumentParser):
    """ArgumentParser whose value options (action store) each accept one occurrence."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.register("action", None, Once)
        self.register("action", "store", Once)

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


BUILD_KEYS = ("target", "build_id", "version")
PROBE_KEYS = ("probe_cmd", "probe_url")
DIGEST_KEYS = ("artifact", "sha256")
IDLE_MS = 3000  # at most this long for the network to go quiet after a goto
BUILD_LINE = re.compile(r"^\s*build(?:[ _-]?id)?\s*[:=]\s*(\S+)\s*$", re.I)
VERSION_SHAPE = re.compile(r"v?\d+(?:\.\d+)+(?:[-+][0-9A-Za-z.+-]*[0-9A-Za-z])?")
VERSION_LINE = re.compile(r"^\s*version\s*[:=]\s*(\S+)\s*$", re.I)


def read_build(path):
    """Fields of build.txt; ValueError unless it names one target, one build and one probe."""
    try:
        text = open(path, encoding="utf-8").read()
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"cannot read {path}: {e}")
    fields = {}
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        k, sep, v = line.partition(":")
        k, v = k.strip(), v.strip()
        if not sep or k not in BUILD_KEYS + PROBE_KEYS + DIGEST_KEYS or k in fields:
            raise ValueError(f"{path}:{n}: unknown, repeated or malformed key {k!r} (run check_packet.py)")
        fields[k] = v
    missing = [k for k in BUILD_KEYS if not fields.get(k)]
    probes = [k for k in PROBE_KEYS if fields.get(k)]
    if missing or len(probes) != 1:
        raise ValueError(f"{path} needs target, build_id, version and exactly one of probe_cmd or probe_url "
                         f"(missing: {', '.join(missing) or 'one probe'})")
    if bool(fields.get("artifact")) != bool(fields.get("sha256")):
        raise ValueError(f"{path}: artifact and sha256 go together (the file the target runs and its receipt hash)")
    if fields.get("sha256") and not re.fullmatch(r"[0-9a-f]{64}", fields["sha256"]):
        raise ValueError(f"{path}: sha256 needs 64 hex characters (from the release-install receipt)")
    return fields


def origin(url):
    u = urllib.parse.urlsplit(url)
    return (u.scheme.lower(), (u.hostname or "").lower(), u.port)


def inside(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def resolve_exe(name):
    """Absolute path of the program a command runs, or None (a relative path is never resolved)."""
    if os.path.isabs(name):
        return name
    if os.sep in name:
        return None
    return shutil.which(name)


def bind_target(build, packet_dir, steps):
    """Problems that let the probe read another build than the journey runs (empty when bound)."""
    problems = []
    target = build["target"]
    target_dir = target if os.path.isabs(target) else None
    if build.get("probe_cmd"):
        argv = shlex.split(build["probe_cmd"])
        exe = resolve_exe(resolve(argv[0])) if argv else None
        if exe is None:
            problems.append(f"probe_cmd {argv[0] if argv else ''!r} is not an absolute path or a program on PATH")
        elif inside(exe, packet_dir) or (target_dir and inside(target_dir, packet_dir)):
            problems.append(f"probe_cmd runs {exe}, a file the packet brings; the probe comes from the target "
                            f"or the system, never from the packet")
        elif target_dir and not inside(exe, target_dir):
            problems.append(f"probe_cmd runs {exe}, outside the target {target_dir}")
    else:
        if "://" not in target or origin(resolve(build["probe_url"])) != origin(target):
            problems.append(f"probe_url {build['probe_url']} is not on the origin of the target {target}")
    for n, st in enumerate(steps, 1):
        if st["do"] == "run" and target_dir:
            exe = resolve_exe(resolve(st["cmd"][0])) if st.get("cmd") else None
            if exe is None or not inside(exe, target_dir):
                problems.append(f"step {n} runs {exe or st.get('cmd')}, outside the target {target_dir}")
        if st["do"] == "http" and "://" in target and origin(resolve(st.get("url", ""))) != origin(target):
            problems.append(f"step {n} calls {st.get('url')}, not on the origin of the target {target}")
    return problems


def observe(build):
    """(ok, text): the probe ran with success and what it printed on stdout."""
    if build.get("probe_cmd"):
        p = subprocess.run([resolve(c) for c in shlex.split(build["probe_cmd"])], capture_output=True,
                           text=True, timeout=60)
        if p.returncode != 0:
            return False, f"probe exit {p.returncode}: {(p.stdout + p.stderr).strip()}"
        return True, p.stdout.strip()
    with urllib.request.urlopen(resolve(build["probe_url"]), timeout=15) as r:
        return True, r.read().decode("utf-8", "replace").strip()


def canonical_version(text):
    """(version, None) from the one canonical field of a probe output, or (None, reason)."""
    text = text.strip()
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, dict):
        v = obj.get("version")
        return (v, None) if isinstance(v, str) and v else (None, "JSON output without a \"version\" string")
    lines = [l for l in text.splitlines() if l.strip()]
    found = [m.group(1) for m in map(VERSION_LINE.match, lines) if m]
    if len(found) == 1:
        return found[0], None
    if len(found) > 1:
        return None, f"{len(found)} 'version:' lines (ambiguous)"
    if len(lines) != 1:
        return None, "no 'version:' line and more than one line of output"
    cands = {m.group(0) for m in VERSION_SHAPE.finditer(lines[0])}
    if len(cands) != 1:
        return None, f"{len(cands)} version-shaped values on the line (need exactly one)"
    return cands.pop(), None


def read_version(build):
    """(version or None, text the probe returned)."""
    try:
        ok, seen = observe(build)
    except Exception as e:  # a probe that cannot run identifies nothing
        return None, f"probe failed: {e}"
    if not ok:
        return None, seen
    got, why = canonical_version(seen)
    return got, seen if got else f"{why}: {seen}"


def version_matches(build, got):
    return got is not None and got in (build["version"], "v" + build["version"], build["build_id"])


def build_field(text):
    """Build ids the probe states as its own field ("build_id" or "build" of a JSON object, one
    "build:" line, or a token of a one-line output); a line that only mentions an id is not one."""
    text = text.strip()
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, dict):
        return {str(obj[k]) for k in ("build_id", "build") if isinstance(obj.get(k), str)}
    lines = [l for l in text.splitlines() if l.strip()]
    found = {m.group(1) for m in map(BUILD_LINE.match, lines) if m}
    if found or len(lines) != 1:
        return found
    return set(re.split(r"[^A-Za-z0-9._+-]+", lines[0]))


def identified(build, seen):
    """(True, how) when the observation names THIS build, not only its version (two builds of one
    version share it): the probe states the build id, or the artifact on the target has the receipt hash."""
    if build["build_id"] in build_field(seen):
        return True, "the probe states the build id"
    if build.get("artifact"):
        import hashlib
        try:
            with open(resolve(build["artifact"]), "rb") as f:
                got = hashlib.sha256(f.read()).hexdigest()
        except OSError as e:
            return False, f"cannot read the artifact {build['artifact']}: {e.strerror}"
        if got == build["sha256"]:
            return True, f"sha256 of {build['artifact']}"
        return False, f"sha256 of {build['artifact']} is {got[:12]}, the receipt says {build['sha256'][:12]}"
    return False, ("the probe states only the version, which every build of that version shares; make the "
                   "probe print the build id, or give artifact and sha256 in build.txt")


def main(argv=None):
    ap = OnceParser()
    ap.add_argument("journey")
    ap.add_argument("--out", required=True)
    ap.add_argument("--build", help="build.txt of the packet; the run proves it tested that build")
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
    build = None
    if a.build:
        try:
            build = read_build(a.build)
        except ValueError as e:
            print(f"bad build: {e}", file=sys.stderr)
            return 2
    os.makedirs(a.out, exist_ok=True)
    needs_browser = any(s["do"] not in ("http", "run") for s in steps)
    report = {"journey": j.get("name", a.journey), "role": j.get("role"), "steps": [],
              "console_errors": [], "failed_requests": [], "result": "pass", "build": "not identified"}
    if build is not None:
        unbound = bind_target(build, os.path.dirname(os.path.abspath(a.build)), steps)
        if unbound:
            print("bad build: " + "; ".join(unbound), file=sys.stderr)
            return 2
        got, seen = read_version(build)
        report["build"] = {"target": build["target"], "build_id": build["build_id"],
                           "version": build["version"], "observed": mask(seen)[:500]}
        ok_id, how = identified(build, seen) if version_matches(build, got) else (False, "")
        report["build"]["identified_by"] = how
        if version_matches(build, got) and not ok_id:
            report["result"] = "fail"
            with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
            print(f"BUILD NOT IDENTIFIED: {build['build_id']}: {how}")
            return 1
        if not version_matches(build, got):
            report["result"] = "fail"
            with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
            print(f"BUILD MISMATCH: build.txt says {build['version']} ({build['build_id']}), "
                  f"running build says: {mask(seen)[:200]}")
            return 1

    pw = browser = page = None
    try:
        base = resolve(j.get("base_url", ""))
        if needs_browser:
            try:
                from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright, expect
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
                    try:  # settles the screenshot only: a page that polls is never idle
                        page.wait_for_load_state("networkidle", timeout=IDLE_MS)
                    except PlaywrightTimeout:
                        pass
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

    if build is not None:  # the build read before the steps must still be the one running after them
        got_after, seen_after = read_version(build)
        report["build"]["observed_after"] = mask(seen_after)[:500]
        if not version_matches(build, got_after) or not identified(build, seen_after)[0]:
            report["result"] = "fail"
            report["steps"].append({"n": 0, "do": "probe after the steps", "status": "fail",
                                    "error": f"BUILD CHANGED during the run: {mask(seen_after)[:200]}"})
            print(f"BUILD CHANGED during the run: build.txt says {build['version']}, after the steps the "
                  f"running build says: {mask(seen_after)[:200]}")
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
    if build is None:
        print(f"RESULT pass {len(report['steps'])} steps (build not identified: not valid for G6; use --build)")
    else:
        print(f"RESULT pass {len(report['steps'])} steps on build {build['build_id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
