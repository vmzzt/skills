#!/usr/bin/env python3
"""check_claims.py binds the claim table to the exact text it verified (study verify-text: a row per
factual sentence of THIS text; ship Step 2: the text that goes out is the text that was checked).
The table carries `Text sha256: <12 hex>` of the text (`--digest`); another text, or a claim sentence
absent from the text, fails. The text is required: a table checked against nothing proves nothing."""
import os
import re
import subprocess
import sys
import tempfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "check_claims.py")
TMP = tempfile.mkdtemp(prefix="claims-")
fails = []


def write(name, text):
    p = os.path.join(TMP, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


def run(*args):
    r = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def check(name, ok, detail=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail.strip()[:300]})"))
    if not ok:
        fails.append(name)


ROWS = "| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n| 1 | \"The total is 3.\" | SUPPORTED | log-A:1 | |\n"
text3 = write("t3.md", "The total is 3.\n")
code, out = run("--digest", text3)
m = re.search(r"sha256:[0-9a-f]{12}", out)
check("--digest prints the digest of the text", code == 0 and m, out)
dig = m.group(0) if m else "sha256:000000000000"
table = write("claims.md", f"Text {dig}\n\n" + ROWS)
code, out = run(table, "--text", text3)
check("table bound to this text passes", code == 0, out)
text8 = write("t8.md", "The total is 8. The process finished.\n")
code, out = run(table, "--text", text8)
check("the same table on a changed text fails (stale)", code == 1 and "stale" in out, out)
code, out = run(write("nodig.md", ROWS), "--text", text3)
check("a table without the text digest fails", code == 1, out)
code, out = run(table)
check("without --text it is a usage error", code == 2, out)
other = write("other.md", f"Text {dig}\n\n" + ROWS.replace("The total is 3.", "The total is 4."))
code, out = run(other, "--text", text3)
check("a claim sentence absent from the text fails", code == 1 and "not in the text" in out, out)
# every sentence of the text is accounted for: a row of the table, or listed under "## Not claims"
two = write("t2.md", "The total is 3. Tested in staging on build 812.\n")
code, out = run("--digest", two)
dig2 = re.search(r"sha256:[0-9a-f]{12}", out).group(0)
only_first = write("only-first.md", f"Text {dig2}\n\n" + ROWS)
code, out = run(only_first, "--text", two)
check("a sentence of the text missing from the table fails", code == 1 and "not checked" in out
      and "Tested in staging" in out, out)
listed = write("listed.md", f"Text {dig2}\n\n" + ROWS + "\n## Not claims\n\n- \"Tested in staging on build 812.\"\n")
code, out = run(listed, "--text", two)
check("a sentence listed under Not claims is accounted for", code == 0, out)
# a row covers a sentence only when it quotes the whole sentence: a fragment of one ("The") covers
# none of the sentences it happens to appear in
frag = write("frag.md", f"Text {dig2}\n\n" + ROWS.replace("The total is 3.", "The")
             + "\n## Not claims\n\n- \"Tested in staging on build 812.\"\n")
code, out = run(frag, "--text", two)
check("a quoted fragment does not cover the sentence it is part of", code == 1 and "not checked" in out
      and "The total is 3." in out, out)
# one row checks one sentence (study verify-text: a row per factual sentence): a row that quotes two
# sentences would cover both with the evidence of one
two = write("two.md", "The total is 3. The balance is 8.\n")
d2 = re.search(r"sha256:[0-9a-f]{12}", run("--digest", two)[1]).group(0)
both = write("both.md", f"Text {d2}\n\n| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n"
            "| 1 | The total is 3. The balance is 8. | SUPPORTED | count log (total only) | |\n")
code, out = run(both, "--text", two)
check("a row that quotes two sentences is refused", code == 1 and "one sentence" in out, out)
each = write("each.md", f"Text {d2}\n\n| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n"
            "| 1 | The total is 3. | SUPPORTED | count log | |\n| 2 | The balance is 8. | SUPPORTED | ledger | |\n")
code, out = run(each, "--text", two)
check("one row per sentence passes", code == 0, out)
nc = write("nc.md", f"Text {d2}\n\n| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n"
          "| 1 | The total is 3. | SUPPORTED | count log | |\n\n## Not claims\n\n- \"The total is 3. The balance is 8.\"\n")
code, out = run(nc, "--text", two)
check("a 'Not claims' item with two sentences is refused", code == 1 and "one sentence" in out, out)
def bound(name, body, rows, extra=""):
    """Run the check on a text and a table of (sentence, evidence) rows bound to it."""
    path = write(name + ".md", body)
    dig = re.search(r"sha256:[0-9a-f]{12}", run("--digest", path)[1]).group(0)
    lines = "".join(f"| {n} | \"{s}\" | SUPPORTED | {e} | |\n" for n, (s, e) in enumerate(rows, 1))
    head = "| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n"
    return run(write(name + "-claims.md", f"Text {dig}\n\n{head}{lines}{extra}"), "--text", path)


# a table of the text holds claims too: a data row nobody checked fails; the header row is a label
TABLE = "The route answers.\n\n| Test | Result |\n|:---|---:|\n| load | 100% |\n\nIt holds.\n\n| Env | State |\n|---|---|\n| qa | up |\n"
PROSE = [("The route answers.", "log:1"), ("It holds.", "log:2")]
code, out = bound("tab", TABLE, PROSE)
check("a table row of the text that nobody checked fails", code == 1 and "table row" in out and "load" in out and "qa" in out, out)
check("the header and the separator of a table are not claims", "Test | Result" not in out and "Env | State" not in out
      and "---" not in out, out)
CHECKED = "\n## Table rows checked\n\n- `| load | 100% |`: %s\n- `| qa | up |`: smoke 12, exit 0\n"
code, out = bound("tab-ok", TABLE, PROSE, CHECKED.replace("%s", "k6 run 7, exit 0"))
check("table rows listed with their evidence pass", code == 0, out)
code, out = bound("tab-noev", TABLE, PROSE, CHECKED.replace("%s", ""))
check("a table row listed without evidence fails", code == 1 and "load" in out, out)
code, out = bound("tab-fence", "The route answers.\n\n```\n| a | b |\n|---|---|\n| 1 | 2 |\n```\n", PROSE[:1])
check("a table inside a code block is not a claim", code == 0, out)
code, out = bound("tab-frag", "The route answers.\n\n| Test | Result |\n|---|---|\n| a | 1 |\n", PROSE[:1],
                  "\n## Table rows checked\n\n- `| aa | 1 |`: log\n")
check("a different row never covers a table row", code == 1, out)
# a pipe inside a cell is written \\| (GitHub table syntax) and read back as text
code, out = bound("pipe", "The field takes `a|b`.\n", [("The field takes `a\\|b`.", "`x \\| y` exit 0")])
check("a sentence with an escaped pipe is checked", code == 0, out)
sys.exit(1 if fails else 0)
