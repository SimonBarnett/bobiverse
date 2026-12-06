using System.Globalization;
using System.Text.Json;

namespace BobEar.Host;

public static class SeatPools
{
    public static int? CursorPercent(string home, string machine, DateTime? now = null)
    {
        var id = (machine ?? "").Trim().ToLowerInvariant();
        if (id.Length == 0)
        {
            return null;
        }
        var live = SeatDigest.LiveCursorPercent(machine, now);
        if (live is not null)
        {
            return live.Value;
        }
        if (string.IsNullOrWhiteSpace(home))
        {
            return null;
        }
        using var doc = Read(Path.Combine(home, "digest.json"));
        if (doc == null || !doc.RootElement.TryGetProperty("machines", out var machines) || machines.ValueKind != JsonValueKind.Object)
        {
            return null;
        }
        if (!machines.TryGetProperty(id, out var node) || node.ValueKind != JsonValueKind.Object)
        {
            return null;
        }
        if (node.TryGetProperty("xai_weekly", out var weekly) && weekly.ValueKind == JsonValueKind.Object)
        {
            var pct = Number(weekly, "remaining_pct");
            if (pct is not null)
            {
                return (int)pct.Value;
            }
        }
        if (node.TryGetProperty("xai", out var xai) && xai.ValueKind == JsonValueKind.Object)
        {
            var pct = Number(xai, "remaining_pct");
            if (pct is not null)
            {
                return (int)pct.Value;
            }
        }
        return null;
    }

    public static bool HasTokens(string home, string machine, string seatType)
    {
        if (seatType.Equals("cursor", StringComparison.OrdinalIgnoreCase))
        {
            return CursorPercent(home, machine) is > 0;
        }
        if (seatType.Equals("copilot", StringComparison.OrdinalIgnoreCase))
        {
            if (CopilotDoc(home) is not JsonElement el)
            {
                return false;
            }
            return Number(el, "remaining") is > 0;
        }
        return false;
    }

    public static string CopilotWord(string home)
    {
        if (CopilotDoc(home) is not JsonElement el)
        {
            return "unknown";
        }
        var remaining = Number(el, "remaining");
        if (remaining is null)
        {
            return "unknown";
        }
        var counter = Count(remaining.Value) + " left";
        var max = Number(el, "max_recorded_usage");
        if (max is null || max.Value <= 0)
        {
            return counter;
        }
        var pct = 100.0 * remaining.Value / max.Value;
        if (pct < 0)
        {
            pct = 0;
        }
        if (pct > 100)
        {
            pct = 100;
        }
        var rounded = (int)Math.Round(pct, MidpointRounding.AwayFromZero);
        return counter + " " + rounded.ToString(CultureInfo.InvariantCulture) + "% of " + Count(max.Value);
    }

    static JsonElement? CopilotDoc(string home)
    {
        if (string.IsNullOrWhiteSpace(home))
        {
            return null;
        }
        using (var digest = Read(Path.Combine(home, "digest.json")))
        {
            if (digest != null
                && digest.RootElement.TryGetProperty("copilot", out var block)
                && block.ValueKind == JsonValueKind.Object
                && block.TryGetProperty("state", out var state)
                && state.ValueKind == JsonValueKind.String
                && !string.IsNullOrWhiteSpace(state.GetString()))
            {
                return block.Clone();
            }
        }
        using var observed = Read(Path.Combine(home, "copilot-observation.json"));
        if (observed != null && observed.RootElement.ValueKind == JsonValueKind.Object)
        {
            return observed.RootElement.Clone();
        }
        return null;
    }

    static string Count(double n)
    {
        var rounded = Math.Round(n, 2, MidpointRounding.AwayFromZero);
        if (Math.Abs(rounded - Math.Round(rounded, MidpointRounding.AwayFromZero)) < 0.001)
        {
            return ((long)Math.Round(rounded, MidpointRounding.AwayFromZero)).ToString(CultureInfo.InvariantCulture);
        }
        return rounded.ToString("0.##", CultureInfo.InvariantCulture);
    }

    static double? Number(JsonElement obj, string name)
    {
        if (!obj.TryGetProperty(name, out var el) || el.ValueKind != JsonValueKind.Number || !el.TryGetDouble(out var n))
        {
            return null;
        }
        return n;
    }

    static JsonDocument? Read(string path)
    {
        try
        {
            var bytes = File.ReadAllBytes(path);
            if (bytes.Length >= 3 && bytes[0] == 0xEF && bytes[1] == 0xBB && bytes[2] == 0xBF)
            {
                bytes = bytes[3..];
            }
            return JsonDocument.Parse(bytes);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException)
        {
            return null;
        }
    }
}
