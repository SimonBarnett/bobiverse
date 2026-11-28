// FR #9802: named pre-TUI steps with stdout spinner until Stop(); FR #9806 calls Stop() before spawn.
namespace Bobiverse.WorkerNet;

internal sealed class StartupProgress : IDisposable
{
    private static readonly char[] SpinnerFrames = { '|', '/', '-', '\\' };

    private readonly TextWriter _out;
    private readonly bool _enabled;
    private readonly Func<long> _nowMs;
    private readonly Timer? _timer;
    private string _step = string.Empty;
    private long _startMs;
    private int _frame;
    private bool _active;
    private bool _stopped;

    internal StartupProgress(TextWriter? writer = null)
        : this(writer, nowMs: null, startTimer: true)
    {
    }

    /// <summary>Test hook: inject clock and optionally disable the background timer.</summary>
    internal StartupProgress(TextWriter? writer, Func<long>? nowMs, bool startTimer)
    {
        _out = writer ?? Console.Out;
        _nowMs = nowMs ?? (() => Environment.TickCount64);
        var opt = Environment.GetEnvironmentVariable("BOB_WORKER_STARTUP_PROGRESS");
        _enabled = !string.Equals(opt, "0", StringComparison.Ordinal);
        if (_enabled && startTimer)
        {
            _timer = new Timer(_ => Tick(), null, 80, 80);
        }
    }

    internal bool IsActive => _active && !_stopped;

    internal void Start(string step)
    {
        if (!_enabled || _stopped)
        {
            return;
        }

        _step = step;
        _startMs = _nowMs();
        _frame = 0;
        _active = true;
        Tick();
    }

    /// <summary>Advance one spinner frame (timer callback or unit tests).</summary>
    internal void Tick()
    {
        if (!_enabled || _stopped || !_active || string.IsNullOrEmpty(_step))
        {
            return;
        }

        var ch = SpinnerFrames[_frame % SpinnerFrames.Length];
        _frame++;
        _out.Write("\rstartup-step " + _step + " ... " + ch);
        _out.Flush();
    }

    /// <summary>Clear the spinner line and log duration_ms= before spawn owns the console.</summary>
    internal void Stop()
    {
        if (_stopped)
        {
            return;
        }

        _stopped = true;
        _timer?.Change(Timeout.Infinite, Timeout.Infinite);
        if (_active && _enabled)
        {
            var elapsed = Math.Max(0, _nowMs() - _startMs);
            _out.Write("\r" + new string(' ', 80) + "\r");
            _out.Flush();
            _out.WriteLine($"startup-step {_step} duration_ms={elapsed}");
            _out.Flush();
        }

        _active = false;
    }

    public void Dispose() => Stop();
}