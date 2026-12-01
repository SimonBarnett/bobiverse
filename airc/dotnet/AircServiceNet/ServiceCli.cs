using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet;

public static class ServiceCli
{
    public const string DefaultServiceName = "AircNet";
    private static readonly Regex ValidServiceName = new(
        "^[A-Za-z0-9_.-]{1,64}$",
        RegexOptions.CultureInvariant | RegexOptions.Compiled);

    private static readonly HashSet<string> ImagePathIrcFlags = new(StringComparer.OrdinalIgnoreCase)
    {
        "sasl",
        "no-sasl",
        "tls-insecure",
    };

    private static readonly HashSet<string> ImagePathIrcValues = new(StringComparer.OrdinalIgnoreCase)
    {
        "host",
        "port",
        "machine",
        "nick",
        "shop-mode",
        "home",
        "password-file",
        "log-file",
        "transport",
        "ws-url",
    };

    public static bool IsImagePathIrcSwitch(string token)
    {
        if (string.IsNullOrEmpty(token) || token[0] != '-')
        {
            return false;
        }

        var key = token.TrimStart('-');
        return ImagePathIrcFlags.Contains(key) || ImagePathIrcValues.Contains(key);
    }

    public static bool IsValidServiceName(string? name) =>
        name is not null && ValidServiceName.IsMatch(name);

    public static bool TryParse(string[] args, out ParsedCli result, out string error)
    {
        result = default;
        error = string.Empty;
        if (args.Length == 0)
        {
            error = "missing command; use --help";
            return false;
        }

        var i = 0;
        var service = false;
        var help = false;
        var version = false;
        var selfTest = false;
        var serviceName = DefaultServiceName;

        while (i < args.Length)
        {
            var token = args[i];
            switch (token)
            {
                case "--service":
                    service = true;
                    i++;
                    break;
                case "--service-name":
                    if (i + 1 >= args.Length)
                    {
                        error = "--service-name requires a value";
                        return false;
                    }
                    serviceName = args[i + 1];
                    i += 2;
                    break;
                case "--help":
                case "-h":
                case "/?":
                    help = true;
                    i++;
                    break;
                case "--version":
                    version = true;
                    i++;
                    break;
                case "--selftest":
                    selfTest = true;
                    i++;
                    break;
                default:
                    if (IsImagePathIrcSwitch(token))
                    {
                        SkipImagePathSwitch(args, ref i);
                        break;
                    }

                    error = "unknown switch " + token;
                    return false;
            }
        }

        if (help)
        {
            result = new ParsedCli(true, false, false, false, serviceName);
            return true;
        }

        if (version)
        {
            result = new ParsedCli(false, true, false, false, serviceName);
            return true;
        }

        if (selfTest)
        {
            if (!IsValidServiceName(DefaultServiceName))
            {
                error = "default service name failed validation";
                return false;
            }
            result = new ParsedCli(false, false, true, false, serviceName);
            return true;
        }

        if (service)
        {
            if (!IsValidServiceName(serviceName))
            {
                error = "invalid --service-name";
                return false;
            }
            result = new ParsedCli(false, false, false, true, serviceName);
            return true;
        }

        error = "no command; use --help";
        return false;
    }

    private static void SkipImagePathSwitch(string[] args, ref int i)
    {
        var key = args[i].TrimStart('-');
        i++;
        if (ImagePathIrcValues.Contains(key) && i < args.Length && !args[i].StartsWith('-'))
        {
            i++;
        }
    }

    public static void WriteHelp(TextWriter writer)
    {
        writer.WriteLine("airc-service-net (FR #11049 ServiceBase + FR #11053 IRC)");
        writer.WriteLine("  --service [--service-name <name>]  run as Windows service (SCM)");
        writer.WriteLine("  --host --port --machine --nick --shop-mode --home --password-file");
        writer.WriteLine("  --log-file --sasl|--no-sasl         IRC options (ImagePath / OnStart args)");
        writer.WriteLine("  --help                             this text");
        writer.WriteLine("  --version                          print source commit");
        writer.WriteLine("  --selftest                         validate defaults and exit 0");
    }
}

public readonly record struct ParsedCli(
    bool Help,
    bool Version,
    bool SelfTest,
    bool Service,
    string ServiceName);