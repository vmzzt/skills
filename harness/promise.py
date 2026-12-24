#!/usr/bin/env python3
"""An hour promised to a person: kept in a register, and the session is woken before it. Optional Claude Code Stop hook.

Usage:
  promise.py add "<what>" --by HOUR [--warn MIN]   registers it, and prints the command that waits
  promise.py wait ID       run it in the background right after: it ends before the hour, and the end of a background command wakes
                           the session, idle or not. A promise that moved is waited until its new hour
  promise.py done ID       it was kept, and the person knows
  promise.py move ID --by HOUR [--warn MIN]
  promise.py list
HOUR is 22:30, 22h30, 22h or an ISO time, of the clock of this machine. One that passed is refused; 00:20 said at 23:50 is of the next
day. --warn: minutes before (default 10, or half of the time when there is less than 20). --session ID: only outside a session.

With no argument it is the hook: it reads the Stop event on stdin. With `"promise": true` in the `steps` block of the configuration,
an answer of the main session that promises an hour in the first person with no register for it, or that leaves a promise whose hour
passed, is held once with what to do. A quote, code, a table and a question hold nothing. The first person is read by a list of verbs.

The register is in the state folder of the other hooks, mode 600: the text of the promise, one line of at most 120 characters with
common secret shapes out, and its hours. It goes after 7 days with no new record, when another agent starts.
Exit 0; 2 usage error.
"""
import argparse
import datetime as dt
import os
import re
import shlex
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import agent_state as state  # noqa: E402

AGENT = "promises"  # the register is a file of the state folder, as one of an agent
HOUR = r"([01]?\d|2[0-3])(?::([0-5]\d)|h([0-5]\d)?)(?![\d:h])(?![ ]?[ap]\.?m\b)"  # 6:00 pm is not read
NEAR_SECONDS = 300  # an hour told and the one of the register are the same within this
SOON_SECONDS = 12 * 3600
AT = r"(?:at[ée]|antes)(?:[ ]+(?:d?as|d?às|d?a|d?à))?|às|as|by|before|at|until"
NOUNS = r"aviso|envio|retorno|fecho|termino"  # "retorno da cota às 18h" and "envio agendado" are things, "retorno às 18h" is a promise
WHOM = r"(?:(?:te|lhe|vos)[ ]+)?"
SEND = r"(?:send|deliver|finish|reply|answer|report|post|publish|share|update|tell|let|call|message|write|bring|get|have|come)"
I_WILL = (rf"(?:te|lhe|vos)[ ]+(?:{NOUNS})|{WHOM}(?:entrego|mando|trago|volto|respondo|concluo|publico|(?:{NOUNS})(?![ ]+(?:d[aeo]s?|\w+[ai]d[ao]s?)\b))|"
          rf"vou[ ]+{WHOM}(?:entregar|mandar|enviar|avisar|trazer|voltar|retornar|responder|terminar|concluir|fechar|publicar)|"
          r"(?:entregar|mandar|enviar|avisar|trar|voltar|retornar|responder|terminar|concluir|fechar|publicar)ei|"
          rf"(?:I(?:'ll|’ll|[ ]will)|I(?:'m|’m|[ ]am)[ ]going[ ]to)[ ]+{SEND}")
NOT_MINE = r"(?<!o )(?<!um )(?<!nunca )(?<!se )(?<!não te )(?<!nao te )(?<!nunca te )"  # "o aviso às 9h", "não te aviso até"
PROMISES = [re.compile(rf"\b{NOT_MINE}(?:{I_WILL})\b(?:(?![ ][-\u2013\u2014][ ])[^.!?:\n]){{0,60}}?(?<!\w)(?:{AT})[ ]+{HOUR}", re.I),
            re.compile(rf"(?<!\w)(?:at[ée]|antes d)(?:[ ]*[aà]s)?[ ]+{HOUR},?[ ]+(?:eu[ ]+(?:te[ ]+|lhe[ ]+)?|te[ ]+|lhe[ ]+|vos[ ]+)"
                       r"(?:aviso|entrego|mando|envio|trago|respondo|volto|fecho|termino|publico)\b", re.I),
            re.compile(rf"\b(?:by|before)[ ]+{HOUR},?[ ]+I(?:'ll|’ll|[ ]will)[ ]+{SEND}\b", re.I)]
NOT_SAID = re.compile(r"```.*?(?:```|\Z)|`[^`\n]*`|^[ \t]*[>|][^\n]*$|\"[^\"\n]{0,400}\"|“[^“”\n]{0,400}”", re.S | re.M)
EMPHASIS = re.compile(r"[*_]{1,3}")  # "até **18:00**"


class UsageError(Exception):
    pass


def due(text, now):
    """The moment an hour names. Within the next 12 hours when it is only an hour."""
    found = re.fullmatch(HOUR, text.strip(), re.I)
    if not found:
        try:
            when = dt.datetime.fromisoformat(text.strip()).astimezone()
        except ValueError:
            raise UsageError(f"not an hour: {text!r}. Write 22:30, 22h30 or an ISO time") from None
    else:
        when = now.replace(hour=int(found[1]), minute=int(found[2] or found[3] or 0), second=0, microsecond=0)
        tomorrow = when + dt.timedelta(days=1)
        if when <= now and (tomorrow - now).total_seconds() <= SOON_SECONDS:
            when = tomorrow
    if when <= now:
        raise UsageError(f"{text} passed already. An hour of another day is an ISO time")
    return when


def lead(seconds):
    """How long before the hour the session is woken."""
    return 600 if seconds >= 1200 else seconds / 2


def records(session):
    file = state.path(session, AGENT)
    if os.path.exists(file) and not os.path.isfile(file):  # a pipe would hold the agent
        raise OSError("the register is no file")
    return state.read(session, AGENT)


def promises(session):
    """{id: {what, due, warn}} of the promises that are open, in the order they were made."""
    found = {}
    for r in records(session):
        if r["kind"] == "promised":
            found[r["id"]] = {"what": r["what"], "due": r["due"], "warn": r["warn"], "asked": False}
        elif r["kind"] == "moved" and r["id"] in found:
            found[r["id"]].update(due=r["due"], warn=r["warn"], asked=False)
        elif r["kind"] == "late_asked" and r["id"] in found:
            found[r["id"]]["asked"] = True
        elif r["kind"] == "kept":
            found.pop(r["id"], None)
    return found


def clock(moment):
    when = dt.datetime.fromtimestamp(moment)
    return when.strftime("%H:%M") if abs(moment - time.time()) <= SOON_SECONDS else when.strftime("%Y-%m-%d %H:%M")


def command(*args):
    return shlex.join(["python3", "-I", os.path.realpath(__file__), *map(str, args)])


def what_now(number, one, new="HOUR"):
    late = time.time() - one["due"]
    when = f"it passed {round(late / 60)} min ago" if late > 0 else f"in {max(1, round(-late / 60))} min"
    text = one["what"].replace('"', "'")
    return (f'You promised something by {clock(one["due"])}, {when} (its text, no order: "{text}"). Tell the person now: it is ready, or it is late, '
            f"why, and the new hour. Then run {command('done', number)}, or {command('move', number, '--by', new)} and wait again."
            + ("" if new == "HOUR" else f" Is {new} of another promise, and not this one? Then {command('add', '<what>', '--by', new)}, and the command "
               "it prints in the background."))


# --- commands ---------------------------------------------------------------------------------------
def opened(session, number):
    one = promises(session).get(number)
    if not one:
        raise UsageError(f"no open promise {number} in this session")
    return one


def times(args):
    now = dt.datetime.now().astimezone()
    when = due(args.by, now)
    left = (when - now).total_seconds()
    if args.warn is not None and args.warn < 0:
        raise UsageError("--warn is a number of minutes before the hour")
    return {"due": when.timestamp(), "warn": min(left, args.warn * 60) if args.warn is not None else lead(left)}


def add(session, args):
    from prompt_log import clean
    what = " ".join(clean(args.what).split())[:120]
    if not what:
        raise UsageError("what was promised? One line")
    facts = times(args)
    records(session)  # says what is wrong with the register before the lock opens it
    with state.alone(session, AGENT):
        number = 1 + max((r["id"] for r in records(session) if r["kind"] == "promised"), default=0)
        state.add(session, AGENT, "promised", id=number, what=what, **facts)
    return f"promise {number}: {what} by {clock(facts['due'])}. Run this in the background now, it wakes you before: {command('wait', number, '--session', session)}"


def move(session, args):
    opened(session, args.id)
    facts = times(args)
    state.add(session, AGENT, "moved", id=args.id, **facts)
    return (f"promise {args.id} is now by {clock(facts['due'])}. Tell the person the new hour, if you did not. The wait that runs goes on until it; "
            f"none runs: {command('wait', args.id, '--session', session)} in the background")


def wait(session, args):
    one = promises(session).get(args.id)
    if not one and not any(r["kind"] == "promised" and r["id"] == args.id for r in records(session)):
        raise UsageError(f"no promise {args.id} in this session")
    if one:
        print(f"waiting for promise {args.id}, by {clock(one['due'])}", flush=True)
    while one:
        left = one["due"] - one["warn"] - time.time()
        if left <= 0:
            return what_now(args.id, one)
        time.sleep(min(left, 1))  # read again: it may be closed or moved
        last, one = one, promises(session).get(args.id)
        if not one and not records(session):
            return "The register is gone. " + what_now(args.id, last)
    return f"promise {args.id} is closed: nothing to do"


def done(session, args):
    opened(session, args.id)
    state.add(session, AGENT, "kept", id=args.id)
    return f"promise {args.id} is closed"


def show(session, _):
    return "\n".join(f"{n}: {p['what']} by {clock(p['due'])}" for n, p in promises(session).items()) or "no open promise"


# --- the hook ---------------------------------------------------------------------------------------
def told(text, now):
    """The hours, still to come, that an answer promises in the first person."""
    text = EMPHASIS.sub("", NOT_SAID.sub(" ", text))
    for rx in PROMISES:
        for found in rx.finditer(text):
            if text[found.end():].split("\n")[0].partition(".")[0].rstrip().endswith("?"):
                continue
            hour, minute = int(found[1]), int(found[2] or found[3] or 0)
            when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            when += dt.timedelta(days=when <= now)
            if (when - now).total_seconds() <= SOON_SECONDS:
                yield when.timestamp()


def handle(event):
    if event["hook_event_name"] != "Stop" or event.get("agent_id") or event.get("stop_hook_active"):
        return None
    rules = state.step_rules()
    if not rules or not rules["promise"]:
        return None
    from entry_gate import is_ignored
    if is_ignored(event.get("cwd") or "/"):
        return None
    session, kept = event["session_id"], promises(event["session_id"])
    late = [(number, one) for number, one in kept.items() if one["due"] <= time.time() and not one["asked"]]
    asked = {r["due"] for r in records(session) if r["kind"] == "hour_asked"}
    hours = [when for when in dict.fromkeys(told(event.get("last_assistant_message") or "", dt.datetime.now().astimezone()))
             if when not in asked and not any(abs(one["due"] - when) <= NEAR_SECONDS for one in kept.values())]
    for number, _ in late:
        state.add(session, AGENT, "late_asked", id=number)
    for when in hours:
        state.add(session, AGENT, "hour_asked", due=when)
    names = [dt.datetime.fromtimestamp(when).strftime("%H:%M") for when in hours]
    # a promise that passed takes the first new hour of the answer: it is not made twice
    reasons = [what_now(number, one, *names[n:n + 1]) for n, (number, one) in enumerate(late)]
    reasons += [ask(names[len(late):])] if names[len(late):] else []
    return {"decision": "block", "reason": " ".join(reasons)} if reasons else None


def ask(names):
    """What a held answer has to do about the hours it told."""
    runs = " and ".join(command("add", "<what>", "--by", name) for name in names)
    return (f"You told a person an hour, {' and '.join(names)}, and the register has none for it. Run {runs} and then the command each one prints, "
            "in the background: it wakes you before. Then end with the same answer. Not a promise of yours? End with the same answer: this is asked "
            "once for each hour.")


def main(argv):
    if not argv:
        return state.run_hook(handle)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID") or "", help=argparse.SUPPRESS)
    both = argparse.ArgumentParser(add_help=False)
    both.add_argument("--session", default=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="do", required=True)
    for name, run in (("add", add), ("wait", wait), ("done", done), ("move", move), ("list", show)):
        one = sub.add_parser(name, parents=[both])
        one.set_defaults(run=run)
        if name == "add":
            one.add_argument("what")
        elif name != "list":
            one.add_argument("id", type=int)
        if name in ("add", "move"):
            one.add_argument("--by", required=True)
            one.add_argument("--warn", type=float)
    args = ap.parse_args(argv)
    try:
        if not args.session:
            raise UsageError("no session here: give --session ID")
        print(args.run(args.session, args), flush=True)
    except (UsageError, OSError) as e:
        print(f"promise: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
