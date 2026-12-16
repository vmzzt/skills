// Module rules (software-architecture module rule MR-0, MR-2 to MR-6, EX-1 to EX-3) as an xUnit test with NetArchTest.Rules.
// Copy into the architecture test project as ModuleRulesTests.cs and set ProductPrefix, SolutionFile
// and RootNames. The test project references every product project; the assemblies come from the
// project references of this build (deps.json), never from whatever DLL sits in the output folder.
// MR-1 (cycles) between projects is already enforced by the build: .NET does not allow project cycles.
//
// Naming: <Product>.<Module>.Api, <Product>.<Module>.Impl, <Product>.Kernel*, root projects in RootNames.
// Exceptions: module-exceptions.json copied to the output directory:
//   [ { "from": "Shop.Orders.Impl", "to": "Shop.Payments.Impl", "reason": "...", "until": "2027-03-31" } ]
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.Json;
using NetArchTest.Rules;
using Xunit;

public sealed class ModuleRulesTests
{
    private const string ProductPrefix = "Shop.";
    // The solution the gate command builds (`dotnet test <SolutionFile>`), relative to a folder above
    // the test output. Only its projects are the inventory; another .sln in the same folder is ignored.
    private const string SolutionFile = "Shop.sln";
    private static readonly string[] RootNames = { "Shop.Host", "Shop.Worker" };

    private enum Kind { Api, Impl, Kernel, Root, Unclassified }

    private sealed record Module(string Name, Kind Kind, Assembly Assembly);

    private sealed record ModuleException(string From, string To, string Reason, string Until);

    private static readonly Lazy<IReadOnlyList<Module>> Modules = new(LoadModules);
    private static readonly Lazy<IReadOnlyList<ModuleException>> Exceptions = new(LoadExceptions);

    private static Kind KindOf(string name)
    {
        if (RootNames.Contains(name)) return Kind.Root;
        if (name.EndsWith(".Api", StringComparison.Ordinal)) return Kind.Api;
        if (name.EndsWith(".Impl", StringComparison.Ordinal)) return Kind.Impl;
        if (name.StartsWith(ProductPrefix + "Kernel", StringComparison.Ordinal)) return Kind.Kernel;
        return Kind.Unclassified;
    }

    // Product assemblies of THIS build: the project references the build wrote into
    // <test assembly>.deps.json. An old DLL left in the output folder is not a project of this build
    // and is never loaded, so a project that lost its reference fails by name.
    private static IReadOnlyList<Module> LoadModules()
    {
        var dir = AppContext.BaseDirectory;
        var testAssembly = Assembly.GetExecutingAssembly().GetName().Name!;
        var depsFile = Path.Combine(dir, testAssembly + ".deps.json");
        Assert.True(File.Exists(depsFile), "no " + depsFile + ": product inventory of this build not covered");
        using var deps = JsonDocument.Parse(File.ReadAllText(depsFile));
        return deps.RootElement.GetProperty("libraries").EnumerateObject()
            .Where(l => l.Value.GetProperty("type").GetString() == "project")
            .Select(l => l.Name.Split('/')[0])
            .Where(n => n.StartsWith(ProductPrefix, StringComparison.Ordinal) && n != testAssembly)
            .Select(n => Assembly.LoadFrom(Path.Combine(dir, n + ".dll")))
            .Select(a => new Module(a.GetName().Name!, KindOf(a.GetName().Name!), a))
            .OrderBy(m => m.Name, StringComparer.Ordinal)
            .ToList();
    }

    private static IReadOnlyList<ModuleException> LoadExceptions()
    {
        var file = Path.Combine(AppContext.BaseDirectory, "module-exceptions.json");
        if (!File.Exists(file)) return Array.Empty<ModuleException>();
        var options = new JsonSerializerOptions { PropertyNameCaseInsensitive = true };
        return JsonSerializer.Deserialize<List<ModuleException>>(File.ReadAllText(file), options)
               ?? new List<ModuleException>();
    }

    private static bool IsExcepted(string from, string to) =>
        Exceptions.Value.Any(e => e.From == from && e.To == to);

    // For every module of kind `fromKind`, its types must not depend on the namespaces of the modules
    // selected by `forbidden`, except the pairs listed in the exceptions file.
    private static void AssertNoDependency(string rule, Kind fromKind, Func<Module, Module, bool> forbidden)
    {
        var failures = new List<string>();
        foreach (var from in Modules.Value.Where(m => m.Kind == fromKind))
        {
            var targets = Modules.Value
                .Where(to => to != from && forbidden(from, to) && !IsExcepted(from.Name, to.Name))
                .Select(to => to.Name)
                .ToArray();
            if (targets.Length == 0) continue;
            var result = Types.InAssembly(from.Assembly).ShouldNot().HaveDependencyOnAny(targets).GetResult();
            if (!result.IsSuccessful)
                failures.AddRange((result.FailingTypeNames ?? Enumerable.Empty<string>())
                    .Select(t => $"{rule} {from.Name}: type {t} depends on one of [{string.Join(", ", targets)}]"));
        }
        Assert.True(failures.Count == 0, string.Join(Environment.NewLine, failures));
    }

    // Product projects of the solution: every <ProductPrefix>* project of SolutionFile (the nearest
    // folder above the test output that holds it), except test projects. Project name = assembly name.
    private static IReadOnlyList<string> SolutionProducts()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null && !File.Exists(Path.Combine(dir.FullName, SolutionFile))) dir = dir.Parent;
        Assert.True(dir != null, "no " + SolutionFile + " above " + AppContext.BaseDirectory + ": product inventory not covered");
        var text = File.ReadAllText(Path.Combine(dir!.FullName, SolutionFile));
        return System.Text.RegularExpressions.Regex.Matches(text, @"([^""\\/]+)\.csproj")
            .Select(m => m.Groups[1].Value)
            .Where(n => n.StartsWith(ProductPrefix, StringComparison.Ordinal))
            .Where(n => !n.EndsWith("Tests", StringComparison.Ordinal) && !n.Contains(".Tests.", StringComparison.Ordinal))
            .Distinct(StringComparer.Ordinal)
            .OrderBy(n => n, StringComparer.Ordinal)
            .ToList();
    }

    [Fact]
    public void Product_assemblies_are_found()
    {
        // Guards against a vacuous or partial pass: every product project of the solution must be
        // loaded here. A project missing from this test project's references is a failure by name,
        // never a silent gap (one old DLL used to be enough).
        var products = SolutionProducts();
        Assert.NotEmpty(products);
        var loaded = Modules.Value.Select(m => m.Name).ToHashSet(StringComparer.Ordinal);
        var missing = products.Where(p => !loaded.Contains(p)).ToList();
        Assert.True(missing.Count == 0, "not covered, add a ProjectReference: " + string.Join(", ", missing));
    }

    [Fact]
    public void R0_every_product_assembly_has_exactly_one_kind()
    {
        var unclassified = Modules.Value.Where(m => m.Kind == Kind.Unclassified).Select(m => m.Name).ToList();
        Assert.True(unclassified.Count == 0, "MR-0 unclassified: " + string.Join(", ", unclassified));
    }

    [Fact]
    public void R2_api_does_not_depend_on_another_api() =>
        AssertNoDependency("MR-2", Kind.Api, (_, to) => to.Kind == Kind.Api);

    [Fact]
    public void R3_impl_does_not_depend_on_another_impl() =>
        AssertNoDependency("MR-3", Kind.Impl, (_, to) => to.Kind == Kind.Impl);

    [Fact]
    public void R4_api_does_not_depend_on_impl_or_root() =>
        AssertNoDependency("MR-4", Kind.Api, (_, to) => to.Kind is Kind.Impl or Kind.Root);

    [Fact]
    public void R5_kernel_depends_only_on_kernel() =>
        AssertNoDependency("MR-5", Kind.Kernel, (_, to) => to.Kind != Kind.Kernel);

    [Fact]
    public void R6_nothing_depends_on_root()
    {
        foreach (var kind in new[] { Kind.Api, Kind.Impl, Kind.Kernel })
            AssertNoDependency("MR-6", kind, (_, to) => to.Kind == Kind.Root);
    }

    [Fact]
    public void EX1_EX2_exceptions_have_reason_and_are_not_expired()
    {
        var today = DateOnly.FromDateTime(DateTime.UtcNow);
        var problems = new List<string>();
        foreach (var e in Exceptions.Value)
        {
            if (string.IsNullOrWhiteSpace(e.Reason) || string.IsNullOrWhiteSpace(e.Until))
                problems.Add($"EX-1 {e.From} -> {e.To}: needs reason and until");
            else if (!DateOnly.TryParseExact(e.Until, "yyyy-MM-dd", out var until))
                problems.Add($"EX-1 {e.From} -> {e.To}: until must be yyyy-MM-dd");
            else if (until < today)
                problems.Add($"EX-2 {e.From} -> {e.To}: expired on {e.Until}");
        }
        Assert.True(problems.Count == 0, string.Join(Environment.NewLine, problems));
    }

    [Fact]
    public void E3_every_exception_is_still_needed()
    {
        var byName = Modules.Value.ToDictionary(m => m.Name);
        var stale = new List<string>();
        foreach (var e in Exceptions.Value)
        {
            if (!byName.TryGetValue(e.From, out var from) || !byName.ContainsKey(e.To))
            {
                stale.Add($"EX-3 {e.From} -> {e.To}: module not found");
                continue;
            }
            var used = Types.InAssembly(from.Assembly).That().HaveDependencyOn(e.To).GetTypes().Any();
            if (!used) stale.Add($"EX-3 {e.From} -> {e.To}: not needed anymore; delete it");
        }
        Assert.True(stale.Count == 0, string.Join(Environment.NewLine, stale));
    }
}
