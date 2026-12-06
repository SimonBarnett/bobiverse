using System;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32;

namespace BobDialogs
{
    /// <summary>FR #8686 / #13664: J: presence for Agents &gt; Jeeves (elevated tray remaps from HKCU\Network).</summary>
    public static class JeevesJDrive
    {
        const int ResourceTypeDisk = 0x1;

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        struct NetResource
        {
            public int Scope;
            public int Type;
            public int DisplayType;
            public int Usage;
            public string LocalName;
            public string RemoteName;
            public string Comment;
            public string Provider;
        }

        [DllImport("mpr.dll", CharSet = CharSet.Unicode)]
        static extern int WNetAddConnection2(ref NetResource netRes, string password, string username, int flags);

        public static bool Present(string driveRoot)
        {
            if (string.IsNullOrEmpty(driveRoot)) return false;
            if (Directory.Exists(driveRoot)) return true;

            char letter = ParseDriveLetter(driveRoot);
            if (letter == '\0') return false;

            string remote = ReadPersistentRemotePath(letter);
            if (string.IsNullOrEmpty(remote)) return false;

            if (!TryAddConnection(letter, remote)) return false;
            return Directory.Exists(driveRoot);
        }

        internal static char ParseDriveLetter(string driveRoot)
        {
            if (driveRoot.Length < 2 || driveRoot[1] != ':' || !char.IsLetter(driveRoot[0])) return '\0';
            if (driveRoot.Length == 2) return char.ToUpperInvariant(driveRoot[0]);
            if (driveRoot.Length == 3 && driveRoot[2] == '\\') return char.ToUpperInvariant(driveRoot[0]);
            return '\0';
        }

        static string ReadPersistentRemotePath(char letter)
        {
            try
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey("Network\\" + letter))
                {
                    if (key == null) return null;
                    return key.GetValue("RemotePath") as string;
                }
            }
            catch
            {
                return null;
            }
        }

        static bool TryAddConnection(char letter, string remote)
        {
            NetResource nr = new NetResource();
            nr.Type = ResourceTypeDisk;
            nr.LocalName = letter + ":";
            nr.RemoteName = remote;
            return WNetAddConnection2(ref nr, null, null, 0) == 0;
        }
    }
}