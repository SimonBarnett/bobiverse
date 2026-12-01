using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>FR #11058: UPDATE allowlist products (scheduler stub until cutover).</summary>
public static partial class UpdateVerb
{
    public const string UsageAllowed = "airc|bob|jeeves [x.y.z]";

    [GeneratedRegex(@"(?is)^\s*UPDATE(?:\s|$)", RegexOptions.Compiled)]
    private static partial Regex UpdateVerbHead();

    [GeneratedRegex(
        @"(?is)^\s*UPDATE\s+(airc|bob|jeeves)(?:\s+v?(\d+\.\d+\.\d+(?:\.\d+)?))?\s*$",
        RegexOptions.Compiled)]
    private static partial Regex AllowlistedUpdate();

    public static bool LooksLikeUpdate(string rest) => UpdateVerbHead().IsMatch(rest ?? "");

    public static bool TryParseAllowlisted(string sanitized, out string jobId, out string product, out string? version, out bool allowlisted)
    {
        product = "";
        version = null;
        allowlisted = false;
        OperatorJobId.Split(sanitized, out jobId, out var rest);
        if (!LooksLikeUpdate(rest))
        {
            return false;
        }

        var m = AllowlistedUpdate().Match(rest);
        if (m.Success)
        {
            product = (m.Groups[1].Value ?? "").ToLowerInvariant();
            var ver = (m.Groups[2].Value ?? "").Trim();
            if (!string.IsNullOrEmpty(ver))
            {
                version = ver;
            }

            allowlisted = true;
            if (string.IsNullOrEmpty(jobId))
            {
                jobId = OperatorJobId.EnsureJobId("");
            }
        }
        else if (string.IsNullOrEmpty(jobId))
        {
            jobId = "00000000";
        }

        return true;
    }

    public static string FormatAcceptReply(string jobId, string product, string? version)
    {
        var bits = new List<string> { "UPDATE accepted", $"id={jobId}", $"product={product}", "status=dotnet-stub" };
        if (!string.IsNullOrEmpty(version))
        {
            bits.Add($"version={version}");
        }

        var body = string.Join(" ", bits);
        return $"{body}\r\nDONE id={jobId} exit=0";
    }
}