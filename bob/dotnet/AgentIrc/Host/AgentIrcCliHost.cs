using System.Diagnostics;
using System.Text;
using Bobiverse.AgentIrc.Listen;
using Bobiverse.AgentIrc.Stdin;

namespace Bobiverse.AgentIrc.Host;

/// <summary>Spawn child CLI with redirected stdin and listen.txt relay (FR #9975).</summary>
public sealed class AgentIrcCliHost
{
    private readonly AgentIrcListenOptions _listenOptions;
    private ListenLoadResult? _loadedRules;
    private ListenMatcher? _matcher;

    public AgentIrcCliHost(AgentIrcListenOptions? listenOptions = null)
    {
        _listenOptions = listenOptions ?? new AgentIrcListenOptions();
    }

    public AgentIrcSession? Session { get; set; }

    public ListenMatcher Matcher => _matcher ??= BuildMatcher();

    public Process StartCli(string fileName, string arguments)
    {
        Session?.EnsureReadyForCliStart();
        var psi = new ProcessStartInfo(fileName, arguments)
        {
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardError = true,
            RedirectStandardOutput = true,
            StandardInputEncoding = new UTF8Encoding(false),
            StandardOutputEncoding = new UTF8Encoding(false),
            StandardErrorEncoding = new UTF8Encoding(false),
        };

        return Process.Start(psi) ?? throw new InvalidOperationException("Failed to start CLI process.");
    }

    public (CliStdinSink Sink, ListenStdinRelay Relay) AttachListenRelay(Process process, string liveNick)
    {
        ArgumentNullException.ThrowIfNull(process);
        if (process.StandardInput is null)
        {
            throw new InvalidOperationException("CLI process stdin is not redirected.");
        }

        var sink = new CliStdinSink(process.StandardInput);
        var relay = new ListenStdinRelay(Matcher, sink, liveNick);
        return (sink, relay);
    }

    public string ResolveListenPath()
    {
        var p = _listenOptions.ListenPath;
        return Path.IsPathRooted(p)
            ? p
            : Path.Combine(_listenOptions.HostBaseDirectory, p);
    }

    private ListenMatcher BuildMatcher()
    {
        var path = ResolveListenPath();
        _loadedRules = ListenRuleLoader.LoadFromFile(path);
        return new ListenMatcher(_loadedRules.Rules);
    }
}