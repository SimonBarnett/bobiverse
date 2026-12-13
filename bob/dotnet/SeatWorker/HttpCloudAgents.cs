using System.Composition;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;

namespace Bobiverse.SeatWorker;

[Export(typeof(ICloudAgents))]
public sealed class HttpCloudAgents : ICloudAgents
{
    public const string Endpoint = "https://api.cursor.com/v1/agents";

    public CloudSnapshot Launch(CloudLaunch launch, string apiKey)
    {
        var mcp = launch.McpServers.Select(s => new { name = s.Name, url = s.Url }).ToArray();
        var body = new
        {
            prompt = new { text = launch.Prompt },
            model = new { id = launch.Model },
            repos = new[] { new { url = "https://github.com/" + launch.Repo, startingRef = "main" } },
            mcpServers = mcp,
        };
        return Post(Endpoint, body, apiKey);
    }

    public CloudSnapshot Poll(string agentId, string apiKey)
    {
        Thread.Sleep(TimeSpan.FromSeconds(10));
        using var http = Client(apiKey);
        var agentUrl = Endpoint + "/" + agentId;
        using var resp = http.GetAsync(agentUrl).GetAwaiter().GetResult();
        var json = resp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
        var code = (int)resp.StatusCode;
        if (code < 200 || code >= 300)
            return Fail(agentId, code, json);
        var snap = Read(json, agentId, code);
        using var runsResp = http.GetAsync(agentUrl + "/runs").GetAwaiter().GetResult();
        var runsJson = runsResp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
        var runsCode = (int)runsResp.StatusCode;
        if (runsCode < 200 || runsCode >= 300)
            return Fail(agentId, runsCode, runsJson);
        return ApplyRuns(snap, runsJson);
    }

    public IEnumerable<CloudSnapshot> Watch(string agentId, string apiKey)
    {
        using var http = Client(apiKey);
        http.Timeout = Timeout.InfiniteTimeSpan;
        var runId = "";
        for (var i = 0; i < 30 && runId.Length == 0; i++)
        {
            if (i > 0) Thread.Sleep(TimeSpan.FromSeconds(2));
            using var resp = http.GetAsync(Endpoint + "/" + agentId).GetAwaiter().GetResult();
            var json = resp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
            var code = (int)resp.StatusCode;
            if (code < 200 || code >= 300)
            {
                yield return Fail(agentId, code, json);
                yield break;
            }
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            var agent = root.TryGetProperty("agent", out var a) ? a : root;
            runId = Text(agent, "latestRunId");
        }
        if (runId.Length == 0)
        {
            yield return PollOnce(agentId, apiKey);
            yield break;
        }
        var req = new HttpRequestMessage(HttpMethod.Get, Endpoint + "/" + agentId + "/runs/" + runId + "/stream");
        req.Headers.Accept.ParseAdd("text/event-stream");
        using var streamResp = http.SendAsync(req, HttpCompletionOption.ResponseHeadersRead).GetAwaiter().GetResult();
        var streamCode = (int)streamResp.StatusCode;
        if (streamCode == 410)
        {
            yield return PollOnce(agentId, apiKey);
            yield break;
        }
        if (streamCode < 200 || streamCode >= 300)
        {
            var streamBody = streamResp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
            yield return Fail(agentId, streamCode, streamBody);
            yield break;
        }
        using var body = streamResp.Content.ReadAsStream();
        using var reader = new StreamReader(body);
        var eventName = "message";
        var data = new StringBuilder();
        var speech = new Speech();
        while (true)
        {
            var line = reader.ReadLine();
            if (line == null) break;
            if (line.Length == 0)
            {
                foreach (var snap in TakeEvent(agentId, eventName, data.ToString(), speech))
                    yield return snap;
                data.Clear();
                eventName = "message";
                continue;
            }
            if (line.StartsWith("event:", StringComparison.Ordinal))
                eventName = line[6..].Trim();
            else if (line.StartsWith("data:", StringComparison.Ordinal))
                data.Append(line[5..].TrimStart());
        }
        foreach (var snap in Flush(agentId, speech))
            yield return snap;
        yield return PollOnce(agentId, apiKey);
    }

    public static string? MonitorLine(string kind, string json)
    {
        var name = (kind ?? "").Trim().ToLowerInvariant();
        if (name is "" or "status" or "heartbeat" or "done" or "result" or "interaction_update")
            return null;
        string text;
        try
        {
            using var doc = JsonDocument.Parse(string.IsNullOrWhiteSpace(json) ? "{}" : json);
            var root = doc.RootElement;
            if (name == "tool_call")
            {
                var tool = Text(root, "name");
                var st = Text(root, "status");
                text = (tool + " " + st).Trim();
                if (text.Length == 0) return null;
                return Clip("tool " + text);
            }
            text = Text(root, "text");
            if (text.Length == 0 && root.TryGetProperty("message", out var msg) && msg.ValueKind == JsonValueKind.String)
                text = msg.GetString() ?? "";
        }
        catch (JsonException)
        {
            return null;
        }
        text = text.Replace('\r', ' ').Replace('\n', ' ').Trim();
        if (text.Length == 0) return null;
        if (name == "thinking") return Clip("thinking " + text);
        if (name == "error") return Clip("error " + text);
        return Clip(text);
    }

    public static void AppendDelta(StringBuilder buf, string piece)
    {
        if (string.IsNullOrEmpty(piece)) return;
        if (buf.Length > 0)
        {
            var left = buf[buf.Length - 1];
            var right = piece[0];
            if (!char.IsWhiteSpace(left) && !char.IsWhiteSpace(right)
                && char.IsLetterOrDigit(left) && char.IsLetterOrDigit(right))
                buf.Append(' ');
        }
        buf.Append(piece);
    }

    static string Clip(string text)
    {
        var flat = string.Join(' ', text.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        return flat.Length <= 180 ? flat : flat[..180];
    }

    sealed class Speech
    {
        public readonly Dictionary<string, StringBuilder> Buf = new()
        {
            ["thinking"] = new StringBuilder(),
            ["assistant"] = new StringBuilder(),
        };
    }

    static List<CloudSnapshot> TakeEvent(string agentId, string kind, string json, Speech speech)
    {
        var found = new List<CloudSnapshot>();
        var name = (kind ?? "").Trim().ToLowerInvariant();
        if (name is "heartbeat" or "status")
        {
            found.Add(new CloudSnapshot { AgentId = agentId, Code = 200 });
            return found;
        }
        if (name == "assistant")
            return found;
        if (name == "thinking")
        {
            var piece = RawText(json);
            if (piece.Length == 0) return found;
            var buf = speech.Buf[name];
            AppendDelta(buf, piece);
            foreach (var line in DrainSentences(name, buf, force: false))
                found.Add(Line(agentId, line));
            return found;
        }
        if (name == "tool_call")
            return found;
        if (name == "error")
        {
            found.AddRange(Flush(agentId, speech));
            var token = ErrorToken(json);
            found.Add(new CloudSnapshot
            {
                AgentId = agentId,
                Status = token,
                Code = 200,
                Events = new[] { "error " + token },
            });
            return found;
        }
        if (name == "result")
        {
            found.AddRange(Flush(agentId, speech));
            string status;
            var pr = "";
            try
            {
                using var doc = JsonDocument.Parse(string.IsNullOrWhiteSpace(json) ? "{}" : json);
                status = Text(doc.RootElement, "status").ToUpperInvariant();
                pr = FindPr(doc.RootElement);
            }
            catch (JsonException)
            {
                status = "";
            }
            if (status.Length == 0) status = "FINISHED";
            found.Add(new CloudSnapshot
            {
                AgentId = agentId,
                Status = status,
                PrUrl = pr,
                Code = 200,
            });
        }
        return found;
    }

    static List<CloudSnapshot> Flush(string agentId, Speech speech)
    {
        var found = new List<CloudSnapshot>();
        foreach (var pair in speech.Buf)
        {
            foreach (var line in DrainSentences(pair.Key, pair.Value, force: true))
                found.Add(Line(agentId, line));
        }
        return found;
    }

    public static IReadOnlyList<string> SpokenLines(string kind, IReadOnlyList<string> pieces)
    {
        var buf = new StringBuilder();
        var found = new List<string>();
        foreach (var piece in pieces)
        {
            AppendDelta(buf, piece);
            found.AddRange(DrainSentences(kind, buf, force: false));
        }
        return found;
    }

    static CloudSnapshot Line(string agentId, string text) =>
        new() { AgentId = agentId, Code = 200, Events = new[] { text } };

    static List<string> DrainSentences(string kind, StringBuilder buf, bool force)
    {
        var found = new List<string>();
        if (buf.Length == 0 || string.IsNullOrEmpty(kind)) return found;
        var text = buf.ToString();
        var emitted = 0;
        while (emitted < text.Length)
        {
            var cut = SentenceCut(text, emitted, force);
            if (cut < 0) break;
            var sentence = text[emitted..cut].Replace('\r', ' ').Replace('\n', ' ').Trim();
            emitted = cut;
            if (sentence.Length == 0) continue;
            var line = MonitorLine(kind, JsonSerializer.Serialize(new { text = sentence }));
            if (line != null) found.Add(line);
        }
        buf.Clear();
        if (emitted < text.Length) buf.Append(text[emitted..]);
        return found;
    }

    static int SentenceCut(string text, int start, bool force)
    {
        for (var i = start; i < text.Length; i++)
        {
            var c = text[i];
            if (c is '.' or '!' or '?' && (i + 1 >= text.Length || char.IsWhiteSpace(text[i + 1])))
                return i + 1;
        }
        var pending = text.Length - start;
        if (pending >= 320)
        {
            var window = Math.Min(320, pending);
            var space = text.LastIndexOf(' ', start + window - 1, window);
            if (space > start) return space + 1;
            return start + window;
        }
        return force && pending > 0 ? text.Length : -1;
    }

    static string RawText(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(string.IsNullOrWhiteSpace(json) ? "{}" : json);
            return Text(doc.RootElement, "text");
        }
        catch (JsonException)
        {
            return "";
        }
    }

    static string ErrorToken(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(string.IsNullOrWhiteSpace(json) ? "{}" : json);
            var code = Text(doc.RootElement, "code");
            if (code.Length == 0) code = Text(doc.RootElement, "message");
            var clean = new string(code.Where(ch => char.IsLetterOrDigit(ch) || ch is '-' or '_').ToArray());
            return clean.Length == 0 ? "ERROR" : clean;
        }
        catch (JsonException)
        {
            return "ERROR";
        }
    }

    CloudSnapshot PollOnce(string agentId, string apiKey)
    {
        using var http = Client(apiKey);
        var agentUrl = Endpoint + "/" + agentId;
        using var resp = http.GetAsync(agentUrl).GetAwaiter().GetResult();
        var json = resp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
        var code = (int)resp.StatusCode;
        if (code < 200 || code >= 300)
            return Fail(agentId, code, json);
        var snap = Read(json, agentId, code);
        using var runsResp = http.GetAsync(agentUrl + "/runs").GetAwaiter().GetResult();
        var runsJson = runsResp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
        var runsCode = (int)runsResp.StatusCode;
        if (runsCode < 200 || runsCode >= 300)
            return Fail(agentId, runsCode, runsJson);
        var done = ApplyRuns(snap, runsJson);
        return new CloudSnapshot
        {
            AgentId = done.AgentId,
            Status = done.Status,
            PrUrl = done.PrUrl,
            Code = done.Code,
            Events = Array.Empty<string>(),
        };
    }

    CloudSnapshot Post(string url, object body, string apiKey)
    {
        using var http = Client(apiKey);
        var json = JsonSerializer.Serialize(body);
        using var content = new StringContent(json, Encoding.UTF8, "application/json");
        using var resp = http.PostAsync(url, content).GetAwaiter().GetResult();
        var text = resp.Content.ReadAsStringAsync().GetAwaiter().GetResult();
        var code = (int)resp.StatusCode;
        if (code < 200 || code >= 300)
            return Fail("", code, text);
        return Read(text, "", code);
    }

    public static CloudSnapshot ApplyRuns(CloudSnapshot agent, string runsJson)
    {
        using var doc = JsonDocument.Parse(runsJson);
        var root = doc.RootElement;
        JsonElement items;
        if (root.ValueKind == JsonValueKind.Array)
            items = root;
        else if (!root.TryGetProperty("items", out items) || items.ValueKind != JsonValueKind.Array)
            return agent;

        var bestStatus = "";
        var bestPr = "";
        var lastStatus = "";
        var lastPr = "";
        foreach (var run in items.EnumerateArray())
        {
            var st = Text(run, "status").ToUpperInvariant();
            if (st.Length == 0) continue;
            lastStatus = st;
            var pr = FindPr(run);
            if (pr.Length > 0) lastPr = pr;
            if (st is "FINISHED" or "COMPLETE" or "COMPLETED")
            {
                bestStatus = st;
                if (pr.Length > 0) bestPr = pr;
            }
        }
        if (bestStatus.Length > 0)
        {
            var pr = bestPr.Length > 0 ? bestPr : (lastPr.Length > 0 ? lastPr : agent.PrUrl);
            return Copy(agent, bestStatus, pr);
        }
        if (lastStatus.Length == 0) return agent;
        return Copy(agent, lastStatus, lastPr.Length > 0 ? lastPr : agent.PrUrl);
    }

    static CloudSnapshot Copy(CloudSnapshot agent, string status, string pr) => new()
    {
        AgentId = agent.AgentId,
        Status = status,
        PrUrl = pr,
        Code = agent.Code == 0 ? 200 : agent.Code,
        Events = new[] { "status " + status },
    };

    static CloudSnapshot Fail(string id, int code, string? body = null) => new()
    {
        AgentId = id,
        Status = "HTTP",
        Code = code,
        ErrorCode = ApiErrorCode(body),
        Events = new[] { "status HTTP " + code },
    };

    public static string ApiErrorCode(string? json)
    {
        if (string.IsNullOrWhiteSpace(json)) return "";
        try
        {
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;
            var code = "";
            if (root.TryGetProperty("error", out var err) && err.ValueKind == JsonValueKind.Object)
                code = Text(err, "code");
            if (code.Length == 0)
                code = Text(root, "code");
            var clean = new string(code.Where(ch => char.IsLetterOrDigit(ch) || ch is '-' or '_').ToArray());
            return clean;
        }
        catch (JsonException)
        {
            return "";
        }
    }

    static HttpClient Client(string apiKey)
    {
        var http = new HttpClient { Timeout = TimeSpan.FromSeconds(60) };
        http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", apiKey);
        return http;
    }

    static CloudSnapshot Read(string json, string fallbackId, int code)
    {
        using var doc = JsonDocument.Parse(json);
        var root = doc.RootElement;
        var agent = root.TryGetProperty("agent", out var a) ? a : root;
        var id = Text(agent, "id");
        if (id.Length == 0) id = fallbackId;
        var status = Text(agent, "status");
        if (root.TryGetProperty("run", out var run))
        {
            var runStatus = Text(run, "status");
            if (runStatus.Length > 0) status = runStatus;
        }
        return new CloudSnapshot
        {
            AgentId = id,
            Status = status,
            PrUrl = FindPr(root),
            Code = code,
            Events = status.Length == 0 ? Array.Empty<string>() : new[] { "status " + status },
        };
    }

    static string FindPr(JsonElement root)
    {
        var raw = root.GetRawText();
        var at = raw.IndexOf("https://github.com/", StringComparison.OrdinalIgnoreCase);
        while (at >= 0)
        {
            var end = at;
            while (end < raw.Length && IsUrlChar(raw[end])) end++;
            var url = raw[at..end];
            if (url.Contains("/pull/", StringComparison.Ordinal)) return url;
            at = raw.IndexOf("https://github.com/", end, StringComparison.OrdinalIgnoreCase);
        }
        return "";
    }

    static bool IsUrlChar(char c) =>
        char.IsLetterOrDigit(c) || c is '-' or '_' or '.' or '/' or ':' or '~' or '%' or '+' or '=' or '&' or '?' or '#';

    public static string PullUrl(string text)
    {
        using var doc = JsonDocument.Parse(JsonSerializer.Serialize(text));
        return FindPr(doc.RootElement);
    }

    static string Text(JsonElement el, string name)
    {
        if (!el.TryGetProperty(name, out var v) || v.ValueKind != JsonValueKind.String) return "";
        return (v.GetString() ?? "").Trim();
    }
}
