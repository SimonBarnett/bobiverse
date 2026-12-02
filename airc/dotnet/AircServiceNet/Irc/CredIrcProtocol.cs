using System.Collections.Concurrent;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>FR #5812 / #11808: CRED persist via=irc + CRED-SEAL on airc-service-net.</summary>
public sealed class CredIrcProtocol
{
    public const string Alg = "x25519-chacha20poly1305";
    private const double DefaultTtlSeconds = 90;
    private static readonly Regex TokenRe = new("^[0-9a-f]{16,64}$", RegexOptions.Compiled | RegexOptions.IgnoreCase);

    private readonly ConcurrentDictionary<string, IrcCredSession> _sessions = new(StringComparer.OrdinalIgnoreCase);
    private readonly Func<string, string, string, string>? _credWriter;

    public CredIrcProtocol(Func<string, string, string, string>? credWriter = null)
    {
        _credWriter = credWriter;
    }

    private sealed class IrcCredSession
    {
        public string Token { get; init; } = "";
        public string Target { get; init; } = "";
        public string Nick { get; init; } = "";
        public string JobId { get; init; } = "";
        public long ExpUnix { get; init; }
        public DateTime ExpMono { get; init; }
        public byte[] PrivateKey { get; init; } = [];
        public string PubB64 { get; init; } = "";
        public Dictionary<int, byte[]> Chunks { get; } = new();
        public int? Total { get; set; }
        public bool Used { get; set; }
    }

    public string? TryBuildReply(string sanitized, string nick, string? installHome)
    {
        if (CredCommand.TryParseSeal(sanitized, out var seal) && seal is not null)
        {
            return HandleSeal(seal, nick, installHome);
        }

        if (CredCommand.TryParsePersist(sanitized, out var cmd) && cmd is not null)
        {
            return HandlePersist(cmd, nick, installHome);
        }

        return null;
    }

    private string HandlePersist(CredPersistCommand cmd, string nick, string? installHome)
    {
        var qid = OperatorJobId.EnsureJobId(cmd.JobId);
        if (!cmd.Persist)
        {
            return FormatFail(qid, "usage cred-persist-needs-target");
        }

        if (string.IsNullOrWhiteSpace(cmd.Target))
        {
            return FormatFail(qid, "usage cred-persist-needs-target");
        }

        if (!string.Equals(cmd.Via, "irc", StringComparison.OrdinalIgnoreCase))
        {
            return FormatFail(qid, "usage cred-persist-via-https-dcc-or-irc");
        }

        var allowlisted = PriorityAllowlist.CredentialTargets(installHome);
        if (!allowlisted.Contains(cmd.Target))
        {
            return FormatFail(qid, "cred-target-not-allowlisted");
        }

        PurgeExpired();
        var priv = X25519.GeneratePrivateKey();
        var pub = X25519.GetPublicKeyFromPrivateKey(priv);
        var token = Convert.ToHexString(RandomNumberGenerator.GetBytes(16)).ToLowerInvariant();
        var expUnix = DateTimeOffset.UtcNow.ToUnixTimeSeconds() + (long)DefaultTtlSeconds;
        var session = new IrcCredSession
        {
            Token = token,
            Target = cmd.Target,
            Nick = (nick ?? "").Trim().ToLowerInvariant(),
            JobId = qid,
            ExpUnix = expUnix,
            ExpMono = DateTime.UtcNow.AddSeconds(DefaultTtlSeconds),
            PrivateKey = priv,
            PubB64 = Base64Url(pub),
        };
        _sessions[token] = session;
        return FormatHello(qid, session);
    }

    private string HandleSeal(CredSealCommand cmd, string nick, string? installHome)
    {
        var qid = OperatorJobId.EnsureJobId(cmd.JobId);
        var tok = (cmd.Token ?? "").Trim().ToLowerInvariant();
        if (string.IsNullOrEmpty(tok) || !TokenRe.IsMatch(tok))
        {
            return FormatFail(qid, "cred-bad-payload");
        }

        PurgeExpired();
        if (!_sessions.TryGetValue(tok, out var session) || session is null)
        {
            return FormatFail(qid, "cred-expired");
        }

        if (session.Used)
        {
            return FormatFail(qid, "cred-replay");
        }

        if (!string.Equals((nick ?? "").Trim(), session.Nick, StringComparison.OrdinalIgnoreCase))
        {
            return FormatFail(qid, "cred-rejected-auth");
        }

        if (DateTime.UtcNow > session.ExpMono
            || DateTimeOffset.UtcNow.ToUnixTimeSeconds() > session.ExpUnix)
        {
            _sessions.TryRemove(tok, out _);
            return FormatFail(qid, "cred-expired");
        }

        if (!TryParseSeq(cmd.Seq, out var n, out var total))
        {
            return FormatFail(qid, "cred-bad-payload");
        }

        byte[] piece;
        try
        {
            piece = Base64UrlDecode(cmd.Ct);
        }
        catch
        {
            return FormatFail(qid, "cred-bad-payload");
        }

        if (session.Total is null)
        {
            session.Total = total;
        }
        else if (session.Total != total)
        {
            return FormatFail(qid, "cred-bad-payload");
        }

        if (session.Chunks.ContainsKey(n))
        {
            return FormatFail(qid, "cred-replay");
        }

        session.Chunks[n] = piece;
        if (session.Chunks.Count < total)
        {
            return FormatChunkOk(qid, session.Chunks.Count, total);
        }

        var persist = TryDecryptAndPersist(session, tok, installHome);
        return persist;
    }

    private string TryDecryptAndPersist(IrcCredSession session, string tok, string? installHome)
    {
        var qid = session.JobId;
        var total = session.Total ?? 0;
        try
        {
            var blob = new List<byte>();
            for (var i = 1; i <= total; i++)
            {
                if (!session.Chunks.TryGetValue(i, out var chunk))
                {
                    _sessions.TryRemove(tok, out _);
                    return FormatFail(qid, "cred-bad-payload");
                }

                blob.AddRange(chunk);
            }

            var buf = blob.ToArray();
            if (buf.Length < 32 + 12 + 16)
            {
                _sessions.TryRemove(tok, out _);
                return FormatFail(qid, "cred-bad-payload");
            }

            var ephPub = buf.AsSpan(0, 32);
            var nonce = buf.AsSpan(32, 12);
            var ct = buf.AsSpan(44);
            var shared = new byte[32];
            X25519.DeriveSecret(shared, session.PrivateKey, ephPub);
            var key = DeriveAeadKey(shared, session.Token, session.Target, session.ExpUnix);
            var aad = Encoding.UTF8.GetBytes($"{session.Token}|{session.Target}|{session.ExpUnix}|{Alg}");
            var plain = AeadDecrypt(key, nonce, ct, aad);
            using var doc = JsonDocument.Parse(plain);
            var user = (doc.RootElement.TryGetProperty("username", out var u) ? u.GetString()
                : doc.RootElement.TryGetProperty("user", out var u2) ? u2.GetString() : "") ?? "";
            var pw = (doc.RootElement.TryGetProperty("password", out var p) ? p.GetString()
                : doc.RootElement.TryGetProperty("pass", out var p2) ? p2.GetString() : "") ?? "";
            user = user.Trim();
            if (string.IsNullOrEmpty(user) || string.IsNullOrEmpty(pw))
            {
                _sessions.TryRemove(tok, out _);
                return FormatFail(qid, "cred-bad-payload");
            }

            var allowlisted = PriorityAllowlist.CredentialTargets(installHome);
            if (!allowlisted.Contains(session.Target))
            {
                _sessions.TryRemove(tok, out _);
                return FormatFail(qid, "cred-target-not-allowlisted");
            }

            var writer = _credWriter ?? CredManNative.WriteGeneric;
            string written;
            try
            {
                written = writer(session.Target, user, pw);
            }
            catch (Exception ex)
            {
                _sessions.TryRemove(tok, out _);
                var reason = SanitizeReason(ex.Message);
                return FormatFail(qid, $"cred-write-failed:{reason}");
            }

            session.Used = true;
            _sessions.TryRemove(tok, out _);
            return FormatPersisted(qid, written, user);
        }
        catch
        {
            _sessions.TryRemove(tok, out _);
            return FormatFail(qid, "cred-bad-payload");
        }
    }

    /// <summary>Test helper: encrypt credentials for a live HELLO session.</summary>
    internal static byte[] SealSingleChunkForTest(IrcCredSessionFields hello, string username, string password)
    {
        var eph = X25519.GeneratePrivateKey();
        var ephPub = X25519.GetPublicKeyFromPrivateKey(eph);
        var peerPub = Base64UrlDecode(hello.PubB64);
        var shared = new byte[32];
        X25519.DeriveSecret(shared, eph, peerPub);
        var key = DeriveAeadKey(shared, hello.Token, hello.Target, hello.ExpUnix);
        var aad = Encoding.UTF8.GetBytes($"{hello.Token}|{hello.Target}|{hello.ExpUnix}|{Alg}");
        var plain = JsonSerializer.SerializeToUtf8Bytes(
            new Dictionary<string, string> { ["username"] = username, ["password"] = password });
        var nonce = RandomNumberGenerator.GetBytes(12);
        var ct = AeadEncrypt(key, nonce, plain, aad);
        var blob = new byte[ephPub.Length + nonce.Length + ct.Length];
        ephPub.CopyTo(blob, 0);
        nonce.CopyTo(blob, ephPub.Length);
        ct.CopyTo(blob, ephPub.Length + nonce.Length);
        return blob;
    }

    internal IrcCredSessionFields? GetSessionPublicFields(string token)
    {
        if (!_sessions.TryGetValue(token, out var s))
        {
            return null;
        }

        return new IrcCredSessionFields
        {
            Token = s.Token,
            PubB64 = s.PubB64,
            ExpUnix = s.ExpUnix,
            Target = s.Target,
        };
    }

    private void PurgeExpired()
    {
        var now = DateTime.UtcNow;
        foreach (var kv in _sessions)
        {
            if (kv.Value.Used || kv.Value.ExpMono <= now)
            {
                _sessions.TryRemove(kv.Key, out _);
            }
        }
    }

    private static byte[] DeriveAeadKey(ReadOnlySpan<byte> shared, string token, string target, long expUnix)
    {
        var info = Encoding.UTF8.GetBytes($"bobiverse-cred-irc|v1|{token}|{target}|{expUnix}");
        var salt = Encoding.UTF8.GetBytes("bobiverse-cred-irc-v1");
        return HKDF.DeriveKey(HashAlgorithmName.SHA256, shared.ToArray(), 32, salt, info);
    }

    private static byte[] AeadEncrypt(byte[] key, ReadOnlySpan<byte> nonce, ReadOnlySpan<byte> plain, ReadOnlySpan<byte> aad)
    {
        var ct = new byte[plain.Length];
        var tag = new byte[16];
        using var aead = new ChaCha20Poly1305(key);
        aead.Encrypt(nonce.ToArray(), plain.ToArray(), ct, tag, aad.ToArray());
        var both = new byte[ct.Length + tag.Length];
        ct.CopyTo(both, 0);
        tag.CopyTo(both, ct.Length);
        return both;
    }

    private static byte[] AeadDecrypt(byte[] key, ReadOnlySpan<byte> nonce, ReadOnlySpan<byte> ctAndTag, ReadOnlySpan<byte> aad)
    {
        if (ctAndTag.Length < 16)
        {
            throw new CryptographicException("aead short");
        }

        var ct = ctAndTag[..^16];
        var tag = ctAndTag[^16..];
        var plain = new byte[ct.Length];
        using var aead = new ChaCha20Poly1305(key);
        aead.Decrypt(nonce.ToArray(), ct.ToArray(), tag.ToArray(), plain, aad.ToArray());
        return plain;
    }

    private static bool TryParseSeq(string seq, out int n, out int total)
    {
        n = 0;
        total = 0;
        var raw = (seq ?? "").Trim();
        var slash = raw.IndexOf('/');
        if (slash < 0)
        {
            return false;
        }

        if (!int.TryParse(raw[..slash], out n) || !int.TryParse(raw[(slash + 1)..], out total))
        {
            return false;
        }

        return n >= 1 && total >= 1 && n <= total;
    }

    private static string FormatHello(string qid, IrcCredSession session)
    {
        var fields =
            $"CRED-HELLO token={session.Token} pub={session.PubB64} exp={session.ExpUnix} alg={Alg} target={session.Target}";
        return $"out id={qid} seq=1 {fields}\r\nDONE id={qid} exit=0 cred-hello";
    }

    private static string FormatChunkOk(string qid, int have, int total) =>
        $"out id={qid} seq=1 CRED chunk-ok have={have} total={total}\r\nDONE id={qid} exit=0 cred-chunk-ok";

    private static string FormatPersisted(string qid, string target, string account)
    {
        var done = $"DONE id={qid} exit=0 cred-persisted target={target} account={account}";
        return $"out id={qid} seq=1 CRED persisted target={target}\r\n{done}";
    }

    private static string FormatFail(string qid, string code) =>
        $"err id={qid} seq=1 {code}\r\nDONE id={qid} exit=1 {code}";

    private static string SanitizeReason(string? reason)
    {
        var s = Regex.Replace(reason ?? "cred-failed", @"[^a-zA-Z0-9._:-]+", "-");
        return s.Length > 60 ? s[..60] : s;
    }

    private static string Base64Url(ReadOnlySpan<byte> data)
    {
        return Convert.ToBase64String(data).TrimEnd('=').Replace('+', '-').Replace('/', '_');
    }

    private static byte[] Base64UrlDecode(string text)
    {
        var raw = (text ?? "").Trim();
        var pad = new string('=', (4 - raw.Length % 4) % 4);
        var b64 = raw.Replace('-', '+').Replace('_', '/') + pad;
        return Convert.FromBase64String(b64);
    }
}

public sealed class IrcCredSessionFields
{
    public string Token { get; init; } = "";
    public string PubB64 { get; init; } = "";
    public long ExpUnix { get; init; }
    public string Target { get; init; } = "";
}