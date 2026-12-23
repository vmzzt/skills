# Adapter: C# / .NET

How a .NET solution (services, desktop apps, workers) fulfills the core skills. The profile says the
solution file, the target OS for real-resource proofs (for example a Windows machine for desktop or
service code) and whether the SDK exists on the agent's machine. If the SDK is not local, tests run
on the machine the profile names, never "assumed green".

## Paths

Every command below runs from the root of your project. `$SKILLS_DIR` is the skills folder the
installer linked (`~/.claude/skills` for Claude Code, `~/.agents/skills` for Codex, or your
`--target`); `install/install.sh` prints the exact `export SKILLS_DIR=...` line at the end. This
adapter is `$SKILLS_DIR/_adapters/csharp/`; a core script is `$SKILLS_DIR/<skill>/scripts/<file>`
(installed with `--prefix P`: `$SKILLS_DIR/P<skill>/scripts/<file>`).

## Summary line to read

`Passed!  - Failed: 0, Passed: N, Skipped: M, Total: N` (or `Failed!`) per test project. Read every
project line; `Skipped` must not grow without a reason.

## Tests by area

| Need | Command |
|---|---|
| One test project | `dotnet test tests/<Project>.Tests` |
| One class or namespace | `dotnet test tests/<Project>.Tests --filter "FullyQualifiedName~<Namespace.Class>"` |
| One test | `dotnet test --filter "FullyQualifiedName=<Namespace.Class.Method>"` |
| By trait (layer) | `dotnet test --filter "Category=Integration"` |
| Full suite (once per final code state) | `dotnet test <solution>.sln --configuration Release` |
| Flaky check | `"$SKILLS_DIR/tdd/scripts/flaky.sh" -n 10 -- dotnet test tests/<Project>.Tests --filter "<filter>" --no-build` |

Layers: unit with xUnit or NUnit and fakes for ports; integration against the real engine (container
or local instance); API e2e with `WebApplicationFactory` per role; OS-level behavior (pipes, services,
ACLs, elevation, UI hosts) proven on the real target OS with a real resource, under the account type
that users have (standard user, not only admin). A test that constructs the expected exception does not
prove an OS fix.

## Lint, format, types

```bash
dotnet format <solution>.sln --verify-no-changes
dotnet build <solution>.sln -warnaserror      # analyzers and nullable warnings as errors
```

Enable `<Nullable>enable</Nullable>` and `<TreatWarningsAsErrors>true</TreatWarningsAsErrors>` in
`Directory.Build.props`.

## Module rule (software-architecture, step 6)

- Unit: one project per module side: `<Product>.<Module>.Api`, `<Product>.<Module>.Impl`,
  `<Product>.Kernel*`, host projects as root. Assembly name equals root namespace.
- MR-1 between projects is enforced by the build (no project reference cycles).
- Tool: NetArchTest.Rules in an architecture test project. Copy the three files from
  `$SKILLS_DIR/_adapters/csharp/`, then set `ProductPrefix` and `RootNames` and reference every
  product project:

```bash
a="$SKILLS_DIR/_adapters/csharp"; d="tests/<Product>.ArchitectureTests"; mkdir -p "$d"
cp "$a/ArchitectureTests.example.csproj" "$d/<Product>.ArchitectureTests.csproj"
cp "$a/ModuleRulesTests.example.cs" "$d/ModuleRulesTests.cs"
cp "$a/module-exceptions.example.json" "$d/module-exceptions.json"
```

- Gate: `dotnet test <Product>.sln` or `dotnet test tests/<Product>.ArchitectureTests` (rules MR-0,
  MR-2 to MR-6, EX-1 to EX-3). Set `SolutionFile` to the one solution the gate builds (`.sln` or
  `.slnx`); another solution in the same folder is not read. The test `Product_assemblies_are_found`
  reads every `<Product>.*` project of `SolutionFile` (test projects excluded) and fails, by name, on
  each one this build does not load. Assemblies come from the project references of the build
  (`<test assembly>.deps.json`), so an old DLL with a product name in the output folder covers nothing. A project whose assembly name differs from its project name
  is renamed or listed by hand. The gate always builds: never `--no-build`, which would judge the
  output folder of an earlier build, its `deps.json` included.
- Namespace match is by prefix: avoid module names that are prefixes of each other (`Pay` and
  `Payments`).

## Mutation

Tool: Stryker.NET (`dotnet tool install -g dotnet-stryker` or a local tool manifest).

```bash
cd tests/<Project>.Tests
dotnet stryker --since:<target-branch> --mutate "**/Orders/Charge*.cs"
```

`--since` limits mutation to files changed against the target branch. Surviving mutants on changed
lines: add a test or write why the mutant is equivalent. Not installed: follow-up task; the manual
regression proof (`tdd` step 5) still applies.

## Coverage

```bash
dotnet test <solution>.sln --collect:"XPlat Code Coverage" --results-directory artifacts/coverage
```

Merge and read with the project's report tool (for example `reportgenerator`); look at changed lines.

## Quality metrics (quality-gate)

Measure from the project root (`quality-gate` step 1). Complexity with lizard (`pip install lizard`),
module size by the core script:

```bash
mkdir -p .quality
python3 "$SKILLS_DIR/quality-gate/scripts/metrics.py" --root . --ext .cs --run-lizard --out .quality/current.json
```

Add to the same `metrics.py` call when the project has them:

| Metric | Report | Flag |
|---|---|---|
| Coverage | `dotnet test --collect:"XPlat Code Coverage"` writes `coverage.cobertura.xml` (Cobertura) under the results folder | `--coverage <report>` |
| Duplication | `npx jscpd src --reporters json --output .quality` writes `.quality/jscpd-report.json` | `--jscpd .quality/jscpd-report.json` |
| Warnings | `dotnet build --no-incremental > .quality/build.log 2>&1 && grep -c ': warning ' .quality/build.log`; no number printed is `not measured` | `--warnings <n>` |

Alternative complexity tool: the .NET code-metrics analyzer rule for excessive complexity as a local guard; the gate still reads lizard.

Each function of a change (`function_delta.py`, `quality-gate` step 3) is read with the compiler of the installed .NET SDK:
nothing to restore or build.

## Security (secure-review)

| Check | Command |
|---|---|
| Advisories | `dotnet list package --vulnerable --include-transitive` |
| Lock honored | `RestorePackagesWithLockFile=true` and `dotnet restore --locked-mode` |
| Central versions | `Directory.Packages.props`; a new package version is never lower than the target branch |
| SAST | `semgrep scan --metrics=off --config p/csharp <changed files>`; CodeQL if the repo has the workflow |
| Fail-open config | `GetEnvironmentVariable("X") ?? "literal"` or options with insecure defaults for secrets, TLS, auth |
| Process and OS | process identified by image path and start time before kill; elevation checked by token, not by a flag; ACLs on state files; no reparse points followed |
| Signing | signed artifacts verified by each generation of client that must accept them |

## Versioning

Version in `Directory.Build.props` (`<Version>`); tag `v<version>` after the proof on the target OS;
release artifacts (installers, packages) kept per tag. Who changes major or minor is in the profile.
