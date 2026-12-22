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

Nothing here is ever `ok`. Exit 2 (or beside the rows of an exit 1): `not measured: <language>, <what to install>`.

| Language | Reads the tree of | Needs |
|---|---|---|
| Python | `ast` of the `python3` that runs the script | that Python knows the syntax of the file |
| TypeScript, JavaScript | the `typescript` nearest to the file, as node finds it; a linked worktree without `node_modules` uses the one of its main checkout | node and `npm ci`. Version 7 is a native program with no parser API for node: the project adds version 6 beside it, `npm install --save-dev @typescript/typescript6` (same publisher). A change that touches `node_modules` is refused: it would run code under review |
| C# | Roslyn of the installed .NET SDK (`dotnet`, or `~/.dotnet`) | the SDK, nothing to restore or build |
| Rust | what `rustc -Zunpretty=ast-tree` prints, one file at a time | rustup; the option is not stable, so each run first measures a known sample |
| Any other with functions | none | the analyzer of the project, on that file |

A file that does not parse is `not measured: <file>:<line>, does not parse`. C# is parsed with `DEBUG` and `TRACE` on:
a function under another symbol is not seen. Tests are measured like the rest; the server often leaves them out.
Folders of generated or third-party code are left out and counted in the last line.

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
