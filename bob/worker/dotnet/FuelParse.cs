using System.Text.Json;

namespace Bobiverse.WorkerNet;

internal static class FuelParse
{
    internal static FuelReading ParseHelperOutput(string text)
    {
        JsonDocument? doc = null;
        var lines = (text ?? "").Split(["\r\n", "\n"], StringSplitOptions.RemoveEmptyEntries);
        for (var i = lines.Length - 1; i >= 0; i--)
        {
            var raw = lines[i];
            var ln = raw.Trim().TrimStart('\uFEFF');
            if (!ln.StartsWith("{"))
            {
                continue;
            }

            try
            {
                doc = JsonDocument.Parse(ln);
                break;
            }
            catch (JsonException)
            {
                // try earlier line
            }
        }

        if (doc is null)
        {
            return FuelReading.Empty;
        }

        using (doc)
        {
            return ParseDocument(doc.RootElement);
        }
    }

    internal static FuelReading ParseDocument(JsonElement root)
    {
        if (root.ValueKind != JsonValueKind.Object)
        {
            return FuelReading.Empty;
        }

        JsonElement cur = default;
        if (root.TryGetProperty("cursor", out var c) && c.ValueKind == JsonValueKind.Object)
        {
            cur = c;
        }

        JsonElement grok = default;
        if (root.TryGetProperty("grok", out var g) && g.ValueKind == JsonValueKind.Object)
        {
            grok = g;
        }

        JsonElement op = default;
        if (root.TryGetProperty("opencode", out var o) && o.ValueKind == JsonValueKind.Object)
        {
            op = o;
        }

        var odUsed = IntOrNull(cur, "on_demand_used_cents") ?? IntOrNull(root, "on_demand_used_cents");
        var odLimit = IntOrNull(cur, "on_demand_limit_cents") ?? IntOrNull(root, "on_demand_limit_cents");
        var odRemain = IntOrNull(cur, "on_demand_remaining_pct") ?? IntOrNull(root, "on_demand_remaining_pct");
        var odState = StrOrNull(cur, "overspend_state") ?? StrOrNull(root, "overspend_state") ?? "unknown";
        if (string.IsNullOrWhiteSpace(odState))
        {
            odState = "unknown";
        }

        odState = odState.Trim().ToLowerInvariant();

        var models = new Dictionary<string, int?>(StringComparer.OrdinalIgnoreCase);
        if (op.ValueKind == JsonValueKind.Object && op.TryGetProperty("models", out var m) && m.ValueKind == JsonValueKind.Object)
        {
            foreach (var prop in m.EnumerateObject())
            {
                models[prop.Name] = IntFromJson(prop.Value);
            }
        }

        var freeIds = new List<string>();
        if (op.ValueKind == JsonValueKind.Object && op.TryGetProperty("free_model_ids", out var ids) &&
            ids.ValueKind == JsonValueKind.Array)
        {
            foreach (var item in ids.EnumerateArray())
            {
                if (item.ValueKind == JsonValueKind.String)
                {
                    freeIds.Add(item.GetString() ?? "");
                }
            }
        }

        return new FuelReading
        {
            CursorHigh = IntOrNull(cur, "high"),
            CursorLow = IntOrNull(cur, "low"),
            GrokPct = IntOrNull(grok, "remaining_pct"),
            GrokState = (StrOrNull(grok, "state") ?? "unknown").Trim().ToLowerInvariant(),
            OnDemandUsedCents = odUsed,
            OnDemandLimitCents = odLimit,
            OnDemandRemainingPct = odRemain,
            OverspendState = odState,
            OpencodeFree = op.ValueKind == JsonValueKind.Object ? IntOrNull(op, "free") : null,
            OpencodeGo = op.ValueKind == JsonValueKind.Object ? IntOrNull(op, "go") : null,
            OpencodeModels = models,
            OpencodeFreeModelIds = freeIds,
        };
    }

    private static int? IntOrNull(JsonElement obj, string name)
    {
        if (obj.ValueKind != JsonValueKind.Object || !obj.TryGetProperty(name, out var v))
        {
            return null;
        }

        return IntFromJson(v);
    }

    private static string? StrOrNull(JsonElement obj, string name)
    {
        if (obj.ValueKind != JsonValueKind.Object || !obj.TryGetProperty(name, out var v))
        {
            return null;
        }

        return v.ValueKind switch
        {
            JsonValueKind.String => v.GetString(),
            JsonValueKind.Number => v.GetRawText(),
            _ => null,
        };
    }

    private static int? IntFromJson(JsonElement v)
    {
        if (v.ValueKind == JsonValueKind.Null || v.ValueKind == JsonValueKind.Undefined)
        {
            return null;
        }

        if (v.ValueKind == JsonValueKind.String && string.IsNullOrEmpty(v.GetString()))
        {
            return null;
        }

        if (v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out var n))
        {
            return n;
        }

        if (v.ValueKind == JsonValueKind.String && int.TryParse(v.GetString(), out n))
        {
            return n;
        }

        return null;
    }
}