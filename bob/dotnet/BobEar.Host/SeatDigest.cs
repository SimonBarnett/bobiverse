using System.Globalization;
using System.Linq;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace BobEar.Host;

public static class SeatDigest
{
    static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(8) };
    static readonly object Gate = new();
    static readonly HashSet<string> Live = new(StringComparer.OrdinalIgnoreCase);
    static readonly Dictionary<string, Dictionary<string, object>> LastWorkerPost = new(StringComparer.OrdinalIgnoreCase);
    static DateTime _nextPool = DateTime.MinValue;
    static DateTime _nextReconcile = DateTime.MinValue;
    static string _liveMachine = "";
    static int? _liveRemaining;
    static DateTime _liveExpiresUtc = DateTime.MinValue;
    static string _lastGoodWeeklyMachine = "";
    static int? _lastGoodWeeklyRemaining;
    static Dictionary<string, object>? _lastGoodWeeklyMeter;
    static DateTime _lastGoodWeeklyUntilUtc = DateTime.MinValue;

    static SeatDigest()
    {
        AppDomain.CurrentDomain.ProcessExit += (_, _) => FlushRemoves();
        AppDomain.CurrentDomain.UnhandledException += (_, _) => FlushRemoves();
    }

    public static List<string> Captured { get; } = new();

    /// <summary>Last merge payload (for host self-checks).</summary>
    public static Dictionary<string, object>? LastMergePayloadForTests { get; private set; }

    /// <summary>Last merge payloads when <see cref="Capture"/> is active (offline checks).</summary>
    public static List<Dictionary<string, object>> CapturedMerges { get; } = new();

    const string XaiGrokLoginExpired = "grok-login-expired";
    const string XaiBillingSource = "cli-chat-proxy:/v1/billing?format=credits";
    const string XaiGrokUsageSource = "grok:usage --json";

    public static string Kind(string nick) =>
        nick.Contains("copilot", StringComparison.OrdinalIgnoreCase) ? "copilot" : "cursor";

    /// <summary>Digest job_type. Shop PR is the implement job and is stored as FR.</summary>
    public static string DigestJobType(string task)
    {
        var t = (task ?? "").Trim().ToUpperInvariant();
        if (t is "MRB" or "FIX" or "UAT")
        {
            return t;
        }
        if (t is "FR" or "PR")
        {
            return "FR";
        }
        return "";
    }

    public static void ResetPool()
    {
        lock (Gate)
        {
            _nextPool = DateTime.MinValue;
            ClearLiveBillingLocked();
            ClearLastGoodWeeklyLocked();
        }
    }

    public static void ResetReconcileForTests()
    {
        lock (Gate)
        {
            _nextReconcile = DateTime.MinValue;
            LastWorkerPost.Clear();
        }
    }

    /// <summary>Latest xAI weekly remaining from the ear billing read (FR #13726).</summary>
    public static int? LiveCursorPercent(string machine, DateTime? now = null)
    {
        var id = (machine ?? "").Trim().ToLowerInvariant();
        if (id.Length == 0)
        {
            return null;
        }
        var clock = (now ?? DateTime.UtcNow).ToUniversalTime();
        lock (Gate)
        {
            if (_liveMachine != id || _liveRemaining is null || clock >= _liveExpiresUtc)
            {
                return null;
            }
            return _liveRemaining.Value;
        }
    }

    public static void Start(string machine, string nick, string model, string kind, Action<string> log)
    {
        Track(machine, nick);
        Send(Worker("worker-upsert", machine, nick, "idle", "", model, kind), "upsert " + nick + " idle", log);
    }

    public static void Idle(string machine, string nick, string model, string kind, Action<string> log) =>
        Send(Worker("worker-work", machine, nick, "idle", "", model, kind), "idle " + nick, log);

    public static void Doing(string machine, string nick, string model, string kind, string work, string jobType, Action<string> log)
    {
        var typed = DigestJobType(jobType);
        var shown = work ?? "";
        if (typed.Length > 0 && !shown.StartsWith(typed + " ", StringComparison.OrdinalIgnoreCase))
        {
            shown = typed + " " + shown.Trim();
        }
        Send(Worker("worker-work", machine, nick, "doing", shown, model, kind, typed), "doing " + nick + " " + shown, log);
    }

    public static void Remove(string machine, string nick, Action<string> log, bool force = false)
    {
        var mid = machine.Trim().ToLowerInvariant();
        if (!force && ShopRoster.TryMembers(mid, out var present) && present.Contains(nick))
        {
            log("digest remove skipped " + nick + " still in " + ShopRoster.Channel(mid));
            return;
        }
        Send(new Dictionary<string, object>
        {
            ["op"] = "worker-remove",
            ["machine"] = mid,
            ["nick"] = nick,
        }, "remove " + nick, log);
        Untrack(nick);
    }

    public static bool PublishPool(string machine, DateTime? now = null, Action<string>? log = null)
    {
        var clock = now ?? DateTime.UtcNow;
        lock (Gate)
        {
            if (clock < _nextPool)
            {
                return false;
            }
            _nextPool = clock.Add(Gap());
        }
        var note = log ?? (_ => { });
        try
        {
            Reconcile(machine, note, tellSkip: true);
        }
        catch (Exception ex)
        {
            note("digest reconcile error=" + ex.Message);
        }
        string? error = null;
        int? remaining = null;
        string? period = null;
        try
        {
            using var doc = JsonDocument.Parse(ReadBilling());
            if (!doc.RootElement.TryGetProperty("config", out var cfg) || cfg.ValueKind != JsonValueKind.Object)
            {
                error = "xai weekly billing has no period";
            }
            else
            {
                period = PeriodEnd(cfg);
                if (period.Length == 0)
                {
                    error = "xai weekly billing has no period";
                }
                else
                {
                    remaining = Remaining(cfg);
                    if (remaining is null)
                    {
                        error = "xai weekly billing has no usage";
                    }
                }
            }
        }
        catch (Exception ex)
        {
            error = ex.Message.Contains("auth.json", StringComparison.Ordinal) ? ex.Message : "xai weekly billing is not reachable";
        }
        if (error != null || remaining is null)
        {
            if (TryPublishGrokUsageMerge(machine, clock, note))
            {
                return true;
            }
            if (Environment.GetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE") != "1"
                && TryPublishLastGoodWeeklyMerge(machine, clock, note))
            {
                return true;
            }
            lock (Gate)
            {
                ClearLiveBillingLocked();
            }
            note("pool xai-weekly error=" + (error ?? "xai weekly billing is not reachable"));
            PublishWeeklyFailureMerge(machine, clock, error, note);
            return true;
        }
        var mid = machine.Trim().ToLowerInvariant();
        lock (Gate)
        {
            StoreLiveBillingLocked(mid, remaining.Value, clock);
        }
        var fetched = clock.ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
        var meter = new Dictionary<string, object>
        {
            ["remaining_pct"] = remaining.Value,
            ["used_pct"] = 100 - remaining.Value,
            ["weekly_known"] = true,
            ["period_end"] = period ?? "",
            ["fetched_at"] = fetched,
            ["source"] = "cli-chat-proxy:/v1/billing?format=credits",
            ["fresh"] = true,
            ["provider"] = "xai",
            ["window"] = "weekly",
            ["direction"] = "remaining",
        };
        Send(new Dictionary<string, object>
        {
            ["op"] = "merge",
            ["machine"] = mid,
            ["id"] = mid,
            ["online"] = true,
            ["weekly"] = remaining.Value,
            ["weekly_known"] = true,
            ["xai_weekly"] = meter,
            ["xai"] = meter,
            ["lastSeen"] = fetched,
        }, "pool " + mid + " remaining=" + remaining.Value.ToString(CultureInfo.InvariantCulture), note);
        lock (Gate)
        {
            RememberLastGoodWeeklyLocked(mid, remaining.Value, meter, clock);
        }
        return true;
    }

    static bool TryPublishGrokUsageMerge(string machine, DateTime clock, Action<string> note)
    {
        if (Environment.GetEnvironmentVariable("BOB_EAR_SKIP_GROK_USAGE") == "1")
        {
            return false;
        }
        if (GrokLiveSession.InteractiveCliSessionLive(out var liveReason))
        {
            note("pool grok-usage skip=" + liveReason);
            return false;
        }
        if (!TryReadGrokUsageJson(out var usedPercent, out var resetsAt, out var readErr))
        {
            if (!string.IsNullOrWhiteSpace(readErr))
            {
                note("pool grok-usage skip=" + readErr);
            }
            return false;
        }
        var remaining = 100 - (int)Math.Round(usedPercent, MidpointRounding.AwayFromZero);
        if (remaining < 0)
        {
            remaining = 0;
        }
        if (remaining > 100)
        {
            remaining = 100;
        }
        var mid = machine.Trim().ToLowerInvariant();
        lock (Gate)
        {
            StoreLiveBillingLocked(mid, remaining, clock);
        }
        var fetched = clock.ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
        var meter = new Dictionary<string, object>
        {
            ["remaining_pct"] = remaining,
            ["used_pct"] = 100 - remaining,
            ["weekly_known"] = true,
            ["period_end"] = resetsAt ?? "",
            ["fetched_at"] = fetched,
            ["source"] = XaiGrokUsageSource,
            ["fresh"] = true,
            ["provider"] = "xai",
            ["window"] = "weekly",
            ["direction"] = "remaining",
        };
        Send(new Dictionary<string, object>
        {
            ["op"] = "merge",
            ["machine"] = mid,
            ["id"] = mid,
            ["online"] = true,
            ["weekly"] = remaining,
            ["weekly_known"] = true,
            ["xai_weekly"] = meter,
            ["xai"] = meter,
            ["lastSeen"] = fetched,
        }, "pool " + mid + " remaining=" + remaining.ToString(CultureInfo.InvariantCulture) + " grok-usage", note);
        lock (Gate)
        {
            RememberLastGoodWeeklyLocked(mid, remaining, meter, clock);
        }
        return true;
    }

    static bool TryPublishLastGoodWeeklyMerge(string machine, DateTime clock, Action<string> note)
    {
        var mid = machine.Trim().ToLowerInvariant();
        var utc = clock.ToUniversalTime();
        int? remaining;
        Dictionary<string, object> meter;
        lock (Gate)
        {
            if (_lastGoodWeeklyMachine != mid
                || _lastGoodWeeklyRemaining is null
                || _lastGoodWeeklyMeter is null
                || utc >= _lastGoodWeeklyUntilUtc)
            {
                return false;
            }
            remaining = _lastGoodWeeklyRemaining;
            meter = CloneMeter(_lastGoodWeeklyMeter);
        }
        var fetched = utc.ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
        meter["fetched_at"] = fetched;
        meter["fresh"] = true;
        meter.Remove("error");
        meter.Remove("error_action");
        meter.Remove("error_source");
        meter.Remove("last_attempt_at");
        lock (Gate)
        {
            StoreLiveBillingLocked(mid, remaining.Value, clock);
        }
        Send(new Dictionary<string, object>
        {
            ["op"] = "merge",
            ["machine"] = mid,
            ["id"] = mid,
            ["online"] = true,
            ["weekly"] = remaining.Value,
            ["weekly_known"] = true,
            ["xai_weekly"] = meter,
            ["xai"] = meter,
            ["lastSeen"] = fetched,
        }, "pool " + mid + " remaining=" + remaining.Value.ToString(CultureInfo.InvariantCulture) + " grok-usage carry", note);
        return true;
    }

    static bool TryReadGrokUsageJson(out double usedPercent, out string? resetsAt, out string? error)
    {
        usedPercent = 0;
        resetsAt = null;
        error = null;
        var fixture = Environment.GetEnvironmentVariable("BOB_GROK_USAGE_FIXTURE");
        string json;
        if (!string.IsNullOrWhiteSpace(fixture))
        {
            try
            {
                json = File.ReadAllText(fixture.Trim());
            }
            catch (Exception ex)
            {
                error = ex.Message;
                return false;
            }
        }
        else
        {
            var exe = GrokUsageExe();
            if (string.IsNullOrWhiteSpace(exe))
            {
                error = "grok.exe missing";
                return false;
            }
            var cwd = Path.GetDirectoryName(exe) ?? "";
            var capture = SeatUser.Capture(exe, "usage --json", cwd, timeoutMs: 120000);
            if (capture.ExitCode != 0)
            {
                error = capture.ErrorText.Length > 0 ? capture.ErrorText : "grok usage exit " + capture.ExitCode.ToString(CultureInfo.InvariantCulture);
                return false;
            }
            json = capture.Output;
            var brace = json.IndexOf('{');
            if (brace > 0)
            {
                json = json[brace..];
            }
        }
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            if (!root.TryGetProperty("usedPercent", out var used) || used.ValueKind != JsonValueKind.Number)
            {
                error = "grok usage has no usedPercent";
                return false;
            }
            usedPercent = used.GetDouble();
            if (root.TryGetProperty("resetsAt", out var reset) && reset.ValueKind == JsonValueKind.String)
            {
                resetsAt = reset.GetString();
            }
            return true;
        }
        catch (Exception ex)
        {
            error = ex.Message;
            return false;
        }
    }

    static string? GrokUsageExe()
    {
        var forced = Environment.GetEnvironmentVariable("BOB_GROK_USAGE_EXE");
        if (!string.IsNullOrWhiteSpace(forced))
        {
            return forced.Trim();
        }
        var authPath = SeatAuth.MachinePath();
        if (!string.IsNullOrWhiteSpace(authPath))
        {
            var grokBin = Path.Combine(Path.GetDirectoryName(authPath) ?? "", "bin", "grok.exe");
            if (File.Exists(grokBin))
            {
                return grokBin;
            }
        }
        var weeklyHome = Environment.GetEnvironmentVariable("BOB_GROK_WEEKLY_USER_HOME");
        if (!string.IsNullOrWhiteSpace(weeklyHome))
        {
            var fromHome = Path.Combine(weeklyHome.Trim().TrimEnd('\\', '/'), ".grok", "bin", "grok.exe");
            if (File.Exists(fromHome))
            {
                return fromHome;
            }
        }
        return null;
    }

    static void PublishWeeklyFailureMerge(string machine, DateTime clock, string? error, Action<string> note)
    {
        var mid = machine.Trim().ToLowerInvariant();
        var fetched = clock.ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
        var err = error ?? "xai weekly billing is not reachable";
        var meterErr = err.Contains("auth.json", StringComparison.Ordinal) || err.Contains("login is expired", StringComparison.Ordinal)
            ? XaiGrokLoginExpired
            : err;
        var meter = new Dictionary<string, object>
        {
            ["provider"] = "xai",
            ["window"] = "weekly",
            ["direction"] = "remaining",
            ["weekly_known"] = false,
            ["source"] = XaiBillingSource,
            ["fetched_at"] = fetched,
            ["fresh"] = false,
            ["error"] = meterErr,
            ["error_source"] = XaiBillingSource,
            ["last_attempt_at"] = fetched,
        };
        if (meterErr == XaiGrokLoginExpired)
        {
            meter["error_action"] = "sign in once on " + mid;
        }
        Send(new Dictionary<string, object>
        {
            ["op"] = "merge",
            ["machine"] = mid,
            ["id"] = mid,
            ["online"] = true,
            ["weekly_known"] = false,
            ["xai_weekly"] = meter,
            ["xai"] = meter,
            ["lastSeen"] = fetched,
        }, "pool " + mid + " error=" + meterErr, note);
    }

    static void StoreLiveBillingLocked(string machine, int remaining, DateTime clock)
    {
        _liveMachine = machine;
        _liveRemaining = remaining;
        _liveExpiresUtc = clock.ToUniversalTime().Add(TimeSpan.FromTicks(Gap().Ticks * 2));
    }

    static void ClearLiveBillingLocked()
    {
        _liveMachine = "";
        _liveRemaining = null;
        _liveExpiresUtc = DateTime.MinValue;
    }

    static void RememberLastGoodWeeklyLocked(string machine, int remaining, Dictionary<string, object> meter, DateTime clock)
    {
        _lastGoodWeeklyMachine = machine;
        _lastGoodWeeklyRemaining = remaining;
        _lastGoodWeeklyMeter = CloneMeter(meter);
        _lastGoodWeeklyUntilUtc = clock.ToUniversalTime().Add(LastGoodWeeklyCarryTtl());
    }

    static void ClearLastGoodWeeklyLocked()
    {
        _lastGoodWeeklyMachine = "";
        _lastGoodWeeklyRemaining = null;
        _lastGoodWeeklyMeter = null;
        _lastGoodWeeklyUntilUtc = DateTime.MinValue;
    }

    static TimeSpan LastGoodWeeklyCarryTtl()
    {
        var raw = Environment.GetEnvironmentVariable("BOB_EAR_LAST_GOOD_WEEKLY_MIN");
        if (int.TryParse(raw, out var minutes) && minutes >= 1 && minutes <= 1440)
        {
            return TimeSpan.FromMinutes(minutes);
        }
        return TimeSpan.FromMinutes(20);
    }

    static Dictionary<string, object> CloneMeter(Dictionary<string, object> meter) =>
        meter.ToDictionary(static kv => kv.Key, static kv => kv.Value);

    static TimeSpan Gap()
    {
        var raw = Environment.GetEnvironmentVariable("BOB_EAR_POOL_EVERY_S");
        if (int.TryParse(raw, out var seconds) && seconds >= 1 && seconds <= 3600)
        {
            return TimeSpan.FromSeconds(seconds);
        }
        return TimeSpan.FromMinutes(1);
    }

    public static Dictionary<string, object> WorkerBody(string op, string machine, string nick, string state, string work, string model, string kind, string jobType = "") =>
        Worker(op, machine, nick, state, work, model, kind, jobType);

    static Dictionary<string, object> Worker(string op, string machine, string nick, string state, string work, string model, string kind, string jobType = "")
    {
        var body = new Dictionary<string, object>
        {
            ["op"] = op,
            ["machine"] = machine.Trim().ToLowerInvariant(),
            ["nick"] = nick,
            ["state"] = state,
            ["kind"] = kind,
            ["agent"] = kind,
            ["model"] = model,
            ["start_model"] = model,
        };
        if (op == "worker-work")
        {
            body["work"] = work;
            body["working_on"] = work;
            if (state == "doing" && jobType.Length > 0)
            {
                body["job_type"] = jobType;
            }
        }
        return body;
    }

    public static void Reconcile(string machine, Action<string>? log = null, bool tellSkip = false)
    {
        var note = log ?? (_ => { });
        try
        {
            if (!ShopRoster.TryMembers(machine, out var present))
            {
                if (tellSkip)
                {
                    note("digest reconcile skip=names");
                }
                return;
            }
            var now = DateTime.UtcNow;
            lock (Gate)
            {
                if (now < _nextReconcile)
                {
                    return;
                }
                _nextReconcile = now.Add(Gap());
            }
            var mid = machine.Trim().ToLowerInvariant();
            var prefix = mid + "-";
            var published = new List<string>();
            var here = new List<string>();
            foreach (var nick in present)
            {
                if (nick.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                {
                    here.Add(nick);
                }
            }
            foreach (var nick in Published(mid))
            {
                if (!nick.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                published.Add(nick);
                if (present.Contains(nick))
                {
                    continue;
                }
                note("digest reconcile " + nick + " left " + ShopRoster.Channel(mid));
                Remove(mid, nick, note);
            }
            note("digest reconcile here=" + string.Join(",", here) + " published=" + string.Join(",", published));
            var publishedSet = new HashSet<string>(published, StringComparer.OrdinalIgnoreCase);
            foreach (var nick in here)
            {
                if (publishedSet.Contains(nick))
                {
                    continue;
                }
                note("digest reconcile missing " + nick);
                if (TryLastWorkerPost(mid, nick, out var last))
                {
                    var state = last.TryGetValue("state", out var st) ? st?.ToString() ?? "" : "";
                    var work = last.TryGetValue("work", out var w) ? w?.ToString() ?? "" : "";
                    var caption = state.Equals("doing", StringComparison.OrdinalIgnoreCase)
                        ? "re-upsert " + nick + " doing " + work
                        : "re-upsert " + nick + " " + state;
                    Send(new Dictionary<string, object>(last), caption, note);
                    Track(mid, nick);
                    continue;
                }
                var kind = Kind(nick);
                Send(Worker("worker-upsert", mid, nick, "idle", "", "", kind), "re-upsert " + nick + " idle", note);
                Track(mid, nick);
            }
        }
        catch (Exception ex)
        {
            note("digest reconcile error=" + ex.Message);
        }
    }

    public static IEnumerable<string> LiveNicks()
    {
        lock (Gate)
        {
            return Live.Select(key => key.Split('|')[^1]).ToArray();
        }
    }

    static IEnumerable<string> Published(string machine)
    {
        var fixture = Environment.GetEnvironmentVariable("BOB_DIGEST_WORKERS_FIXTURE");
        string json;
        if (!string.IsNullOrWhiteSpace(fixture))
        {
            json = File.ReadAllText(fixture);
        }
        else
        {
            var url = (Environment.GetEnvironmentVariable("BOB_DIGEST_URL") ?? "").Trim();
            if (url.Length == 0)
            {
                url = "https://bob.ntsa.uk/bob/v1/digest";
            }
            json = Http.GetStringAsync(url).GetAwaiter().GetResult();
        }
        using var doc = JsonDocument.Parse(json);
        var root = doc.RootElement;
        if (root.TryGetProperty("machines", out var machines)
            && machines.TryGetProperty(machine, out var row))
        {
            root = row;
        }
        if (!TryList(root, "worker_list", out var list) && !TryList(root, "workers", out list))
        {
            yield break;
        }
        foreach (var item in list.EnumerateArray())
        {
            if (item.TryGetProperty("nick", out var nick) && nick.ValueKind == JsonValueKind.String)
            {
                var text = (nick.GetString() ?? "").Trim();
                if (text.Length > 0)
                {
                    yield return text;
                }
            }
        }
    }

    static bool TryList(JsonElement row, string name, out JsonElement list)
    {
        if (row.TryGetProperty(name, out list) && list.ValueKind == JsonValueKind.Array)
        {
            return true;
        }
        list = default;
        return false;
    }

    static void Send(Dictionary<string, object> payload, string caption, Action<string> log)
    {
        if (payload.TryGetValue("op", out var opObj) && opObj is string op && op == "merge")
        {
            LastMergePayloadForTests = new Dictionary<string, object>(payload);
        }
        RememberWorkerPost(payload);
        if (Capture())
        {
            lock (Gate)
            {
                Captured.Add(caption);
                if (payload.TryGetValue("op", out var capOp) && capOp is string capOpName && capOpName == "merge")
                {
                    CapturedMerges.Add(new Dictionary<string, object>(payload));
                }
            }
            log("digest " + caption);
            return;
        }
        try
        {
            var json = JsonSerializer.Serialize(payload);
            using var content = new StringContent(json, Encoding.UTF8, "application/json");
            using var response = Http.PostAsync(ReportUrl(), content).GetAwaiter().GetResult();
            log("digest " + caption + " http=" + ((int)response.StatusCode).ToString(CultureInfo.InvariantCulture));
        }
        catch (Exception)
        {
            log("digest " + caption + " error=digest is not reachable");
        }
    }

    static bool Capture() =>
        Environment.GetEnvironmentVariable("BOB_EAR_SEAT_NO_AGENT") == "1"
        || Environment.GetEnvironmentVariable("BOB_DIGEST_CAPTURE") == "1";

    static string ReportUrl()
    {
        var url = Environment.GetEnvironmentVariable("BOB_REPORT_URL");
        if (string.IsNullOrWhiteSpace(url))
        {
            url = Environment.GetEnvironmentVariable("BOB_DIGEST_URL");
        }
        return string.IsNullOrWhiteSpace(url) ? "https://bob.ntsa.uk/bob/v1/report" : url.Trim();
    }

    static string ReadBilling()
    {
        var fixture = Environment.GetEnvironmentVariable("BOB_XAI_WEEKLY_FIXTURE");
        if (!string.IsNullOrWhiteSpace(fixture))
        {
            return File.ReadAllText(fixture);
        }
        var text = SeatAuth.ReadMachineText();
        var root = JsonNode.Parse(text) as JsonObject ?? throw new InvalidOperationException("auth.json login is expired");
        var token = FreshBearer(root);
        using var request = new HttpRequestMessage(HttpMethod.Get, "https://cli-chat-proxy.grok.com/v1/billing?format=credits");
        request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
        request.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
        request.Headers.TryAddWithoutValidation("User-Agent", "xai-grok-cli");
        request.Headers.TryAddWithoutValidation("x-xai-token-auth", "xai-grok-cli");
        using var response = Http.Send(request);
        if (!response.IsSuccessStatusCode)
        {
            throw new InvalidOperationException(response.StatusCode == System.Net.HttpStatusCode.Unauthorized
                ? "auth.json login is expired"
                : "xai weekly billing is not reachable");
        }
        return response.Content.ReadAsStringAsync().GetAwaiter().GetResult();
    }

    static string FreshBearer(JsonObject root)
    {
        JsonObject? entry = null;
        var client = "b1a00492-073a-47ea-816f-4c329264a828";
        foreach (var prop in root)
        {
            if (prop.Value is not JsonObject obj || !prop.Key.Contains("x.ai", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }
            if (obj["key"] is not JsonValue && obj["access_token"] is not JsonValue)
            {
                continue;
            }
            entry = obj;
            var oidc = obj["oidc_client_id"]?.ToString() ?? "";
            if (oidc.Length > 0)
            {
                client = oidc;
            }
            else
            {
                var cut = prop.Key.IndexOf("::", StringComparison.Ordinal);
                if (cut >= 0 && cut + 2 < prop.Key.Length)
                {
                    client = prop.Key[(cut + 2)..];
                }
            }
            break;
        }
        if (entry == null)
        {
            throw new InvalidOperationException("auth.json login is expired");
        }
        var token = entry["key"]?.ToString() ?? "";
        if (token.Length == 0)
        {
            token = entry["access_token"]?.ToString() ?? "";
        }
        if (token.Length == 0)
        {
            throw new InvalidOperationException("auth.json login is expired");
        }
        var when = DateTime.MinValue;
        var stamp = entry["expires_at"]?.ToString() ?? "";
        var dated = DateTime.TryParse(stamp, CultureInfo.InvariantCulture, DateTimeStyles.AdjustToUniversal | DateTimeStyles.AssumeUniversal, out when);
        if (!dated || when.ToUniversalTime() > DateTime.UtcNow.AddMinutes(10))
        {
            return token;
        }
        var refresh = entry["refresh_token"]?.ToString() ?? "";
        if (refresh.Length == 0)
        {
            throw new InvalidOperationException("auth.json login is expired");
        }
        using var body = new FormUrlEncodedContent(new Dictionary<string, string>
        {
            ["grant_type"] = "refresh_token",
            ["client_id"] = client,
            ["refresh_token"] = refresh,
        });
        using var request = new HttpRequestMessage(HttpMethod.Post, "https://auth.x.ai/oauth2/token") { Content = body };
        request.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
        request.Headers.TryAddWithoutValidation("User-Agent", "xai-grok-cli");
        using var response = Http.Send(request);
        if (!response.IsSuccessStatusCode)
        {
            throw new InvalidOperationException("auth.json login is expired");
        }
        using var doc = JsonDocument.Parse(response.Content.ReadAsStringAsync().GetAwaiter().GetResult());
        var access = doc.RootElement.TryGetProperty("access_token", out var got) && got.ValueKind == JsonValueKind.String ? got.GetString() ?? "" : "";
        if (access.Length == 0)
        {
            throw new InvalidOperationException("auth.json login is expired");
        }
        entry["key"] = access;
        if (entry["access_token"] is not null)
        {
            entry["access_token"] = access;
        }
        if (doc.RootElement.TryGetProperty("refresh_token", out var next) && next.ValueKind == JsonValueKind.String && !string.IsNullOrWhiteSpace(next.GetString()))
        {
            entry["refresh_token"] = next.GetString();
        }
        if (doc.RootElement.TryGetProperty("expires_in", out var ttl) && ttl.TryGetInt32(out var seconds) && seconds > 0)
        {
            entry["expires_at"] = DateTime.UtcNow.AddSeconds(seconds).ToString("yyyy-MM-ddTHH:mm:ssZ", CultureInfo.InvariantCulture);
        }
        try
        {
            var path = SeatAuth.MachinePath();
            AuthJsonGuard.Write(
                path,
                root.ToJsonString(new JsonSerializerOptions { WriteIndented = true }) + Environment.NewLine);
        }
        catch (Exception)
        {
        }
        return access;
    }

    static string Bearer(JsonElement node, string path)
    {
        if (node.ValueKind != JsonValueKind.Object)
        {
            return "";
        }
        var here = path.Contains("x.ai", StringComparison.OrdinalIgnoreCase) || path.Contains("grok", StringComparison.OrdinalIgnoreCase);
        if (here && node.TryGetProperty("access_token", out var token) && token.ValueKind == JsonValueKind.String)
        {
            var value = token.GetString() ?? "";
            if (value.Length > 0 && !Expired(node))
            {
                return value;
            }
        }
        foreach (var prop in node.EnumerateObject())
        {
            if (prop.NameEquals("api_key") || prop.Value.ValueKind != JsonValueKind.Object)
            {
                continue;
            }
            var found = Bearer(prop.Value, path + "/" + prop.Name);
            if (found.Length > 0)
            {
                return found;
            }
        }
        return "";
    }

    static bool Expired(JsonElement node)
    {
        if (!node.TryGetProperty("expires_at", out var el) || el.ValueKind != JsonValueKind.String)
        {
            return false;
        }
        return DateTime.TryParse(el.GetString(), CultureInfo.InvariantCulture, DateTimeStyles.AdjustToUniversal | DateTimeStyles.AssumeUniversal, out var when)
            && when.ToUniversalTime() <= DateTime.UtcNow;
    }

    static string PeriodEnd(JsonElement cfg)
    {
        if (cfg.TryGetProperty("currentPeriod", out var period) && period.ValueKind == JsonValueKind.Object
            && period.TryGetProperty("end", out var end) && end.ValueKind == JsonValueKind.String)
        {
            return end.GetString() ?? "";
        }
        if (cfg.TryGetProperty("billingPeriodEnd", out var alt) && alt.ValueKind == JsonValueKind.String)
        {
            return alt.GetString() ?? "";
        }
        return "";
    }

    static int? Remaining(JsonElement cfg)
    {
        if (!cfg.TryGetProperty("creditUsagePercent", out var used))
        {
            return 100;
        }
        if (used.ValueKind != JsonValueKind.Number || !used.TryGetDouble(out var value) || value < 0 || value > 100)
        {
            return null;
        }
        var pct = (int)Math.Round(value, MidpointRounding.AwayFromZero);
        return Math.Max(0, Math.Min(100, 100 - pct));
    }

    static void Track(string machine, string nick)
    {
        lock (Gate)
        {
            Live.Add(machine.Trim().ToLowerInvariant() + "|" + nick);
        }
    }

    static void Untrack(string nick)
    {
        lock (Gate)
        {
            Live.RemoveWhere(row => row.EndsWith("|" + nick, StringComparison.OrdinalIgnoreCase));
            var suffix = "|" + nick;
            var drop = LastWorkerPost.Keys.Where(key => key.EndsWith(suffix, StringComparison.OrdinalIgnoreCase)).ToArray();
            foreach (var key in drop)
            {
                LastWorkerPost.Remove(key);
            }
        }
    }

    static void RememberWorkerPost(Dictionary<string, object> payload)
    {
        if (!payload.TryGetValue("op", out var opObj) || opObj is not string op)
        {
            return;
        }
        if (op is not ("worker-work" or "worker-upsert"))
        {
            return;
        }
        if (!payload.TryGetValue("nick", out var nickObj) || nickObj is not string nick)
        {
            return;
        }
        if (!payload.TryGetValue("machine", out var midObj) || midObj is not string mid)
        {
            return;
        }
        var key = mid.Trim().ToLowerInvariant() + "|" + nick;
        lock (Gate)
        {
            LastWorkerPost[key] = new Dictionary<string, object>(payload);
        }
    }

    static bool TryLastWorkerPost(string machine, string nick, out Dictionary<string, object> payload)
    {
        var key = machine.Trim().ToLowerInvariant() + "|" + nick;
        lock (Gate)
        {
            if (LastWorkerPost.TryGetValue(key, out var stored))
            {
                payload = new Dictionary<string, object>(stored);
                return true;
            }
        }
        payload = new Dictionary<string, object>();
        return false;
    }

    static void FlushRemoves()
    {
        string[] rows;
        lock (Gate)
        {
            rows = Live.ToArray();
        }
        foreach (var row in rows)
        {
            var cut = row.IndexOf('|');
            if (cut <= 0)
            {
                continue;
            }
            try
            {
                Remove(row[..cut], row[(cut + 1)..], _ => { }, force: true);
            }
            catch (Exception)
            {
            }
        }
    }
}
