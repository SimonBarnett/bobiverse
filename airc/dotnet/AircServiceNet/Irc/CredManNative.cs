using System.Runtime.InteropServices;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>FR #11808 / #5802: LocalSystem CredWriteW (parity with airc_credman.py).</summary>
internal static class CredManNative
{
    private const uint CredTypeGeneric = 1;
    private const uint CredPersistLocalMachine = 2;

    public static string WriteGeneric(string target, string username, string password)
    {
        var t = (target ?? "").Trim();
        var user = (username ?? "").Trim();
        var pw = password ?? "";
        if (string.IsNullOrEmpty(t))
        {
            throw new CredManException("target-empty");
        }

        if (string.IsNullOrEmpty(user))
        {
            throw new CredManException("username-empty");
        }

        if (string.IsNullOrEmpty(pw))
        {
            throw new CredManException("password-empty");
        }

        var blob = System.Text.Encoding.Unicode.GetBytes(pw);
        try
        {
            var blobPtr = Marshal.AllocCoTaskMem(blob.Length);
            try
            {
                Marshal.Copy(blob, 0, blobPtr, blob.Length);
                var cred = new NativeCredential
                {
                    Flags = 0,
                    Type = CredTypeGeneric,
                    TargetName = t,
                    Comment = null,
                    LastWritten = default,
                    CredentialBlobSize = (uint)blob.Length,
                    CredentialBlob = blobPtr,
                    Persist = CredPersistLocalMachine,
                    AttributeCount = 0,
                    Attributes = IntPtr.Zero,
                    TargetAlias = null,
                    UserName = user,
                };
                if (!CredWriteW(ref cred, 0))
                {
                    var err = Marshal.GetLastWin32Error();
                    throw new CredManException($"winerror-{err}");
                }
            }
            finally
            {
                try
                {
                    Array.Clear(blob, 0, blob.Length);
                }
                catch
                {
                    // best-effort wipe
                }

                if (blobPtr != IntPtr.Zero)
                {
                    Marshal.FreeCoTaskMem(blobPtr);
                }
            }
        }
        finally
        {
            pw = "";
        }

        return t;
    }

    [DllImport("advapi32", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CredWriteW(ref NativeCredential credential, uint flags);

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct NativeCredential
    {
        public uint Flags;
        public uint Type;
        public string? TargetName;
        public string? Comment;
        public System.Runtime.InteropServices.ComTypes.FILETIME LastWritten;
        public uint CredentialBlobSize;
        public IntPtr CredentialBlob;
        public uint Persist;
        public uint AttributeCount;
        public IntPtr Attributes;
        public string? TargetAlias;
        public string? UserName;
    }
}

internal sealed class CredManException : Exception
{
    public CredManException(string message) : base(message)
    {
    }
}