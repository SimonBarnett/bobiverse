using System.Text.Json;
using System.Text.Json.Serialization;

namespace Bobiverse.WorkerNet;

internal static class FuelCache
{
    internal const string FileName = "agent-list-fuel.json";
    internal const double MaxAgeSeconds = 45.0;
    internal const int MaxBytes = 65536;

    private static readonly JsonSerializerOptions JsonOpts = new()
    {
        WriteIndented = false,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
        PropertyNamingPolicy = null,
    };

    internal static string DefaultCachePath()
    {
        var explicitPath = Environment.GetEnvironmentVariable("BOB_AGENT_LIST_FUEL_CACHE");
        if (!string.IsNullOrWhiteSpace(explicitPath))
        {
            return explicitPath;
        }

        var baseDir = Environment.GetEnvironmentVariable("BOB_OPENCODE_PAUSE_STATE_DIR");
        if (string.IsNullOrWhiteSpace(baseDir))
        {
            baseDir = Environment.GetEnvironmentVariable("LOCALAPPDATA");
        }

        if (string.IsNullOrWhiteSpace(baseDir))
        {
            baseDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                "AppData",
                "Local");
        }

        return Path.Combine(baseDir, "Bobiverse", "worker", "state", FileName);
    }

    internal static FuelReading? TryLoadFresh(string path, double nowUnix, double maxAgeSeconds = MaxAgeSeconds)
    {
        if (!File.Exists(path))
        {
            return null;
        }

        try
        {
            var info = new FileInfo(path);
            if (info.Length > MaxBytes)
            {
                return null;
            }

            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            if (doc.RootElement.ValueKind != JsonValueKind.Object)
            {
                return null;
            }

            if (!doc.RootElement.TryGetProperty("ts", out var tsEl))
            {
                return null;
            }

            if (!TryParseTimestamp(tsEl, out var ts))
            {
                return null;
            }

            var age = nowUnix - ts;
            if (age < 0 || age > maxAgeSeconds)
            {
                return null;
            }

            return FuelFromCacheElement(doc.RootElement);
        }
        catch (IOException)
        {
            return null;
        }
        catch (JsonException)
        {
            return null;
        }
    }

    internal static bool TrySave(string path, FuelReading fuel, double nowUnix)
    {
        if (!FuelRules.AnyKnown(fuel))
        {
            return false;
        }

        try
        {
            var dir = Path.GetDirectoryName(path);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }

            var payload = JsonSerializer.Serialize(ToCacheDocument(fuel, nowUnix), JsonOpts);
            var tmp = path + "." + Guid.NewGuid().ToString("n") + ".tmp";
            File.WriteAllText(tmp, payload);
            if (File.Exists(path))
            {
                File.Replace(tmp, path, null);
            }
            else
            {
                File.Move(tmp, path);
            }

            return true;
        }
        catch (IOException)
        {
            return false;
        }
    }

    internal static Dictionary<string, object?> ToCacheDocument(FuelReading fuel, double nowUnix)
    {
        return new Dictionary<string, object?>(StringComparer.Ordinal)
        {
            ["ts"] = nowUnix,
            ["cursor_high"] = fuel.CursorHigh,
            ["cursor_low"] = fuel.CursorLow,
            ["grok_pct"] = fuel.GrokPct,
            ["grok_state"] = fuel.GrokState ?? "unknown",
            ["on_demand_used_cents"] = fuel.OnDemandUsedCents,
            ["on_demand_limit_cents"] = fuel.OnDemandLimitCents,
            ["on_demand_remaining_pct"] = fuel.OnDemandRemainingPct,
            ["overspend_state"] = fuel.OverspendState ?? "unknown",
            ["opencode_free"] = fuel.OpencodeFree,
            ["opencode_go"] = fuel.OpencodeGo,
            ["opencode_models"] = fuel.OpencodeModels,
            ["opencode_free_model_ids"] = fuel.OpencodeFreeModelIds.ToList(),
        };
    }

    internal static FuelReading FuelFromCacheElement(JsonElement doc)
    {
        // Build from flat cache keys (not nested helper shape).
        var models = new Dictionary<string, int?>(StringComparer.OrdinalIgnoreCase);
        if (doc.TryGetProperty("opencode_models", out var m) && m.ValueKind == JsonValueKind.Object)
        {
            foreach (var prop in m.EnumerateObject())
            {
                if (prop.Value.ValueKind == JsonValueKind.Number && prop.Value.TryGetInt32(out var n))
                {
                    models[prop.Name] = n;
                }
                else if (prop.Value.ValueKind == JsonValueKind.Null)
                {
                    models[prop.Name] = null;
                }
            }
        }

        var ids = new List<string>();
        if (doc.TryGetProperty("opencode_free_model_ids", out var arr) && arr.ValueKind == JsonValueKind.Array)
        {
            foreach (var item in arr.EnumerateArray())
            {
                if (item.ValueKind == JsonValueKind.String)
                {
                    ids.Add(item.GetString() ?? "");
                }
            }
        }

        static int? GetInt(JsonElement d, string n)
        {
            if (!d.TryGetProperty(n, out var v))
            {
                return null;
            }

            if (v.ValueKind == JsonValueKind.Null)
            {
                return null;
            }

            if (v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out var i))
            {
                return i;
            }

            return null;
        }

        static string GetStr(JsonElement d, string n, string def)
        {
            if (!d.TryGetProperty(n, out var v) || v.ValueKind != JsonValueKind.String)
            {
                return def;
            }

            var s = v.GetString();
            return string.IsNullOrWhiteSpace(s) ? def : s.Trim().ToLowerInvariant();
        }

        return new FuelReading
        {
            CursorHigh = GetInt(doc, "cursor_high"),
            CursorLow = GetInt(doc, "cursor_low"),
            GrokPct = GetInt(doc, "grok_pct"),
            GrokState = GetStr(doc, "grok_state", "unknown"),
            OnDemandUsedCents = GetInt(doc, "on_demand_used_cents"),
            OnDemandLimitCents = GetInt(doc, "on_demand_limit_cents"),
            OnDemandRemainingPct = GetInt(doc, "on_demand_remaining_pct"),
            OverspendState = GetStr(doc, "overspend_state", "unknown"),
            OpencodeFree = GetInt(doc, "opencode_free"),
            OpencodeGo = GetInt(doc, "opencode_go"),
            OpencodeModels = models,
            OpencodeFreeModelIds = ids,
        };
    }

    private static bool TryParseTimestamp(JsonElement tsEl, out double ts)
    {
        ts = 0;
        if (tsEl.ValueKind == JsonValueKind.Number)
        {
            if (!tsEl.TryGetDouble(out ts))
            {
                return false;
            }

            return !double.IsNaN(ts) && !double.IsInfinity(ts);
        }

        if (tsEl.ValueKind == JsonValueKind.String &&
            double.TryParse(tsEl.GetString(), System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out ts))
        {
            return !double.IsNaN(ts) && !double.IsInfinity(ts);
        }

        return false;
    }
}