using System.Collections.Concurrent;

namespace Bobiverse.AircServiceNet.Irc;

/// <summary>One in-flight shell per operator nick (FR #2632 simplified).</summary>
public sealed class OperatorShellJobQueue
{
    private readonly ConcurrentDictionary<string, byte> _inflight = new(StringComparer.OrdinalIgnoreCase);
    private readonly Func<string, string, Task> _onReply;
    private readonly AircServiceLog? _log;
    private readonly string? _workingDirectory;

    public OperatorShellJobQueue(
        Func<string, string, Task> onReply,
        AircServiceLog? log = null,
        string? workingDirectory = null)
    {
        _onReply = onReply;
        _log = log;
        _workingDirectory = workingDirectory;
    }

    public bool TryStart(string nick, string sanitized)
    {
        var key = (nick ?? "").Trim();
        if (string.IsNullOrEmpty(key))
        {
            return false;
        }

        if (!OperatorShell.TryParse(sanitized, out var jobId, out var request, out var error))
        {
            return false;
        }

        if (!string.IsNullOrEmpty(error))
        {
            _ = _onReply(key, OperatorShell.FormatParseErrorReply(jobId, error));
            return true;
        }

        if (request is null)
        {
            return false;
        }

        if (!_inflight.TryAdd(key, 0))
        {
            var busyId = request.JobId;
            var busy =
                $"err id={busyId} seq=1 busy: prior shell still emitting\r\nDONE id={busyId} exit=1";
            _ = _onReply(key, busy);
            return true;
        }

        _ = Task.Run(async () =>
        {
            try
            {
                _log?.Info($"shell-start nick={key} job={request.JobId} kind={request.Kind}");
                var outcome = await OperatorShell.RunAsync(request, _workingDirectory);
                var reply = OperatorShell.FormatReply(outcome);
                await _onReply(key, reply);
                _log?.Info($"shell-done nick={key} job={request.JobId} exit={outcome.ExitCode}");
            }
            catch (Exception ex)
            {
                _log?.Info($"shell-fail nick={key} job={request.JobId} err={ex.Message}");
                var fail =
                    $"err id={request.JobId} seq=1 shell internal error\r\nDONE id={request.JobId} exit=1";
                await _onReply(key, fail);
            }
            finally
            {
                _inflight.TryRemove(key, out _);
            }
        });

        return true;
    }
}