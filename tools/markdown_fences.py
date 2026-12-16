"""Recognize Markdown fences by marker and length."""
import re

OPEN = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def fenced_lines(lines):
    """Yield (line, state, info). State is open, code, close or prose."""
    marker = ""
    for text in lines:
        line = text.rstrip("\r\n")
        m = OPEN.fullmatch(line)
        if marker:
            if m and m[1][0] == marker[0] and len(m[1]) >= len(marker) and not m[2].strip():
                marker = ""
                yield text, "close", ""
            else:
                yield text, "code", ""
        elif m and (m[1][0] == "~" or "`" not in m[2]):
            marker = m[1]
            yield text, "open", m[2].strip()
        else:
            yield text, "prose", ""
