using Org.BouncyCastle.Crypto.Agreement;
using Org.BouncyCastle.Crypto.Parameters;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>Raw 32-byte X25519. .NET 8 has no X25519 type.</summary>
internal static class X25519
{
    public static byte[] GeneratePrivateKey()
    {
        var priv = new X25519PrivateKeyParameters(new Org.BouncyCastle.Security.SecureRandom());
        return priv.GetEncoded();
    }

    public static byte[] GetPublicKeyFromPrivateKey(byte[] privateKey)
    {
        var priv = new X25519PrivateKeyParameters(privateKey, 0);
        var pub = priv.GeneratePublicKey();
        return pub.GetEncoded();
    }

    public static void DeriveSecret(byte[] shared, byte[] privateKey, ReadOnlySpan<byte> peerPublic)
    {
        var priv = new X25519PrivateKeyParameters(privateKey, 0);
        var peer = new X25519PublicKeyParameters(peerPublic.ToArray(), 0);
        var agree = new X25519Agreement();
        agree.Init(priv);
        agree.CalculateAgreement(peer, shared, 0);
    }
}
