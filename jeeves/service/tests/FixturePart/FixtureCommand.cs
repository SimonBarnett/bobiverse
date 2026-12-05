using System.Composition;
using Jeeves.Contracts;

namespace Jeeves.FixturePart;

[Export(typeof(IJeevesCommand))]
public sealed class FixtureCommand : IJeevesCommand
{
    public string Name => "fixture";
    public string Description => "catalog fixture";
    public string Syntax => "fixture";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        var roster = api.Roster.Refresh();
        return new[] { "fixture-called", roster };
    }
}
