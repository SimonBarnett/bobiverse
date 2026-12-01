using System.Text;

namespace Bobiverse.AircServiceNet;

public sealed class AircServiceLog
{
    private readonly object _gate = new();
    private readonly string? _file;
    private readonly HashSet<string> _secrets = new(StringComparer.Ordinal);

    public AircServiceLog(string? logFile, IEnumerable<string?> secrets)
    {
        _file = string.IsNullOrWhiteSpace(logFile) ? null : Path.GetFullPath(logFile!);
        foreach (var s in secrets)
        {
            if (!string.IsNullOrEmpty(s))
            {
                _secrets.Add(s);
            }
        }
    }

    public void Info(string message) => Write(message);

    public void InfoTransportTls(string host, int port, string nick) =>
        Info($"registered nick={nick} via transport=tls host={host} port={port}");

    public void InfoTransportWss(string url, string nick) =>
        Info($"registered nick={nick} via transport=wss url={SanitizeServerText(url, 120)}");

    public void InfoAgpkAnnounced(string channel) => Info($"agpk-announced channel={channel}");

    public void InfoJoinSent(string channel) => Info($"join-sent channel={channel}");

    public void InfoJoined(string channel, string nick) => Info($"joined channel={channel} nick={nick}");

    public void InfoControlChannel(string channel, string reason) =>
        Info($"control-channel={channel} reason={reason}");

    public void InfoChanServ(string status) => Info($"chanserv-info status={status}");

    public void InfoServerPass(string source) => Info($"server-pass=present source={source}");

    public void InfoException(Exception ex)
    {
        var hr = ex.HResult;
        Info($"exception type={ex.GetType().Name} hresult=0x{hr:X8}");
    }

    private void Write(string line)
    {
        var utc = DateTime.UtcNow.ToString("yyyy-MM-dd HH:mm:ss.fff");
        var row = $"INFO {utc} {line}";
        lock (_gate)
        {
            if (_file is not null)
            {
                try
                {
                    var dir = Path.GetDirectoryName(_file)!;
                    Directory.CreateDirectory(dir);
                    File.AppendAllText(_file, row + Environment.NewLine, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
                }
                catch (IOException)
                {
                }
            }
        }
    }

    public string SanitizeServerText(string? text, int maxLen = 200)
    {
        if (string.IsNullOrEmpty(text))
        {
            return "";
        }

        var sb = new StringBuilder(text.Length);
        foreach (var ch in text)
        {
            if (ch < ' ' || ch == '\u007f')
            {
                continue;
            }

            sb.Append(ch);
        }

        var s = sb.ToString();
        foreach (var secret in _secrets)
        {
            s = s.Replace(secret, "***", StringComparison.Ordinal);
        }

        return s.Length <= maxLen ? s : s[..maxLen];
    }
}