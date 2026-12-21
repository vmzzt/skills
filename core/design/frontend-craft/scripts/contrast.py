#!/usr/bin/env python3
"""WCAG 2.x contrast check for design tokens.

Usage: contrast.py tokens.json [--markdown]

tokens.json:
{
  "colors": { "bg": "#0A0A0A", "surface-1": "#141414", "text": "#F2F2F2", "text-2": "#B3B3B3",
              "action": "#F5A524", "on-action": "#1A1000" },
  "checks": [
    { "fg": ["text", "text-2"], "on": ["bg", "surface-1"], "role": "text", "use": "body text" },
    { "fg": ["action"], "on": ["bg", "surface-1"], "role": "icon", "use": "icon on the toolbar" },
    { "fg": ["on-action"], "on": ["action"], "role": "text", "use": "label on primary button" }
  ]
}
"role" decides the floor, from a closed list (WCAG 2.2: 1.4.3 text, 1.4.11 non-text):
  text 4.5 (the default: a check without role is text) | large-text 3.0 (>= 24px, or >= 18.66px bold)
  icon 3.0 | border 3.0 (an input or control boundary) | ui-component 3.0 | focus-indicator 3.0
"min" is optional: it may raise the floor of the role, never lower it (a lower min is raised, with a
note; below 3.0 or above 21 is bad input, exit 2). "use" is free text for the report only; its words
never change the floor. An unknown role is bad input (exit 2).
"fg" and "on" are non-empty lists of token names: a check with no pair is bad input (exit 2).
Prints a matrix (fg x bg) with ratios; exit 1 if any check fails, 2 on bad input.
"""
if __name__ == "__main__" and __import__("sys").argv[1:2] in (["-h"], ["--help"]):
    print(__doc__)
    raise SystemExit(0)
import json
import sys

FLOOR = 3.0   # WCAG 2.2: 1.4.11 non-text contrast and 1.4.3 large text
TEXT = 4.5    # WCAG 2.2: 1.4.3 normal text
ROLES = {"text": TEXT, "large-text": FLOOR, "icon": FLOOR, "border": FLOOR, "ui-component": FLOOR,
         "focus-indicator": FLOOR}


def channel(c):
    c = c / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color):
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(x * 2 for x in h)
    if len(h) != 6:
        raise ValueError(f"only opaque #RGB or #RRGGBB supported: {hex_color}")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def ratio(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    try:
        with open(sys.argv[1]) as f:
            data = json.load(f)
        colors = data["colors"]
        checks = data.get("checks", [])
        if not isinstance(colors, dict) or not isinstance(checks, list):
            raise TypeError('"colors" is an object of token: hex and "checks" is a list')
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"bad input: {sys.argv[1]}: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if not checks:
        print("bad input: no checks; a contrast file without checks proves nothing", file=sys.stderr)
        return 2
    for name, value in colors.items():
        try:
            luminance(value)
        except (ValueError, AttributeError) as e:
            print(f"bad input: token {name}: {e}", file=sys.stderr)
            return 2

    for i, chk in enumerate(checks):
        if not isinstance(chk, dict) or not all(
                isinstance(chk.get(k), list) and chk[k] and all(isinstance(t, str) and t.strip() for t in chk[k])
                for k in ("fg", "on")):
            print(f"bad input: check {i}: needs non-empty 'fg' and 'on' lists of token names; "
                  "a check with no pair proves nothing", file=sys.stderr)
            return 2
        role = chk.get("role", "text")
        if not isinstance(role, str) or role not in ROLES:
            print(f"bad input: check {i} ({chk.get('use', '')}): role {role!r} is not one of "
                  f"{', '.join(ROLES)}", file=sys.stderr)
            return 2
        floor = ROLES[role]
        m = chk.get("min", floor)
        if isinstance(m, bool) or not isinstance(m, (int, float)) or m < FLOOR or m > 21:
            print(f"bad input: check {i} ({chk.get('use', '')}): min {m!r} is below the WCAG floor {FLOOR} "
                  "(or not a ratio from 3 to 21)", file=sys.stderr)
            return 2
        if m < floor:
            print(f"note: check {i} ({chk.get('use', '') or role}): min {m} raised to {floor}, the minimum for role {role}")
            m = floor
        chk["min"], chk["role"] = m, role

    failures = 0
    print("| foreground | background | ratio | min | role | use | result |")
    print("|---|---|---|---|---|---|---|")
    for chk in checks:
        for fg in chk["fg"]:
            for bg in chk["on"]:
                if fg not in colors or bg not in colors:
                    print(f"| {fg} | {bg} | - | {chk['min']} | {chk['role']} | {chk.get('use', '')} | UNKNOWN TOKEN |")
                    failures += 1
                    continue
                r = ratio(colors[fg], colors[bg])
                ok = r + 1e-9 >= chk["min"]
                failures += 0 if ok else 1
                print(f"| {fg} {colors[fg]} | {bg} {colors[bg]} | {r:.2f}:1 | {chk['min']}:1 | {chk['role']} | "
                      f"{chk.get('use', '')} | {'ok' if ok else 'FAIL'} |")
    print()
    print(f"FAIL: {failures} pair(s) below minimum" if failures else "OK: all pairs meet the minimum")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
