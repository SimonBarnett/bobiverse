using System.Security.AccessControl;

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
