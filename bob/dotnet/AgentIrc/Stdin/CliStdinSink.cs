namespace Bobiverse.AgentIrc.Stdin;

/// <summary>Line-oriented UTF-8 stdin writer for a redirected child process.</summary>
public sealed class CliStdinSink : IDisposable
{
    private readonly TextWriter _writer;
    private readonly object _gate = new();
    private bool _closed;
    private bool _reportedClose;

    public CliStdinSink(TextWriter writer)
    {
        _writer = writer ?? throw new ArgumentNullException(nameof(writer));
    }

    public bool IsClosed => _closed;

    public event Action<string>? Closed;

    public void WritePayloadLine(string payload)
    {
        if (_closed || string.IsNullOrEmpty(payload))
        {
            return;
        }

        var sanitized = SanitizePayload(payload);
        if (sanitized.Length == 0)
        {
            return;
        }

        lock (_gate)
        {
            if (_closed)
            {
                return;
            }

            try
            {
                _writer.WriteLine(sanitized);
                _writer.Flush();
            }
            catch (Exception ex) when (ex is IOException or ObjectDisposedException)
            {
                MarkClosed($"stdin closed: {ex.GetType().Name}");
            }
        }
    }

    public void Dispose()
    {
        MarkClosed("dispose");
        _writer.Dispose();
    }

    internal static string SanitizePayload(string payload)
    {
        var sb = new System.Text.StringBuilder(payload.Length);
        foreach (var ch in payload)
        {
            if (ch is '\r' or '\n' or '\0')
            {
                continue;
            }

            sb.Append(ch);
        }

        return sb.ToString();
    }

    private void MarkClosed(string reason)
    {
        if (_closed)
        {
            return;
        }

        _closed = true;
        if (!_reportedClose)
        {
            _reportedClose = true;
            Closed?.Invoke(reason);
        }
    }
}