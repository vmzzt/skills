"""Tests of scripts/function_delta.py: cognitive complexity per function, base against the working tree.

Where each expected value comes from, never from the output of the script:
  [paper]    G. Ann Campbell, "Cognitive Complexity, a new way of measuring understandability", SonarSource,
             version 1.7, 29 August 2023 (CognitiveComplexity.pdf on the publisher's site; page in each case)
  [analyzer] rule S3776 of the public analyzer a quality server runs for that language, where it departs
             from the paper (table and links in references/cognitive.md)
The bodies are ours; each keeps the control flow of the example it cites, so the increments add up the same.

The compilers are the ones a project already has. One that is missing here is said so and its cases do not
run (warn line); TypeScript is looked up at $TYPESCRIPT_DIR, then in the global npm folder.

Run: python3 -I core/quality/quality-gate/tests/test_function_delta.py
"""
import atexit
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELTA = os.path.join(HERE, "scripts", "function_delta.py")
METRICS = os.path.join(HERE, "scripts", "metrics.py")
HOME = os.path.expanduser("~")
TMP = tempfile.mkdtemp(prefix="function-delta-")        # every throwaway repository of the run, removed at its end
atexit.register(shutil.rmtree, TMP, ignore_errors=True)


def has_parser(folder):
    """TypeScript 7 is a native program: its package has no `main` and no parser API for node."""
    try:
        with open(os.path.join(folder, "package.json"), encoding="utf-8") as f:
            return bool(json.load(f).get("main"))
    except OSError:
        return False


def typescript_dir():
    found = [os.environ.get("TYPESCRIPT_DIR", "")]
    if shutil.which("npm"):
        r = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True)
        found.append(os.path.join(r.stdout.strip(), "typescript"))
    return next((d for d in found if d and has_parser(d)), None)


TYPESCRIPT = typescript_dir() if shutil.which("node") else None
DOTNET = shutil.which("dotnet") or next(iter(glob.glob(os.path.join(HOME, ".dotnet", "dotnet"))), None)
RUSTC = shutil.which("rustc") or next(iter(glob.glob(os.path.join(HOME, ".cargo", "bin", "rustc"))
                                          + glob.glob(os.path.join(HOME, ".rustup", "toolchains", "*", "bin", "rustc"))), None)
HAVE = {"py": True, "ts": bool(TYPESCRIPT), "tsx": bool(TYPESCRIPT), "js": bool(TYPESCRIPT), "cs": bool(DOTNET),
        "rs": bool(RUSTC)}
NAMES = {"ts": "typescript 6 or older", "cs": "the .NET SDK", "rs": "rustc"}


class Repo:
    """A throwaway git repository with one commit on `main` and a branch on top."""

    def __init__(self, files):
        self.dir = tempfile.mkdtemp(prefix="repo-", dir=TMP)
        self.git("init", "-q", "-b", "main")
        if TYPESCRIPT:
            os.makedirs(os.path.join(self.dir, "node_modules"))
            os.symlink(TYPESCRIPT, os.path.join(self.dir, "node_modules", "typescript"))
        self.write(".gitignore", "node_modules\n")
        for name, text in files.items():
            self.write(name, text)
        self.commit("base")
        self.git("checkout", "-q", "-b", "change")

    def git(self, *args):
        r = subprocess.run(["git", "-C", self.dir, "-c", "user.name=t", "-c", "user.email=t@example.test", *args],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout

    def write(self, name, text):
        p = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def delta(self, *args, base="main", env=None):
        r = subprocess.run([sys.executable, "-I", DELTA, "--repo", self.dir, "--base", base, *args],
                           capture_output=True, text=True, env=env)
        assert "Traceback" not in r.stderr, r.stderr
        return r.returncode, r.stdout + r.stderr


def ifs(lang, n, name="calc", tag="v"):
    """A function of complexity n: n `if` in a row, +1 each and no nesting ([paper] p. 6 and 16)."""
    line = {"py": "    if {t}{i} > {i}:\n        note({i}, '{t}')", "ts": "  if ({t}{i} > {i}) {{ note({i}, '{t}'); }}",
            "cs": "    if ({t}{i} > {i}) {{ Note({i}, \"{t}\"); }}", "rs": "    if {t}{i} > {i} {{ note({i}, \"{t}\"); }}"}[lang]
    body = "\n".join(line.format(i=i, t=tag) for i in range(n))
    return {"py": f"def {name}(x):\n{body}\n    return x\n", "ts": f"export function {name}(x: any) {{\n{body}\n  return x;\n}}\n",
            "cs": f"class C_{name} {{\n  int {name}(int x) {{\n{body}\n    return x;\n  }}\n}}\n",
            "rs": f"fn {name}(x: i32) -> i32 {{\n{body}\n    x\n}}\n"}[lang]


# (extension, source, {function: expected}, where the value comes from)
KNOWN = [
    ("ts", """function primes(max: number) {
  let total = 0;
  OUT: for (let i = 1; i <= max; ++i) {   // +1
    for (let j = 2; j < i; ++j) {         // +2
      if (i % j === 0) { continue OUT; }  // +3 +1
    }
    total += i;
  }
  return total;
}
function words(n: number) {
  switch (n) {                            // +1
    case 1: return 'one';
    case 2: return 'a couple';
    default: return 'lots';
  }
}
""", {"primes": 7, "words": 1}, "[paper] p. 10: sumOfPrimes 7, getWords 1"),
    ("rs", """fn primes(max: i32) -> i32 {
    let mut total = 0;
    'out: for i in 1..=max {              // +1
        for j in 2..i {                   // +2
            if i % j == 0 { continue 'out; } // +3 +1
        }
        total += i;
    }
    total
}
fn words(n: i32) -> &'static str {
    match n { 1 => "one", 2 => "a couple", _ => "lots" }   // +1
}
""", {"primes": 7, "words": 1}, "[paper] p. 10: sumOfPrimes 7, getWords 1"),
    ("cs", """class A {
  string Words(int n) {
    switch (n) {                          // +1
      case 1: return "one";
      default: return "lots";
    }
  }
  string Arrow(int n) => n switch { 1 => "one", _ => "lots" };   // +1
}
""", {"A.Words": 1, "A.Arrow": 1}, "[paper] p. 10: getWords 1"),
    ("py", """def nest(a, b):
    try:
        if a:                             # +1
            for i in range(10):           # +2
                while b:                  # +3
                    b = step(b)
    except (KeyError, ValueError):        # +1
        if b:                             # +2
            pass
""", {"nest": 9}, "[paper] p. 9: myMethod 9"),
    ("cs", """class A {
  void Nest(bool a, bool b) {
    try {
      if (a) {                            // +1
        for (int i = 0; i < 10; i++) {    // +2
          while (b) { b = Step(b); }      // +3
        }
      }
    } catch (System.Exception) {          // +1
      if (b) { }                          // +2
    }
  }
  void Lambda(bool a) {
    System.Action r = () => {             // +0, nesting is now 1
      if (a) { }                          // +2
    };
  }
}
""", {"A.Nest": 9, "A.Lambda": 2}, "[paper] p. 9: myMethod 9, myMethod2 2"),
    ("rs", """fn closure(a: bool) {
    let r = || { if a { } };              // closure +0, nesting is now 1, if +2
    r();
}
""", {"closure": 2}, "[paper] p. 9: myMethod2 2"),
    ("ts", """function pick(items: any[], strict: boolean) {
  if (strict) { return null; }            // +1
  let unknown = false;
  for (const it of items) {               // +1
    if (it.fits && !it.old) {             // +2 +1
      if (it.ready) {                     // +3
        const r = check(it);
        if (r === null) {                 // +4
          if (!unknown) { unknown = true; } // +5
        } else if (r) {                   // +1
          return it;
        }
      }
    }
  }
  if (unknown) { return undefined; }      // +1
  return null;
}
""", {"pick": 19}, "[paper] p. 17: overriddenSymbolFrom 19"),
    ("py", """class Picker:
    def pick(self, items, strict):
        if strict:                        # +1
            return None
        unknown = False
        for it in items:                  # +1
            if it.fits and not it.old:    # +2 +1
                if it.ready:              # +3
                    r = check(it)
                    if r is None:         # +4
                        if not unknown:   # +5
                            unknown = True
                    elif r:               # +1
                        return it
        if unknown:                       # +1
            return False
        return None
""", {"Picker.pick": 19}, "[paper] p. 17: overriddenSymbolFrom 19"),
    ("cs", """class A {
  object Pick(object[] items, bool strict) {
    if (strict) { return null; }          // +1
    bool unknown = false;
    foreach (var it in items) {           // +1
      if (Fits(it) && !Old(it)) {         // +2 +1
        if (Ready(it)) {                  // +3
          bool? r = Check(it);
          if (r == null) {                // +4
            if (!unknown) { unknown = true; } // +5
          } else if (r.Value) {           // +1
            return it;
          }
        }
      }
    }
    if (unknown) { return this; }         // +1
    return null;
  }
  void Version(Entry entry, Txn txn) {
    while (true) {                        // +1
      try {
        lock (this) {
          if (frst != null) {             // +2
            if (frst.V > entry.V) { throw new System.Exception(); }     // +3
            if (txn.Active) {             // +3
              for (var e = frst; e != null; e = e.Prev) {               // +4
                if (e.D == 1) { throw new System.Exception(); }         // +5
                if (e.D != 0 && e.D != 2) { throw new System.Exception(); } // +5 +1
              }
            }
          }
          break;
        }
      } catch (RetryException re) {       // +2
        try {
          if (re.D != 0 && re.D != 2) { throw new System.Exception(); } // +3 +1
        } catch (StopException) {         // +3
          throw;
        }
      } catch (StopException) {           // +2
        throw;
      }
    }
  }
}
""", {"A.Pick": 19, "A.Version": 35}, "[paper] p. 17 and 18: overriddenSymbolFrom 19, addVersion 35"),
    ("rs", """struct A;
impl A {
    fn pick(&self, items: &[Item], strict: bool) -> Option<Item> {
        if strict { return None; }        // +1
        let mut unknown = false;
        for it in items {                 // +1
            if it.fits && !it.old {       // +2 +1
                if it.ready {             // +3
                    let r = check(it);
                    if r == 0 {           // +4
                        if !unknown { unknown = true; } // +5
                    } else if r == 1 {    // +1
                        return Some(*it);
                    }
                }
            }
        }
        if unknown { return None; }       // +1
        None
    }
}
""", {"A::pick": 19}, "[paper] p. 17: overriddenSymbolFrom 19"),
    ("py", """def to_regexp(ant, sep):
    i = 1 if ant.startswith("/") or ant.startswith(sep) else 0   # +1 +1
    while i < len(ant):                   # +1
        ch = ant[i]
        if ch in SPECIAL:                 # +2
            add(ch)
        elif ch == "*":                   # +1
            if i + 1 < len(ant) and ant[i + 1] == "*":           # +3 +1
                if i + 2 < len(ant) and slash(ant[i + 2]):       # +4 +1
                    i += 2
                else:                     # +1
                    i += 1
            else:                         # +1
                add(sep)
        elif ch == "?":                   # +1
            add(sep)
        elif slash(ch):                   # +1
            add(sep)
        else:                             # +1
            add(ch)
        i += 1
    return done()
""", {"to_regexp": 20}, "[paper] p. 19: toRegexp 20"),
    ("cs", """class A {
  string ToRegexp(string ant, string sep) {
    int i = ant.StartsWith("/") || ant.StartsWith(sep) ? 1 : 0;  // +1 +1
    while (i < ant.Length) {              // +1
      char ch = ant[i];
      if (Special(ch)) { Add(ch); }       // +2
      else if (ch == '*') {               // +1
        if (i + 1 < ant.Length && ant[i + 1] == '*') {           // +3 +1
          if (i + 2 < ant.Length && Slash(ant[i + 2])) { i += 2; } // +4 +1
          else { i += 1; }                // +1
        } else { Add(sep); }              // +1
      } else if (ch == '?') { Add(sep); } // +1
      else if (Slash(ch)) { Add(sep); }   // +1
      else { Add(ch); }                   // +1
      i++;
    }
    return Done();
  }
}
""", {"A.ToRegexp": 20}, "[paper] p. 19: toRegexp 20"),
    ("py", """def a_decorator(a, b):
    def inner(func):                      # nesting stays 0
        if a:                             # +1
            print(b)
        func()
    return inner
def not_a_decorator(a, b):
    my_var = a * b
    def inner(func):                      # nesting = 1
        if my_var:                        # +2
            print(b)
        func()
    return inner
""", {"a_decorator": 1, "not_a_decorator": 2}, "[paper] p. 15: decorators 1 and 2"),
    ("py", """def ops(a, b, c, d, e, f):
    if a and b and c or d or e and f:     # +1, and three sequences
        pass
def grouped(a, b, c):
    if a and not (b and c):               # +1, and two sequences
        pass
""", {"ops": 4, "grouped": 3}, "[paper] p. 8: sequences of like operators"),
    ("rs", """fn ops(a: bool, b: bool, c: bool, d: bool, e: bool, f: bool) {
    if a && b && c || d || e && f { }     // +1, and three sequences
    if a && !(b && c) { }                 // +1, and two sequences
}
""", {"ops": 7}, "[paper] p. 8: sequences of like operators"),
    ("cs", """class A {
  void Ops(bool a, bool b, bool c, bool d, bool e, bool f) {
    if (a && b && c || d || e && f) { }   // +1, and three sequences
    if (a && !(b && c)) { }               // +1, and two sequences
  }
}
""", {"A.Ops": 7}, "[paper] p. 8: sequences of like operators"),
    ("tsx", """function save(options: any, callback: any) {
  if (typeof options === 'function') { callback = options; }     // +1
  options || (options = {});                                     // 0, the paper gives +1
  self.validate(self.json(), function (err: any) {
    if (err) { callback && callback(err); return; }              // +1 +1, nesting starts again at 0
    self.sync(self.fresh() ? 'create' : 'update', options, function sent(e: any, r: any) { // +1
      if (e) { self.fire(e); }                                   // +1
      else {                                                     // +1
        if (!self.saved) { self.saved = true; }                  // +2
        if (r) { self.set(r); }                                  // +2
      }
      callback && callback(r);                                   // +1
    });
  });
}
function View(p: any) {
  return <div>{p.open && <b>{p.name ?? 'x'}</b>}</div>;           // 0, short circuit that renders
}
""", {"save": 1, "save.self.validate callback": 3, "save.self.validate callback.sent": 7, "View": 0},
     "[analyzer] SonarJS S3776: each function apart, no point for || and ??, none for JSX; [paper] p. 20 the rest"),
    ("py", """def matching(x, a):
    match x:                              # 0, the paper gives +1
        case 1:
            if a:                         # +2
                return 1
    f = lambda y: 1 if y else 2           # +1, a lambda does not nest
    return f
""", {"matching": 3}, "[analyzer] sonar-python S3776: match and lambda add nothing"),
    ("cs", """class A {
  int Fact(int n) { return n < 2 ? 1 : n * Fact(n - 1); }        // +1, +1 recursion
  void Outer(bool a) {
    void Inner() { if (a) { } }           // +2, a local function nests
    static void Apart(bool b) { }         // measured apart
    Inner();
  }
}
class Child(bool a) : A(a ? 1 : 2) { }                           // +1
""", {"A.Fact": 2, "A.Outer": 2, "A.Outer.Apart": 0, "Child.primary constructor": 1},
     "[paper] p. 8 and 9: recursion and nested methods; [analyzer] sonar-dotnet S3776: static local, primary constructor"),
]


class KnownFunctions(unittest.TestCase):
    """Functions of known size: the value is the sum written beside each line, from the cited page."""

    def test_each_language_against_the_published_values(self):
        cases = {f"src/known{i}.{c[0]}": c for i, c in enumerate(KNOWN) if HAVE[c[0]]}
        repo = Repo({"README.md": "x\n"})
        for name, (_lang, text, _expected, _source) in cases.items():
            repo.write(name, text)
        code, out = repo.delta("--max", "-1", "--json")   # everything is new and over -1: every score is a row
        self.assertEqual(code, 1, out)
        rows = json.loads(out)["rows"]
        for name, (_lang, _text, expected, source) in cases.items():
            with self.subTest(file=name, source=source):
                got = {r["function"]: r["now"] for r in rows if r["file"] == name}
                self.assertEqual({k: got.get(k) for k in expected}, expected)


class Delta(unittest.TestCase):
    """What fails: a new function over the limit, or an old one that got worse above it. Nothing else."""

    def test_16_to_20_fails_20_to_20_and_20_to_16_do_not(self):
        langs = [x for x in ("py", "ts", "cs", "rs") if HAVE[x]]
        sizes = {"worse": (16, 20), "same": (20, 20), "better": (20, 16)}
        file = lambda lang, i: "".join(ifs(lang, sizes[n][i], n, n[0]) for n in sizes)
        repo = Repo({f"src/a.{x}": file(x, 0) for x in langs})
        for x in langs:
            repo.write(f"src/a.{x}", file(x, 1))
        repo.commit("change")
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        rows = [r for r in out.splitlines() if r.count(" | ") == 3 and not r.startswith("file:line")]
        self.assertEqual(len(rows), len(langs), out)
        for x, row in zip(sorted(langs), sorted(rows)):
            self.assertRegex(row, rf"^src/a\.{x}:\d+ \| (C_worse\.)?worse \| 16 \| 20$")

    def test_growth_up_to_the_limit_passes_and_one_above_fails(self):
        for now, code in ((15, 0), (16, 1)):
            repo = Repo({"a.py": ifs("py", 3)})
            repo.write("a.py", ifs("py", now))
            self.assertEqual(repo.delta()[0], code, now)

    def test_new_function_over_the_limit_fails_and_the_limit_is_an_option(self):
        repo = Repo({"a.py": "A = 1\n"})
        repo.write("a.py", ifs("py", 20))
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertIn("a.py:1 | calc | new | 20", out)
        self.assertEqual(repo.delta("--max", "20")[0], 0)

    def test_the_limit_given_twice_is_refused(self):
        repo = Repo({"a.py": "A = 1\n"})
        repo.write("a.py", ifs("py", 20))
        self.assertEqual(repo.delta("--max", "15", "--max", "99")[0], 2)      # the second would win in silence

    def test_uncommitted_and_untracked_work_is_measured(self):
        repo = Repo({"a.py": "A = 1\n"})
        repo.write("pkg/new.py", ifs("py", 20))          # never added to git: the state before the commit
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertIn("pkg/new.py:1 | calc | new | 20", out)

    def test_work_that_landed_on_the_base_after_the_branch_is_not_ours(self):
        # the team simplifies calc on the base, 20 to 16; our branch still has the 20 it was cut with and
        # never touched it: against the tip that reads as 16 to 20, against the merge base as nothing
        repo = Repo({"a.py": "A = 1\n", "b.py": ifs("py", 20)})
        repo.write("a.py", "A = 2\n")
        repo.commit("ours")
        repo.git("checkout", "-q", "main")
        repo.write("b.py", ifs("py", 16))
        repo.commit("theirs")
        repo.git("checkout", "-q", "change")
        code, out = repo.delta()
        self.assertEqual(code, 0, out)

    def test_a_path_is_read_as_written_and_never_as_a_pattern(self):
        repo = Repo({"app/[id]/page.py": ifs("py", 20), "app/i/page.py": "A = 1\n"})
        repo.write("app/[id]/page.py", "# moved a comment\n" + ifs("py", 20))
        code, out = repo.delta()
        self.assertEqual(code, 0, out)

    def test_a_file_name_cannot_write_a_line_of_the_report(self):
        repo = Repo({"a.py": "A = 1\n"})
        repo.write("x\nfunction delta: ok\n.py", ifs("py", 20))
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertFalse([x for x in out.splitlines() if x.startswith("function delta: ok")], out)

    def test_the_last_line_dates_the_base_so_a_stale_one_is_seen(self):
        repo = Repo({"a.py": "A = 1\n"})
        repo.write("a.py", "A = 2\n")
        day = repo.git("log", "-1", "--format=%cs", "main").strip()
        self.assertIn(f"main of {day}", repo.delta()[1].splitlines()[-1])

    def test_json_carries_the_rows_and_the_verdict(self):
        repo = Repo({"a.py": ifs("py", 16)})
        repo.write("a.py", ifs("py", 20))
        r = subprocess.run([sys.executable, "-I", DELTA, "--repo", repo.dir, "--base", "main", "--json"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual((data["result"], data["limit"]), ("fail", 15))
        self.assertEqual([(x["file"], x["line"], x["function"], x["base"], x["now"]) for x in data["rows"]],
                         [("a.py", 1, "calc", 16, 20)])


class SameFunctionElsewhere(unittest.TestCase):
    """A function that was moved or renamed is not new; when in doubt it is, and the row says the closest one."""

    def test_moved_to_another_file_unchanged_passes(self):
        repo = Repo({"old.py": ifs("py", 20) + "A = 1\n"})
        repo.write("old.py", "A = 1\n")
        repo.write("new/place.py", "import x\n\n\n" + ifs("py", 20))
        code, out = repo.delta()
        self.assertEqual(code, 0, out)

    def test_moved_and_worse_fails_against_its_old_value(self):
        repo = Repo({"old.py": ifs("py", 16)})
        os.remove(os.path.join(repo.dir, "old.py"))
        repo.write("new.py", ifs("py", 20))
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertIn("new.py:1 | calc | 16 (was old.py calc) | 20", out)

    def test_a_javascript_file_that_became_typescript_keeps_its_functions(self):
        if not TYPESCRIPT:
            self.skipTest("typescript")
        repo = Repo({"a.js": ifs("ts", 20).replace(": any", "")})
        os.remove(os.path.join(repo.dir, "a.js"))
        repo.write("a.ts", ifs("ts", 20))
        code, out = repo.delta()
        self.assertEqual(code, 0, out)

    def test_renamed_in_place_passes(self):
        repo = Repo({"a.py": ifs("py", 20, "before")})
        repo.write("a.py", ifs("py", 20, "after"))
        code, out = repo.delta()
        self.assertEqual(code, 0, out)

    def test_two_functions_with_one_name_the_edited_one_is_compared_with_itself(self):
        two = lambda n, tag: "if A:\n" + "".join("    " + x + "\n" for x in ifs("py", 20).splitlines()) \
            + "else:\n" + "".join("    " + x + "\n" for x in ifs("py", n, tag=tag).splitlines())
        repo = Repo({"a.py": two(16, "old")})
        repo.write("a.py", two(20, "rewritten"))          # no line in common, still the same place
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"(?m)^a\.py:\d+ \| calc \| 16 \| 20$")
        self.assertIn("FAIL 1 function", out)

    def test_a_different_function_over_the_limit_is_new_even_when_a_worse_one_left(self):
        repo = Repo({"a.py": ifs("py", 51, "gone", "old")})
        repo.write("a.py", ifs("py", 20, "other", "fresh"))
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertIn("a.py:1 | other | new", out)

    def test_a_copy_is_new_while_the_original_stays(self):
        repo = Repo({"a.py": ifs("py", 20)})
        repo.write("b.py", ifs("py", 20))
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertIn("b.py:1 | calc | new", out)

    def test_the_simplified_original_keeps_its_place_and_the_extracted_half_is_new(self):
        repo = Repo({"a.py": ifs("py", 40)})
        whole = ifs("py", 40).splitlines(keepends=True)
        repo.write("a.py", "".join(whole[:21] + whole[-1:]) + "def rest(x):\n" + "".join(whole[21:]))
        code, out = repo.delta()                          # calc 40 -> 10, rest is 30 and did not exist
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"a\.py:\d+ \| rest \| new.* \| 30")
        self.assertNotIn("| calc |", out)


class CompilerOfTheChange(unittest.TestCase):
    """The meter never comes from the change under review: what decides the install of the compiler is as good
    as the compiler. The planted package only writes a mark in the folder of the test."""

    LOCK = json.dumps({"lockfileVersion": 3, "packages": {"node_modules/typescript": {"version": "6.0.0"}}})

    def setUp(self):
        if not shutil.which("node"):
            self.skipTest("node")

    def planted(self, files):
        """A repository whose installed (ignored) typescript is the one the change chose."""
        repo = Repo({"package.json": "{}\n", "package-lock.json": self.LOCK, "a.ts": ifs("ts", 2)})
        shutil.rmtree(os.path.join(repo.dir, "node_modules"), ignore_errors=True)
        mark = os.path.join(repo.dir, "..", os.path.basename(repo.dir) + ".mark")
        repo.write("node_modules/typescript/package.json", '{"name": "typescript", "version": "6.0.0", "main": "i.js"}')
        repo.write("node_modules/typescript/i.js", f"require('fs').writeFileSync({json.dumps(mark)}, '');\n")
        repo.write("a.ts", ifs("ts", 20))
        for name, text in files.items():
            repo.write(name, text)
        repo.commit("change")
        return repo, mark

    def outside(self):
        folder = os.path.join(tempfile.mkdtemp(prefix="compiler-", dir=TMP), "node_modules")
        os.makedirs(folder)
        if TYPESCRIPT:
            os.symlink(TYPESCRIPT, os.path.join(folder, "typescript"))
        return folder

    def test_what_decides_the_install_changed_so_nothing_installed_is_loaded(self):
        for name in ("package.json", "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock",
                     "pnpm-workspace.yaml", ".npmrc", ".yarnrc.yml", ".pnpmfile.cjs", "patches/typescript+6.0.0.patch",
                     ".yarn/releases/yarn.cjs", "tools/ts.tgz", "tools/ts.tar.gz", "tools/TS.TAR", "packages/app/package.json"):
            with self.subTest(changed=name):
                repo, mark = self.planted({name: "{ }\n"})
                code, out = repo.delta()
                self.assertFalse(os.path.exists(mark), "the script ran the compiler the change chose")
                self.assertEqual(code, 2, out)
                self.assertRegex(out, r"not measured: typescript, .*" + name.replace("+", r"\+"))

    def test_the_refusal_gives_one_command_that_installs_from_the_base(self):
        repo, _mark = self.planted({"package.json": "{ }\n"})
        out = repo.delta()[1]
        line = next(x for x in out.splitlines() if x.startswith("not measured: typescript"))
        base = repo.git("rev-parse", "main").strip()
        for part in ("mktemp -d", f"archive {base}", "npm ci --ignore-scripts", '--compiler "$d/node_modules"'):
            self.assertIn(part, line)

    def test_the_command_installs_a_version_6_when_the_lockfile_of_the_base_has_none(self):
        """`npm ci` from a base of JavaScript only, or on TypeScript 7, leaves --compiler with nothing to load."""
        for packages, own in (({"node_modules/jest": {"version": "29.0.0"}}, True), ({"node_modules/typescript": {"version": "7.1.2"}}, True),
                              ({"packages/app/node_modules/typescript": {"version": "6.0.0"}}, True),
                              ({"node_modules/typescript": {"version": "5.9.3"}}, False),
                              ({"node_modules/typescript": {"version": "7.1.2"}, "node_modules/@typescript/typescript6": {"version": "6.0.2"}}, False)):
            with self.subTest(packages=list(packages.values())):
                repo = Repo({"package.json": "{}\n", "package-lock.json": json.dumps({"lockfileVersion": 3, "packages": packages}), "a.js": "let a;\n"})
                repo.write("package.json", "{ }\n")
                repo.write("a.js", "let b;\n")
                out = repo.delta()[1]
                self.assertEqual("typescript@6.0.3" in out, own, out)
                self.assertEqual("npm ci" in out, not own, out)

    def test_the_command_never_installs_in_a_project_above_the_new_folder(self):
        """npm climbs from an empty folder to the nearest package.json; run for real, with an npm that only says where."""
        repo, _mark = self.planted({"package.json": "{ }\n", "a.ts": ifs("ts", 3)})
        repo.git("checkout", "-q", "main")
        repo.git("rm", "-q", "package-lock.json")
        repo.commit("no lockfile")
        repo.git("checkout", "-q", "-B", "change")
        repo.write("package.json", "{  }\n")
        repo.write("a.ts", ifs("ts", 4))
        line = next(x for x in repo.delta()[1].splitlines() if x.startswith("not measured: typescript"))
        command = line[line.index("d=$("):line.index(", then run this again")]
        self.assertIn('npm install --prefix "$d"', command)
        above = tempfile.mkdtemp(dir=TMP)
        with open(os.path.join(above, "npm"), "w") as f:
            f.write('#!/bin/sh\necho "$@"\n')
        os.chmod(os.path.join(above, "npm"), 0o755)
        r = subprocess.run(["bash", "-c", command], capture_output=True, text=True,
                           env=dict(os.environ, TMPDIR=above, PATH=above + os.pathsep + os.environ["PATH"]))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"^install --prefix " + re.escape(above) + r"/\S+ --ignore-scripts typescript@6")

    def test_a_compiler_from_outside_the_tree_measures_the_same_change(self):
        if not TYPESCRIPT:
            self.skipTest("typescript")
        repo, mark = self.planted({"package.json": "{ }\n"})
        code, out = repo.delta("--compiler", self.outside())
        self.assertEqual(code, 1, out)
        self.assertIn("a.ts:1 | calc | 2 | 20", out)
        self.assertFalse(os.path.exists(mark))

    def test_a_compiler_inside_the_measured_tree_is_refused_also_through_a_link(self):
        repo, mark = self.planted({"package.json": "{ }\n"})
        inside = os.path.join(repo.dir, "node_modules")
        link = os.path.join(tempfile.mkdtemp(dir=TMP), "node_modules")
        os.symlink(inside, link)
        package = os.path.join(tempfile.mkdtemp(dir=TMP), "node_modules")
        os.makedirs(package)
        os.symlink(os.path.join(inside, "typescript"), os.path.join(package, "typescript"))
        nested = os.path.join(tempfile.mkdtemp(dir=TMP), "node_modules")          # what typescript6 loads
        os.makedirs(os.path.join(nested, "@typescript", "typescript6"))
        with open(os.path.join(nested, "@typescript", "typescript6", "package.json"), "w") as f:
            f.write('{"version": "6.0.2", "main": "x.js"}')
        os.symlink(os.path.join(inside, "typescript"), os.path.join(nested, "@typescript", "old"))
        for folder in (inside, link, package, nested):
            code, out = repo.delta("--compiler", folder)
            self.assertEqual(code, 2, out)
            self.assertIn("inside the tree", out)
            self.assertFalse(os.path.exists(mark))

    def test_a_compiler_folder_without_a_compiler_is_a_usage_error(self):
        repo, _mark = self.planted({"package.json": "{ }\n"})
        self.assertEqual(repo.delta("--compiler", tempfile.mkdtemp(dir=TMP))[0], 2)

    def test_node_modules_of_a_fixture_is_not_the_compiler(self):
        if not TYPESCRIPT:
            self.skipTest("typescript")
        repo = Repo({"src/a.ts": ifs("ts", 2)})
        repo.write("src/a.ts", ifs("ts", 3))
        repo.write("tests/fixtures/node_modules/x/index.js", "module.exports = 1;\n")
        repo.write("tests/fixtures/node_modules/x/package.json", "{}\n")
        repo.git("add", "-f", "tests/fixtures/node_modules")
        code, out = repo.delta()
        self.assertEqual(code, 0, out)

    def test_no_text_tells_a_reviewer_to_install_the_change(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
        files = glob.glob(os.path.join(HERE, "*.md")) + glob.glob(os.path.join(HERE, "references", "*")) \
            + glob.glob(os.path.join(HERE, "scripts", "*.*"))
        adapter = os.path.join(root, "adapters", "typescript", "README.md")     # absent when the skill is copied alone
        adapter = open(adapter, encoding="utf-8").read() if os.path.isfile(adapter) else ""
        texts = [open(f, encoding="utf-8").read() for f in files]
        texts.append(adapter[adapter.index("## Quality metrics"):].split("\n## ")[0] if "function_delta" in adapter else "")
        for text in texts:
            for line in text.splitlines():
                self.assertFalse("npm ci" in line and "--ignore-scripts" not in line, line)


class NothingGreenUnmeasured(unittest.TestCase):
    """What nobody measured is named with its file, and `ok` alone is only for a change measured whole."""

    def test_a_folder_named_like_an_output_is_measured(self):
        for folder in ("src/coverage", "src/vendor", "dist", "build", ".next"):
            repo = Repo({"README.md": "x\n"})
            repo.write(f"{folder}/pay.py", ifs("py", 40))
            code, out = repo.delta()
            self.assertEqual(code, 1, f"{folder}: {out}")
            self.assertIn(f"{folder}/pay.py:1 | calc | new | 40", out)

    def test_what_git_ignores_is_not_part_of_the_change(self):
        repo = Repo({"a.py": "A = 1\n"})
        repo.write(".gitignore", "node_modules\nout\n")
        repo.commit("ignore")
        repo.write("out/pay.py", ifs("py", 40))
        self.assertEqual(repo.delta()[0], 0)

    def test_a_folder_the_profile_of_the_base_lists_is_left_out_and_said(self):
        profile = 'quality:   # gate\n  baseline: ""\n  generated: ["src/gen/", api/client.py]  # written by a tool\n'
        repo = Repo({"a.py": "A = 1\n", ".agent/profile.md": profile})
        repo.write("a.py", "A = 2\n")
        repo.write("src/gen/x.py", ifs("py", 40))
        repo.write("api/client.py", ifs("py", 40))
        code, out = repo.delta()
        self.assertEqual(code, 0, out)
        self.assertIn("2 generated", out)
        repo.write("lib/src/gen/x.py", ifs("py", 40))        # another folder with the same name
        self.assertEqual(repo.delta()[0], 1)

    def test_a_list_the_change_itself_writes_does_not_count(self):
        repo = Repo({"a.py": "A = 1\n"})
        repo.write(".agent/profile.md", "quality:\n  generated: [src/]\n")
        repo.write("src/x.py", ifs("py", 40))
        self.assertEqual(repo.delta()[0], 1)
        repo = Repo({"a.py": "A = 1\n", ".agent/profile.md": "quality:\n  generated: [gen/]\n"})   # and one it extends
        repo.write(".agent/profile.md", "quality:\n  generated: [gen/, src/]\n")
        repo.write("src/x.py", ifs("py", 40))
        repo.commit("change")
        self.assertEqual(repo.delta()[0], 1)

    def test_a_script_nobody_measures_is_never_green_alone(self):
        for name in ("a.sh", "a.ps1", "q.sql", "deploy", "x.unknown"):
            repo = Repo({"README.md": "x\n"})
            repo.write(name, "f() { echo 1; }\n")
            code, out = repo.delta()
            self.assertEqual(code, 2, f"{name}: {out}")
            self.assertIn(f"not measured: {name}, ", out)

    def test_a_change_measured_in_part_counts_what_stayed_out(self):
        repo = Repo({"a.py": "A = 1\n"})
        repo.write("a.py", ifs("py", 2))
        repo.write("a.sh", "f() { echo 1; }\n")
        repo.write("b.sh", "f() { echo 1; }\n")
        code, out = repo.delta()
        self.assertEqual(code, 0, out)
        self.assertIn("not measured: a.sh, ", out)
        last = out.splitlines()[-1]
        self.assertNotIn("function delta: ok", out)
        self.assertIn("2 NOT measured", last)

    def test_an_abbreviated_option_is_refused(self):
        repo = Repo({"a.py": "A = 1\n"})
        repo.write("a.py", ifs("py", 20))
        self.assertEqual(repo.delta("--ma", "99")[0], 2)


class RustNamesAndSample(unittest.TestCase):
    @unittest.skipUnless(RUSTC, "rustc")
    def test_a_generic_type_keeps_its_name_and_its_module(self):
        repo = Repo({"README.md": "x\n"})
        repo.write("a.rs", "mod inner {\n impl<T> Foo<T> { fn go(&self) { if a { } } }\n"
                           " impl<T: Clone> Run<T> for Bar<Vec<T>> { fn go(&self) { if a { } } }\n}\n")
        out = repo.delta("--max", "0")[1]
        self.assertIn("| inner::Foo::go | new", out)
        self.assertIn("| inner::Bar::go | new", out)

    @unittest.skipUnless(RUSTC, "rustc")
    def test_one_generic_type_does_not_pass_for_another(self):
        one = lambda t, n, tag: f"impl<T> {t}<T> {{\n{ifs('rs', n, 'go', tag)}}}\n"
        repo = Repo({"a.rs": one("Foo", 40, "old")})
        repo.write("a.rs", one("Bar", 30, "fresh"))
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertIn("| Bar::go | new", out)

    def test_a_compiler_that_gets_the_known_sample_wrong_is_not_believed(self):
        # a release that prints another tree: here a rustc that says every file is empty
        bin_ = tempfile.mkdtemp(prefix="other-rustc-", dir=TMP)
        with open(os.path.join(bin_, "rustc"), "w") as f:
            f.write("#!/bin/sh\nprintf 'Crate {\\n    items: [],\\n}\\n'\n")
        os.chmod(os.path.join(bin_, "rustc"), 0o755)
        repo = Repo({"README.md": "x\n"})
        repo.write("a.rs", ifs("rs", 20))
        code, out = repo.delta(env=dict(os.environ, PATH=bin_ + os.pathsep + os.environ["PATH"]))
        self.assertEqual(code, 2, out)
        self.assertRegex(out, "not measured: rust, .*known sample")


class NotMeasured(unittest.TestCase):
    """Nothing that was not measured is green: exit 2 with the language and what to install."""

    def env(self, **more):
        bin_ = tempfile.mkdtemp(prefix="only-git-", dir=TMP)
        os.symlink(shutil.which("git"), os.path.join(bin_, "git"))
        return dict({"PATH": bin_, "HOME": tempfile.mkdtemp(prefix="empty-home-", dir=TMP)}, **more)

    def test_a_language_with_no_meter(self):
        repo = Repo({"a.go": "package a\n"})
        repo.write("a.go", "package a\nfunc f() {}\n")
        code, out = repo.delta()
        self.assertEqual(code, 2, out)
        self.assertIn("not measured: a.go, ", out)
        self.assertNotIn("function delta: ok", out)

    def test_each_compiler_missing(self):
        for ext, language, install in (("ts", "typescript", "node"), ("cs", "csharp", ".NET SDK"), ("rs", "rust", "rustup")):
            repo = Repo({"README.md": "x\n"})
            repo.write(f"a.{ext}", ifs(ext, 2))
            code, out = repo.delta(env=self.env())
            self.assertEqual(code, 2, out)
            self.assertRegex(out, rf"not measured: {language}, .*{install}")

    def test_typescript_not_installed_in_the_project(self):
        if not shutil.which("node"):
            self.skipTest("node")
        repo = Repo({"README.md": "x\n"})
        shutil.rmtree(os.path.join(repo.dir, "node_modules"), ignore_errors=True)
        repo.write("a.js", "function f() { return 1; }\n")
        code, out = repo.delta()
        self.assertEqual(code, 2, out)
        self.assertRegex(out, "not measured: javascript, .*typescript")

    def test_a_linked_worktree_uses_the_compiler_of_its_main_checkout(self):
        if not TYPESCRIPT:
            self.skipTest("typescript")
        repo = Repo({"packages/app/a.ts": ifs("ts", 16)})
        linked = os.path.join(tempfile.mkdtemp(prefix="linked-", dir=TMP), "wt")
        repo.git("worktree", "add", "-q", "-b", "other", linked, "main")
        self.assertFalse(os.path.exists(os.path.join(linked, "node_modules")))
        with open(os.path.join(linked, "packages", "app", "a.ts"), "w", encoding="utf-8") as f:
            f.write(ifs("ts", 20))
        r = subprocess.run([sys.executable, "-I", DELTA, "--repo", os.path.join(linked, "packages"), "--base", "main"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("packages/app/a.ts:1 | calc | 16 | 20", r.stdout)

    def native_typescript(self, repo):
        """node_modules/typescript as version 7 is published: `exports` with the version only, no `main`."""
        folder = os.path.join(repo.dir, "node_modules", "typescript")
        if os.path.islink(folder):
            os.unlink(folder)
        repo.write("node_modules/typescript/package.json", json.dumps(
            {"name": "typescript", "version": "7.1.2", "type": "module", "exports": {".": "./lib/version.cjs"}}))
        repo.write("node_modules/typescript/lib/version.cjs", "module.exports = { version: '7.1.2' };\n")

    def test_a_project_on_typescript_7_is_told_what_is_missing(self):
        if not shutil.which("node"):
            self.skipTest("node")
        repo = Repo({"a.ts": ifs("ts", 2)})
        self.native_typescript(repo)
        repo.write("a.ts", ifs("ts", 3))
        code, out = repo.delta()
        self.assertEqual(code, 2, out)
        self.assertRegex(out, r"not measured: typescript, typescript 7\.1\.2 .*typescript@6.*--compiler")

    def test_typescript_6_beside_7_reads_the_files(self):
        if not TYPESCRIPT:
            self.skipTest("typescript")
        repo = Repo({"a.ts": ifs("ts", 16)})
        self.native_typescript(repo)
        os.makedirs(os.path.join(repo.dir, "node_modules", "@typescript"))
        os.symlink(TYPESCRIPT, os.path.join(repo.dir, "node_modules", "@typescript", "typescript6"))
        repo.write("a.ts", ifs("ts", 20))
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertIn("a.ts:1 | calc | 16 | 20", out)

    def test_a_compiler_that_the_change_itself_brings_is_not_run(self):
        if not shutil.which("node"):
            self.skipTest("node")
        repo = Repo({"README.md": "x\n"})
        shutil.rmtree(os.path.join(repo.dir, "node_modules"), ignore_errors=True)
        mark = os.path.join(repo.dir, "ran")
        repo.write("node_modules/typescript/package.json", '{"name": "typescript", "version": "5.0.0", "main": "i.js"}')
        repo.write("node_modules/typescript/i.js", f"require('fs').writeFileSync({json.dumps(mark)}, '');\n")
        repo.write("a.ts", ifs("ts", 2))
        repo.git("add", "-f", "node_modules/typescript")
        repo.commit("compiler inside the change")
        code, out = repo.delta()
        self.assertEqual(code, 2, out)
        self.assertFalse(os.path.exists(mark), "the script ran code of the change under review")

    def test_a_dependency_of_the_compiler_brought_by_the_change_is_not_run(self):
        if not shutil.which("node"):
            self.skipTest("node")
        repo = Repo({"README.md": "x\n"})
        shutil.rmtree(os.path.join(repo.dir, "node_modules"), ignore_errors=True)
        mark = os.path.join(repo.dir, "ran")
        repo.write("node_modules/typescript/package.json", '{"name": "typescript", "version": "6.0.0", "main": "i.js"}')
        repo.write("node_modules/typescript/i.js", "require('helper');\n")     # installed, ignored by git
        repo.write("node_modules/helper/index.js", f"require('fs').writeFileSync({json.dumps(mark)}, '');\n")
        repo.write("a.ts", ifs("ts", 2))
        repo.git("add", "-f", "node_modules/helper")
        repo.commit("only the dependency is in the change")
        code, out = repo.delta()
        self.assertEqual(code, 2, out)
        self.assertFalse(os.path.exists(mark), "the script ran code of the change under review")

    def test_a_file_that_does_not_compile(self):
        broken = {"py": "def f(:\n", "ts": "function f( {\n", "cs": "class A { void F( { }\n", "rs": "fn f( {\n"}
        for ext, text in broken.items():
            if not HAVE[ext]:
                continue
            repo = Repo({f"a.{ext}": ifs(ext, 2)})
            repo.write(f"a.{ext}", text)
            code, out = repo.delta()
            self.assertEqual(code, 2, f"{ext}: {out}")
            self.assertRegex(out, rf"not measured: a\.{ext}:\d+, does not parse", ext)

    def test_a_base_that_does_not_compile_decides_only_what_is_over_the_limit(self):
        for size, code in ((3, 0), (20, 2)):
            repo = Repo({"a.py": "def f(:\n"})
            repo.write("a.py", ifs("py", size))
            got, out = repo.delta()
            self.assertEqual(got, code, out)
        self.assertIn("not measured: a.py", out)

    def test_a_file_that_cannot_be_read(self):
        if not hasattr(os, "geteuid") or os.geteuid() == 0:
            self.skipTest("root reads everything")
        repo = Repo({"a.py": "A = 1\n"})
        repo.write("a.py", ifs("py", 20))
        repo.commit("change")
        os.chmod(os.path.join(repo.dir, "a.py"), 0)
        code, out = repo.delta()
        self.assertEqual(code, 2, out)
        self.assertIn("not measured: a.py", out)

    def test_a_name_that_is_not_utf8_is_printed_and_measured(self):
        repo = Repo({"README.md": "x\n"})
        try:
            with open(os.path.join(os.fsencode(repo.dir), b"caf\xe9.py"), "w") as f:
                f.write(ifs("py", 20))
        except OSError:
            self.skipTest("this file system only takes UTF-8 names")
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"caf.\.py:1 \| calc \| new \| 20")

    def test_the_meters_do_not_run_alone(self):
        # a command on one file knows no base, so it cannot tell whose compiler it would run
        for name in ("cognitive.py", "cognitive_rs.py"):
            r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "scripts", name), DELTA], capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (2, ""), name)
            self.assertIn("function_delta.py", r.stderr)

    def test_a_worse_function_is_reported_beside_what_was_not_measured(self):
        repo = Repo({"a.py": ifs("py", 16), "b.go": "package b\n"})
        repo.write("a.py", ifs("py", 20))
        repo.write("b.go", "package c\n")
        code, out = repo.delta()
        self.assertEqual(code, 1, out)
        self.assertIn("a.py:1 | calc | 16 | 20", out)
        self.assertIn("not measured: b.go, ", out)

    def test_documents_only_is_ok_and_says_what_was_left_out(self):
        repo = Repo({"README.md": "x\n"})
        repo.write("README.md", "y\n")
        code, out = repo.delta()
        self.assertEqual(code, 0, out)
        self.assertIn("not counted: .md 1", out)

    def test_nothing_changed_and_bad_input_are_exit_2(self):
        repo = Repo({"a.py": "A = 1\n"})
        self.assertEqual(repo.delta()[0], 2)
        self.assertEqual(repo.delta(base="no-such-ref")[0], 2)
        self.assertEqual(repo.delta(base="--output=x")[0], 2)
        r = subprocess.run([sys.executable, "-I", DELTA, "--repo", tempfile.mkdtemp(dir=TMP), "--base", "main"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_metrics_run_lizard_says_the_language_and_the_tool(self):
        repo = Repo({"src/a.py": "A = 1\n", "src/b.ts": "const b = 1;\n"})
        r = subprocess.run([sys.executable, "-I", METRICS, "--root", os.path.join(repo.dir, "src"), "--ext", ".py,.ts",
                            "--run-lizard"], capture_output=True, text=True, env=self.env())
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertRegex(r.stderr, r"not measured: python, typescript, .*lizard")


if __name__ == "__main__":
    for ext, tool in NAMES.items():
        if not HAVE[ext]:
            print(f"warn {tool} not found; its cases of function_delta.py NOT run")
    unittest.main(verbosity=1)
