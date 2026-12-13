using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace BobEar.Host;

/// <summary>FR #1546 / #14642: capture *_console PM replies for Invoke-AircRemote -ReplyFile.</summary>
public static class AircReplies
{
    static readonly Regex ConsoleNick = new(@".+_console$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
    static readonly Regex HexId = new(@"(?i)\bid=([0-9a-f]+)\b", RegexOptions.CultureInvariant);
    static readonly Regex RawId = new(@"(?i)\bid=(\S+)", RegexOptions.CultureInvariant);
    static readonly Regex ReplyBody = new(
        @"^(?:(?:out|err)\s+id=\S+\s+seq=\d+\s|"
        + @"err\s+seq=\d+\s|"
        + @"DONE\s+(?:id=\S+\s+)?exit=-?\d+\b|"
        + @"UPDATE\s+\w[\w-]*\b)",
        RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    public static bool IsConsoleNick(string nick) =>
        !string.IsNullOrWhiteSpace(nick) && ConsoleNick.IsMatch(nick.Trim());

    public static bool IsReplyBody(string body) => ReplyBody.IsMatch((body ?? "").Trim());

    public static void Append(string? home, string src, string body)
    {
        if (string.IsNullOrWhiteSpace(home) || !IsConsoleNick(src) || !IsReplyBody(body))
        {
            return;
        }
        Directory.CreateDirectory(home);
        var dest = Path.Combine(home, "airc-replies.jsonl");
        var row = new Dictionary<string, string>
        {
            ["ts"] = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
            ["from"] = src.Trim(),
            ["body"] = body.Trim(),
        };
        var line = JsonSerializer.Serialize(row) + "\n";
        File.AppendAllText(dest, line, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
    }

    /// <summary>FR #5588 / #5679: synthetic err+DONE when an over-long *_console PRIVMSG is dropped.</summary>
    public static void NoteOverlongConsoleDrop(string? home, string earNick, string consoleNick, string text, int budget)
    {
        if (string.IsNullOrWhiteSpace(home) || !IsConsoleNick(consoleNick))
        {
            return;
        }
        var nbytes = Encoding.UTF8.GetByteCount(text ?? "");
        string errBody;
        string doneBody;
        var m = HexId.Match(text ?? "");
        if (m.Success)
        {
            var qid = m.Groups[1].Value.ToLowerInvariant();
            errBody = $"err id={qid} seq=1 code=too_long bytes={nbytes} budget={budget}";
            doneBody = $"DONE id={qid} exit=1";
        }
        else
        {
            var raw = RawId.Match(text ?? "");
            var rawTok = raw.Success ? raw.Groups[1].Value.Trim() : "";
            errBody = rawTok.Length > 0
                ? $"err seq=1 code=too_long id={rawTok} bytes={nbytes} budget={budget}"
                : $"err seq=1 code=too_long bytes={nbytes} budget={budget}";
            doneBody = "DONE exit=1";
        }
        Append(home, consoleNick, errBody);
        Append(home, consoleNick, doneBody);
    }
}

public sealed class OutboxDrainOptions
{
    public string? Home { get; init; }
    public string EarNick { get; init; } = "";
}