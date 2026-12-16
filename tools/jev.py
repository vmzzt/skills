#!/usr/bin/env python3
"""Small client for the TypeSafe System One API (model Jev), used as the cheap judge of the evals.

Docs: https://docs.typesafe.ai/api/system-one.md (request), https://docs.typesafe.ai/api/errors.md
(limits: 64k tokens per request, 32k per question; retry 429 and 529 with backoff).
The key comes from the environment variable TYPESAFE_API_KEY only. This module never prints, logs or
stores the key, and error texts carry the HTTP status, never the request headers.

Library only: `import jev` from a script in tools/ (tools/trigger-eval.py, tools/behavior-eval.py).
"""
import json
import os
import random
import time
import urllib.error
import urllib.request

URL = "https://api.typesafe.ai/v1/systemone"
DEFAULT_MODEL = "jev-latest"
ENV = "TYPESAFE_API_KEY"
OPT_OUT = "SKILLS_EXTERNAL_JUDGE"  # `jev`: opt in to the outside service on `auto`; `off`: never call it


class JevError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def disabled():
    return os.environ.get(OPT_OUT, "").strip().lower() == "off"


def opted_in():
    return os.environ.get(OPT_OUT, "").strip().lower() == "jev"


def available():
    """An explicit `--judge jev` may run: a key is set and the service is not switched off."""
    return bool(os.environ.get(ENV)) and not disabled()


def auto_enabled():
    """`auto` calls the outside service only with the explicit opt-in (SKILLS_EXTERNAL_JUDGE=jev) AND a key.
    A key in the environment alone is never consent."""
    return opted_in() and available()


def ask(state, questions, model=DEFAULT_MODEL, timeout=120, retries=5, consent=False):
    """POST one System One request. Returns the `answers` map and the usage: (answers, usage).
    Consent is enforced here: the call goes out only with SKILLS_EXTERNAL_JUDGE=jev or with
    `consent=True` from a caller that got an explicit flag (such as `--judge jev`).
    Raises JevError with the status (never the key) when the call fails after the retries."""
    key = os.environ.get(ENV)
    if disabled():
        raise JevError(f"{OPT_OUT}=off: the outside judge is disabled")
    if not (consent or opted_in()):
        raise JevError(f"no consent: set {OPT_OUT}=jev or pass an explicit flag; a key alone never enables the outside service")
    if not key:
        raise JevError(f"{ENV} is not set")
    body = json.dumps({"model": model, "state": state, "questions": questions}).encode("utf-8")
    last = "no call"
    opener = urllib.request.build_opener(NoRedirect())
    for attempt in range(retries):
        req = urllib.request.Request(URL, data=body, method="POST", headers={
            "Authorization": "Bearer " + key, "Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("answers"), dict):
                raise JevError("invalid reply schema")
            return data["answers"], data.get("usage") or {}
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code not in (429, 500, 502, 503, 504, 529):
                break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = f"network: {type(e).__name__}"
        except ValueError:
            raise JevError("invalid JSON reply") from None
        if attempt + 1 == retries:
            break
        time.sleep(min(30, 2 ** attempt) + random.random())
    raise JevError(last)
