namespace Bobiverse.AgentIrc;

/// <summary>Configurable stdout/stderr substrings that mark CLI busy vs not-busy (FR #9976).</summary>
public sealed class AgentIrcBusyMarkers
{
    /// <summary>Substrings (ordinal ignore-case) that mean the wrapped CLI is busy.</summary>
    public IList<string> Busy { get; init; } = new List<string> { "busy:", "status=busy" };

    /// <summary>Substrings that mean the wrapped CLI is not busy.</summary>
    public IList<string> NotBusy { get; init; } = new List<string> { "not-busy:", "status=idle", "status=not-busy" };

    public bool IsBusyLine(string? line)
    {
        if (string.IsNullOrWhiteSpace(line))
        {
            return false;
        }

        foreach (var marker in Busy)
        {
            if (LineMatches(line, marker))
            {
                return true;
            }
        }

        return false;
    }

    public bool IsNotBusyLine(string? line)
    {
        if (string.IsNullOrWhiteSpace(line))
        {
            return false;
        }

        foreach (var marker in NotBusy)
        {
            if (LineMatches(line, marker))
            {
                return true;
            }
        }

        return false;
    }

    private static bool LineMatches(string line, string marker)
    {
        if (string.IsNullOrEmpty(marker))
        {
            return false;
        }

        return line.Contains(marker, StringComparison.OrdinalIgnoreCase);
    }
}