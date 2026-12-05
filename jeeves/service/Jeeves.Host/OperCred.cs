using System.Runtime.InteropServices;
using System.Text;

namespace Jeeves.Host;

public static class OperCred
{
    public const string DefaultPath = @"C:\ai\jeeves\config\oper.cred";

    public readonly record struct Cred(string Name, string Password);

    public static IReadOnlyList<string> OpLines(bool operOk, IReadOnlyList<string> channels, string nick)
    {
        var who = string.IsNullOrWhiteSpace(nick) ? "Jeeves" : nick.Trim();
        var lines = new List<string>();
        foreach (var channel in channels)
        {
            if (operOk)
            {
                lines.Add("SAMODE " + channel + " +o " + who);
            }
            else
            {
                lines.Add("PRIVMSG ChanServ :OP " + channel);
            }
        }
        return lines;
    }

    public static Cred? Load(string? path = null)
    {
        var target = string.IsNullOrWhiteSpace(path) ? DefaultPath : path;
        var env = Environment.GetEnvironmentVariable("BOB_OPER_FILE");
        if (!string.IsNullOrWhiteSpace(env))
        {
            target = env;
        }
        if (!File.Exists(target))
        {
            return null;
        }
        var raw = File.ReadAllBytes(target);
        var body = raw;
        if (raw.Length >= 5 && (StartsWith(raw, "AIRC1") || StartsWith(raw, "AIRC2")))
        {
            body = raw[5..];
        }
        var plain = Unprotect(body);
        var text = Encoding.UTF8.GetString(plain).TrimStart('\uFEFF');
        var lines = text.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        if (lines.Length < 2 || lines[0].Length == 0 || lines[1].Length == 0)
        {
            return null;
        }
        return new Cred(lines[0], lines[1]);
    }

    static bool StartsWith(byte[] raw, string magic)
    {
        var bytes = Encoding.ASCII.GetBytes(magic);
        for (var i = 0; i < bytes.Length; i++)
        {
            if (raw[i] != bytes[i])
            {
                return false;
            }
        }
        return true;
    }

    static byte[] Unprotect(byte[] body)
    {
        var inBlob = new DataBlob { cbData = body.Length, pbData = Marshal.AllocHGlobal(body.Length) };
        Marshal.Copy(body, 0, inBlob.pbData, body.Length);
        var outBlob = new DataBlob();
        try
        {
            if (!CryptUnprotectData(ref inBlob, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, 0, ref outBlob))
            {
                throw new InvalidOperationException("CryptUnprotectData failed");
            }
            var plain = new byte[outBlob.cbData];
            Marshal.Copy(outBlob.pbData, plain, 0, outBlob.cbData);
            return plain;
        }
        finally
        {
            Marshal.FreeHGlobal(inBlob.pbData);
            if (outBlob.pbData != IntPtr.Zero)
            {
                LocalFree(outBlob.pbData);
            }
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    struct DataBlob
    {
        public int cbData;
        public IntPtr pbData;
    }

    [DllImport("crypt32.dll", SetLastError = true)]
    static extern bool CryptUnprotectData(
        ref DataBlob pDataIn,
        IntPtr ppszDataDescr,
        IntPtr pOptionalEntropy,
        IntPtr pvReserved,
        IntPtr pPromptStruct,
        uint dwFlags,
        ref DataBlob pDataOut);

    [DllImport("kernel32.dll")]
    static extern IntPtr LocalFree(IntPtr hMem);
}
