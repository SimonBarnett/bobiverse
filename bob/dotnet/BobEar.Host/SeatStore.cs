namespace BobEar.Host;

public sealed class SeatStore
{
    readonly string _root;

    public SeatStore(string installRoot) => _root = installRoot;

    public int? Read(string seatType)
    {
        var path = PathFor(seatType);
        if (!File.Exists(path))
        {
            return null;
        }
        var line = File.ReadAllText(path).Trim();
        return int.TryParse(line, out var n) ? n : null;
    }

    public void Write(string seatType, int target)
    {
        var path = PathFor(seatType);
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        File.WriteAllText(path, target + "\n");
        if (seatType == "cursor")
        {
            var marker = Path.Combine(_root, "run", "seat_target.0");
            if (target == 0)
            {
                Directory.CreateDirectory(Path.GetDirectoryName(marker)!);
                if (!File.Exists(marker))
                {
                    File.WriteAllText(marker, "seats-off\n");
                }
            }
            else if (File.Exists(marker))
            {
                File.Delete(marker);
            }
        }
        if (target > 0)
        {
            var last = Path.Combine(_root, "config", seatType + "_last_target");
            File.WriteAllText(last, target + "\n");
        }
    }

    public int? LastPositive(string seatType)
    {
        var path = Path.Combine(_root, "config", seatType + "_last_target");
        if (!File.Exists(path))
        {
            return null;
        }
        var line = File.ReadAllText(path).Trim();
        return int.TryParse(line, out var n) && n > 0 ? n : null;
    }

    string PathFor(string seatType)
    {
        var name = seatType == "cursor" ? "seat_target" : seatType + "_target";
        return Path.Combine(_root, "config", name);
    }
}
