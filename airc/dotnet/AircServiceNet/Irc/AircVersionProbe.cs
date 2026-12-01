namespace Bobiverse.AircServiceNet.Irc;

/// <summary>Read airc VERSION for JOB VERSION replies (FR #5281 shape).</summary>
public static class AircVersionProbe
{
    public static string ReadAircVersion(string home)
    {
        if (!string.IsNullOrWhiteSpace(home))
        {
            var parent = Path.GetFullPath(Path.Combine(home, ".."));
            var versionPath = Path.Combine(parent, "VERSION");
            if (File.Exists(versionPath))
            {
                var text = File.ReadAllText(versionPath).Trim();
                if (!string.IsNullOrEmpty(text))
                {
                    return text.Split(['\r', '\n'], StringSplitOptions.RemoveEmptyEntries)[0].Trim();
                }
            }
        }

        var asm = typeof(AircVersionProbe).Assembly.GetName().Version;
        if (asm is not null)
        {
            return asm.ToString(3);
        }

        return "-";
    }
}