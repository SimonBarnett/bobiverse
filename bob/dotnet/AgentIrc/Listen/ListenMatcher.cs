using System.Text.RegularExpressions;

namespace Bobiverse.AgentIrc.Listen;

/// <summary>Matches IRC trailing payloads against listen.txt regex rules for the live nick.</summary>
public sealed class ListenMatcher
{
    public static readonly TimeSpan DefaultMatchTimeout = TimeSpan.FromSeconds(2);

    private readonly IReadOnlyList<ListenRule> _rules;
    private readonly object _gate = new();
    private string? _compiledForNick;
    private CompiledRuleSet? _compiled;

    public ListenMatcher(IReadOnlyList<ListenRule> rules)
    {
        _rules = rules ?? throw new ArgumentNullException(nameof(rules));
    }

    public IReadOnlyList<string> CompileDiagnostics { get; private set; } = Array.Empty<string>();

    public bool Matches(string payload, string liveNick)
    {
        if (string.IsNullOrEmpty(payload))
        {
            return false;
        }

        var set = GetCompiled(liveNick);
        foreach (var re in set.Regexes)
        {
            try
            {
                if (re.IsMatch(payload))
                {
                    return true;
                }
            }
            catch (RegexMatchTimeoutException)
            {
                // treat as non-match for this rule
            }
        }

        return false;
    }

    private CompiledRuleSet GetCompiled(string liveNick)
    {
        lock (_gate)
        {
            if (_compiled is not null && string.Equals(_compiledForNick, liveNick, StringComparison.Ordinal))
            {
                return _compiled;
            }

            var regexes = new List<Regex>();
            var diags = new List<string>();
            foreach (var rule in _rules)
            {
                var substituted = ListenNickSubstitutor.SubstituteNick(rule.PatternText, liveNick);
                try
                {
                    var re = new Regex(
                        substituted,
                        RegexOptions.CultureInvariant,
                        DefaultMatchTimeout);
                    regexes.Add(re);
                }
                catch (Exception ex)
                {
                    diags.Add($"listen.txt:{rule.LineNumber} invalid pattern: {ex.GetType().Name}");
                }
            }

            CompileDiagnostics = diags;
            _compiledForNick = liveNick;
            _compiled = new CompiledRuleSet(regexes);
            return _compiled;
        }
    }

    private sealed class CompiledRuleSet
    {
        public CompiledRuleSet(List<Regex> regexes) => Regexes = regexes;

        public List<Regex> Regexes { get; }
    }
}