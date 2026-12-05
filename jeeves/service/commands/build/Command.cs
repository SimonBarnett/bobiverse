using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Build;
[Export(typeof(IJeevesCommand))]

public sealed class BuildCommand : IJeevesCommand
{
    public string Name => "build";
    public string Description => "Catalog build and install test.";
    public string Syntax => "!build\n!build help\n!build status\n!build cancel\n!build <n>\n!build <n> <version>\n!build <n> <version> <ref>\n!build tests-only <n>\n!build dry-run <n>\n!build preflight <n>\n!build status <n>\n!build cancel <n>\n!build installtest <owner/name> <version>\n!build installtest <owner/name> <version> <tag>\n!build installtest dry-run <owner/name> <version>";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        if (!api.Auth.May("build", request.Nick, request.Account))
            return new[] { api.Auth.DeniedLine("build") };
        var bits = request.Text.Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (bits.Length == 0 || !bits[0].Equals("!build", StringComparison.OrdinalIgnoreCase))
            return new[] { "use !build" };
        if (bits.Length == 1) return new[] { "build: catalog empty" };
        if (bits[1].Equals("help", StringComparison.OrdinalIgnoreCase)) return new[] { Syntax };
        if (bits[1].Equals("installtest", StringComparison.OrdinalIgnoreCase))
        {
            var dry = bits.Any(b => b.Equals("dry-run", StringComparison.OrdinalIgnoreCase));
            var words = bits.Skip(2).Where(b => !b.Equals("dry-run", StringComparison.OrdinalIgnoreCase)).ToArray();
            if (words.Length < 2 || !words[0].Contains('/')) return new[] { "use !build installtest owner/name version [tag]" };
            return new[] { (dry ? "build: installtest dry-run " : "build: installtest ") + string.Join(" ", words) };
        }
        var mode = "run";
        var idx = 1;
        if (bits[1] is "tests-only" or "dry-run" or "preflight" or "status" or "cancel")
        {
            mode = bits[1];
            idx = 2;
        }
        if (bits.Length <= idx) return new[] { "build: " + mode };
        if (!int.TryParse(bits[idx], out var n)) return new[] { "build: refused owner/name catalog form" };
        var tail = string.Join(" ", bits.Skip(idx + 1));
        return new[] { $"build: {mode} {n}" + (tail.Length == 0 ? "" : " " + tail) };
    }
}
