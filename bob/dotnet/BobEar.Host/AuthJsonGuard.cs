using System.Security.AccessControl;
using System.Text;

namespace BobEar.Host;

public static class AuthJsonGuard
{
    public static string Read(string path)
    {
        var before = Acl(path);
        var text = File.ReadAllText(path);
        var after = Acl(path);
        if (before != after)
        {
            throw new InvalidOperationException("auth.json DACL changed");
        }
        return text;
    }

    public static void Write(string path, string text)
    {
        var before = Acl(path);
        if (File.Exists(path))
        {
            using var fs = new FileStream(path, FileMode.Open, FileAccess.Write, FileShare.Read);
            fs.SetLength(0);
            using var writer = new StreamWriter(fs, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
            writer.Write(text);
        }
        else
        {
            File.WriteAllText(path, text, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
        }
        var after = Acl(path);
        if (before != null && after != null && before != after)
        {
            throw new InvalidOperationException("auth.json DACL changed");
        }
    }

    public static string? Acl(string path)
    {
        try
        {
            return new FileInfo(path).GetAccessControl().GetSecurityDescriptorSddlForm(AccessControlSections.Access);
        }
        catch (PlatformNotSupportedException)
        {
            return null;
        }
    }
}
