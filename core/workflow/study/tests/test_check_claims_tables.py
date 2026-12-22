"""check_claims.py and a text that is a table (study verify-text): when a table of the text has a source
column (Source, Fonte, Evidence, Evidência), each data row is one claim and its source is in its own line.
The verifier still fills the claims file: it states `Table rows verified: N of N SUPPORTED`, with N the
rows the script counts in the text. The digest of the text, the em dash and the forbidden word hold as before.
Expected values come from the rule in SKILL.md (Step 3) and scripts/check_claims.py docstring.

Run: python3 -I core/workflow/study/tests/test_check_claims_tables.py
"""
import os
import re
import subprocess
import sys
import tempfile

SCRIPT = os.environ.get("CHECK_CLAIMS", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "check_claims.py"))
TMP = tempfile.mkdtemp(prefix="claims-tables-")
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
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" ({detail.strip()[:400]})"))
    if not ok:
        fails.append(name)


def digest(path):
    return re.search(r"sha256:[0-9a-f]{12}", run("--digest", path)[1]).group(0)


def claims(text_path, body):
    return write("claims.md", f"Text {digest(text_path)}\n\n{body}")


HOURS = ("| Day | Hours | Source |\n|---|---|---|\n"
         "| 21/12 | 6.5 | git log, 3 repos, 09:02 to 17:40 |\n"
         "| 22/12 | 7.0 | PR https://git.example.com/acme/api/pull/9 events |\n")
t_hours = write("hours.md", HOURS)

code, out = run(claims(t_hours, "Table rows verified: 2 of 2 SUPPORTED\n"), "--text", t_hours)
check("a text that is a sourced table passes with no row per sentence", code == 0, out)

code, out = run(claims(t_hours, "Table rows verified: 1 of 2 SUPPORTED\n"), "--text", t_hours)
check("a count that is not the rows of the text fails", code == 1 and "table rows" in out.lower(), out)

code, out = run(claims(t_hours, "Table rows verified: 2 of 2 UNSUPPORTED\n"), "--text", t_hours)
check("rows that are not all supported fail", code == 1, out)

code, out = run(claims(t_hours, ""), "--text", t_hours)
check("no 'Table rows verified' line fails", code == 1 and "Table rows verified" in out, out)

t_nosrc = write("nosrc.md", HOURS.replace("git log, 3 repos, 09:02 to 17:40", ""))
code, out = run(claims(t_nosrc, "Table rows verified: 2 of 2 SUPPORTED\n"), "--text", t_nosrc)
check("a row with an empty source cell fails: the source lives in the row", code == 1 and "no source" in out, out)

t_dash = write("dashsrc.md", HOURS.replace("git log, 3 repos, 09:02 to 17:40", "-"))
code, out = run(claims(t_dash, "Table rows verified: 2 of 2 SUPPORTED\n"), "--text", t_dash)
check("a dash as the source counts as empty", code == 1 and "no source" in out, out)

code, out = run(claims(t_hours, "Table rows verified: 2 of 2 SUPPORTED\n"), "--text", write("other.md", HOURS.replace("6.5", "8.0")))
check("the digest still binds the claims to the exact text (stale)", code == 1 and "stale" in out, out)

t_pt = write("pt.md", "| Dia | Horas | Fonte |\n|---|---|---|\n| 21/12 | 6,5 | git log do repo web |\n")
code, out = run(claims(t_pt, "Table rows verified: 1 of 1 SUPPORTED\n"), "--text", t_pt)
check("the column Fonte works as Source", code == 0, out)

t_dashrow = write("dashrow.md", HOURS.replace("21/12", "21/12 \u2014 sábado"))
code, out = run(claims(t_dashrow, "Table rows verified: 2 of 2 SUPPORTED\n"), "--text", t_dashrow)
check("an em dash in a row still fails", code == 1 and "dash" in out, out)

code, out = run(claims(t_hours, "Table rows verified: 2 of 2 SUPPORTED\n"), "--text", t_hours, "--forbid", "hours")
check("a forbidden word in the header still fails", code == 1 and "forbidden" in out, out)

# prose plus a sourced table: the prose still needs its row, the table needs the count
mixed = write("mixed.md", "The week has 13.5 hours.\n\n" + HOURS)
ROW = "| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n| 1 | \"The week has 13.5 hours.\" | SUPPORTED | table below, rows 1 and 2 | |\n"
code, out = run(claims(mixed, ROW + "\nTable rows verified: 2 of 2 SUPPORTED\n"), "--text", mixed)
check("prose with a sourced table: sentence row plus the count passes", code == 0, out)
code, out = run(claims(mixed, "Table rows verified: 2 of 2 SUPPORTED\n"), "--text", mixed)
check("prose with no row for its sentence still fails", code == 1 and "sentence not checked" in out, out)

# a table with no source column keeps the old rule: each row listed with its evidence
plain_t = write("plain.md", "| Item | Count |\n|---|---|\n| apples | 3 |\n")
code, out = run(claims(plain_t, "Table rows verified: 1 of 1 SUPPORTED\n"), "--text", plain_t)
check("a table with no source column is not accepted by the count line", code == 1, out)
listed = "| # | Sentence | Verdict | Evidence | Correction |\n|---|---|---|---|---|\n| 1 | \"Intro.\" | SUPPORTED | x:1 | |\n\n## Table rows checked\n- | apples | 3 |: count.txt:1\n"
plain_t2 = write("plain2.md", "Intro.\n\n| Item | Count |\n|---|---|\n| apples | 3 |\n")
code, out = run(claims(plain_t2, listed.split("\n", 0)[0]), "--text", plain_t2)
check("the old list 'Table rows checked' still works for a table with no source column", code == 0, out)

print("\n%d failing" % len(fails) if fails else "\nall passed")
sys.exit(1 if fails else 0)
