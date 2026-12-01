using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace Bobiverse.AircServiceNet;

/// <summary>Load or mint ConsoleHome identity.json for AGPK v1 (FR #11055 / FR #7131 parity).</summary>
public static class ConsoleSealIdentity
{
    public static string? AgpkPrivmsgBody(string home)
    {
        var pk = TryLoadPublicKey(home);
        return pk is null ? null : "AGPK v1 " + pk;
    }

    public static string? TryLoadPublicKey(string home)
    {
        var path = Path.Combine(home, "identity.json");
        if (!File.Exists(path))
        {
            try
            {
                EnsureIdentity(home);
            }
            catch (IOException)
            {
                return null;
            }
            catch (UnauthorizedAccessException)
            {
                return null;
            }
        }

        try
        {
            var doc = JsonSerializer.Deserialize<IdentityDoc>(File.ReadAllText(path));
            return string.IsNullOrWhiteSpace(doc?.Pk) ? null : doc.Pk.Trim();
        }
        catch (JsonException)
        {
            return null;
        }
    }

    public static void EnsureIdentity(string home)
    {
        Directory.CreateDirectory(home);
        var path = Path.Combine(home, "identity.json");
        if (File.Exists(path))
        {
            return;
        }

        Span<byte> publicKey = stackalloc byte[32];
        Span<byte> privateKey = stackalloc byte[32];
        RandomNumberGenerator.Fill(publicKey);
        RandomNumberGenerator.Fill(privateKey);
        var doc = new IdentityDoc
        {
            V = 1,
            Sk = Convert.ToBase64String(privateKey),
            Pk = Convert.ToBase64String(publicKey),
        };
        var json = JsonSerializer.Serialize(doc) + Environment.NewLine;
        File.WriteAllText(path, json, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
    }

    private sealed class IdentityDoc
    {
        public int V { get; set; }
        public string? Sk { get; set; }
        public string? Pk { get; set; }
    }
}