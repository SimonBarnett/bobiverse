// FR #9977: ProcessStartInfo argv for redirected CLI stdin (no shell).
using System.Diagnostics;
using System.Text;

namespace Bobiverse.WorkerNet;

internal static class CliProcessStart
{
    internal static ProcessStartInfo BuildRedirectedStdin(string fileName, IReadOnlyList<string> argv)
    {
        return new ProcessStartInfo(fileName, JoinWindowsArgv(argv))
        {
            UseShellExecute = false,
            RedirectStandardInput = true,
            RedirectStandardError = true,
            RedirectStandardOutput = true,
            StandardInputEncoding = new UTF8Encoding(false),
            StandardOutputEncoding = new UTF8Encoding(false),
            StandardErrorEncoding = new UTF8Encoding(false),
        };
    }

    internal static string JoinWindowsArgv(IReadOnlyList<string> argv)
    {
        if (argv.Count == 0)
        {
            return "";
        }

        var sb = new StringBuilder();
        foreach (var arg in argv)
        {
            if (sb.Length > 0)
            {
                sb.Append(' ');
            }

            sb.Append(QuoteWindowsArg(arg ?? ""));
        }

        return sb.ToString();
    }

    private static string QuoteWindowsArg(string arg)
    {
        if (arg.Length == 0)
        {
            return "\"\"";
        }

        if (!arg.Contains(' ') && !arg.Contains('"') && !arg.Contains('\t'))
        {
            return arg;
        }

        var sb = new StringBuilder();
        sb.Append('"');
        foreach (var ch in arg)
        {
            sb.Append(ch);
        }

        sb.Append('"');
        return sb.ToString();
    }
}