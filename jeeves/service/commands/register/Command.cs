using System.Composition;
using Jeeves.Contracts;
namespace Jeeves.Command.Register;
[Export(typeof(IJeevesCommand))]

public sealed class RegisterCommand : IJeevesCommand
{
    public string Name => "register";
    public string Description => "Register or unregister a shop.";
    public string Syntax => "!register +<#channel|machine>\n!register -<#channel|machine>\n!register -<#channel|machine> confirm\n!register -<#channel|machine> dry-run";
    public IReadOnlyList<string> Execute(IHostApi api, CommandRequest request)
    {
        var bits = request.Text.Trim().Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (bits.Length < 2 || !bits[0].Equals("!register", StringComparison.OrdinalIgnoreCase) || (bits[1][0] != '+' && bits[1][0] != '-'))
            return new[] { "use !register +target or !register -target [confirm|dry-run]" };
        if (!api.Auth.RegisterAllowed(request.Account == "op"))
            return new[] { "ERR !register denied (+o/+h required)" };
        var target = bits[1][1..];
        if (bits[1][0] == '+')
        {
            var reply = api.Roster.Register(target);
            api.Announce("REGISTERED v1 " + target.TrimStart('#'));
            return new[] { reply };
        }
        var dry = bits.Any(b => b.Equals("dry-run", StringComparison.OrdinalIgnoreCase));
        var confirm = bits.Any(b => b.Equals("confirm", StringComparison.OrdinalIgnoreCase));
        var reply2 = api.Roster.Unregister(target, confirm, dry, api.Utc);
        if (confirm && !dry) api.Announce("UNREGISTERED v1 " + target.TrimStart('#'));
        return new[] { reply2 };
    }
}
