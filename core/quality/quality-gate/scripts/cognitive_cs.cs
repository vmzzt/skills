// Cognitive complexity per function of C#, on the tree of the compiler that ships in the .NET SDK (Roslyn).
// Called by cognitive.py, which compiles this file with the csc of that same SDK (no package, no network):
//   dotnet exec cognitive_cs.dll <Roslyn folder of the SDK>
//   stdin  [{"path": "a.cs", "text": "..."}]    stdout  [{"functions": [{name, line, end, score}]} | {"error": "3, message"}]
// What adds a point, and where the count of the quality server departs from the paper: ../references/cognitive.md
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text.Json;
using System.Threading;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

static class Program
{
    static void Main(string[] args)
    {
        AppDomain.CurrentDomain.AssemblyResolve += (_, e) =>
        {
            var path = Path.Combine(args[0], new AssemblyName(e.Name).Name + ".dll");
            return File.Exists(path) ? Assembly.LoadFrom(path) : null;
        };
        var deep = new Thread(Run, 256 << 20);      // a long chain of operators is a deep tree
        deep.Start();
        deep.Join();
    }

    [MethodImpl(MethodImplOptions.NoInlining)]      // the compiler's types load after the resolver is set
    static void Run()
    {
        using var input = JsonDocument.Parse(Console.OpenStandardInput());
        using var output = new Utf8JsonWriter(Console.OpenStandardOutput());
        output.WriteStartArray();
        foreach (var source in input.RootElement.EnumerateArray())
            Cognitive.Write(output, source.GetProperty("text").GetString());
        output.WriteEndArray();
    }
}

static class Cognitive
{
    static readonly CSharpParseOptions Options =
        new CSharpParseOptions(LanguageVersion.Preview).WithPreprocessorSymbols("DEBUG", "TRACE", "NET");

    public static void Write(Utf8JsonWriter output, string text)
    {
        var tree = CSharpSyntaxTree.ParseText(text, Options);
        var error = tree.GetDiagnostics().FirstOrDefault(d => d.Severity == DiagnosticSeverity.Error);
        output.WriteStartObject();
        if (error != null)
            output.WriteString("error", $"{Line(error.Location, false)}, {error.GetMessage()}");
        else
        {
            output.WriteStartArray("functions");
            foreach (var (name, node, body) in Functions(tree.GetRoot()))
            {
                output.WriteStartObject();
                output.WriteString("name", name);
                output.WriteNumber("line", Line(node.GetLocation(), false));
                output.WriteNumber("end", Line(node.GetLocation(), true));
                output.WriteNumber("score", new Score(body).Total);
                output.WriteEndObject();
            }
            output.WriteEndArray();
        }
        output.WriteEndObject();
    }

    static int Line(Location at, bool end)
    {
        var span = at.GetLineSpan();
        return (end ? span.EndLinePosition : span.StartLinePosition).Line + 1;
    }

    /// <summary>Every member the server reports on: its name, the node that gives the lines, the nodes counted.</summary>
    static IEnumerable<(string, SyntaxNode, SyntaxNode[])> Functions(SyntaxNode root)
    {
        var top = root.ChildNodes().OfType<GlobalStatementSyntax>().ToArray<SyntaxNode>();
        if (top.Length > 0)
            yield return ("top-level statements", top[0], top);
        foreach (var n in root.DescendantNodes())
        {
            SyntaxNode body = n switch
            {
                BaseMethodDeclarationSyntax or AccessorDeclarationSyntax or FieldDeclarationSyntax => n,
                PropertyDeclarationSyntax p => (SyntaxNode)p.ExpressionBody ?? p.Initializer,
                IndexerDeclarationSyntax i => i.ExpressionBody,
                LocalFunctionStatementSyntax l when IsStatic(l) => n,
                PrimaryConstructorBaseTypeSyntax p => p.ArgumentList,
                _ => null,
            };
            if (body != null)
                yield return (Name(n), n, new[] { body });
        }
    }

    public static bool IsStatic(LocalFunctionStatementSyntax l) => l.Modifiers.Any(SyntaxKind.StaticKeyword);

    static string Name(SyntaxNode node) =>
        string.Join(".", node.AncestorsAndSelf().Select(Part).Where(p => !string.IsNullOrEmpty(p)).Reverse());

    static string Part(SyntaxNode n) => n switch
    {
        BaseTypeDeclarationSyntax t => t.Identifier.Text,
        MethodDeclarationSyntax m => m.Identifier.Text,
        ConstructorDeclarationSyntax => "constructor",
        DestructorDeclarationSyntax => "destructor",
        OperatorDeclarationSyntax o => "operator " + o.OperatorToken.Text,
        ConversionOperatorDeclarationSyntax o => "operator " + o.Type,
        PropertyDeclarationSyntax p => p.Identifier.Text,
        EventDeclarationSyntax e => e.Identifier.Text,
        IndexerDeclarationSyntax => "this[]",
        AccessorDeclarationSyntax a => a.Keyword.Text,
        FieldDeclarationSyntax f => f.Declaration.Variables[0].Identifier.Text,
        LocalFunctionStatementSyntax l => l.Identifier.Text,
        PrimaryConstructorBaseTypeSyntax => "primary constructor",
        _ => null,
    };
}

sealed class Score
{
    readonly HashSet<SyntaxNode> counted = new();   // the right side of a sequence that already gave its point
    MethodDeclarationSyntax method;
    bool recursive;

    public int Total { get; private set; }

    public Score(IEnumerable<SyntaxNode> bodies)
    {
        foreach (var body in bodies)
        {
            method = body as MethodDeclarationSyntax;
            if (body is LocalFunctionStatementSyntax)
                Children(body, 1);                  // the server counts a static local function one level deep
            else
                Visit(body, 0);
        }
        if (recursive)
            Total++;
    }

    void Children(SyntaxNode n, int nest)
    {
        foreach (var child in n.ChildNodes())
            Visit(child, nest);
    }

    void Visit(SyntaxNode n, int nest)
    {
        switch (n)
        {
            case IfStatementSyntax i when i.Parent is ElseClauseSyntax:
                break;                              // `else if`: the else gave the point, the first if the nesting
            case IfStatementSyntax or ConditionalExpressionSyntax or SwitchStatementSyntax or SwitchExpressionSyntax
                or ForStatementSyntax or ForEachStatementSyntax or WhileStatementSyntax or DoStatementSyntax
                or CatchClauseSyntax:
                Total += 1 + nest++;
                break;
            case GotoStatementSyntax:
                Total += 1 + nest;
                break;
            case ElseClauseSyntax:
                Total++;
                break;
            case BreakStatementSyntax or ContinueStatementSyntax when n.ChildNodes().Any():
                Total++;                            // a jump to a label
                break;
            case SimpleLambdaExpressionSyntax or ParenthesizedLambdaExpressionSyntax:
                nest++;
                break;
            case LocalFunctionStatementSyntax l:
                if (Cognitive.IsStatic(l))
                    return;                         // measured apart
                nest++;
                break;
            case BinaryExpressionSyntax b when b.IsKind(SyntaxKind.LogicalAndExpression) || b.IsKind(SyntaxKind.LogicalOrExpression):
                Sequence(b, b.Left, b.Right);
                break;
            case BinaryPatternSyntax p:
                Sequence(p, p.Left, p.Right);
                break;
            case InvocationExpressionSyntax { Expression: IdentifierNameSyntax called } call:
                recursive |= method != null && called.Identifier.ValueText == method.Identifier.ValueText
                    && call.ArgumentList.Arguments.Count == method.ParameterList.Parameters.Count;
                break;
        }
        Children(n, nest);
    }

    /// <summary>One point where a run of the same operator starts.</summary>
    void Sequence(SyntaxNode n, SyntaxNode left, SyntaxNode right)
    {
        if (!counted.Contains(n) && !Bare(left).IsKind(n.Kind()))
            Total++;
        if (Bare(right).IsKind(n.Kind()))
            counted.Add(Bare(right));
    }

    static SyntaxNode Bare(SyntaxNode n) => n switch
    {
        ParenthesizedExpressionSyntax p => Bare(p.Expression),
        ParenthesizedPatternSyntax p => Bare(p.Pattern),
        _ => n,
    };
}
