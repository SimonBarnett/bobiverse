using System.Composition;
using Jeeves.Contracts;

namespace Jeeves.Command.Focus;

[Export(typeof(IJeevesCommand))]
public sealed class FocusCommand : IJeevesCommand
{
    public string Name => "focus";
    public string Description => "List focused repos, or set HI, MID, or LOW priority.";
    public string Syntax => "!focus\n!focus hi|mid|low <owner/repo>\n!focus <owner/repo> hi|mid|low";

    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        var text = request.Text.Trim();
        if (!text.StartsWith("!focus", StringComparison.OrdinalIgnoreCase))
        {
            return new[] { "unknown command; try !help" };
        }
        var rest = text.Length <= 6 ? "" : text[6..].Trim();
        if (rest.Length == 0)
        {
            return FocusStore.List();
        }
        var parts = rest.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (parts[0].Equals("strict", StringComparison.OrdinalIgnoreCase))
        {
            if (parts.Length == 2 && parts[1].Equals("on", StringComparison.OrdinalIgnoreCase))
            {
                return FocusStore.SetStrict(true);
            }
            if (parts.Length == 2 && parts[1].Equals("off", StringComparison.OrdinalIgnoreCase))
            {
                return FocusStore.SetStrict(false);
            }
            return new[] { "focus: usage !focus strict on|off" };
        }
        var leading = FocusStore.PriorityOf(parts[0]);
        if (leading is { } pri && parts.Length >= 2)
        {
            var repo = string.Join(' ', parts.Skip(1));
            if (!IsRepo(repo))
            {
                return Usage();
            }
            api.Queue.AddFocus(repo, null, pri.Priority);
            return FocusStore.Set(repo, pri.Priority, pri.Label);
        }
        if (parts.Length == 2 && FocusStore.PriorityOf(parts[1]) is { } trailing && IsRepo(parts[0]))
        {
            api.Queue.AddFocus(parts[0], null, trailing.Priority);
            return FocusStore.Set(parts[0], trailing.Priority, trailing.Label);
        }
        return Usage();
    }

    static bool IsRepo(string token) =>
        token.Contains('/') || token.All(ch => char.IsLetterOrDigit(ch) || ch is '.' or '_' or '-');

    static string[] Usage() => new[] { "focus: usage !focus [hi|mid|low] owner/repo" };
}
