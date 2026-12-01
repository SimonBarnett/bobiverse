using System.Runtime.InteropServices;
using System.Text;

namespace Bobiverse.AircServiceNet.Irc;

public sealed class IrcLineCodec
{
    public const int MaxSendBytes = 512;

    private readonly List<byte> _buffer = new();

    public void AppendBytes(ReadOnlySpan<byte> chunk)
    {
        foreach (var b in chunk)
        {
            _buffer.Add(b);
        }
    }

    public bool TryReadLine(out string line)
    {
        for (var i = 0; i < _buffer.Count; i++)
        {
            if (_buffer[i] != (byte)'\n')
            {
                continue;
            }

            var span = CollectionsMarshal.AsSpan(_buffer)[..i];
            if (span.Length > 0 && span[^1] == (byte)'\r')
            {
                span = span[..^1];
            }

            line = Encoding.UTF8.GetString(span);
            _buffer.RemoveRange(0, i + 1);
            return true;
        }

        line = "";
        return false;
    }

    public static byte[] EncodeOutgoing(string line)
    {
        var flat = (line ?? "").Replace("\r", "").Replace("\n", "");
        var bytes = Encoding.UTF8.GetBytes(flat + "\r\n");
        if (bytes.Length > MaxSendBytes)
        {
            throw new InvalidOperationException("IRC line exceeds 512 bytes");
        }

        return bytes;
    }

    /// <summary>IRCv3 WebSocket: one message per line, no CRLF terminator (FR #11445).</summary>
    public static byte[] EncodeWebSocketOutgoing(string line)
    {
        var flat = (line ?? "").Replace("\r", "").Replace("\n", "");
        var bytes = Encoding.UTF8.GetBytes(flat);
        if (bytes.Length > MaxSendBytes)
        {
            throw new InvalidOperationException("IRC line exceeds 512 bytes");
        }

        return bytes;
    }

    public static string DecodeWebSocketMessage(ReadOnlySpan<byte> payload)
    {
        if (payload.IsEmpty)
        {
            return "";
        }

        var text = Encoding.UTF8.GetString(payload);
        return text.Replace("\r", "").Replace("\n", "");
    }
}