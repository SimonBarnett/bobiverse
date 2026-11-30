namespace Bobiverse.AgentIrc.Tests.Stdin;

[Trait("Category", "Stdin")]
[Trait("Fr", "9975")]
public sealed class ListenStdinGuardTests
{
    private static readonly string[] ForbiddenTokens =
    {
        "SendKeys",
        "CONIN$",
        "WriteConsoleInput",
        "SendInput",
        "keybd_event",
        "System.Windows.Forms",
    };

    [Fact]
    public void AgentIrc_sources_avoid_console_injection_tokens()
    {
        var dir = Path.GetFullPath(
            Path.Combine(AppContext.BaseDirectory, "..", "..", "..", ".."));
        Assert.True(Directory.Exists(dir), $"missing AgentIrc source dir: {dir}");

        var files = Directory.EnumerateFiles(dir, "*.*", SearchOption.AllDirectories)
            .Where(p => p.EndsWith(".cs", StringComparison.OrdinalIgnoreCase) ||
                        p.EndsWith(".csproj", StringComparison.OrdinalIgnoreCase))
            .Where(p => !p.Contains($"{Path.DirectorySeparatorChar}AgentIrc.Tests{Path.DirectorySeparatorChar}", StringComparison.Ordinal))
            .Where(p => !p.Contains($"{Path.DirectorySeparatorChar}FakeCli{Path.DirectorySeparatorChar}", StringComparison.Ordinal));

        foreach (var path in files)
        {
            var text = File.ReadAllText(path);
            foreach (var token in ForbiddenTokens)
            {
                Assert.DoesNotContain(token, text, StringComparison.Ordinal);
            }
        }
    }
}