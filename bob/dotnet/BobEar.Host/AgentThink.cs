using System.Text;
using System.Text.RegularExpressions;

namespace BobEar.Host;

/// <summary>Turns agent.exe stream-json thinking deltas into shop lines the ear already relays.</summary>
sealed class AgentThink
{
    static readonly Regex Field = new("\"(?:thinking|thinking_delta)\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"", RegexOptions.Compiled);
    readonly string _outbox;
    readonly StringBuilder _hold = new();
    string _last = "";

    public AgentThink(string outbox) => _outbox = outbox;

    static readonly Regex TextField = new("\"text\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"", RegexOptions.Compiled);

    public void Push(string line)
    {
        if (string.IsNullOrEmpty(line))
        {
            return;
        }
        if (line.Contains("\"type\":\"thinking\"", StringComparison.Ordinal) || line.Contains("\"type\": \"thinking\"", StringComparison.Ordinal))
        {
            var text = TextField.Match(line);
            if (text.Success)
            {
                Take(Unescape(text.Groups[1].Value));
            }
            return;
        }
        if (_hold.Length > "thinking ".Length)
        {
            Emit();
        }
        foreach (Match match in Field.Matches(line))
        {
            Take(Unescape(match.Groups[1].Value));
        }
    }

    void Take(string bit)
    {
        bit = bit.Trim();
        if (bit.Length == 0)
        {
            return;
        }
        if (_hold.Length == 0)
        {
            _hold.Append("thinking ");
        }
        else if (!char.IsWhiteSpace(_hold[^1]) && !char.IsWhiteSpace(bit[0]))
        {
            _hold.Append(' ');
        }
        _hold.Append(bit);
        if (Ends(_hold) || _hold.Length >= 180)
        {
            Emit();
        }
    }

    void Emit()
    {
        var text = string.Join(' ', _hold.ToString().Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        _hold.Clear();
        if (text.Length == 0 || text == _last || text == "thinking")
        {
            return;
        }
        if (text.Length > 180)
        {
            text = text[..177] + "...";
        }
        _last = text;
        try
        {
            File.AppendAllText(_outbox, text + Environment.NewLine);
        }
        catch (Exception)
        {
        }
    }

    static bool Ends(StringBuilder text)
    {
        for (var i = text.Length - 1; i >= 0; i--)
        {
            if (char.IsWhiteSpace(text[i]))
            {
                continue;
            }
            return text[i] is '.' or '!' or '?';
        }
        return false;
    }

    static string Unescape(string raw)
    {
        var sb = new StringBuilder(raw.Length);
        for (var i = 0; i < raw.Length; i++)
        {
            if (raw[i] != '\\' || i + 1 >= raw.Length)
            {
                sb.Append(raw[i]);
                continue;
            }
            var next = raw[++i];
            sb.Append(next switch
            {
                'n' => ' ',
                'r' => ' ',
                't' => ' ',
                '"' => '"',
                '\\' => '\\',
                _ => next,
            });
        }
        return sb.ToString();
    }
}
