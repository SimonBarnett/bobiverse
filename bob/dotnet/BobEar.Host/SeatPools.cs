using System.Text.Json;

namespace BobEar.Host;

public static class SeatPools
{
    public static int? CursorPercent(string home, string machine)
    {
        var id = (machine ?? "").Trim().ToLowerInvariant();
        if (string.IsNullOrWhiteSpace(home) || id.Length == 0)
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

    public static string CopilotWord(string home)
    {
        var word = Availability(CopilotDoc(home));
        return word is "Available" or "Not Available" ? word : "unknown";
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

    static string? Availability(JsonElement? doc)
    {
        if (doc is not JsonElement el || el.ValueKind != JsonValueKind.Object)
        {
            return null;
        }
        var state = el.TryGetProperty("state", out var stateEl) && stateEl.ValueKind == JsonValueKind.String
            ? (stateEl.GetString() ?? "").Trim().ToLowerInvariant()
            : "";
        var rem = Number(el, "remaining");
        var pct = Number(el, "percent_remaining");
        var unlimited = el.TryGetProperty("unlimited", out var unlimitedEl) && unlimitedEl.ValueKind == JsonValueKind.True;
        if (unlimited || (pct is not null && pct.Value > 0) || (rem is not null && rem.Value > 0))
        {
            return "Available";
        }
        if (state == "exhausted" && !unlimited && rem is not null && rem.Value <= 0 && (pct is null || pct.Value <= 0))
        {
            return "Not Available";
        }
        return null;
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
