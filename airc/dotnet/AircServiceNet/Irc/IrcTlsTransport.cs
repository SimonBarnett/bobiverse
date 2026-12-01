using System.Net.Security;
using System.Net.Sockets;
using System.Security.Cryptography.X509Certificates;

namespace Bobiverse.AircServiceNet.Irc;

public sealed class IrcTlsTransport : IIrcTransport
{
    public IrcTransportKind Kind => IrcTransportKind.Tls;

    private readonly IrcLineCodec _codec = new();
    private TcpClient? _tcp;
    private SslStream? _ssl;
    private volatile bool _connected;
    private readonly byte[] _readBuf = new byte[4096];
    private RemoteCertificateValidationCallback? _testValidator;

    public bool IsConnected => _connected;

    public IrcTlsTransport()
    {
    }

    internal IrcTlsTransport(RemoteCertificateValidationCallback? testValidator)
    {
        _testValidator = testValidator;
    }

    public async Task ConnectAsync(
        IrcTransportTarget target,
        TimeSpan connectTimeout,
        TimeSpan tlsTimeout,
        bool tlsInsecure,
        CancellationToken ct)
    {
        if (target.Kind != IrcTransportKind.Tls)
        {
            throw new ArgumentException("tls transport required", nameof(target));
        }

        _connected = false;
        try
        {
            var host = target.HostOrUrl;
            var port = target.Port;
            _tcp = new TcpClient();
            using var connectCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            connectCts.CancelAfter(connectTimeout);
            await _tcp.ConnectAsync(host, port, connectCts.Token).ConfigureAwait(false);

            var net = _tcp.GetStream();
            _ssl = new SslStream(net, leaveInnerStreamOpen: false);

            var opts = new SslClientAuthenticationOptions
            {
                TargetHost = host,
                EnabledSslProtocols = System.Security.Authentication.SslProtocols.Tls12
                    | System.Security.Authentication.SslProtocols.Tls13,
            };

            using var tlsCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            tlsCts.CancelAfter(tlsTimeout);

            if (_testValidator is not null)
            {
                await _ssl.AuthenticateAsClientAsync(
                    new SslClientAuthenticationOptions
                    {
                        TargetHost = host,
                        RemoteCertificateValidationCallback = _testValidator,
                    },
                    tlsCts.Token).ConfigureAwait(false);
            }
            else if (tlsInsecure)
            {
                await _ssl.AuthenticateAsClientAsync(
                    new SslClientAuthenticationOptions
                    {
                        TargetHost = host,
                        RemoteCertificateValidationCallback = static (_, _, _, _) => true,
                    },
                    tlsCts.Token).ConfigureAwait(false);
            }
            else
            {
                await _ssl.AuthenticateAsClientAsync(opts, tlsCts.Token).ConfigureAwait(false);
            }

            _connected = true;
        }
        catch
        {
            await DisposeAsync().ConfigureAwait(false);
            throw;
        }
    }

    public Task WriteLineAsync(string line, CancellationToken ct)
    {
        if (!_connected || _ssl is null)
        {
            return Task.CompletedTask;
        }

        return WriteLineCoreAsync(line, ct);
    }

    private async Task WriteLineCoreAsync(string line, CancellationToken ct)
    {
        if (!_connected || _ssl is null)
        {
            return;
        }

        var bytes = IrcLineCodec.EncodeOutgoing(line);
        await _ssl.WriteAsync(bytes, ct).ConfigureAwait(false);
        await _ssl.FlushAsync(ct).ConfigureAwait(false);
    }

    public async Task<(IrcReadResult Result, string? Line)> ReadLineAsync(TimeSpan timeout, CancellationToken ct)
    {
        if (_ssl is null)
        {
            return (IrcReadResult.Error, null);
        }

        var deadline = DateTime.UtcNow + timeout;
        while (DateTime.UtcNow < deadline)
        {
            ct.ThrowIfCancellationRequested();
            if (_codec.TryReadLine(out var line))
            {
                return (IrcReadResult.Line, line);
            }

            using var readCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            readCts.CancelAfter(deadline - DateTime.UtcNow);
            try
            {
                var n = await _ssl.ReadAsync(_readBuf, readCts.Token).ConfigureAwait(false);
                if (n == 0)
                {
                    return (IrcReadResult.Eof, null);
                }

                _codec.AppendBytes(_readBuf.AsSpan(0, n));
            }
            catch (OperationCanceledException) when (!ct.IsCancellationRequested)
            {
                continue;
            }
            catch (IOException)
            {
                return (IrcReadResult.Error, null);
            }
        }

        return (IrcReadResult.Timeout, null);
    }

    public async ValueTask DisposeAsync()
    {
        _connected = false;
        if (_ssl is not null)
        {
            await _ssl.DisposeAsync().ConfigureAwait(false);
            _ssl = null;
        }

        _tcp?.Dispose();
        _tcp = null;
    }
}