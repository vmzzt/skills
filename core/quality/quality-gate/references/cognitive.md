# Cognitive complexity per function of a change

Read it when `function_delta.py` prints a row, prints `not measured`, or gives a number that is not the one of
the quality server.

## What adds a point

`1 + nesting` for `if`, loops, `catch`, ternary and `switch`; `1` for `else if` and `else`, for each run of the
same logical operator and for a jump to a label. The body of each of them nests one level deeper. That is the
paper. Where the analyzer a quality server runs for the language departs from it, the script follows the
analyzer (rule S3776): the point is to see today the number the server prints at the end.

| | TypeScript, JavaScript | Python | C# | Rust |
|---|---|---|---|---|
| Function inside a function | measured apart, nesting starts at 0 again | adds to the outer one, one level deeper; a decorator that only wraps does not nest | local function and lambda add to the outer one, one level deeper; a static local function is measured apart | nested `fn` and closure add to the outer one, one level deeper |
| Logical operators | only runs of `&&`; the "or" and `??` operators give a default and add nothing; none in a JSX short circuit | `and`, `or` | `&&`, the "or" operator, the patterns `and`, `or` | `&&`, the "or" operator; not the `&&` of a let chain |
| `switch`, `match` | 1 + nesting | `match` adds nothing, its cases nest | statement and expression, 1 + nesting | 1 + nesting |
| Other | labeled `break`, `continue` | `else` of a loop or of a `try` is 1; a lambda does not nest | `goto` is 1 + nesting; direct recursion of a method is 1 | labeled `break`, `continue` |

Checked on 2026-12-22 against the analyzers themselves, never against this script's own output: every comparable
case of their public test files gave the same number (Python 25 of 25, C# 79 of 79, JavaScript 40 of 40, Rust 24 of
24), and in 100 files of 9 open source projects the script put over 15 exactly the 128 functions the JavaScript
analyzer reports there. A number that differs from the server today: the analyzer moved; compare with its rule
first, then fix the table, the script and the test together.

## Same function or new

1. Same file and same name: the same function, whatever its body.
2. The same body anywhere in the change (its own name does not count): moved or renamed.
3. Among the functions that left their place: at least half of the lines alike, closest pair first; the same name,
   then the same file, break a tie. The row says `16 (was old.py calc)`.

In doubt (nothing half alike) it is **new**, so it fails when it is over the limit, and the row names the closest one:
`new (closest: old.py calc, 51, 40% alike)`. A person decides with both in sight. A copy is new while the original
stays; the half extracted from a big function is new.

## Not measured

`function delta: ok` is only for a change measured whole. What has no number is a line `not measured: ...`:

- **Exit 2**: nothing was measured, or a meter could not read what it reads (no compiler, a file that does not parse).
- **`partial`, exit 0**: files of a language with no meter stayed out. Each is named and the last line counts them:
  a person reads them. Any format that is not known to hold no function (`.md`, `.json`, `.css`, images) is one of them.
- Left out by choice: only what `quality.generated` of the profile lists, in the copy the base has. No folder is left
  out for its name: `src/coverage` and `dist` are measured when they are in the change.

| Language | Reads the tree of | Needs |
|---|---|---|
| Python | `ast` of the `python3` that runs the script | that Python knows the syntax of the file |
| TypeScript, JavaScript | the `typescript` nearest to the file, as node finds it (a linked worktree without `node_modules`: the one of its main checkout), or the one of `--compiler` | node, and the section below |
| C# | Roslyn of the installed .NET SDK (`dotnet`, or `~/.dotnet`) | the SDK, nothing to restore or build |
| Rust | what `rustc -Zunpretty=ast-tree` prints, one file at a time | rustup; the option is not stable, so each run first measures a known sample |

A file that does not parse is `not measured: <file>:<line>, does not parse`. C# is parsed with `DEBUG` and `TRACE` on:
a function under another symbol is not seen. Tests are measured like the rest; the server often leaves them out.

## The compiler never comes from the change

The `typescript` in `node_modules` is code: it runs on the machine of the reviewer and it gives the score. When the
change touches what decides the install (a manifest, a lockfile, `.npmrc` or other configuration, a patch or an archive
of a package) or a `node_modules` the compiler loads from, the script loads nothing installed. It prints one command
that installs from the base, with no install script, in a new folder:

```bash
d=$(mktemp -d) && git -C <repo> archive <merge-base> | tar -x -C "$d" && (cd "$d" && npm ci --ignore-scripts)
"$SKILLS_DIR/quality-gate/scripts/function_delta.py" --repo <worktree> --base origin/<target> --compiler "$d/node_modules"
```

`--compiler` refuses a folder inside the measured tree, also through a link. When the `package-lock.json` of the base
has no `typescript` 6 or older (version 7 has no parser API for node), the command installs `typescript@6.0.3` alone.

Reviewing a change of someone else, always pass `--compiler`: the script sees what the change touches, not what an
earlier install of that branch, or an install script it runs, already left in `node_modules`.

## Decision: the compiler of the project, not a package (2026-12-22)

The gate read complexity from `lizard`, which no machine had, so it never ran and nobody noticed.

| Path | Same count as the server | What it needs | Verdict |
|---|---|---|---|
| Tree of the compiler the project already has | yes, checked above | nothing new | **chosen** |
| `lizard -Ecognitive` (1.26.2) | no: follows the paper, on a stream of tokens; in TypeScript it counts the "or" operator, which the server does not | a package with two dependencies on every machine | stays for the cyclomatic number of the ratchet |
| `eslint-plugin-sonarjs`, the analyzer packages for .NET | yes, the same engine | one package per project and language, and a build for .NET | good where the project already has it |
| clippy `cognitive_complexity` | no: its own page says not to use it as a measurement tool | a build | no |

`CONTRACT.md` section 8 forbids an in-house scanner: detection of secrets, flaws, packages and policies belongs to
mature tools. This counts control flow on a tree a mature parser built and gives no security verdict: a deterministic
helper, like the line count of `metrics.py`. Rule (a) of that section holds: what did not run is never clean.
Reopen when a maintained tool gives the same count for the four languages with nothing to install per project.

## Sources

- G. Ann Campbell, "Cognitive Complexity, a new way of measuring understandability", SonarSource, version 1.7,
  29 August 2023: rules on pages 6 to 9, exceptions on 12 to 15, specification on 16, examples on 10 and 17 to 20.
- Rule S3776 in the public analyzers: `github.com/SonarSource/SonarJS`, `sonar-python`, `sonar-dotnet`, `sonar-rust`
  (read for behavior; no code of theirs is here).
- `github.com/terryyin/lizard`, `lizard_ext/lizardcognitive.py`; `rust-lang.github.io/rust-clippy`, `cognitive_complexity`.
