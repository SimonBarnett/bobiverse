using Bobiverse.AgentIrc.Listen;

namespace Bobiverse.AgentIrc.Tests.Listen;

[Trait("Category", "Listen")]
[Trait("Fr", "9975")]
public sealed class ListenMatcherTests
{
    [Fact]
    public void Parse_ignores_comments_and_blanks()
    {
        var text = """

            # comment
            ^hello$

            ^world$
            """;
        var result = ListenRuleLoader.ParseText(text);
        Assert.Equal(2, result.Rules.Count);
        Assert.Equal(3, result.Rules[0].LineNumber);
        Assert.Equal("^hello$", result.Rules[0].PatternText);
    }

    [Fact]
    public void Nick_token_is_regex_escaped()
    {
        var escaped = ListenNickSubstitutor.SubstituteNick("^{nick}$", "[bob]");
        Assert.Equal("^\\[bob\\]$", escaped);
        var matcher = new ListenMatcher(new[] { new ListenRule(1, "^{nick}$") });
        Assert.True(matcher.Matches("[bob]", "[bob]"));
        Assert.False(matcher.Matches("bob", "[bob]"));
    }

    [Fact]
    public void Multiple_nick_tokens_and_collision()
    {
        var matcher = new ListenMatcher(new[] { new ListenRule(1, "^{nick}\\d$") });
        Assert.True(matcher.Matches("bob1", "bob"));
        Assert.False(matcher.Matches("bob10", "bob"));
    }

    [Fact]
    public void Case_sensitive_unless_pattern_has_ignorecase()
    {
        var strict = new ListenMatcher(new[] { new ListenRule(1, "^Hello$") });
        Assert.False(strict.Matches("hello", "x"));
        var ic = new ListenMatcher(new[] { new ListenRule(1, "(?i)^Hello$") });
        Assert.True(ic.Matches("hello", "x"));
    }

    [Fact]
    public void Recompiles_when_nick_changes()
    {
        var matcher = new ListenMatcher(new[] { new ListenRule(1, "^{nick}$") });
        Assert.True(matcher.Matches("alice", "alice"));
        Assert.True(matcher.Matches("bob", "bob"));
    }

    [Fact]
    public void Invalid_pattern_skipped_with_diagnostic()
    {
        var matcher = new ListenMatcher(new[] { new ListenRule(2, "(") });
        Assert.False(matcher.Matches("x", "nick"));
        Assert.NotEmpty(matcher.CompileDiagnostics);
    }

    [Fact]
    public void Load_missing_file_empty_rules()
    {
        var path = Path.Combine(Path.GetTempPath(), "agentirc-listen-missing-" + Guid.NewGuid().ToString("n"));
        var loaded = ListenRuleLoader.LoadFromFile(path);
        Assert.Empty(loaded.Rules);
        Assert.NotEmpty(loaded.Diagnostics);
    }
}