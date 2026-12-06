using System.Runtime.InteropServices;
using System.Text;

namespace BobEar.Host;

static class SeatConsole
{
    const int StdOutput = -11;

    public static string Read(int pid)
    {
        if (pid <= 0)
        {
            return "";
        }
        if (!AttachConsole((uint)pid))
        {
            return "";
        }
        try
        {
            var handle = GetStdHandle(StdOutput);
            if (!GetConsoleScreenBufferInfo(handle, out var info))
            {
                return "";
            }
            var width = (short)(info.Window.Right - info.Window.Left + 1);
            var height = (short)(info.Window.Bottom - info.Window.Top + 1);
            if (width < 1 || height < 1 || width > 400 || height > 200)
            {
                return "";
            }
            var cells = new CharInfo[width * height];
            var size = new Coord { X = width, Y = height };
            var region = info.Window;
            if (!ReadConsoleOutput(handle, cells, size, new Coord(), ref region))
            {
                return "";
            }
            var block = new StringBuilder();
            for (var y = 0; y < height; y++)
            {
                var line = new StringBuilder();
                for (var x = 0; x < width; x++)
                {
                    var ch = cells[(y * width) + x].UnicodeChar;
                    line.Append(ch == '\0' ? ' ' : ch);
                }
                var text = line.ToString().TrimEnd();
                if (text.Length > 0)
                {
                    block.AppendLine(text);
                }
            }
            return block.ToString().Trim();
        }
        finally
        {
            FreeConsole();
        }
    }

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool AttachConsole(uint processId);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool FreeConsole();

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern IntPtr GetStdHandle(int handle);

    [DllImport("kernel32.dll", SetLastError = true)]
    static extern bool GetConsoleScreenBufferInfo(IntPtr handle, out ConsoleBuffer info);

    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool ReadConsoleOutput(IntPtr handle, [Out] CharInfo[] buffer, Coord size, Coord origin, ref SmallRect region);

    [StructLayout(LayoutKind.Sequential)]
    struct Coord
    {
        public short X;
        public short Y;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct SmallRect
    {
        public short Left;
        public short Top;
        public short Right;
        public short Bottom;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct ConsoleBuffer
    {
        public Coord Size;
        public Coord Cursor;
        public short Attributes;
        public SmallRect Window;
        public Coord Maximum;
    }

    [StructLayout(LayoutKind.Explicit, CharSet = CharSet.Unicode)]
    struct CharInfo
    {
        [FieldOffset(0)] public char UnicodeChar;
        [FieldOffset(2)] public short Attributes;
    }
}
