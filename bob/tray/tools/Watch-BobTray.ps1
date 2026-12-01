# Hidden Bob Fleet tray watcher + system tray icon. Flashes on ACTION_REQUIRED.
# Title is Bob Fleet. Primary bar is weekly remaining (CLI billing log).
# Job list: every registered fleet machine (bundled registry + local store +
# read-only filesystem peer peek). Fail closed: unreachable / lastSeen stale.
# No WinRM. See docs/bob-fleet-peer-peek.md.
# GOOD UI: dark TipForm on left-click / Status only. No hover events
# (no MouseMove, no iconProbe). Card stays parked until X (no hideTip).
# Restart watcher kills Watch-Bobiverse + bobiverse irc_agent, starts
# _Watch-Bobiverse-<id>, then relaunches this tray. BAD: native
# NotifyIcon.Text white chip - Clear-BobNativeTip always.
# Exactly one TipForm; never Form.Show after ShowParkedAt.
# Empty fuel: explicit Agents choices refuse; Plan may prompt for session XAI_API_KEY or CURSOR_API_KEY
# (child process env only; never persist User/Machine env or auth.json).
# Agents (submenu) / Plan (top-level click). Agents lists Automatic, Grok, Cursor, OpenCode.
# Every click = a NEW agent (never resume/continue/attach). Automatic is Grok then Cursor then OpenCode.
# An explicit row passes --agent and never starts a different agent.
# Engine mode (bob-tray.exe owns the icon) must not call --list-agents while this script is starting.
# Replaces the blank Interactive PowerShell window.
# Not a Windows service. Requires powershell.exe -STA.
# FR #5052: MUST_REPORT = timer/webhook/heartbeat/IRC-post failures (Invoke-BobMustReportFailure).
# BEST_EFFORT empty catch { } stays for Dispose/Hide/Parse/ToInt/timer Stop-Start/CIM list.
[CmdletBinding()]
param(
    # CAST IRON (Simon 2026-09-27): cursor + xAI usage POST to digest webhook every 30s.
    [int]$PollSec = 60,
    [int]$StallSec = 600,
    [int]$HeartbeatStaleSec = 90,
    [string]$RepoRoot
)

$ErrorActionPreference = 'Continue'
if (-not $RepoRoot) { $RepoRoot = Split-Path $PSScriptRoot -Parent }
$RepoRoot = [IO.Path]::GetFullPath($RepoRoot)
$psd1 = Join-Path $RepoRoot 'src\BobBridge.psd1'
if (-not (Test-Path $psd1)) { throw "missing $psd1" }

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
# CatchException before any Control. Otherwise a recycle Stop-Process mid-Timer tick
# surfaces PipelineStoppedException as the Windows Forms JIT dialog.
try {
    [System.Windows.Forms.Application]::SetUnhandledExceptionMode([System.Windows.Forms.UnhandledExceptionMode]::CatchException)
}
catch { }
Add-Type -Name Native -Namespace BobTray -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
[DllImport("kernel32.dll")] public static extern IntPtr GetConsoleWindow();
'@
$hwnd = [BobTray.Native]::GetConsoleWindow()
if ($hwnd -ne [IntPtr]::Zero) { [void][BobTray.Native]::ShowWindow($hwnd, 0) }

# ThreadException / UnhandledException handlers (mode already set above when possible).
try {
    [System.Windows.Forms.Application]::add_ThreadException({
            param($sender, $e)
            $ex = $e.Exception
            if ($ex -is [System.Management.Automation.PipelineStoppedException]) { return }
            if ($ex -and $ex.GetType().FullName -eq 'System.Management.Automation.PipelineStoppedException') { return }
            try { Write-TrayLog ('ThreadException: ' + $ex.Message) } catch { }
            try {
                if (Get-Command Report-BobDeterministicException -ErrorAction SilentlyContinue) {
                    Report-BobDeterministicException -Site 'Watch-BobTray.ThreadException' -Exception $ex -ScriptPath $PSCommandPath | Out-Null
                }
            }
            catch { }
        })
    [AppDomain]::CurrentDomain.add_UnhandledException({
            param($sender, $e)
            $obj = $e.ExceptionObject
            if ($obj -is [System.Management.Automation.PipelineStoppedException]) { return }
            try { Write-TrayLog ('UnhandledException: ' + $obj) } catch { }
            try {
                if (Get-Command Report-BobDeterministicException -ErrorAction SilentlyContinue) {
                    Report-BobDeterministicException -Site 'Watch-BobTray.UnhandledException' -Exception $obj -ScriptPath $PSCommandPath | Out-Null
                }
            }
            catch { }
        })
}
catch { }

if (-not ('BobTrayUi.TipForm' -as [type])) {
    $refs = @(
        [System.Windows.Forms.Form].Assembly.Location,
        [System.Drawing.Point].Assembly.Location
    )
    Add-Type -ReferencedAssemblies $refs -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace BobTrayUi {
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT {
        public int Left;
        public int Top;
        public int Right;
        public int Bottom;
    }
    [StructLayout(LayoutKind.Sequential)]
    public struct NOTIFYICONIDENTIFIER {
        public uint cbSize;
        public IntPtr hWnd;
        public uint uID;
        public Guid guidItem;
    }
    public class IconRect {
        public int X;
        public int Y;
        public int Width;
        public int Height;
        public string Source;
        public bool Ok;
    }
    public static class Shell {
        [DllImport("shell32.dll")]
        public static extern int Shell_NotifyIconGetRect(ref NOTIFYICONIDENTIFIER identifier, out RECT iconLocation);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern IntPtr FindWindow(string lpClassName, string lpWindowName);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern IntPtr FindWindowEx(IntPtr hwndParent, IntPtr hwndChildAfter, string lpszClass, string lpszWindow);
        [DllImport("user32.dll")]
        public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);
        [DllImport("user32.dll")]
        public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
        [DllImport("user32.dll")]
        public static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);
        public const int WM_SETREDRAW = 0x000B;
        public static void SetRedraw(IntPtr hwnd, bool enable) {
            if (hwnd == IntPtr.Zero) return;
            SendMessage(hwnd, WM_SETREDRAW, enable ? new IntPtr(1) : IntPtr.Zero, IntPtr.Zero);
        }
        [DllImport("user32.dll", SetLastError = true)]
        public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);
        public static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);
        public const int SW_SHOWNOACTIVATE = 4;
        public const int SW_SHOWNA = 8;
        public const uint NIM_MODIFY = 1;
        public const uint NIF_TIP = 0x00000004;
        [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
        public static extern bool Shell_NotifyIcon(uint dwMessage, ref NOTIFYICONDATA lpdata);
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        public struct NOTIFYICONDATA {
            public int cbSize;
            public IntPtr hWnd;
            public uint uID;
            public uint uFlags;
            public uint uCallbackMessage;
            public IntPtr hIcon;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
            public string szTip;
        }
        public static void ClearNotifyTip(IntPtr hWnd, uint uID) {
            NOTIFYICONDATA d = new NOTIFYICONDATA();
            d.cbSize = Marshal.SizeOf(typeof(NOTIFYICONDATA));
            d.hWnd = hWnd;
            d.uID = uID;
            d.uFlags = NIF_TIP;
            d.szTip = "";
            Shell_NotifyIcon(NIM_MODIFY, ref d);
        }
        public const int TTM_POP = 0x041C;
        public const int SW_HIDE = 0;
        public static void HideTooltipWindows() {
            IntPtr h = IntPtr.Zero;
            for (int i = 0; i < 16; i++) {
                h = FindWindowEx(IntPtr.Zero, h, "tooltips_class32", null);
                if (h == IntPtr.Zero) break;
                SendMessage(h, TTM_POP, IntPtr.Zero, IntPtr.Zero);
                ShowWindow(h, SW_HIDE);
            }
        }
        public const uint SWP_NOSIZE = 0x0001;
        public const uint SWP_NOMOVE = 0x0002;
        public const uint SWP_NOACTIVATE = 0x0010;
        public const uint SWP_SHOWWINDOW = 0x0040;
        public const uint SWP_HIDEWINDOW = 0x0080;

        public static bool TryGetNotifyIconRect(IntPtr hWnd, uint uID, out RECT rect) {
            rect = new RECT();
            if (hWnd == IntPtr.Zero) return false;
            NOTIFYICONIDENTIFIER nid = new NOTIFYICONIDENTIFIER();
            nid.cbSize = (uint)Marshal.SizeOf(typeof(NOTIFYICONIDENTIFIER));
            nid.hWnd = hWnd;
            nid.uID = uID;
            nid.guidItem = Guid.Empty;
            int hr = Shell_NotifyIconGetRect(ref nid, out rect);
            return hr == 0 && (rect.Right - rect.Left) > 0 && (rect.Bottom - rect.Top) > 0;
        }

        public static bool TryGetTrayNotifyRect(out RECT rect) {
            rect = new RECT();
            IntPtr tray = FindWindow("Shell_TrayWnd", null);
            if (tray == IntPtr.Zero) return false;
            IntPtr area = FindWindowEx(tray, IntPtr.Zero, "TrayNotifyWnd", null);
            IntPtr target = area != IntPtr.Zero ? area : tray;
            return GetWindowRect(target, out rect) && (rect.Right - rect.Left) > 0;
        }

        public static IconRect QueryNotifyIconRect(IntPtr hWnd, uint uID) {
            IconRect r = new IconRect();
            RECT rect;
            if (TryGetNotifyIconRect(hWnd, uID, out rect)) {
                r.Ok = true;
                r.Source = "icon";
                r.X = rect.Left;
                r.Y = rect.Top;
                r.Width = rect.Right - rect.Left;
                r.Height = rect.Bottom - rect.Top;
                return r;
            }
            if (TryGetTrayNotifyRect(out rect)) {
                r.Ok = true;
                r.Source = "tray";
                r.X = rect.Left;
                r.Y = rect.Top;
                r.Width = rect.Right - rect.Left;
                r.Height = rect.Bottom - rect.Top;
                return r;
            }
            r.Ok = false;
            r.Source = "";
            return r;
        }
    }
    public class TipForm : Form {
        static TipForm _live;
        public static TipForm Live { get { return _live; } }
        public static int LiveCount {
            get { return (_live != null && !_live.IsDisposed) ? 1 : 0; }
        }
        public TipForm() {
            if (_live != null && !_live.IsDisposed && !object.ReferenceEquals(_live, this)) {
                try { _live.TryHide(); } catch { }
                try { _live.Dispose(); } catch { }
            }
            _live = this;
            this.DoubleBuffered = true;
            this.SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint, true);
            this.UpdateStyles();
        }
        protected override void Dispose(bool disposing) {
            if (object.ReferenceEquals(_live, this)) _live = null;
            base.Dispose(disposing);
        }
        public bool IsUsable {
            get { return !this.IsDisposed; }
        }
        protected override bool ShowWithoutActivation { get { return true; } }
        protected override CreateParams CreateParams {
            get {
                CreateParams cp = base.CreateParams;
                cp.ExStyle |= 0x08000000; // WS_EX_NOACTIVATE
                cp.ExStyle |= 0x00000080; // WS_EX_TOOLWINDOW
                cp.ExStyle |= 0x00000008; // WS_EX_TOPMOST
                return cp;
            }
        }
        public bool TryHide() {
            if (this.IsDisposed) return true;
            try {
                if (this.IsHandleCreated) {
                    Shell.SetWindowPos(
                        this.Handle,
                        IntPtr.Zero,
                        0, 0, 0, 0,
                        Shell.SWP_NOSIZE | Shell.SWP_NOMOVE | Shell.SWP_NOACTIVATE | Shell.SWP_HIDEWINDOW);
                }
                if (this.Visible) this.Hide();
                return this.IsDisposed || !this.Visible;
            } catch (ObjectDisposedException) {
                return true;
            }
        }
        public bool ShowParkedAt(int x, int y) {
            if (this.IsDisposed) return false;
            try {
                this.Left = x;
                this.Top = y;
                if (!this.IsHandleCreated) this.CreateHandle();
                if (this.IsDisposed) return false;
                bool pos = Shell.SetWindowPos(
                    this.Handle,
                    Shell.HWND_TOPMOST,
                    x,
                    y,
                    this.Width,
                    this.Height,
                    Shell.SWP_NOACTIVATE | Shell.SWP_SHOWWINDOW);
                if (this.IsDisposed) return false;
                // Visible bookkeeping only. Do not call Form.Show() - that is a second dialog.
                if (!this.Visible) this.Visible = true;
                if (!this.Visible && !this.IsDisposed) {
                    Shell.ShowWindow(this.Handle, Shell.SW_SHOWNA);
                    if (!this.IsDisposed) this.Visible = true;
                }
                if (!this.Visible && !this.IsDisposed) {
                    Shell.ShowWindow(this.Handle, Shell.SW_SHOWNOACTIVATE);
                    if (!this.IsDisposed) this.Visible = true;
                }
                return !this.IsDisposed && this.Visible && pos;
            } catch (ObjectDisposedException) {
                return false;
            }
        }
    }
}
'@
}

Remove-Module BobBridge -ErrorAction SilentlyContinue
Import-Module $psd1 -Force

$watchJobs = Join-Path $RepoRoot 'tools\Watch-BobJobs.ps1'
$watchBobiverse = Join-Path $RepoRoot 'tools\Watch-Bobiverse.ps1'
$logDir = Join-Path $env:USERPROFILE '.grok\long-running-background-tasks'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir 'watch_bob_tray.log'

function Write-TrayLog([string]$m) {
    Add-Content -Path $logPath -Value ('{0:o} {1}' -f [datetime]::UtcNow, $m) -ErrorAction SilentlyContinue
}

# t794u/t797u/t798u helpers: Exit ordering + detached service stop/restart, and the install inventory for the About dialog.
foreach ($helper in @('BobTrayLifecycle.ps1', 'BobTrayObserveSeats.ps1', 'Get-BobInstallInfo.ps1', 'BobTrayClickedSeats.ps1', 'BobTrayStartWorker.ps1', 'BobTrayRecycleSeat.ps1', 'BobTrayDialogs.ps1', 'BobTrayWarmStep.ps1')) {
    $helperPath = Join-Path $RepoRoot ('tools\' + $helper)
    if (Test-Path -LiteralPath $helperPath) { . $helperPath } else { Write-TrayLog ('missing helper ' + $helperPath) }
}
$script:trayServiceName = 'ircBob'
$script:trayExitReason = ''
$script:aboutForm = $null


function Invoke-BobTrayTimedTick {
    <#
      FR #4142: wrap a timer body; log when a tick exceeds WarnSec (default 2s).
      Used by the engine poll / startworker timers so a spinning UI thread is visible in watch_bob_tray.log.
    #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][scriptblock]$Body,
        [double]$WarnSec = 2.0
    )
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        & $Body
    }
    finally {
        $sw.Stop()
        if ($sw.Elapsed.TotalSeconds -ge [double]$WarnSec) {
            Write-TrayLog ('tick slow name={0} sec={1:n2}' -f $Name, $sw.Elapsed.TotalSeconds)
        }
    }
}

# --- FR #7579: engine cycle alive-first, step log, timed-out blocking steps ---
$script:BobTrayEngineStepTimeoutSec = 45
$script:BobTrayEngineCycleLogName = 'tray-engine-cycle.log'

function Get-BobTrayEngineCycleLogPath {
    param([string]$Root)
    $root = if ($Root) { $Root } else { $RepoRoot }
    $logDir = Join-Path $root 'logs'
    if (-not (Test-Path -LiteralPath $logDir)) {
        New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    }
    return (Join-Path $logDir $script:BobTrayEngineCycleLogName)
}

function Write-BobTrayEngineCycleLog {
    param(
        [Parameter(Mandatory)][string]$Message,
        [string]$Root
    )
    try {
        $clean = ([string]$Message).Replace([char]13, ' ').Replace([char]10, ' ')
        $line = '{0:o} {1}' -f [datetime]::UtcNow, $clean
        Add-Content -LiteralPath (Get-BobTrayEngineCycleLogPath -Root $Root) -Value $line -Encoding ascii -ErrorAction SilentlyContinue
    } catch { }
}

function Write-BobTrayEngineAliveStamp {
    param([string]$Dir)
    try {
        $d = if ($Dir) { [string]$Dir } else { [string]$script:startWorkerDir }
        if (-not $d) { return $false }
        if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
        Set-Content -LiteralPath (Join-Path $d 'engine.alive') -Value ('{0} pid={1}' -f [datetime]::UtcNow.ToString('o'), $PID) -Encoding ASCII
        return $true
    } catch { return $false }
}

function Write-BobTrayStartupWatchdogSeed {
    <#
      FR #7601: write engine.alive + tray-status.json before the first hover/digest fetch
      so HealEngine / Ensure-BobTrayRunning never see a silent startup hang as a dead engine.
    #>
    param(
        [string]$Dir,
        [string]$Root
    )
    $d = if ($Dir) { [string]$Dir } else { [string]$script:startWorkerDir }
    $r = if ($Root) { [string]$Root } else { [string]$RepoRoot }
    try {
        if (Get-Command Write-BobTrayAlive -ErrorAction SilentlyContinue -and $d) {
            [void](Write-BobTrayAlive -Dir $d)
        }
    } catch { }
    [void](Write-BobTrayEngineAliveStamp -Dir $d)
    try {
        if ($r -and (Get-Command Write-BobTrayStatusSnapshot -ErrorAction SilentlyContinue) -and (Get-Command New-BobTrayStatusModel -ErrorAction SilentlyContinue)) {
            $mid = [string]$env:BOB_MACHINE_ID
            $model = New-BobTrayStatusModel -Hover $null -AlertKind 'none' -Alerts @() -Version '' `
                -Machine $mid -Title 'starting' -Short 'starting' -Attention $false -AttentionSeq 0 -Pulse $false
            [void](Write-BobTrayStatusSnapshot -Root $r -Model $model)
        }
    } catch { }
    return $true
}

function Invoke-BobTrayEngineReportTimeout {
    param(
        [Parameter(Mandatory)][string]$StepName,
        [int]$TimeoutSec,
        [string]$Root
    )
    $msg = 'engine step timeout name={0} timeoutSec={1}' -f $StepName, $TimeoutSec
    try { Write-TrayLog $msg } catch { }
    Write-BobTrayEngineCycleLog -Root $Root -Message $msg
    # FR #7659: one intake per step name per process hour. The cycle log still records every timeout.
    if (-not $script:BobTrayEngineTimeoutReportedAt) {
        $script:BobTrayEngineTimeoutReportedAt = @{}
    }
    $prev = $script:BobTrayEngineTimeoutReportedAt[$StepName]
    if ($prev -and (([datetime]::UtcNow) - [datetime]$prev).TotalMinutes -lt 60) { return }
    $script:BobTrayEngineTimeoutReportedAt[$StepName] = [datetime]::UtcNow
    try {
        if (Get-Command Report-BobDeterministicException -ErrorAction SilentlyContinue) {
            $ex = New-Object System.TimeoutException $msg
            Report-BobDeterministicException -Site ('Watch-BobTray.engine-step.' + $StepName) -Exception $ex -ScriptPath $PSCommandPath | Out-Null
            return
        }
    } catch { }
    try {
        $hf = Join-Path $Root 'src\Private\Invoke-BobMustReportFailure.ps1'
        if (Test-Path -LiteralPath $hf) { . $hf }
        if (Get-Command Invoke-BobMustReportFailure -ErrorAction SilentlyContinue) {
            Invoke-BobMustReportFailure -Component 'tray' -Site ('Watch-BobTray.engine-step.' + $StepName) -Exception (New-Object System.TimeoutException $msg) | Out-Null
        }
    } catch { }
}

function Invoke-BobTrayEngineStep {
    <#
      FR #7579 / #7594: log step start/end; run Body with TimeoutSec. On timeout: log, report once, continue.
      Body runs in a background job so a hung CLI/network call cannot freeze the cycle forever.
      Returns @{ ok; timedOut; name; seconds; output } (FR #7594 captures Receive-Job output).
    #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][scriptblock]$Body,
        [int]$TimeoutSec = -1,
        [string]$Root,
        [object[]]$ArgumentList
    )
    $root = if ($Root) { $Root } else { $RepoRoot }
    if ($TimeoutSec -lt 0) { $TimeoutSec = [int]$script:BobTrayEngineStepTimeoutSec }
    if ($TimeoutSec -lt 1) { $TimeoutSec = 1 }
    Write-BobTrayEngineCycleLog -Root $root -Message ('step-start name={0}' -f $Name)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $job = $null
    $timedOut = $false
    $failed = $null
    $output = $null
    try {
        if ($null -ne $ArgumentList -and @($ArgumentList).Count -gt 0) {
            $job = Start-Job -ScriptBlock $Body -ArgumentList $ArgumentList
        } else {
            $job = Start-Job -ScriptBlock $Body
        }
        $ok = Wait-Job -Job $job -Timeout $TimeoutSec
        if (-not $ok) {
            $timedOut = $true
            try { Stop-Job -Job $job -ErrorAction SilentlyContinue } catch { }
        } else {
            # FR #7594: capture job output (e.g. stall-alerts list / jobs-watcher state).
            try { $output = Receive-Job -Job $job -ErrorAction Stop } catch { $failed = $_.Exception }
            if ($job.State -eq 'Failed' -and -not $failed) {
                try { $failed = $job.ChildJobs[0].JobStateInfo.Reason } catch { $failed = New-Object System.Exception 'job failed' }
            }
        }
    } catch {
        $failed = $_.Exception
    } finally {
        try { if ($job) { Remove-Job -Job $job -Force -ErrorAction SilentlyContinue } } catch { }
        $sw.Stop()
    }
    if ($timedOut) {
        Write-BobTrayEngineCycleLog -Root $root -Message ('step-timeout name={0} sec={1:n2} limit={2}' -f $Name, $sw.Elapsed.TotalSeconds, $TimeoutSec)
        Invoke-BobTrayEngineReportTimeout -StepName $Name -TimeoutSec $TimeoutSec -Root $root
        return @{ ok = $false; timedOut = $true; name = $Name; seconds = $sw.Elapsed.TotalSeconds; output = $null }
    }
    if ($failed) {
        Write-BobTrayEngineCycleLog -Root $root -Message ('step-error name={0} sec={1:n2} err={2}' -f $Name, $sw.Elapsed.TotalSeconds, $failed.Message)
        try {
            if (Get-Command Report-BobDeterministicException -ErrorAction SilentlyContinue) {
                Report-BobDeterministicException -Site ('Watch-BobTray.engine-step.' + $Name) -Exception $failed -ScriptPath $PSCommandPath | Out-Null
            }
        } catch { }
        return @{ ok = $false; timedOut = $false; name = $Name; seconds = $sw.Elapsed.TotalSeconds; error = $failed; output = $null }
    }
    Write-BobTrayEngineCycleLog -Root $root -Message ('step-end name={0} sec={1:n2}' -f $Name, $sw.Elapsed.TotalSeconds)
    return @{ ok = $true; timedOut = $false; name = $Name; seconds = $sw.Elapsed.TotalSeconds; output = $output }
}

function Invoke-BobTrayEngineSelfTest {
    # FR #7579 offline acceptance (BOB_TRAY_ENGINE_SELFTEST=1). No machine names.
    param([string]$Root)
    $root = if ($Root) { $Root } else { Join-Path $env:TEMP ('bob-tray-engine-selftest-' + [guid]::NewGuid().ToString('n')) }
    New-Item -ItemType Directory -Force -Path (Join-Path $root 'run\startworker') | Out-Null
    New-Item -ItemType Directory -Force -Path (Join-Path $root 'logs') | Out-Null
    $script:startWorkerDir = Join-Path $root 'run\startworker'
    $RepoRoot = $root
    function script:Write-TrayLog([string]$m) { Write-BobTrayEngineCycleLog -Root $root -Message ('traylog ' + $m) }
    $script:BobTrayEngineSelfTestReported = [System.Collections.ArrayList]::new()
    function script:Report-BobDeterministicException {
        param($Site, $Exception, $ScriptPath)
        [void]$script:BobTrayEngineSelfTestReported.Add([string]$Site)
    }
    Write-BobTrayEngineAliveStamp -Dir $script:startWorkerDir | Out-Null
    Write-BobTrayEngineCycleLog -Root $root -Message 'cycle-start'
    [void](Invoke-BobTrayEngineStep -Name 'alpha' -Root $root -TimeoutSec 5 -Body { Start-Sleep -Milliseconds 20 })
    [void](Invoke-BobTrayEngineStep -Name 'bravo' -Root $root -TimeoutSec 5 -Body { Start-Sleep -Milliseconds 20 })
    Write-BobTrayEngineCycleLog -Root $root -Message 'cycle-end'
    # FIX #7608: wrap Get-Content in @() so a 1-line scalar cannot -join by character
    $log1 = @(Get-Content -LiteralPath (Get-BobTrayEngineCycleLogPath -Root $root) -Encoding ascii -ErrorAction Stop)
    $joined = ($log1 -join "`n")
    if ($joined -notmatch 'step-start name=alpha' -or $joined -notmatch 'step-end name=alpha' -or $joined -notmatch 'step-start name=bravo') {
        throw ('normal cycle log order failed log={0}' -f $joined)
    }
    $alive1 = Get-Item -LiteralPath (Join-Path $script:startWorkerDir 'engine.alive')
    $t1 = $alive1.LastWriteTimeUtc
    Start-Sleep -Milliseconds 1100
    Write-BobTrayEngineAliveStamp -Dir $script:startWorkerDir | Out-Null
    $hung = Invoke-BobTrayEngineStep -Name 'hung' -Root $root -TimeoutSec 2 -Body { Start-Sleep -Seconds 600 }
    if (-not $hung.timedOut) { throw 'hung step did not time out' }
    if ($script:BobTrayEngineSelfTestReported.Count -lt 1) { throw 'timeout did not report exception' }
    Write-BobTrayEngineAliveStamp -Dir $script:startWorkerDir | Out-Null
    $alive2 = Get-Item -LiteralPath (Join-Path $script:startWorkerDir 'engine.alive')
    if ($alive2.LastWriteTimeUtc -le $t1) { throw 'alive stamp did not advance after hung step' }
    $log2 = Get-Content -LiteralPath (Get-BobTrayEngineCycleLogPath -Root $root) -Encoding ascii -Raw
    if ($log2 -notmatch 'step-timeout name=hung') { throw 'hung step not named in log' }
    # FR #7601: startup seed writes engine.alive + tray-status.json before a hung first hover;
    # alive stamp must keep advancing while that hung fetch is in flight.
    if (Get-Command Write-BobTrayStartupWatchdogSeed -ErrorAction SilentlyContinue) {
        function script:New-BobTrayStatusModel {
            param($Hover, [string]$AlertKind = 'none', [string[]]$Alerts = @(), [string]$Version = '', [string]$Machine = '', [string]$Title = '',
                [string]$Short = '', [bool]$Attention = $false, [int64]$AttentionSeq = 0, [bool]$Pulse = $false)
            return [ordered]@{ v = 1; title = $Title; short = $Short; machine = $Machine; alert = $AlertKind }
        }
        function script:Write-BobTrayStatusSnapshot {
            param([string]$Root, $Model)
            $dir = Join-Path $Root 'run'
            if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
            $path = Join-Path $dir 'tray-status.json'
            [IO.File]::WriteAllText($path, '{"v":1,"title":"starting"}', (New-Object System.Text.UTF8Encoding $false))
            return $path
        }
        function script:Write-BobTrayAlive {
            param([string]$Dir)
            if (-not (Test-Path -LiteralPath $Dir)) { New-Item -ItemType Directory -Force -Path $Dir | Out-Null }
            Set-Content -LiteralPath (Join-Path $Dir 'tray.alive') -Value ('{0} pid={1}' -f [datetime]::UtcNow.ToString('o'), $PID) -Encoding ASCII
            return $true
        }
        Remove-Item -LiteralPath (Join-Path $script:startWorkerDir 'engine.alive') -Force -ErrorAction SilentlyContinue
        [void](Write-BobTrayStartupWatchdogSeed -Dir $script:startWorkerDir -Root $root)
        if (-not (Test-Path -LiteralPath (Join-Path $script:startWorkerDir 'engine.alive'))) { throw 'FR7601 seed missing engine.alive' }
        if (-not (Test-Path -LiteralPath (Join-Path $root 'run\tray-status.json'))) { throw 'FR7601 seed missing tray-status.json' }
        $tSeed = (Get-Item -LiteralPath (Join-Path $script:startWorkerDir 'engine.alive')).LastWriteTimeUtc
        $hungStart = Invoke-BobTrayEngineStep -Name 'startup-update-hover' -Root $root -TimeoutSec 2 -Body { Start-Sleep -Seconds 600 }
        if (-not $hungStart.timedOut) { throw 'FR7601 startup hover did not time out' }
        Start-Sleep -Milliseconds 1100
        Write-BobTrayEngineAliveStamp -Dir $script:startWorkerDir | Out-Null
        $tAfter = (Get-Item -LiteralPath (Join-Path $script:startWorkerDir 'engine.alive')).LastWriteTimeUtc
        if ($tAfter -le $tSeed) { throw 'FR7601 alive stamp did not advance during hung startup hover' }
    }
    Write-Output 'FR7579_SELFTEST_OK'
}

if ($env:BOB_TRAY_ENGINE_SELFTEST -eq '1') {
    try {
        Invoke-BobTrayEngineSelfTest -Root $env:BOB_TRAY_ENGINE_SELFTEST_ROOT
        exit 0
    } catch {
        Write-Error $_
        exit 1
    }
}


function Test-BobTrayTipAlive {
    try {
        return ($null -ne $script:tip -and -not $script:tip.IsDisposed)
    }
    catch { return $false }
}

function Enable-BobDoubleBuffer {
    param([System.Windows.Forms.Control]$Control)
    if (-not $Control) { return }
    try {
        $prop = $Control.GetType().GetProperty('DoubleBuffered', [Reflection.BindingFlags]'Instance,NonPublic')
        if ($prop) { $prop.SetValue($Control, $true, $null) }
    } catch { }
}

function Suspend-BobTrayPaint {
    # Only the tile host - never SuspendLayout / WM_SETREDRAW on TipForm.
    # Suspending the form then Controls.Clear left a blank visible card (and
    # looked like a "new empty dialog" on poll refresh).
    try {
        if ($script:tileHost -and -not $script:tileHost.IsDisposed) { $script:tileHost.SuspendLayout() }
    } catch { }
}

function Resume-BobTrayPaint {
    try {
        if ($script:tileHost -and -not $script:tileHost.IsDisposed) {
            $script:tileHost.ResumeLayout($true)
            $script:tileHost.Invalidate($true)
            $script:tileHost.Update()
        }
    } catch { }
}

function Test-BobTrayTipVisible {
    if (-not (Test-BobTrayTipAlive)) { return $false }
    try { return [bool]$script:tip.Visible }
    catch { return $false }
}

function Get-BobNotifyIconRect {
    param([System.Windows.Forms.NotifyIcon]$NotifyIcon)
    try {
        $hWnd = [IntPtr]::Zero
        $id = [uint32]0
        $t = $NotifyIcon.GetType()
        $flags = [Reflection.BindingFlags]'Instance,NonPublic'
        $windowField = $t.GetField('window', $flags)
        $idField = $t.GetField('id', $flags)
        if ($windowField -and $idField) {
            $window = $windowField.GetValue($NotifyIcon)
            if ($window) {
                $hWnd = $window.Handle
                $id = [uint32]$idField.GetValue($NotifyIcon)
            }
        }
        $r = [BobTrayUi.Shell]::QueryNotifyIconRect($hWnd, $id)
        if ($r -and $r.Ok) {
            return [pscustomobject]@{
                X      = [int]$r.X
                Y      = [int]$r.Y
                Width  = [int]$r.Width
                Height = [int]$r.Height
                Source = [string]$r.Source
            }
        }
    }
    catch {
        Write-TrayLog ('icon rect error: ' + $_.Exception.Message)
    }
    return $null
}

function Add-RoundRect([System.Drawing.Drawing2D.GraphicsPath]$path, $x, $y, $w, $h, $r) {
    $d = $r * 2
    $path.AddArc($x, $y, $d, $d, 180, 90)
    $path.AddArc($x + $w - $d, $y, $d, $d, 270, 90)
    $path.AddArc($x + $w - $d, $y + $h - $d, $d, $d, 0, 90)
    $path.AddArc($x, $y + $h - $d, $d, $d, 90, 90)
    $path.CloseFigure()
}

# Font Awesome Free solid robot (CC BY 4.0), drawn at tray size.
function New-FaRobotIcon {
    param([System.Drawing.Color]$Badge)
    $sz = 16
    $bmp = New-Object System.Drawing.Bitmap $sz, $sz
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $g.Clear([System.Drawing.Color]::Transparent)
    $fg = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(232, 236, 241))
    $eye = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(28, 33, 40))
    $ant = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(232, 236, 241)), 1.2
    $g.DrawLine($ant, 8.0, 1.2, 8.0, 4.0)
    $g.FillEllipse($fg, 7.0, 0.4, 2.0, 2.0)
    $body = New-Object System.Drawing.Drawing2D.GraphicsPath
    Add-RoundRect $body 3.2 4.2 9.6 10.4 1.6
    $g.FillPath($fg, $body)
    $g.FillRectangle($fg, 1.6, 7.2, 1.8, 4.4)
    $g.FillRectangle($fg, 12.6, 7.2, 1.8, 4.4)
    $g.FillEllipse($eye, 5.1, 7.0, 2.2, 2.2)
    $g.FillEllipse($eye, 8.7, 7.0, 2.2, 2.2)
    if ($Badge.A -gt 0) {
        $br = New-Object System.Drawing.SolidBrush $Badge
        $g.FillEllipse($br, 10.2, 10.2, 5.2, 5.2)
        $br.Dispose()
    }
    $body.Dispose(); $fg.Dispose(); $eye.Dispose(); $ant.Dispose()
    $h = $bmp.GetHicon()
    $icon = [System.Drawing.Icon]::FromHandle($h)
    $clone = $icon.Clone()
    $g.Dispose(); $bmp.Dispose()
    return $clone
}

function Get-BobTrayVendorNotifyIcon {
    param([string]$Root)
    $exe = Join-Path $Root 'vendor\jeeves\JeevesAgent.exe'
    if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { return $null }
    try {
        $ico = [System.Drawing.Icon]::ExtractAssociatedIcon($exe)
        if ($ico) { return $ico }
    }
    catch { }
    return $null
}

$script:bobTrayVendorNotifyIcon = Get-BobTrayVendorNotifyIcon -Root $RepoRoot
if ($script:bobTrayVendorNotifyIcon) {
    $iconIdle = $script:bobTrayVendorNotifyIcon
    $iconAlertA = $script:bobTrayVendorNotifyIcon
    $iconAlertB = $script:bobTrayVendorNotifyIcon
    $iconContext = $script:bobTrayVendorNotifyIcon
    Write-TrayLog 'tray icon vendor\jeeves\JeevesAgent.exe'
} else {
    $iconIdle = New-FaRobotIcon -Badge ([System.Drawing.Color]::Transparent)
    $iconAlertA = New-FaRobotIcon -Badge ([System.Drawing.Color]::FromArgb(220, 50, 47))
    $iconAlertB = New-FaRobotIcon -Badge ([System.Drawing.Color]::FromArgb(255, 180, 0))
    $iconContext = New-FaRobotIcon -Badge ([System.Drawing.Color]::FromArgb(210, 153, 34))
    Write-TrayLog 'tray icon Font Awesome robot (vendor JeevesAgent.exe missing)'
}

# --- Agents submenu (AgentMonitor watch seats) -----------------------------
# The two watch-seat agents (Cursor, Grok) become ONE "Agents" tray menu; you
# then select which. Each entry uses the SAME icon as its Desktop shortcut (the
# agent app .exe, matching AgentMonitor shortcuts/*.lnk IconLocation). If an
# agent app is not installed the icon is greyed and clicking it initialises the
# setup (tools/Install-AgentMonitor.ps1). App installed = exe on disk (#180);
# Watch-AgentHealth.cmd is only needed to launch the watch seat.
# Skill: agent-monitor-setup.
$script:agentMonitorDirCandidates = @(
    (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Watch-AgentHealth'),
    (Join-Path $env:USERPROFILE 'Desktop\Watch-AgentHealth'),
    'C:\ai\AgentMonitor',
    'D:\ai\AgentMonitor'
)
$script:installAgentMonitor = Join-Path $RepoRoot 'tools\Install-AgentMonitor.ps1'

function Resolve-BobTrayAgentMonitorDir {
    foreach ($d in $script:agentMonitorDirCandidates) {
        if (-not $d) { continue }
        $cmd = Join-Path $d 'Watch-AgentHealth.cmd'
        if (Test-Path -LiteralPath $cmd) { return $d }
    }
    return $script:agentMonitorDirCandidates[0]
}

$script:agentMonitorDir = Resolve-BobTrayAgentMonitorDir
$script:agentMonitorCmd = Join-Path $script:agentMonitorDir 'Watch-AgentHealth.cmd'

function Resolve-BobTrayDesktopShortcutExe {
    param([string]$Kind)
    # Desktop / Public Desktop .lnk IconLocation or TargetPath (parity with agent shortcuts).
    $kind = ([string]$Kind).ToLowerInvariant()
    $names = if ($kind -eq 'cursor') {
        @('Cursor.lnk', 'cursor.lnk')
    }
    elseif ($kind -eq 'grok') {
        @('Grok Bot.lnk', 'Grok.lnk', 'GrokBot.lnk')
    }
    else { @() }
    $dirs = @(
        [Environment]::GetFolderPath('Desktop')
        (Join-Path $env:USERPROFILE 'Desktop')
        (Join-Path $env:PUBLIC 'Desktop')
    ) | Where-Object { $_ } | Select-Object -Unique
    try {
        $sh = New-Object -ComObject WScript.Shell
        foreach ($d in $dirs) {
            if (-not (Test-Path -LiteralPath $d)) { continue }
            foreach ($n in $names) {
                $lnkPath = Join-Path $d $n
                if (-not (Test-Path -LiteralPath $lnkPath)) { continue }
                $lnk = $sh.CreateShortcut($lnkPath)
                $icon = ([string]$lnk.IconLocation).Split(',')[0].Trim().Trim('"')
                if ($icon -and (Test-Path -LiteralPath $icon)) { return $icon }
                $target = [string]$lnk.TargetPath
                if ($target -and (Test-Path -LiteralPath $target)) { return $target }
            }
        }
    }
    catch { }
    return $null
}

function Get-BobTrayAgentExeCandidates {
    param([string]$Kind)
    $kind = ([string]$Kind).ToLowerInvariant()
    $cands = @()
    $fromLnk = Resolve-BobTrayDesktopShortcutExe $kind
    if ($fromLnk) { $cands += $fromLnk }
    if ($kind -eq 'cursor') {
        $cands += @(
            (Join-Path $env:LOCALAPPDATA 'Programs\cursor\Cursor.exe'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Cursor\Cursor.exe'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Cursor\cursor.exe'),
            (Join-Path ${env:ProgramFiles} 'Cursor\Cursor.exe'),
            (Join-Path ${env:ProgramFiles} 'cursor\Cursor.exe')
        )
        try {
            $cmd = Get-Command cursor.cmd, cursor.exe, Cursor.exe -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($cmd -and $cmd.Source -and (Test-Path -LiteralPath $cmd.Source)) {
                $cands = @([string]$cmd.Source) + $cands
            }
        } catch { }
    }
    elseif ($kind -eq 'grok') {
        # Prefer Grok Bot desktop app before CLI grok.exe (better tray icon).
        # Ionos / fleet often install under Program Files (Public Desktop Grok Bot.lnk).
        $cands += @(
            (Join-Path ${env:ProgramFiles} 'Grok Bot\Grok Bot.exe'),
            (Join-Path ${env:ProgramFiles(x86)} 'Grok Bot\Grok Bot.exe'),
            (Join-Path $env:LOCALAPPDATA 'Programs\Grok Bot\Grok Bot.exe'),
            (Join-Path $env:LOCALAPPDATA 'Programs\GrokBot\Grok Bot.exe'),
            (Join-Path $env:LOCALAPPDATA 'Programs\grok-bot\Grok Bot.exe'),
            (Join-Path $env:USERPROFILE '.grok\bin\grok.exe')
        )
        try {
            $cmd = Get-Command 'Grok Bot.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($cmd -and $cmd.Source -and (Test-Path -LiteralPath $cmd.Source)) {
                $cands = @([string]$cmd.Source) + $cands
            }
        } catch { }
    }
    return @($cands | Where-Object { $_ } | Select-Object -Unique)
}

function Resolve-BobTrayAgentExe {
    param([string]$Kind)
    foreach ($p in Get-BobTrayAgentExeCandidates $Kind) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    return $null
}

function Resolve-BobTrayAgentIconExe {
    param([string]$Kind)
    # Icon path: Desktop shortcut first (same as agent .lnk), then branded desktop apps.
    $kind = ([string]$Kind).ToLowerInvariant()
    $fromLnk = Resolve-BobTrayDesktopShortcutExe $kind
    if ($fromLnk) { return $fromLnk }
    if ($kind -eq 'grok') {
        foreach ($p in @(
                (Join-Path ${env:ProgramFiles} 'Grok Bot\Grok Bot.exe'),
                (Join-Path ${env:ProgramFiles(x86)} 'Grok Bot\Grok Bot.exe'),
                (Join-Path $env:LOCALAPPDATA 'Programs\Grok Bot\Grok Bot.exe'),
                (Join-Path $env:LOCALAPPDATA 'Programs\GrokBot\Grok Bot.exe'),
                (Join-Path $env:LOCALAPPDATA 'Programs\grok-bot\Grok Bot.exe')
            )) {
            if ($p -and (Test-Path -LiteralPath $p)) { return $p }
        }
    }
    return (Resolve-BobTrayAgentExe $Kind)
}

function Get-BobTrayAgentDefs {
    # kind = Watch-AgentHealth.cmd argument; exe = resolved agent app path (#180).
    @(
        [ordered]@{ name = 'Cursor'; kind = 'cursor'; exe = (Resolve-BobTrayAgentExe 'cursor') }
        [ordered]@{ name = 'Grok'; kind = 'grok'; exe = (Resolve-BobTrayAgentExe 'grok') }
    )
}

function Test-BobTrayAgentInstalled {
    param($Agent)
    # Grey only when the agent *app* is missing. Watch-AgentHealth deploy is separate (#180).
    if (-not $Agent) { return $false }
    $exe = [string]$Agent.exe
    if (-not $exe) { $exe = Resolve-BobTrayAgentExe $Agent.kind }
    return [bool]($exe -and (Test-Path -LiteralPath $exe))
}

function Test-BobTrayAgentMonitorReady {
    $script:agentMonitorDir = Resolve-BobTrayAgentMonitorDir
    $script:agentMonitorCmd = Join-Path $script:agentMonitorDir 'Watch-AgentHealth.cmd'
    return (Test-Path -LiteralPath $script:agentMonitorCmd)
}

function ConvertTo-BobTrayGrayImage {
    param([System.Drawing.Image]$Image)
    $w = $Image.Width; $h = $Image.Height
    $out = New-Object System.Drawing.Bitmap $w, $h
    $g = [System.Drawing.Graphics]::FromImage($out)
    $cm = New-Object System.Drawing.Imaging.ColorMatrix
    $cm.Matrix00 = 0.30; $cm.Matrix01 = 0.30; $cm.Matrix02 = 0.30
    $cm.Matrix10 = 0.59; $cm.Matrix11 = 0.59; $cm.Matrix12 = 0.59
    $cm.Matrix20 = 0.11; $cm.Matrix21 = 0.11; $cm.Matrix22 = 0.11
    $cm.Matrix33 = 0.92
    $ia = New-Object System.Drawing.Imaging.ImageAttributes
    $ia.SetColorMatrix($cm)
    $rect = New-Object System.Drawing.Rectangle 0, 0, $w, $h
    $g.DrawImage($Image, $rect, 0, 0, $w, $h, [System.Drawing.GraphicsUnit]::Pixel, $ia)
    $g.Dispose()
    return $out
}

function Test-BobTrayImageMostlyEmpty {
    param([System.Drawing.Bitmap]$Bitmap)
    if (-not $Bitmap) { return $true }
    try {
        $w = [Math]::Min(8, $Bitmap.Width)
        $h = [Math]::Min(8, $Bitmap.Height)
        if ($w -le 0 -or $h -le 0) { return $true }
        $opaque = 0
        for ($y = 0; $y -lt $h; $y++) {
            for ($x = 0; $x -lt $w; $x++) {
                $c = $Bitmap.GetPixel($x, $y)
                if ($c.A -gt 32 -and ($c.R + $c.G + $c.B) -gt 24) { $opaque++ }
            }
        }
        return ($opaque -lt 2)
    }
    catch { return $false }
}

function New-BobTrayAgentBadgeImage {
    param([string]$Kind)
    $kind = ([string]$Kind).ToLowerInvariant()
    $letter = 'A'
    # Bright chips - black/near-black badges vanish on the dark TipForm / menu.
    $bgCol = [System.Drawing.Color]::FromArgb(88, 166, 255)
    $fgCol = [System.Drawing.Color]::White
    if ($kind -eq 'cursor') {
        $letter = 'C'
        $bgCol = [System.Drawing.Color]::FromArgb(232, 236, 241)
        $fgCol = [System.Drawing.Color]::FromArgb(28, 33, 40)
    }
    elseif ($kind -eq 'grok') {
        $letter = 'G'
        $bgCol = [System.Drawing.Color]::FromArgb(255, 180, 0)
        $fgCol = [System.Drawing.Color]::FromArgb(28, 33, 40)
    }
    $bmp = New-Object System.Drawing.Bitmap 32, 32
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.Clear([System.Drawing.Color]::Transparent)
    $brush = New-Object System.Drawing.SolidBrush $bgCol
    $g.FillEllipse($brush, 1, 1, 30, 30)
    $brush.Dispose()
    $font = New-Object System.Drawing.Font('Segoe UI', 14.0, [System.Drawing.FontStyle]::Bold)
    $sf = New-Object System.Drawing.StringFormat
    $sf.Alignment = [System.Drawing.StringAlignment]::Center
    $sf.LineAlignment = [System.Drawing.StringAlignment]::Center
    $fgBrush = New-Object System.Drawing.SolidBrush $fgCol
    $g.DrawString($letter, $font, $fgBrush, (New-Object System.Drawing.RectangleF 0, 0, 32, 32), $sf)
    $fgBrush.Dispose(); $font.Dispose(); $sf.Dispose(); $g.Dispose()
    return $bmp
}

function ConvertTo-BobTrayTipVisibleImage {
    param([System.Drawing.Image]$Image)
    # Dark app glyphs (Cursor/Grok) disappear on the dark tip - plate them on a light chip.
    if (-not $Image) { return $null }
    $size = 32
    $out = New-Object System.Drawing.Bitmap $size, $size
    $g = [System.Drawing.Graphics]::FromImage($out)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.Clear([System.Drawing.Color]::Transparent)
    $plate = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(232, 236, 241))
    $g.FillEllipse($plate, 0, 0, $size - 1, $size - 1)
    $plate.Dispose()
    $pad = 4
    $dest = New-Object System.Drawing.Rectangle $pad, $pad, ($size - 2 * $pad), ($size - 2 * $pad)
    $g.DrawImage($Image, $dest)
    $g.Dispose()
    return $out
}

function Get-BobTrayAgentImage {
    param($Agent, [bool]$Installed)
    $img = $null
    $kind = ''
    if ($Agent -and $Agent.kind) { $kind = [string]$Agent.kind }
    $iconExe = $null
    if ($kind) { $iconExe = Resolve-BobTrayAgentIconExe $kind }
    if (-not $iconExe -and $Agent -and $Agent.exe) { $iconExe = [string]$Agent.exe }
    try {
        if ($iconExe -and (Test-Path -LiteralPath $iconExe)) {
            $ico = [System.Drawing.Icon]::ExtractAssociatedIcon($iconExe)
            if ($ico) { $img = $ico.ToBitmap() }
            if ($img -and (Test-BobTrayImageMostlyEmpty $img)) {
                $img.Dispose()
                $img = $null
            }
        }
    }
    catch { $img = $null }
    if (-not $img) {
        if ($kind) { $img = New-BobTrayAgentBadgeImage $kind }
        else {
            try { $img = $iconIdle.ToBitmap() } catch { $img = New-BobTrayAgentBadgeImage 'cursor' }
        }
    }
    else {
        # Extracted exe icons are often black-on-transparent; plate for dark tip/menu.
        $plated = ConvertTo-BobTrayTipVisibleImage $img
        if ($plated) {
            try { $img.Dispose() } catch { }
            $img = $plated
        }
    }
    # Soft greyscale when not installed - keep alpha high enough to stay visible on dark tip.
    if (-not $Installed -and $img) {
        $gray = ConvertTo-BobTrayGrayImage $img
        if ($img -ne $gray) { try { $img.Dispose() } catch { } }
        $img = $gray
    }
    return $img
}

function Initialize-BobTrayAgentSetup {
    param($Agent)
    if (-not (Test-Path $script:installAgentMonitor)) {
        Write-TrayLog ('agents: setup script missing ' + $script:installAgentMonitor)
        return
    }
    Write-TrayLog ('agents: initialise setup for {0}' -f $Agent.kind)
    $ps = (Get-Command powershell.exe).Source
    Start-Process -FilePath $ps `
        -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $script:installAgentMonitor, '-Agent', $Agent.kind) `
        -WorkingDirectory $RepoRoot | Out-Null
}

function ConvertTo-BobTrayProcessArgumentString {
    param([string[]]$ArgumentList)
    # ProcessStartInfo.Arguments needs Windows-style quoting (PS 5.1 has no Start-Process -Environment).
    $parts = foreach ($a in @($ArgumentList)) {
        $s = [string]$a
        if ($s -notmatch '[\s"]') { $s }
        else { '"' + ($s.Replace('"', '\"')) + '"' }
    }
    return ($parts -join ' ')
}

function Get-BobTrayGrokSessionRoot {
    return (Join-Path ([IO.Path]::GetTempPath()) 'bob-grok-session')
}

function New-BobTrayGrokSessionEnv {
    # grok >= 1.0.41 resolves the OAuth session in ~/.grok/auth.json BEFORE XAI_API_KEY, so a
    # session key from the #314 dialog was silently ignored on any signed-in machine.
    # GROK_AUTH_PATH -> a fresh per-start temp path with no auth.json makes the child resolve
    # auth_type=ApiKey (skills/config under ~/.grok stay as-is). The key stays child-env only:
    # never User/Machine env, never written to disk by the tray.
    param([Parameter(Mandatory = $true)][string]$ApiKey)
    try { Clear-BobTrayGrokSessionDirs } catch { }
    $dir = Join-Path (Get-BobTrayGrokSessionRoot) ([guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    return @{
        XAI_API_KEY    = $ApiKey
        GROK_AUTH_PATH = (Join-Path $dir 'auth.json')
    }
}

function Register-BobTrayGrokSession {
    param($Process, [hashtable]$SessionEnv)
    if (-not $SessionEnv -or -not $SessionEnv.ContainsKey('GROK_AUTH_PATH')) { return }
    $dir = Split-Path -Parent ([string]$SessionEnv['GROK_AUTH_PATH'])
    $script:bobTrayGrokSessions = @(@($script:bobTrayGrokSessions | Where-Object { $_ }) + @([pscustomobject]@{ Process = $Process; Dir = $dir }))
}

function Clear-BobTrayGrokSessionDirs {
    # If the session key is rejected, grok's TUI can fall back to a browser sign-in and save an
    # auth.json into the session dir. Remove each session dir once its child exits, and sweep
    # untracked leftovers (e.g. from a previous tray) older than MaxAgeHours.
    param([int]$MaxAgeHours = 24)
    $keep = @()
    foreach ($s in @($script:bobTrayGrokSessions | Where-Object { $_ })) {
        $exited = $true
        try { if ($s.Process) { $exited = [bool]$s.Process.HasExited } } catch { $exited = $true }
        if (-not $exited) { $keep += $s; continue }
        try {
            if (Test-Path -LiteralPath $s.Dir) { Remove-Item -LiteralPath $s.Dir -Recurse -Force -ErrorAction Stop }
            Write-TrayLog ('grok session: removed session auth dir ' + $s.Dir)
        }
        catch { $keep += $s }
    }
    $script:bobTrayGrokSessions = @($keep)
    $root = Get-BobTrayGrokSessionRoot
    if (-not (Test-Path -LiteralPath $root)) { return }
    $live = @{}
    foreach ($s in $script:bobTrayGrokSessions) { $live[[string]$s.Dir] = $true }
    $cutoff = (Get-Date).AddHours(-$MaxAgeHours)
    foreach ($d in @(Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue)) {
        if ($live.ContainsKey($d.FullName)) { continue }
        if ($d.LastWriteTime -lt $cutoff) {
            try { Remove-Item -LiteralPath $d.FullName -Recurse -Force -ErrorAction Stop } catch { }
        }
    }
}

function Start-BobTrayProcessWithSessionEnv {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$ArgumentList,
        [string]$WorkingDirectory,
        [hashtable]$SessionEnv
    )
    if (-not $SessionEnv -or $SessionEnv.Count -eq 0) {
        return (Start-Process -FilePath $FilePath `
                -ArgumentList $ArgumentList `
                -WorkingDirectory $WorkingDirectory -WindowStyle Hidden -PassThru)
    }
    # Child-only env: UseShellExecute=false + ProcessStartInfo.EnvironmentVariables.
    # Never persist API keys to User/Machine environment or rewrite auth.json.
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FilePath
    $psi.Arguments = ConvertTo-BobTrayProcessArgumentString -ArgumentList $ArgumentList
    if ($WorkingDirectory) { $psi.WorkingDirectory = $WorkingDirectory }
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    foreach ($k in @($SessionEnv.Keys)) {
        $psi.EnvironmentVariables[[string]$k] = [string]$SessionEnv[$k]
    }
    $proc = [System.Diagnostics.Process]::Start($psi)
    Register-BobTrayGrokSession -Process $proc -SessionEnv $SessionEnv
    return $proc
}

function Get-BobTrayWatchWorkspace {
    # FR #369 / #102: explicit -Cwd for Watch-AgentHealth.
    # Default per-machine seat work dir C:\bob-seat-work\<machine> - never live \ai trees.
    # Config: BOB_SEAT_WORK (exact path) or BOB_SEAT_WORK_ROOT (parent; child = <machine>).
    param([string]$FallbackRoot = '')
    $exact = ([string]$env:BOB_SEAT_WORK).Trim()
    if ($exact) {
        $path = [IO.Path]::GetFullPath($exact)
        if (-not (Test-Path -LiteralPath $path)) {
            New-Item -ItemType Directory -Force -Path $path | Out-Null
        }
        return $path
    }

    $mid = $null
    try { $mid = Get-BobTrayMachineId } catch { $mid = $null }
    if (-not $mid) { $mid = ([string]$env:BOB_MACHINE_ID).Trim() }
    if (-not $mid) { $mid = ([string]$env:COMPUTERNAME).Trim() }
    if (-not $mid) { $mid = 'local' }
    $mid = ($mid.ToLowerInvariant() -replace '[^a-z0-9_-]+', '-').Trim('-')
    if (-not $mid) { $mid = 'local' }

    $parent = ([string]$env:BOB_SEAT_WORK_ROOT).Trim()
    if (-not $parent) {
        $parent = 'C:\bob-seat-work'
    }
    else {
        $parent = [IO.Path]::GetFullPath($parent)
    }
    # Refuse accidental config that points the seat at a live \ai root.
    $parentLeaf = [IO.Path]::GetFileName($parent.TrimEnd('\', '/'))
    if ($parentLeaf -eq 'ai' -or $parent -match '(?i)[/\\]ai$') {
        $parent = 'C:\bob-seat-work'
    }

    $path = Join-Path $parent $mid
    try {
        if (-not (Test-Path -LiteralPath $path)) {
            New-Item -ItemType Directory -Force -Path $path | Out-Null
        }
        return [IO.Path]::GetFullPath($path)
    }
    catch {
        Write-TrayLog ("agents: seat work dir create failed {0}: {1}" -f $path, $_.Exception.Message)
    }
    if ($FallbackRoot -and (Test-Path -LiteralPath $FallbackRoot)) {
        $fb = [IO.Path]::GetFullPath($FallbackRoot)
        if ($fb -notmatch '(?i)[/\\]ai$') { return $fb }
    }
    # Last resort: still prefer bob-seat-work\local over \ai
    $last = 'C:\bob-seat-work\local'
    New-Item -ItemType Directory -Force -Path $last | Out-Null
    return [IO.Path]::GetFullPath($last)
}

function Watch-BobTrayAgentWatchEarlyExit {
    # FR #102: if the watch worker dies within ~10s, surface it (log + balloon).
    param(
        $Process,
        [int]$Seconds = 10,
        [string]$BootstrapLog = ''
    )
    if (-not $Process) { return }
    $pidWatch = 0
    try { $pidWatch = [int]$Process.Id } catch { return }
    $deadline = (Get-Date).AddSeconds([Math]::Max(3, $Seconds))
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 500
        if ($Process.HasExited) { break }
        if (-not (Get-Process -Id $pidWatch -ErrorAction SilentlyContinue)) { break }
    }
    $alive = Get-Process -Id $pidWatch -ErrorAction SilentlyContinue
    if ($alive) { return }
    $logHint = if ($BootstrapLog) { $BootstrapLog } else { (Join-Path $env:TEMP 'Watch-AgentHealth-start.log') }
    $msg = ('agents: watch seat exited after early start (pid={0}; see {1})' -f $pidWatch, $logHint)
    Write-TrayLog $msg
    try {
        if (Get-Command Show-BobTrayBalloon -ErrorAction SilentlyContinue) {
            Show-BobTrayBalloon -Title 'Watch seat failed' -Text $msg
        }
        elseif ($script:NotifyIcon) {
            $script:NotifyIcon.ShowBalloonTip(8000, 'Watch seat failed', $msg, [System.Windows.Forms.ToolTipIcon]::Error)
        }
    }
    catch { }
}

function Get-BobTrayFuelLocalMachineId {
    $mid = [string]$env:BOB_MACHINE_ID
    if (-not $mid) {
        try { $mid = [string](Get-ThisMachineId) } catch { $mid = $null }
    }
    if (-not $mid -and $script:lastFuelSnapshot -and $script:lastFuelSnapshot.machine) {
        $mid = [string]$script:lastFuelSnapshot.machine
    }
    if ($mid) {
        try { $mid = [string](Resolve-BobiverseMachineId $mid) } catch { }
        return $mid.Trim().ToLowerInvariant()
    }
    return $null
}

function Get-BobTrayGrokFuelRemaining {
    # CAST IRON (Simon 2026-09-27 + AgentMonitor#150): Grok agent start uses LOCAL
    # weekly remaining (Get-BobWeeklyRemaining / unified.jsonl), not digest
    # pcent.grok-chat (that key is Cursor Sand) and not a poisoned seat-cache 0.
    # Grok 1.0.41: remaining_pct=$null (TipForm n/a) is a real local reading â€”
    # return $null so Resolve-BobTrayGrokFuelAtStart uses Get-BobGrokAvailability.
    if (Get-Command Get-BobWeeklyRemaining -ErrorAction SilentlyContinue) {
        try {
            $w = Get-BobWeeklyRemaining
            if ($w) {
                if ($null -ne $w.remaining_pct -and [string]$w.remaining_pct -ne '') {
                    try { return [int]$w.remaining_pct } catch { }
                }
                # Local billing doc present with unknown % â€” do not fall through to
                # TipForm snapshot / digest Sand 0% (false exhaustion dialog).
                return $null
            }
        }
        catch { }
    }
    # FR #9942: live digest machines.<id>.xai_weekly beats stale tray-digest-pools /
    # TipForm paint. Fresh 0% must not lose to a cached 94% heading row.
    if (Get-Command Get-BobTrayMachineXaiWeekly -ErrorAction SilentlyContinue) {
        try {
            $xw = Get-BobTrayMachineXaiWeekly
            if ($xw -and $null -ne $xw.remaining_pct -and [string]$xw.remaining_pct -ne '') {
                try {
                    $digestRemain = [int]$xw.remaining_pct
                    $fresh = $false
                    try { if ($xw.fresh -eq $true) { $fresh = $true } } catch { }
                    $age = 999999
                    try {
                        if ($null -ne $xw.age_s -and [string]$xw.age_s -ne '') { $age = [int]$xw.age_s }
                    } catch { }
                    if ($fresh -or $age -le 120 -or $digestRemain -le 0) {
                        return $digestRemain
                    }
                } catch { }
            }
        } catch { }
    }
    $snap = $script:lastFuelSnapshot
    $mid = Get-BobTrayFuelLocalMachineId
    if ($snap) {
        foreach ($m in @($snap.machines)) {
            if (-not $m) { continue }
            $id = [string]$m.id
            if (-not $id) { continue }
            try { $id = [string](Resolve-BobiverseMachineId $id) } catch { }
            if (-not $id) { continue }
            if ($mid -and ($id.ToLowerInvariant() -eq $mid)) {
                # Prefer availability when snapshot % is absent; never invent 0 from n/a.
                if ($null -ne $m.remaining_pct -and [string]$m.remaining_pct -ne '') {
                    try { return [int]$m.remaining_pct } catch { }
                }
                return $null
            }
        }
        if ($null -ne $snap.remaining_pct -and [string]$snap.remaining_pct -ne '') {
            try { return [int]$snap.remaining_pct } catch { }
        }
    }
    return $null
}

function Get-BobTrayDigestReportUrl {
    # FR #6142: trim before blank check so whitespace-only env falls back to canonical.
    $u = ([string]$env:BOB_DIGEST_REPORT_URL).Trim()
    if ($u) { return $u }
    return 'https://bob.ntsa.uk/bob/v1/report'
}

function Get-BobTrayMachineXaiWeekly {
    <#
      FR #7498: read machines.<id>.xai_weekly from the digest (remaining_pct, account,
      period_end, fetched_at). Never pcent.grok-chat / cursor_pools / bare weekly ---
      those are Cursor Sand leftovers, not the xAI weekly meter.
      Returns a pscustomobject when the meter exists; $null when blank/missing/unreachable.
    #>
    param(
        [string]$MachineId,
        [object]$Digest
    )
    $mid = [string]$MachineId
    if (-not $mid) { $mid = Get-BobTrayFuelLocalMachineId }
    if (-not $mid) { return $null }
    try { $mid = [string](Resolve-BobiverseMachineId $mid) } catch { }
    $mid = $mid.Trim().ToLowerInvariant()
    $doc = $Digest
    if (-not $doc) {
        # Prefer hover cache when it already carries digest machines (avoids a second GET).
        if ($script:lastFuelSnapshot -and $script:lastFuelSnapshot.digest_machines) {
            $doc = [pscustomobject]@{ machines = $script:lastFuelSnapshot.digest_machines }
        }
    }
    if (-not $doc) {
        try {
            # FR #7615 / #7602: HttpWebRequest Timeout + ReadWriteTimeout (PS 5.1 IWR hang).
            if (-not (Get-Command Invoke-BobDigestHttpGet -ErrorAction SilentlyContinue)) {
                $helperCands = @(
                    (Join-Path $RepoRoot 'src\Private\Invoke-BobDigestHttpGet.ps1'),
                    (Join-Path $PSScriptRoot '..\src\Private\Invoke-BobDigestHttpGet.ps1')
                )
                foreach ($hc in $helperCands) {
                    if (Test-Path -LiteralPath $hc -PathType Leaf) { . $hc; break }
                }
            }
            if (-not (Get-Command Invoke-BobDigestHttpGet -ErrorAction SilentlyContinue)) {
                throw 'Invoke-BobDigestHttpGet missing'
            }
            $got = Invoke-BobDigestHttpGet -Uri (Get-BobTrayDigestReportUrl) -TimeoutSec 8
            if (-not $got -or [int]$got.StatusCode -lt 200 -or [int]$got.StatusCode -ge 300) {
                throw ('digest HTTP status {0}' -f $(if ($got) { $got.StatusCode } else { 'null' }))
            }
            # UTF-8 body already decoded by Invoke-BobDigestHttpGet (PS 5.1 Latin-1 trap avoided).
            $doc = [string]$got.Text | ConvertFrom-Json
        }
        catch {
            Write-TrayLog ('agents: digest xai_weekly read failed: ' + $_.Exception.Message)
            return $null
        }
    }
    $ent = $null
    if ($doc.machines) {
        if ($doc.machines -is [System.Collections.IDictionary] -or ($doc.machines.PSObject.Properties.Name -contains $mid)) {
            try { $ent = $doc.machines.$mid } catch { $ent = $null }
        }
        if (-not $ent) {
            foreach ($m in @($doc.machines)) {
                if (-not $m) { continue }
                $id = [string]$m.id
                if (-not $id) { continue }
                try { $id = [string](Resolve-BobiverseMachineId $id) } catch { }
                if ($id -and $id.ToLowerInvariant() -eq $mid) { $ent = $m; break }
            }
        }
    }
    if (-not $ent) { return $null }
    $xw = $null
    try {
        $names = @($ent.PSObject.Properties.Name)
        if ($names -contains 'xai_weekly') { $xw = $ent.xai_weekly }
    } catch { $xw = $null }
    if ($null -eq $xw) { return $null }
    $remain = $null
    try {
        if ($null -ne $xw.remaining_pct -and [string]$xw.remaining_pct -ne '') {
            $remain = [int]$xw.remaining_pct
        }
    } catch { $remain = $null }
    $acct = $null
    try { if ($xw.account) { $acct = [string]$xw.account } } catch { }
    $periodEnd = $null
    try { if ($xw.period_end) { $periodEnd = [string]$xw.period_end } } catch { }
    $fetchedAt = $null
    try { if ($xw.fetched_at) { $fetchedAt = [string]$xw.fetched_at } } catch { }
    $fresh = $null
    try {
        if ($null -ne $xw.PSObject.Properties['fresh']) { $fresh = [bool]$xw.fresh }
    } catch { $fresh = $null }
    $age = $null
    try {
        if ($null -ne $xw.age_s -and [string]$xw.age_s -ne '') { $age = [int]$xw.age_s }
    } catch { $age = $null }
    $err = $null
    try { if ($xw.error) { $err = [string]$xw.error } } catch { }
    return [pscustomobject]@{
        remaining_pct = $remain
        account       = $acct
        period_end    = $periodEnd
        fetched_at    = $fetchedAt
        fresh         = $fresh
        age_s         = $age
        error         = $err
        source        = 'digest-xai_weekly'
    }
}

function Resolve-BobTrayGrokFuelAtStart {
    <#
      Grok watch-seat start fuel gate (CAST IRON Simon 2026-09-27 + FR #430 + FR #7498):
      Local weekly remaining first (TipForm machine tile / Get-BobWeeklyRemaining).
      Digest fill uses machines.<id>.xai_weekly only (never pcent.grok-chat / cursor_pools /
      bare weekly --- those are Cursor Sand leftovers). Fill only when no local unified.jsonl.
      - remaining > 0  => pool
      - remaining = 0  => session-key (dialog) - confirmed exhaustion only
      - remaining blank: Get-BobGrokAvailability - verified local auth+period => pool;
        unknown/stale/auth-failed => stop-unknown (never treat as exhausted)
    #>
    param(
        [object]$Digest,
        [string]$MachineId
    )
    $remain = Get-BobTrayGrokFuelRemaining
    $week = $null
    if (Get-Command Get-BobWeeklyRemaining -ErrorAction SilentlyContinue) {
        try { $week = Get-BobWeeklyRemaining } catch { $week = $null }
    }
    $remainReason = 'local-remaining-pct'
    # FR #7498: digest fill from xai_weekly only when this host has NO local unified.jsonl.
    # Local n/a => Get-BobGrokAvailability.
    if ($null -eq $remain -and -not $week -and $Digest) {
        $xw = Get-BobTrayMachineXaiWeekly -MachineId $MachineId -Digest $Digest
        if ($xw -and $null -ne $xw.remaining_pct -and [string]$xw.remaining_pct -ne '') {
            try {
                $remain = [int]$xw.remaining_pct
                $remainReason = 'digest-xai_weekly'
            } catch { $remain = $null }
        }
    }
    if ($null -ne $remain) {
        if ([int]$remain -gt 0) {
            return [pscustomobject]@{
                remaining    = [int]$remain
                fuel_mode    = 'pool'
                action       = 'start-pool'
                availability = 'available'
                reason       = $remainReason
            }
        }
        return [pscustomobject]@{
            remaining    = [int]$remain
            fuel_mode    = 'session-key'
            action       = 'prompt-session'
            availability = 'exhausted'
            reason       = ($remainReason + '-zero')
        }
    }
    $auth = $null
    if (Get-Command Get-BobGrokAuthSnapshot -ErrorAction SilentlyContinue) {
        try { $auth = Get-BobGrokAuthSnapshot } catch { $auth = $null }
    }
    $avail = $null
    if (Get-Command Get-BobGrokAvailability -ErrorAction SilentlyContinue) {
        try { $avail = Get-BobGrokAvailability -Weekly $week -Auth $auth } catch { $avail = $null }
    }
    if ($avail -and [string]$avail.state -eq 'available') {
        return [pscustomobject]@{
            remaining    = $null
            fuel_mode    = 'pool'
            action       = 'start-pool'
            availability = 'available'
            reason       = [string]$avail.reason
        }
    }
    if ($avail -and [string]$avail.state -eq 'exhausted') {
        return [pscustomobject]@{
            remaining    = 0
            fuel_mode    = 'session-key'
            action       = 'prompt-session'
            availability = 'exhausted'
            reason       = [string]$avail.reason
        }
    }
    $reason = 'unknown'
    $state = 'unknown'
    if ($avail) {
        $reason = [string]$avail.reason
        $state = [string]$avail.state
    }
    return [pscustomobject]@{
        remaining    = $null
        fuel_mode    = 'unknown'
        action       = 'stop-unknown'
        availability = $state
        reason       = $reason
    }
}

function Publish-BobTrayFuelMode {
    <#
      FR #356: report fuel_mode on the seat's machine entry. Never send the key.
    #>
    param(
        [Parameter(Mandatory = $true)][ValidateSet('pool', 'session-key', 'unknown')][string]$FuelMode,
        [string]$MachineId
    )
    $mid = [string]$MachineId
    if (-not $mid) { $mid = Get-BobTrayFuelLocalMachineId }
    if (-not $mid) {
        Write-TrayLog 'agents: fuel_mode publish skipped (no machine id)'
        return $false
    }
    try { $mid = [string](Resolve-BobiverseMachineId $mid) } catch { }
    $payload = [ordered]@{
        op        = 'merge'
        machine   = $mid
        online    = $true
        fuel_mode = $FuelMode
        fuel      = $FuelMode
    }
    $json = ($payload | ConvertTo-Json -Compress -Depth 5)
    if ($json -match '(?i)xai_api_key|password|sk-|Bearer') {
        Write-TrayLog 'agents: fuel_mode publish blocked (secret-like payload)'
        return $false
    }
    try {
        if (Get-Command Invoke-BobDigestWebhookMergePost -ErrorAction SilentlyContinue) {
            Invoke-BobDigestWebhookMergePost -Payload ([pscustomobject]$payload) | Out-Null
        }
        else {
            Invoke-RestMethod -Method Post -Uri (Get-BobTrayDigestReportUrl) -Body $json -ContentType 'application/json; charset=utf-8' -TimeoutSec 8 | Out-Null
        }
        Write-TrayLog ('agents: reported fuel_mode={0} machine={1}' -f $FuelMode, $mid)
        return $true
    }
    catch {
        Write-TrayLog ('agents: fuel_mode publish failed: ' + $_.Exception.Message)
        return $false
    }
}

function Get-BobTrayCursorFuelRemaining {
    # CAST IRON (Simon 2026-09-27): Cursor pool check is LOCAL Spending only
    # (Get-BobCursorAgentWeeklyRemaining / planUsage.autoPercentUsed). Never GET digest
    # or trust digest cursor_pools / pcent to decide whether a pool has remaining.
    if (Get-Command Get-BobCursorAgentWeeklyRemaining -ErrorAction SilentlyContinue) {
        try {
            $localDoc = Get-BobCursorAgentWeeklyRemaining
            if ($localDoc) {
                $fromLocal = $null
                if (Get-Command Get-BobCursorGroupRemainFromLocalDoc -ErrorAction SilentlyContinue) {
                    $fromLocal = Get-BobCursorGroupRemainFromLocalDoc -LocalCursorDoc $localDoc -GroupId 'auto'
                }
                if ($null -eq $fromLocal -and $null -ne $localDoc.remaining_pct -and [string]$localDoc.remaining_pct -ne '') {
                    try { $fromLocal = [int]$localDoc.remaining_pct } catch { }
                }
                if ($null -ne $fromLocal) { return [int]$fromLocal }
            }
        }
        catch { }
    }
    # Fallback: last TipForm snapshot (already local-preferring via Get-BobCursorPoolsForTray).
    $snap = $script:lastFuelSnapshot
    if (-not $snap) { return $null }
    $autoIds = @('auto', 'low-cost-models', 'cursor-models')
    $bestAuto = $null
    $bestAny = $null
    foreach ($p in @($snap.cursor_pools)) {
        if (-not $p) { continue }
        if ($null -eq $p.remaining_pct -or [string]$p.remaining_pct -eq '') { continue }
        try { $v = [int]$p.remaining_pct } catch { continue }
        if ($null -eq $bestAny -or $v -gt $bestAny) { $bestAny = $v }
        $gid = [string]$p.group_id
        if (-not $gid -and $p.id) { $gid = [string]$p.id }
        $gid = $gid.ToLowerInvariant()
        if ($autoIds -contains $gid) {
            if ($null -eq $bestAuto -or $v -gt $bestAuto) { $bestAuto = $v }
        }
    }
    if ($null -ne $bestAuto) { return $bestAuto }
    if ($null -ne $snap.account_remaining_pct -and [string]$snap.account_remaining_pct -ne '') {
        try { return [int]$snap.account_remaining_pct } catch { }
    }
    return $bestAny
}

function Test-BobTrayAgentFuelExhausted {
    param([string]$Kind)
    $k = ([string]$Kind).ToLowerInvariant()
    if ($k -eq 'grok') {
        # FR #356: blank/missing is NOT exhausted (dialog); it is unknown -> stop elsewhere.
        $decision = Resolve-BobTrayGrokFuelAtStart
        return ($decision.action -eq 'prompt-session')
    }
    $remain = $null
    if ($k -eq 'cursor') { $remain = Get-BobTrayCursorFuelRemaining }
    # Cursor: unknown/null local remaining => do not block (host may have no Cursor login).
    if ($null -eq $remain) { return $false }
    return ($remain -le 0)
}

# FR #8719 / BOB-23: MarchHare Cursor token gate uses fleet-cursor-private.json (si@ntsa.uk),
# never Get-BobTrayCursorFuelRemaining (local box). Fail-when is "gates on local box only".
function Test-BobTrayMarchHareCursorExhausted {
    param(
        [string]$InstallRoot = ''
    )
    $roots = New-Object System.Collections.Generic.List[string]
    foreach ($c in @(
            $InstallRoot,
            $script:RepoRoot,
            $env:BOB_DIGEST_HOME,
            $env:BOB_HOME,
            $(if ($script:RepoRoot) { Join-Path $script:RepoRoot 'home' } else { '' })
        )) {
        $t = ([string]$c).Trim()
        if ($t -and -not $roots.Contains($t)) { [void]$roots.Add($t) }
    }
    foreach ($root in $roots) {
        $path = Join-Path $root 'fleet-cursor-private.json'
        if (-not (Test-Path -LiteralPath $path)) { continue }
        try {
            $raw = Get-Content -LiteralPath $path -Raw -ErrorAction Stop
            $doc = $raw | ConvertFrom-Json
        }
        catch { continue }
        if (-not $doc) { continue }
        $fresh = $false
        try { $fresh = [bool]$doc.fresh } catch { $fresh = $false }
        if (-not $fresh) { continue }
        $rem = $null
        try {
            if ($null -ne $doc.remaining -and [string]$doc.remaining -ne '') {
                $rem = [int]$doc.remaining
            }
        }
        catch { $rem = $null }
        if ($null -eq $rem) { continue }
        return ($rem -le 0)
    }
    return $false
}

function Show-BobTrayMarchHareCursorGateDialog {
    Write-TrayLog 'agents: MarchHare Cursor tokens exhausted - dialog + quit (FR #8719 / BOB-23)'
    try {
        [void][System.Windows.Forms.MessageBox]::Show(
            "MarchHare has no Cursor tokens remaining.`r`nNot starting a Cursor seat (fleet si@ntsa.uk meter).",
            'Bobiverse — MarchHare Cursor tokens',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning
        )
    }
    catch { }
}

# FR #8733 / BOB-28: Workers > Open Code — dialog + quit when free and paid are both exhausted.
# Null / missing free or go (paid) does not gate. Fixture free=0 paid/go=0 trips the gate.
function Test-BobTrayOpenCodePaidExhausted {
    param(
        [string]$InstallRoot = '',
        [string]$FuelPath = ''
    )
    $path = ([string]$FuelPath).Trim()
    if (-not $path) { $path = ([string]$env:BOB_OPENCODE_FUEL_FILE).Trim() }
    if (-not $path) { $path = ([string]$env:BOB_OPENCODE_FUEL_CACHE_FILE).Trim() }
    if (-not $path) {
        $root = ([string]$InstallRoot).Trim()
        if (-not $root) { $root = ([string]$script:RepoRoot).Trim() }
        if ($root) { $path = Join-Path $root 'run\opencode-fuel.json' }
    }
    if (-not $path -or -not (Test-Path -LiteralPath $path)) { return $false }
    try {
        $raw = Get-Content -LiteralPath $path -Raw -ErrorAction Stop
        $doc = $raw | ConvertFrom-Json
    }
    catch { return $false }
    if (-not $doc) { return $false }
    $free = $null
    $paid = $null
    try {
        if ($null -ne $doc.free -and [string]$doc.free -ne '') { $free = [int]$doc.free }
        elseif ($null -ne $doc.'opencode-free' -and [string]$doc.'opencode-free' -ne '') { $free = [int]$doc.'opencode-free' }
    }
    catch { $free = $null }
    try {
        if ($null -ne $doc.go -and [string]$doc.go -ne '') { $paid = [int]$doc.go }
        elseif ($null -ne $doc.paid -and [string]$doc.paid -ne '') { $paid = [int]$doc.paid }
        elseif ($null -ne $doc.'opencode-go' -and [string]$doc.'opencode-go' -ne '') { $paid = [int]$doc.'opencode-go' }
    }
    catch { $paid = $null }
    if ($null -eq $free -or $null -eq $paid) { return $false }
    return ($free -le 0 -and $paid -le 0)
}

function Show-BobTrayOpenCodePaidExhaustedDialog {
    Write-TrayLog 'Workers Open Code: paid exhausted dialog + quit (FR #8733 / BOB-28)'
    try {
        [void][System.Windows.Forms.MessageBox]::Show(
            'OpenCode free and paid fuel are exhausted. Not starting an OpenCode seat.',
            'Bobiverse - Open Code',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning
        )
    }
    catch { }
}

function Show-BobTraySessionApiKeyDialog {
    param(
        [string]$Title = 'Session API key',
        [string]$Prompt = 'No remaining tokens. Enter an API key for this start only (not saved).'
    )
    $form = New-Object System.Windows.Forms.Form
    $form.Text = $Title
    $form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedDialog
    $form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
    $form.MinimizeBox = $false
    $form.MaximizeBox = $false
    $form.ShowInTaskbar = $true
    $form.TopMost = $true
    $form.ClientSize = New-Object System.Drawing.Size 440, 150
    $lbl = New-Object System.Windows.Forms.Label
    $lbl.AutoSize = $false
    $lbl.Location = New-Object System.Drawing.Point 12, 12
    $lbl.Size = New-Object System.Drawing.Size 416, 48
    $lbl.Text = $Prompt
    $tb = New-Object System.Windows.Forms.TextBox
    $tb.Location = New-Object System.Drawing.Point 12, 68
    $tb.Size = New-Object System.Drawing.Size 416, 24
    $tb.UseSystemPasswordChar = $true
    $ok = New-Object System.Windows.Forms.Button
    $ok.Text = 'OK'
    $ok.DialogResult = [System.Windows.Forms.DialogResult]::OK
    $ok.Location = New-Object System.Drawing.Point 272, 108
    $ok.Size = New-Object System.Drawing.Size 75, 28
    $cancel = New-Object System.Windows.Forms.Button
    $cancel.Text = 'Cancel'
    $cancel.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
    $cancel.Location = New-Object System.Drawing.Point 353, 108
    $cancel.Size = New-Object System.Drawing.Size 75, 28
    $form.AcceptButton = $ok
    $form.CancelButton = $cancel
    $form.Controls.AddRange(@($lbl, $tb, $ok, $cancel))
    try {
        $result = $form.ShowDialog()
        if ($result -ne [System.Windows.Forms.DialogResult]::OK) { return $null }
        $key = [string]$tb.Text
        if ([string]::IsNullOrWhiteSpace($key)) { return $null }
        return $key.Trim()
    }
    finally {
        try { $tb.Text = '' } catch { }
        try { $form.Dispose() } catch { }
    }
}

function Start-BobTrayAgentWatch {
    param($Agent)
    # FR #2523: bob-worker is the only shop build seat. Do not spawn Watch-AgentHealth alongside it.
    if (Get-Command Test-BobWorkerProductActive -ErrorAction SilentlyContinue) {
        if (Test-BobWorkerProductActive -InstallRoot $RepoRoot) {
            Write-TrayLog 'agents: FR #2523 refusing Watch-AgentHealth start - bob-worker.exe is installed; use tray Agent (bob-worker)'
            try {
                [void][System.Windows.Forms.MessageBox]::Show(
                    "bob-worker is installed on this box.`r`nUse the tray Agent item (bob-worker) for shop seats.`r`nLegacy Watch-AgentHealth is disabled alongside bob-worker (FR #2523).",
                    'Bob Fleet Agents',
                    [System.Windows.Forms.MessageBoxButtons]::OK,
                    [System.Windows.Forms.MessageBoxIcon]::Information
                )
            }
            catch { }
            return
        }
    }
    if (-not (Test-BobTrayAgentMonitorReady)) {
        Initialize-BobTrayAgentSetup $Agent
        return
    }
    # #285 + CAST IRON (Simon 2026-09-27): hide the watch PowerShell host; agent TUI
    # must be visible (Build-BobWatchSeatLaunchArgs passes -Windows on, never off).
    # Direct -WatchWorker avoids an outer re-spawn.
    $ps1 = Join-Path $script:agentmonitorDir 'Watch-AgentHealth.exe'
    if (-not (Test-Path -LiteralPath $ps1)) {
        Write-TrayLog ('agents: missing Watch-AgentHealth.exe under ' + $script:agentMonitorDir)
        return
    }
    $slotHelpers = Join-Path $RepoRoot 'tools\Bob-WatchSeatSlot.ps1'
    if (-not (Test-Path -LiteralPath $slotHelpers)) {
        $slotHelpers = Join-Path $PSScriptRoot 'Bob-WatchSeatSlot.ps1'
    }
    if (Test-Path -LiteralPath $slotHelpers) {
        . $slotHelpers
    }
    else {
        Write-TrayLog 'agents: missing Bob-WatchSeatSlot.ps1 (FR #345)'
        return
    }
    $kind = ([string]$Agent.kind).ToLowerInvariant()
    $sessionEnv = $null
    # FR #8719 / BOB-23: MarchHare fleet meter before any local Cursor fuel / BYOK prompt.
    if ($kind -eq 'cursor' -and (Test-BobTrayMarchHareCursorExhausted -InstallRoot $RepoRoot)) {
        Show-BobTrayMarchHareCursorGateDialog
        return
    }
    # FR #8733 / BOB-28: Open Code free+paid exhausted → dialog + quit.
    if ($kind -eq 'opencode' -and (Test-BobTrayOpenCodePaidExhausted -InstallRoot $RepoRoot)) {
        Show-BobTrayOpenCodePaidExhaustedDialog
        return
    }
    if ($kind -eq 'grok') {
        # Local weekly first (CAST IRON); digest xai_weekly only fills nulls (FR #7498).
        $fuel = Resolve-BobTrayGrokFuelAtStart
        if ($fuel.action -eq 'stop-unknown') {
            $why = if ($fuel.reason) { [string]$fuel.reason } else { 'unknown' }
            Write-TrayLog ('agents: grok fuel_mode=unknown reason={0} - refusing keyless start' -f $why)
            try { Publish-BobTrayFuelMode -FuelMode 'unknown' } catch { }
            try {
                [void][System.Windows.Forms.MessageBox]::Show(
                    ("Grok Build availability is {0} ({1}). Not exhausted - fix local auth/billing freshness, then retry. Do not enter an API key unless the pool is confirmed at 0%." -f $(if ($fuel.availability) { $fuel.availability } else { 'unknown' }), $why),
                    'Grok fuel unknown',
                    [System.Windows.Forms.MessageBoxButtons]::OK,
                    [System.Windows.Forms.MessageBoxIcon]::Warning
                )
            }
            catch { }
            return
        }
        if ($fuel.action -eq 'prompt-session') {
            Write-TrayLog 'agents: grok fuel remaining 0 - requesting session XAI_API_KEY dialog'
            $key = Show-BobTraySessionApiKeyDialog -Title 'Grok session API key' -Prompt "No Grok tokens remaining on this machine.`r`nEnter XAI_API_KEY for this start only (not saved; process-scoped for the child only)."
            if (-not $key) {
                Write-TrayLog 'agents: no tokens - dialog cancelled; nothing started'
                try { Publish-BobTrayFuelMode -FuelMode 'session-key' } catch { }
                try {
                    [void][System.Windows.Forms.MessageBox]::Show(
                        'no tokens',
                        'Grok seat',
                        [System.Windows.Forms.MessageBoxButtons]::OK,
                        [System.Windows.Forms.MessageBoxIcon]::Information
                    )
                }
                catch { }
                return
            }
            $sessionEnv = New-BobTrayGrokSessionEnv -ApiKey $key
            try { Publish-BobTrayFuelMode -FuelMode 'session-key' } catch { }
        }
        else {
            Write-TrayLog ('agents: grok fuel_mode=pool remaining={0}' -f $fuel.remaining)
            try { Publish-BobTrayFuelMode -FuelMode 'pool' } catch { }
        }
    }
    elseif (Test-BobTrayAgentFuelExhausted -Kind $kind) {
        if ($kind -eq 'cursor') {
            # FR #10001: this machine's CURSOR_API_KEY or ~/.cursor login. Do not prompt when either is present.
            $cred = Resolve-BobCursorSeatCredential
            if ($cred.Source -eq 'local-env') {
                $key = [Environment]::GetEnvironmentVariable('CURSOR_API_KEY', 'User')
                if ([string]::IsNullOrWhiteSpace($key)) {
                    $key = [Environment]::GetEnvironmentVariable('CURSOR_API_KEY', 'Process')
                }
                Write-TrayLog 'agents: cursor using local CURSOR_API_KEY (value not logged)'
                $sessionEnv = @{ CURSOR_API_KEY = $key }
                $key = $null
            }
            elseif ($cred.Source -eq 'local-login') {
                Write-TrayLog 'agents: cursor using local login (~/.cursor); no session key dialog'
            }
            else {
            Write-TrayLog 'agents: cursor fuel remaining 0 - requesting session CURSOR_API_KEY dialog'
            $key = Show-BobTraySessionApiKeyDialog -Title 'Cursor session API key' -Prompt "No Cursor tokens remaining (auto / cursor_pools).`r`nEnter CURSOR_API_KEY for this start only (not saved; process-scoped for the child only)."
            if (-not $key) {
                Write-TrayLog 'agents: no tokens - dialog cancelled; nothing started'
                try {
                    [void][System.Windows.Forms.MessageBox]::Show(
                        'no tokens',
                        'Cursor seat',
                        [System.Windows.Forms.MessageBoxButtons]::OK,
                        [System.Windows.Forms.MessageBoxIcon]::Information
                    )
                }
                catch { }
                return
            }
            $sessionEnv = @{ CURSOR_API_KEY = $key }
            }
        }
    }
    $ps = $ps1
    # FR #345: explicit next free slot + -IrcHome (pairs AgentMonitor #97)
    try {
        $pick = Resolve-BobWatchNextFreeSlot -Kind $kind -ExcludePid $PID
    }
    catch {
        Write-TrayLog ('agents: no free slot: ' + $_.Exception.Message)
        try {
            $script:notifyIcon.ShowBalloonTip(8000, 'Bob Fleet Agents', ('No free {0} watch slot' -f $kind), [System.Windows.Forms.ToolTipIcon]::Error)
        }
        catch { }
        return
    }
    New-Item -ItemType Directory -Force -Path $pick.IrcHome | Out-Null
    # CAST IRON (Simon 2026-09-23): tray/agent links ALWAYS -New (skills + prompt), never resume.
    # Cursor always --model auto (Simon 2026-09-23).
    # FR #369 / #102: always pass -Cwd (per-machine bob-seat-work; never live \ai).
    # FR #345: explicit slot + -IrcHome.
    $cwd = Get-BobTrayWatchWorkspace -FallbackRoot $script:agentMonitorDir
    $launchArgs = Build-BobWatchSeatLaunchArgs -ScriptPath $ps1 -Kind $kind -Slot $pick.Slot -IrcHome $pick.IrcHome -New -Cwd $cwd
    Write-TrayLog ('agents: launch {0} NEW slot={1} home={2} cwd={3} model={4} sessionKey={5}' -f $Agent.kind, $pick.Slot, $pick.IrcHome, $cwd, $(if ($kind -eq 'cursor') { 'auto' } else { 'n/a' }), $(if ($sessionEnv) { 'yes' } else { 'no' }))
    Write-BobTrayStartLog -Action 'tray-start' -Fields @{
        kind = $kind
        slot = $pick.Slot
        home = $pick.IrcHome
        cwd  = $cwd
    }
    $child = Start-BobTrayProcessWithSessionEnv -FilePath $ps -ArgumentList $launchArgs -WorkingDirectory $script:agentMonitorDir -SessionEnv $sessionEnv
    # FR #7907: secret-free marker while a legacy Cursor key is in the child only.
    if ($sessionEnv -and $sessionEnv.ContainsKey('CURSOR_API_KEY') -and $child -and $child.Id) {
        try {
            $markerDir = Join-Path $env:LOCALAPPDATA 'Bobiverse\tray\run'
            New-Item -ItemType Directory -Force -Path $markerDir | Out-Null
            $markerPath = Join-Path $markerDir 'cursor-key-override.json'
            $markerObj = [ordered]@{
                source     = 'api_key'
                pid        = [int]$child.Id
                written_at = [DateTime]::UtcNow.ToString('o')
            }
            $markerJson = ($markerObj | ConvertTo-Json -Compress)
            [IO.File]::WriteAllText($markerPath, $markerJson, (New-Object System.Text.UTF8Encoding $false))
            $child.EnableRaisingEvents = $true
            Register-ObjectEvent -InputObject $child -EventName Exited -MessageData $markerPath -Action {
                try { Remove-Item -LiteralPath $Event.MessageData -Force -ErrorAction SilentlyContinue } catch { }
            } | Out-Null
        }
        catch { }
    }
    Watch-BobTrayAgentWatchEarlyExit -Process $child -Seconds 10 -BootstrapLog (Join-Path $env:TEMP 'Watch-AgentHealth-start.log')
    # Async verify (do not block tray UI long): background job checks identity
    $verifyScript = {
        param($Kind, $Slot, $SeatIrcHome, $Helpers, $RepoRoot)
        . $Helpers
        $v = Test-BobWatchSeatIdentityOk -Kind $Kind -Slot $Slot -ExpectedHome $SeatIrcHome -TimeoutSec 60
        $logLine = if ($v.ok) {
            'tray-verify-ok'
        }
        else {
            'tray-verify-fail'
        }
        Write-BobTrayStartLog -Action $logLine -Fields @{
            kind   = $Kind
            slot   = $Slot
            home   = $SeatIrcHome
            nick   = $v.nick
            reason = $v.reason
        }
        if (-not $v.ok) {
            $null = Stop-BobWatchSeatByHome -IrcHome $SeatIrcHome -Reason ('tray-verify-fail: ' + $v.reason)
        }
        return $v
    }
    try {
        Start-Job -ScriptBlock $verifyScript -ArgumentList @($kind, $pick.Slot, $pick.IrcHome, $slotHelpers, $RepoRoot) | Out-Null
    }
    catch {
        # Fallback synchronous short wait if jobs blocked
        $v = Test-BobWatchSeatIdentityOk -Kind $kind -Slot $pick.Slot -ExpectedHome $pick.IrcHome -TimeoutSec 15
        if (-not $v.ok) {
            Write-TrayLog ('agents: verify fail slot={0} {1}' -f $pick.Slot, $v.reason)
            try {
                $script:notifyIcon.ShowBalloonTip(10000, 'Bob Fleet Agents', ('Seat {0} identity failed: {1}' -f $pick.Slot, $v.reason), [System.Windows.Forms.ToolTipIcon]::Error)
            }
            catch { }
            [void](Stop-BobWatchSeatByHome -IrcHome $pick.IrcHome -Reason $v.reason)
        }
        else {
            Write-TrayLog ('agents: verify ok slot={0} nick={1}' -f $pick.Slot, $v.nick)
        }
    }
}

function Stop-BobTrayAgentWatchSeat {
    param(
        [ValidateSet('cursor', 'grok')][string]$Kind,
        [int]$Slot
    )
    $slotHelpers = Join-Path $RepoRoot 'tools\Bob-WatchSeatSlot.ps1'
    if (-not (Test-Path -LiteralPath $slotHelpers)) {
        $slotHelpers = Join-Path $PSScriptRoot 'Bob-WatchSeatSlot.ps1'
    }
    if (-not (Test-Path -LiteralPath $slotHelpers)) {
        Write-TrayLog 'agents: stop missing Bob-WatchSeatSlot.ps1'
        return
    }
    . $slotHelpers
    $seatHomePath = Get-BobWatchSeatHomePath -Kind $Kind -Slot $Slot
    $st = Read-BobWatchSeatState -StatePath (Get-BobWatchSeatStatePath -Kind $Kind -Slot $Slot)
    if ($st -and $st.ircHome) { $seatHomePath = [string]$st.ircHome }
    $stop = Stop-BobWatchSeatByHome -IrcHome $seatHomePath -Reason 'tray-stop'
    Write-BobTrayStartLog -Action 'tray-stop' -Fields @{
        kind   = $Kind
        slot   = $Slot
        home   = $seatHomePath
        ok     = $stop.ok
        killed = $stop.killed
        reason = $stop.reason
    }
    Write-TrayLog ('agents: stop {0} slot={1} ok={2} killed={3} {4}' -f $Kind, $Slot, $stop.ok, $stop.killed, $stop.reason)
    if (-not $stop.ok) {
        try {
            $script:notifyIcon.ShowBalloonTip(8000, 'Bob Fleet Agents', $stop.reason, [System.Windows.Forms.ToolTipIcon]::Warning)
        }
        catch { }
    }
}

function Invoke-BobTrayAgent {
    param($Agent)
    # FR #2523: same gate as Start-BobTrayAgentWatch (bob-worker product wins).
    if (Get-Command Test-BobWorkerProductActive -ErrorAction SilentlyContinue) {
        if (Test-BobWorkerProductActive -InstallRoot $RepoRoot) {
            Write-TrayLog 'agents: FR #2523 Invoke-BobTrayAgent blocked - bob-worker active'
            return
        }
    }
    if (-not (Test-BobTrayAgentInstalled $Agent)) {
        Initialize-BobTrayAgentSetup $Agent
        return
    }
    if (-not (Test-BobTrayAgentMonitorReady)) {
        Initialize-BobTrayAgentSetup $Agent
        return
    }
    Start-BobTrayAgentWatch $Agent
}

function Get-BobTrayVisionaryCloneRoot {
    foreach ($c in @('D:\ai\skills-visionary', 'C:\ai\skills-visionary', 'C:\src\skills-visionary')) {
        if (Test-Path -LiteralPath (Join-Path $c '.grok\skills\visionary\SKILL.md')) {
            return [IO.Path]::GetFullPath($c)
        }
    }
    return $null
}

function Sync-BobTrayVisionarySkills {
    # Plan seats load visionary ONLY from https://github.com/SimonBarnett/skills-visionary
    # (sister pack may include git-setup slice; do not pull agentic_build skills here).
    $installer = Join-Path $RepoRoot 'tools\Install-VisionarySkills.ps1'
    if (-not (Test-Path -LiteralPath $installer)) {
        throw "missing $installer"
    }
    $ps = (Get-Command powershell.exe).Source
    $out = & $ps -NoProfile -ExecutionPolicy Bypass -File $installer -Pull 2>&1
    $code = $LASTEXITCODE
    foreach ($line in @($out)) { Write-TrayLog ('visionary: ' + $line) }
    $root = Get-BobTrayVisionaryCloneRoot
    if ($code -ne 0) {
        # A failed refresh must not block Plan when a previous skills-visionary copy exists:
        # launch with that copy and log the warning (the dialog is only for "nothing to load").
        if ($root) {
            Write-TrayLog ('plan: WARNING visionary sync failed (exit {0}); launching with existing copy {1}' -f $code, $root)
            return $root
        }
        $why = @(@($out) | ForEach-Object { [string]$_ } | Where-Object { $_ -match '\S' } | Select-Object -First 1)
        $detail = if ($why.Count) { ': ' + ([string]$why[0]).Trim() } else { '' }
        throw ('Install-VisionarySkills failed (exit {0}){1}' -f $code, $detail)
    }
    if ($root) { return $root }
    throw 'skills-visionary clone not found after sync'
}

function Resolve-BobTrayGrokCliExe {
    $p = Join-Path $env:USERPROFILE '.grok\bin\agent.exe'
    if (Test-Path -LiteralPath $p) { return $p }
    $cmd = Get-Command agent.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd -and $cmd.Source) { return [string]$cmd.Source }
    return $null
}

function Resolve-BobTrayCursorAgentCmd {
    $p = Join-Path $env:LOCALAPPDATA 'cursor-agent\agent.cmd'
    if (Test-Path -LiteralPath $p) { return $p }
    $cmd = Get-Command agent.cmd, cursor-agent.cmd -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd -and $cmd.Source) { return [string]$cmd.Source }
    return $null
}

function Initialize-BobTrayConsoleLauncher {
    # CreateProcess + CREATE_NEW_CONSOLE with an explicit child environment block.
    # .NET ProcessStartInfo cannot ask for a NEW console when UseShellExecute=false (needed for
    # child-only env), and Start-Process has no -Environment on PS 5.1.
    if ('BobTray.ConsoleLauncher' -as [type]) { return }
    Add-Type -TypeDefinition @'
using System;
using System.Collections;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
namespace BobTray {
public static class ConsoleLauncher {
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct STARTUPINFO {
        public int cb; public string lpReserved; public string lpDesktop; public string lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
        public short wShowWindow, cbReserved2;
        public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError;
    }
    [StructLayout(LayoutKind.Sequential)]
    struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool CreateProcessW(string app, StringBuilder cmd, IntPtr pa, IntPtr ta, bool inherit,
        uint flags, IntPtr env, string cwd, ref STARTUPINFO si, out PROCESS_INFORMATION pi);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    const uint CREATE_NEW_CONSOLE = 0x00000010;
    const uint CREATE_UNICODE_ENVIRONMENT = 0x00000400;
    // FR #8568: break away from parent job objects (monitor/shell kill-on-close).
    const uint CREATE_BREAKAWAY_FROM_JOB = 0x01000000;
    // FR #9078: Access Denied when the parent job forbids breakaway (e.g. schtasks TipForm).
    const int ERROR_ACCESS_DENIED = 5;
    public static int Start(string app, string commandLine, string cwd, string title, IDictionary overrides) {
        var env = new SortedDictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (DictionaryEntry e in Environment.GetEnvironmentVariables()) { env[(string)e.Key] = (string)e.Value; }
        if (overrides != null) {
            foreach (DictionaryEntry e in overrides) {
                string k = Convert.ToString(e.Key);
                if (e.Value == null) { env.Remove(k); } else { env[k] = Convert.ToString(e.Value); }
            }
        }
        var sb = new StringBuilder();
        foreach (var kv in env) { sb.Append(kv.Key).Append('=').Append(kv.Value).Append('\0'); }
        sb.Append('\0');
        IntPtr block = Marshal.StringToHGlobalUni(sb.ToString());
        sb.Clear();
        try {
            string cwdArg = string.IsNullOrEmpty(cwd) ? null : cwd;
            var si = new STARTUPINFO();
            si.cb = Marshal.SizeOf(typeof(STARTUPINFO));
            si.lpTitle = string.IsNullOrEmpty(title) ? null : title;
            PROCESS_INFORMATION pi;
            if (!CreateProcessW(app, new StringBuilder(commandLine), IntPtr.Zero, IntPtr.Zero, false,
                    CREATE_NEW_CONSOLE | CREATE_UNICODE_ENVIRONMENT | CREATE_BREAKAWAY_FROM_JOB, block,
                    cwdArg, ref si, out pi)) {
                int err = Marshal.GetLastWin32Error();
                if (err != ERROR_ACCESS_DENIED) {
                    throw new System.ComponentModel.Win32Exception(err);
                }
                // FR #9078: retry without BREAKAWAY. Seat stays in the parent job and can die
                // if that job closes with KILL_ON_JOB_CLOSE (weaker than FR #8568 breakaway).
                si = new STARTUPINFO();
                si.cb = Marshal.SizeOf(typeof(STARTUPINFO));
                si.lpTitle = string.IsNullOrEmpty(title) ? null : title;
                if (!CreateProcessW(app, new StringBuilder(commandLine), IntPtr.Zero, IntPtr.Zero, false,
                        CREATE_NEW_CONSOLE | CREATE_UNICODE_ENVIRONMENT, block,
                        cwdArg, ref si, out pi)) {
                    throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                }
            }
            CloseHandle(pi.hThread);
            CloseHandle(pi.hProcess);
            return pi.dwProcessId;
        }
        finally { Marshal.FreeHGlobal(block); }
    }
}
}
'@
}

function Start-BobTrayVisibleProcessWithSessionEnv {
    # Plan seats: the TUI needs its OWN visible console window. The tray is a hidden powershell
    # (-WindowStyle Hidden) that owns a hidden console. ProcessStartInfo UseShellExecute=false +
    # CreateNoWindow=false does not create a console: the plan agent.exe attached to the tray's
    # hidden console and ran invisibly ("plan mode does not start"). Start-Process (no session key)
    # joined -ArgumentList unquoted on PS 5.1, splitting --rules into words.
    # Now: CreateProcess CREATE_NEW_CONSOLE, Windows-quoted args, session key only in the child's
    # environment block (never tray / User / Machine env, never on disk).
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$ArgumentList,
        [string]$WorkingDirectory,
        [hashtable]$SessionEnv,
        [string]$Title = 'Plan seat'
    )
    Initialize-BobTrayConsoleLauncher
    $argStr = ConvertTo-BobTrayProcessArgumentString -ArgumentList $ArgumentList
    $app = $FilePath
    $cmdLine = ('"{0}" {1}' -f $FilePath, $argStr)
    if ([IO.Path]::GetExtension($FilePath) -match '^\.(cmd|bat)$') {
        # CreateProcess cannot run a batch file directly: cmd.exe /d /s /c ""x.cmd" args"
        $app = $env:ComSpec
        if (-not $app) { $app = Join-Path $env:WINDIR 'System32\cmd.exe' }
        $cmdLine = ('"{0}" /d /s /c ""{1}" {2}"' -f $app, $FilePath, $argStr)
    }
    $overrides = @{}
    if ($SessionEnv) {
        foreach ($k in @($SessionEnv.Keys)) { $overrides[[string]$k] = [string]$SessionEnv[$k] }
    }
    $childPid = [BobTray.ConsoleLauncher]::Start($app, $cmdLine, $WorkingDirectory, $Title, $overrides)
    $overrides = $null
    $proc = $null
    try { $proc = [System.Diagnostics.Process]::GetProcessById($childPid) }
    catch { $proc = [pscustomobject]@{ Id = $childPid; HasExited = $true } }
    Write-TrayLog ('plan: started pid={0} (own console) {1}' -f $childPid, (Split-Path -Leaf $FilePath))
    Register-BobTrayGrokSession -Process $proc -SessionEnv $SessionEnv
    return $childPid
}

function Test-BobTrayJeevesDrive {
    # FR #8686 / BOB-36: J: must be mapped. Pass -DriveRoot in a fixture; the menu uses the default.
    param([string]$DriveRoot = 'J:\')
    if ([string]::IsNullOrWhiteSpace($DriveRoot)) { return $false }
    return [bool](Test-Path -LiteralPath $DriveRoot)
}

function Start-BobTrayPriorityExe {
    # FR #8699 / BOB-50: vendored PriorityAgent.exe.
    # Weights row Priority from live GET /bob/v1/models (model, context, effort).
    $exe = Join-Path $RepoRoot 'vendor\priority\PriorityAgent.exe'
    $model = Get-BobTrayWeightsLaunchField -AgentName 'Priority' -Field 'model'
    $context = Get-BobTrayWeightsLaunchField -AgentName 'Priority' -Field 'context'
    $effort = Get-BobTrayWeightsLaunchField -AgentName 'Priority' -Field 'effort'
    Write-TrayLog ("priority-models webhook model=$model context=$context effort=$effort source=models-webhook")
    if (-not $model) {
        Write-TrayLog 'priority refuse reason=weights-model-missing'
        [void][System.Windows.Forms.MessageBox]::Show(
            'Weights has no Priority model (GET /bob/v1/models). Save Weights, then try again.',
            'Priority - model',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning)
        return
    }
    if ($context) { Write-TrayLog ("priority-models context-not-passed unsupported-by-cli context=$context") }
    Write-TrayLog ('Priority: start exe ' + $exe)
    if (-not (Test-Path -LiteralPath $exe)) {
        Write-TrayLog ('Priority exe missing: ' + $exe)
        return
    }
    $pargs = @('--model', $model)
    if ($context) { $pargs += @('--context', $context) }
    if ($effort) { $pargs += @('--effort', $effort) }
    Start-Process -FilePath $exe -ArgumentList $pargs -WorkingDirectory (Split-Path -Parent $exe) | Out-Null
}

function Test-BobTrayPriorityFuelEmpty {
    # FR #8698 / BOB-52: true when this box's fuel file says remaining_pct <= 0 or status empty.
    # Missing file = unknown = allow (do not block).
    param([string]$FuelPath)
    if ([string]::IsNullOrWhiteSpace($FuelPath)) { return $false }
    if (-not (Test-Path -LiteralPath $FuelPath)) { return $false }
    try { $doc = Get-Content -Raw -LiteralPath $FuelPath | ConvertFrom-Json } catch { return $false }
    $st = ([string]$doc.status).Trim().ToLowerInvariant()
    if ($st -in @('empty', 'exhausted', 'out-of-fuel', 'out_of_fuel')) { return $true }
    foreach ($k in @('remaining_pct', 'remaining', 'tokens_remaining')) {
        $v = $doc.$k
        if ($null -eq $v -or [string]$v -eq '') { continue }
        return ([int]$v -le 0)
    }
    return $false
}

function Test-BobTrayPlanFuelEmpty {
    # FR #8692 / BOB-46: true when this box's fuel file says remaining_pct <= 0 or status empty.
    param([string]$FuelPath)
    if ([string]::IsNullOrWhiteSpace($FuelPath)) { return $false }
    if (-not (Test-Path -LiteralPath $FuelPath)) { return $false }
    try { $doc = Get-Content -Raw -LiteralPath $FuelPath | ConvertFrom-Json } catch { return $false }
    $st = ([string]$doc.status).Trim().ToLowerInvariant()
    if ($st -in @('empty', 'exhausted', 'out-of-fuel', 'out_of_fuel')) { return $true }
    foreach ($k in @('remaining_pct', 'remaining', 'tokens_remaining')) {
        $v = $doc.$k
        if ($null -eq $v -or [string]$v -eq '') { continue }
        return ([int]$v -le 0)
    }
    return $false
}

function Start-BobTrayJeevesExe {
    # FR #9689 / #11433: vendored JeevesAgent.exe (not bob-worker --mode jeeves).
    $exe = Join-Path $RepoRoot 'vendor\jeeves\JeevesAgent.exe'
    $jeevesCwd = 'J:\'
    $model = Get-BobTrayWeightsLaunchField -AgentName 'Jeeves' -Field 'model'
    $context = Get-BobTrayWeightsLaunchField -AgentName 'Jeeves' -Field 'context'
    $effort = Get-BobTrayWeightsLaunchField -AgentName 'Jeeves' -Field 'effort'
    Write-TrayLog ("jeeves-models webhook model=$model context=$context effort=$effort source=models-webhook")
    if (-not $model) {
        Write-TrayLog 'jeeves refuse reason=weights-model-missing'
        [void][System.Windows.Forms.MessageBox]::Show(
            'Weights has no Jeeves model (GET /bob/v1/models). Save Weights, then try again.',
            'Bob - Jeeves',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning)
        return
    }
    if ($context) { Write-TrayLog ("jeeves-models context-not-passed unsupported-by-cli context=$context") }
    Write-TrayLog 'jeeves-dag lazy root=J:\.grok\skills'
    Write-TrayLog 'jeeves-mcp path=J:\.grok\skills'
    Write-TrayLog 'cwd J:'
    Write-TrayLog ('Jeeves: start exe ' + $exe)
    if (-not (Test-Path -LiteralPath $exe)) {
        Write-TrayLog ('Jeeves exe missing: ' + $exe)
        return
    }
    $pargs = @('--install-root', $RepoRoot, '--model', $model)
    if ($context) { $pargs += @('--context', $context) }
    if ($effort) { $pargs += @('--effort', $effort) }
    Start-Process -FilePath $exe -ArgumentList $pargs -WorkingDirectory $jeevesCwd | Out-Null
}

function Start-BobTrayPlanExe {
    # FR #8693 / BOB-44 + FR #9271 / BOB-TRAY-UI-10 + FR #9605: vendor\plan\PlanAgent.exe (Pack/Sync mirror).
    # Do not fall back to bob-worker --mode plan or plan\PlanAgent.exe.
    # FR #9661: pass --root <install>\plan (+ PLAN_AGENT_ROOT); vendor exe FATAL without the plan seat tree.
    $exe = Join-Path $RepoRoot 'vendor\plan\PlanAgent.exe'
    $planRoot = Join-Path $RepoRoot 'plan'
    $agentsMd = Join-Path $planRoot 'AGENTS.md'
    $model = Get-BobTrayWeightsLaunchField -AgentName 'Plan' -Field 'model'
    $context = Get-BobTrayWeightsLaunchField -AgentName 'Plan' -Field 'context'
    $effort = Get-BobTrayWeightsLaunchField -AgentName 'Plan' -Field 'effort'
    Write-TrayLog ("plan-models webhook model=$model context=$context effort=$effort source=models-webhook")
    if (-not $model) {
        Write-TrayLog 'plan refuse reason=weights-model-missing'
        [void][System.Windows.Forms.MessageBox]::Show(
            'Weights has no Plan model (GET /bob/v1/models). Save Weights, then try again.',
            'Plan - model',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning)
        return
    }
    if ($context) { Write-TrayLog ("plan-models context-not-passed unsupported-by-cli context=$context") }
    $mcpDir = Join-Path $RepoRoot 'run'
    New-Item -ItemType Directory -Force -Path $mcpDir | Out-Null
    $mcpPath = Join-Path $mcpDir 'plan-mcp.json'
    $mcpUrl = 'https://plan.ntsa.uk/mcp'
    Set-Content -LiteralPath $mcpPath -Encoding utf8 -Value ('{"mcpServers":{"plan":{"url":"' + $mcpUrl + '"}}}')
    Write-TrayLog ('plan-mcp url=' + $mcpUrl + ' config=' + $mcpPath)
    Write-TrayLog ('Plan: start exe ' + $exe + ' --root ' + $planRoot)
    if (-not (Test-Path -LiteralPath $exe)) {
        Write-TrayLog ('Plan exe missing: ' + $exe)
        [void][System.Windows.Forms.MessageBox]::Show(
            ('PlanAgent.exe not found at:{0}{1}{0}{0}Install or repair the bob MSI (BOB-49 / skills-visionary PlanAgent).' -f [Environment]::NewLine, $exe),
            'Plan - missing exe',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning)
        return
    }
    if (-not (Test-Path -LiteralPath $agentsMd)) {
        Write-TrayLog ('Plan AGENTS.md missing: ' + $agentsMd)
        [void][System.Windows.Forms.MessageBox]::Show(
            ('Plan seat tree not found at:{0}{1}{0}{0}Install or repair the bob MSI (plan\AGENTS.md + .grok\skills).' -f [Environment]::NewLine, $agentsMd),
            'Plan - missing AGENTS.md',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Warning)
        return
    }
    # FR #2585 / #2590: do not embed quotes in ArgumentList values (they become part of --root).
    $prevPlanRoot = $env:PLAN_AGENT_ROOT
    $env:PLAN_AGENT_ROOT = $planRoot
    try {
        $pargs = @('--root', $planRoot, '--model', $model)
        if ($context) { $pargs += @('--context', $context) }
        if ($effort) { $pargs += @('--effort', $effort) }
        Start-Process -FilePath $exe -ArgumentList $pargs -WorkingDirectory (Split-Path -Parent $exe) | Out-Null
    } finally {
        if ($null -eq $prevPlanRoot) { Remove-Item Env:PLAN_AGENT_ROOT -ErrorAction SilentlyContinue }
        else { $env:PLAN_AGENT_ROOT = $prevPlanRoot }
    }
}

function Start-BobTrayWorkerExe {
    <#
    .SYNOPSIS
      Tray Agent / Plan click (t762u): start a NEW bob-worker.exe, which picks cursor > grok > key-dialog by token availability.
    .DESCRIPTION
      One plain click, no submenu. Every click starts a FRESH agent: no resume / continue / attach to any earlier session, window or
      process (t765u). The exe is copied to %LOCALAPPDATA%\Bobiverse\worker\bin\bob-worker-<hash>.exe and THAT copy is run, so a running
      seat never locks <install>\worker\bob-worker.exe and an MSI upgrade / uninstall is never blocked by (or kills) a seat.
      ONE window per click: the exe's own console hosts the agent (the agent inherits it; no second console, no watcher window); the exe owns the IRC relay, !bored,
      IRC-loss exit and hang restarts, and ending either the exe or the agent ends both. Plan = exe --mode plan (no IRC).
    #>
    param(
        [ValidateSet('agent', 'plan', 'jeeves')][string]$Mode,
        [ValidateSet('', 'auto', 'grok', 'cursor', 'opencode')][string]$Agent = '',
        [string]$SeatId = '',
        # FR #9346: default 'other' is fail-closed (blocked when empty-online.disabled).
        [string]$Trigger = 'other',
        [string]$Model = '',
        # FR #9586: Weights context/effort from GET /bob/v1/models into child SessionEnv.
        [string]$Effort = '',
        [string]$Context = '',
        [switch]$Quiet,
        [switch]$Restore
    )
    # FR #8719 / BOB-23: Workers > Cursor — MarchHare token gate (dialog + quit; not local box fuel).
    if ($Mode -eq 'agent' -and ([string]$Agent).ToLowerInvariant() -eq 'cursor') {
        if (Test-BobTrayMarchHareCursorExhausted -InstallRoot $RepoRoot) {
            Show-BobTrayMarchHareCursorGateDialog
            return
        }
    }
    try {
        # Shop seats are cloud clients inside bob-ear. The tray must not launch a desktop CLI
        # (bob-worker agent / grok / cursor / opencode), including menu, !startworker, empty-online
        # fill, and recycle restore. Plan and Jeeves clicks stay.
        if ($Mode -eq 'agent') {
            $cliMsg = 'Desktop CLI seats are not started by the tray. Cloud seats run inside bob-ear.'
            Write-TrayLog ('{0}: refused: desktop-cli trigger={1}' -f $Mode, $Trigger)
            if (-not $Quiet) { try { [void][System.Windows.Forms.MessageBox]::Show($cliMsg, 'Bobiverse', 'OK', 'Information') } catch { } }
            return 0
        }
        # FR #7669: seat target 0 refuses every start path. Running seats are not stopped here.
        if ($Mode -eq 'agent' -and (Test-BobTraySeatsOff)) {
            $offMsg = 'Seats are off on this machine (seat target 0).'
            Write-TrayLog ('{0}: refused: {1} trigger={2}' -f $Mode, $offMsg, $Trigger)
            if (-not $Quiet) { try { [void][System.Windows.Forms.MessageBox]::Show($offMsg, 'Bobiverse', 'OK', 'Information') } catch { } }
            return 0
        }
        # FR #9240 / #9346: empty-online.disabled blocks every non-manual trigger (fail-closed:
        # auto-start, restore-after-recycle, other, empty, unknown). TipForm menu / workers-* /
        # jeeves-menu and explicit !startworker stay allowed.
        if ($Mode -eq 'agent' -and (Get-Command Test-BobTrayEmptyOnlineBlocksAutoStart -ErrorAction SilentlyContinue)) {
            $blockAuto = $false
            try { $blockAuto = [bool](Test-BobTrayEmptyOnlineBlocksAutoStart -Root $RepoRoot -Trigger $Trigger) } catch {
                try {
                    $blockAuto = [bool]((Test-BobTrayEmptyOnlineDisabled -Root $RepoRoot) -and (Test-BobTraySeatStartTriggerIsAuto -Trigger $Trigger))
                } catch { $blockAuto = $false }
            }
            if ($blockAuto) {
                Write-TrayLog ('{0}: refused: empty-online.disabled blocks auto trigger={1}' -f $Mode, $Trigger)
                try {
                    if (Get-Command Write-BobTrayUnrequestedSeatStartIntake -ErrorAction SilentlyContinue) {
                        [void](Write-BobTrayUnrequestedSeatStartIntake -Root $RepoRoot -Trigger $Trigger -Site 'Start-BobTrayWorkerExe')
                    }
                } catch { }
                return 0
            }
        }
        # t815u / FR #2667: hard cap of 2 AGENT seats only (plan is uncapped; same as startworker / bob_worker)
        # FR #8403: -Restore replaces a seat the recycle just stopped (net-zero), so it must not
        # be refused by the cap; otherwise a batch recycle of >2 seats leaves the later seats stopped.
        if (-not $Restore) {
            $capRefusal = Get-BobTrayWorkerCapRefusal -Mode $Mode
            if ($capRefusal) {
                Write-TrayLog ('{0}: refused: {1}' -f $Mode, $capRefusal)
                if (-not $Quiet) { try { [void][System.Windows.Forms.MessageBox]::Show($capRefusal, 'Bobiverse', 'OK', 'Information') } catch { } }
                return 0
            }
        }
        $exe = Join-Path $RepoRoot 'worker\bob-worker.exe'
        if (-not (Test-Path -LiteralPath $exe)) {
            Write-TrayLog ('{0}: worker exe missing: {1} (reinstall the bob MSI)' -f $Mode, $exe)
            if (-not $Quiet) { try { [void][System.Windows.Forms.MessageBox]::Show(('bob-worker.exe is missing:{0}{1}{0}{0}Reinstall or upgrade the bob MSI.' -f "`n", $exe), 'Bobiverse', 'OK', 'Warning') } catch { } }
            return 0
        }
        # FR #2413 / MRB #2417: prefer shared plan from bob-worker --describe-launch.
        $mid = Get-BobTrayMachineId
        $plan = $null
        $explicit = ([string]$Agent).Trim().ToLowerInvariant()
        try {
            $dargv = @('--describe-launch', '--mode', $Mode, '--install-root', $RepoRoot)
            if ($mid) { $dargv += @('--machine-id', $mid) }
            if ($explicit -and $explicit -ne 'auto') { $dargv += @('--agent', $explicit) }
            $json = & $exe @dargv 2>$null | Out-String
            if ($json) { $plan = $json | ConvertFrom-Json }
        } catch { $plan = $null }
        if ($plan -and $plan.run_exe -and $plan.argv) {
            $run = [string]$plan.run_exe
            $binDir = Split-Path -Parent $run
            New-Item -ItemType Directory -Force -Path $binDir | Out-Null
            if (-not (Test-Path -LiteralPath $run)) {
                Copy-Item -LiteralPath $exe -Destination $run -Force
            }
            $argv = @($plan.argv)
            $wd = [string]$plan.cwd
            if (-not $wd) { $wd = Join-Path $RepoRoot $(if ($Mode -eq 'plan') { 'plan' } else { 'worker' }) }
            $title = [string]$plan.title
            if (-not $title) { $title = ('Bob {0} - starting (closing this window ends the agent)' -f $Mode) }
        } else {
            $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.Substring(0, 12).ToLowerInvariant()
            $binDir = Join-Path $env:LOCALAPPDATA 'Bobiverse\worker\bin'
            New-Item -ItemType Directory -Force -Path $binDir | Out-Null
            $run = Join-Path $binDir ('bob-worker-{0}.exe' -f $hash)
            if (-not (Test-Path -LiteralPath $run)) {
                Copy-Item -LiteralPath $exe -Destination $run -Force
            }
            $argv = @('--mode', $Mode, '--install-root', $RepoRoot)
            if ($mid) { $argv += @('--machine-id', $mid) }
            if ($explicit -and $explicit -ne 'auto') { $argv += @('--agent', $explicit) }
            $wd = Join-Path $RepoRoot $(if ($Mode -eq 'plan') { 'plan' } else { 'worker' })
            $title = ('Bob {0} - starting (closing this window ends the agent)' -f $Mode)
        }
        # FR #1643: defer delete while hashed run exe is still in use by a live seat (locked = leave for later).
        Get-ChildItem -LiteralPath $binDir -Filter 'bob-worker-*.exe' -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -ne $run } |
            ForEach-Object {
                $old = $_.FullName
                try {
                    $fs = [System.IO.File]::Open($old, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
                    $fs.Close(); $fs.Dispose()
                    Remove-Item -LiteralPath $old -Force -ErrorAction Stop
                }
                catch {
                    # in use / defer - seat still holds this bob-worker-<hash>.exe
                }
            }
        # FR #8321: a restart starts the clicked model, paid or free, never the default.
        # FR #9586: also pin Weights effort/context into child env (worker_start_model reads them).
        $restoreEnv = $null
        $pinnedModel = ([string]$Model).Trim() -replace "[`t`r`n]", ''
        $pinnedEffort = ([string]$Effort).Trim() -replace "[`t`r`n]", ''
        $pinnedContext = ([string]$Context).Trim() -replace "[`t`r`n]", ''
        if ($pinnedModel -and $explicit -and $explicit -ne 'auto') {
            $pinKey = switch ($explicit) {
                'grok' { 'BOB_GROK_MODEL' }
                'cursor' { 'BOB_CURSOR_MODEL' }
                'opencode' { 'BOB_OPENCODE_MODEL' }
                default { '' }
            }
            if ($pinKey) {
                $restoreEnv = @{ $pinKey = $pinnedModel; 'BOB_SEAT_MODEL_PIN' = '1' }
            }
        }
        if ($pinnedEffort -or $pinnedContext) {
            if (-not $restoreEnv) { $restoreEnv = @{} }
            if ($pinnedEffort) {
                $restoreEnv['BOB_WORKER_START_EFFORT'] = $pinnedEffort
                $restoreEnv['BOB_GROK_EFFORT'] = $pinnedEffort
            }
            if ($pinnedContext) {
                $restoreEnv['BOB_WORKER_START_CONTEXT'] = $pinnedContext
                $restoreEnv['BOB_GROK_CONTEXT'] = $pinnedContext
            }
        }
        # t787u: CREATE_NEW_CONSOLE — each click needs its own visible console.
        # FR #8679 / BOB-37: Agents > Jeeves cwd is J: (mapped to Ergo ai\jeeves).
        # FR #8682 / BOB-38: skill-dag MCP root on J:\.grok\skills.
        if ($Trigger -eq 'jeeves-menu') {
            $wd = 'J:\'
            if (-not $restoreEnv) { $restoreEnv = @{} }
            $restoreEnv['BOB_JEEVES_MCP_ROOT'] = 'J:\.grok\skills'
        }
        $childPid = Get-BobTrayLaunchPidFromOutput -Output @(Start-BobTrayVisibleProcessWithSessionEnv -FilePath $run -ArgumentList $argv -WorkingDirectory $wd -Title $title -SessionEnv $restoreEnv)
        $picked = if ($explicit) { $explicit } else { 'auto' }
        Write-TrayLog ('{0}: started bob-worker.exe pid={1} mode={2} agent={3} own visible console (NEW agent every click; explicit agent never substitutes)' -f $Mode, $childPid, $Mode, $picked)
        if ([int]$childPid -gt 0) {
            $seatForLog = if ($SeatId) { [string]$SeatId } else { [string]$mid }
            if (-not $seatForLog) { $seatForLog = 'unknown' }
            $trigForLog = if ($Trigger) { [string]$Trigger } else { 'other' }
            Write-BobTraySeatStart -Log { param($m) Write-TrayLog $m } -SeatId $seatForLog -WorkerPid ([int]$childPid) -Trigger $trigForLog
            # FR #7692: a named click is the seat identity. Automatic has no kind and is not recorded.
            # FR #8321: remember the launch model so a recycle restarts the same paid/free model.
            # A recycle gets a new pid-suffixed nick, so re-record it under the new nick too.
            if ($explicit -and $explicit -ne 'auto' -and $mid) {
                $recModel = $pinnedModel
                $canRecordModel = [bool](Get-Command Get-BobTrayClickedSeatModel -ErrorAction SilentlyContinue)
                if (-not $recModel -and $canRecordModel) {
                    $recModel = Get-BobTrayClickedLaunchModel -Root $RepoRoot -Kind $explicit
                }
                $recNick = ('{0}-{1}' -f $mid.ToLowerInvariant(), [int]$childPid)
                if ($canRecordModel) {
                    Add-BobTrayClickedSeat -Root $RepoRoot -Nick $recNick -Kind $explicit -Machine $mid -Model $recModel
                } else {
                    Add-BobTrayClickedSeat -Root $RepoRoot -Nick $recNick -Kind $explicit -Machine $mid
                }
            }
        }
        return [int]$childPid   # t810u: the remote !startworker path reports it
    }
    catch {
        Write-TrayLog ('{0}: start failed: {1}' -f $Mode, $_.Exception.Message)
        return 0
    }
}

$script:attention = $false
$script:attentionSeq = 0
$script:bobTrayGrokSessions = @()
$script:flashOn = $false
$script:lastAlerts = @()
$script:jobsPid = $null
$script:jobsOwned = $false
$script:hoverTitle = Get-BobTrayTitle -MachineId $env:BOB_MACHINE_ID
$script:hoverBody = $script:hoverTitle
$script:remainingPct = $null
# Last TipForm fuel snapshot from Update-Hover (machines / cursor_pools / account).
# Used by Start-BobTrayAgentWatch when deciding whether to prompt for a session API key.
$script:lastFuelSnapshot = $null
$script:alertKind = 'none'
$script:iconRectCache = $null
$script:cardClosed = $false
# FR #9170: timestamp menu arm (items stay Enabled). Exit ignores clicks for menuArmMs after MenuOpened.
# Never bulk Enabled=false — STA starve greys the menu for tens of seconds (MenuItemsArmed ~30s late).
$script:menuArmMs = 350
$script:menuArmUntilUtc = [datetime]::MinValue
$script:menuOpenSticky = $false
$script:tileHost = $null
$script:tip = $null
$script:tipRecreating = $false
$script:notifyTipText = ' '
$seen = @{
    watcher_down = $false
    grokbot_down = $false
    inbox        = @{}
    running      = @{}
    stall        = @{}
}

function Test-JobsWatcherUp {
    # FR #11032: bare Get-CimInstance can exceed the 45s jobs-watcher step (flamingo ex).
    $rows = @(Get-BobWin32ProcessRows -TimeoutSec 8)
    return @($rows | Where-Object {
            $_.CommandLine -and
            $_.CommandLine -match 'Watch-BobJobs\.ps1' -and
            $_.CommandLine -notmatch '(?i)-Once\b'
        })
}

function Test-IrcAgentUp {
    $hits = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -and
            $_.CommandLine -match 'irc_agent\.py' -and
            $_.CommandLine -match 'bobiverse'
        })
    return $hits
}

function Test-BobiverseWatcherUp {
    $hits = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -and
            ($_.CommandLine -match 'Watch-Bobiverse\.ps1' -or $_.CommandLine -match '_Watch-Bobiverse')
        })
    return $hits
}

function Get-BobTrayMachineId {
    $mid = $null
    try { $mid = Get-ThisMachineId } catch { }
    if (-not $mid) { $mid = [string]$env:BOB_MACHINE_ID }
    if (-not $mid) { $mid = [string]$env:COMPUTERNAME }
    if ($mid) { return $mid.ToLowerInvariant() }
    return $null
}

function Stop-BobiverseMoot {
    $mid = Get-BobTrayMachineId
    if ($mid) {
        $task = "_Watch-Bobiverse-$mid"
        try {
            Stop-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
            Write-TrayLog "stopped scheduled task $task"
        }
        catch { }
    }
    foreach ($p in @(Test-BobiverseWatcherUp)) {
        try {
            Stop-Process -Id ([int]$p.ProcessId) -Force -ErrorAction SilentlyContinue
            Write-TrayLog "killed Watch-Bobiverse pid=$($p.ProcessId)"
        }
        catch { }
    }
    foreach ($p in @(Test-IrcAgentUp)) {
        try {
            Stop-Process -Id ([int]$p.ProcessId) -Force -ErrorAction SilentlyContinue
            Write-TrayLog "killed bobiverse irc_agent pid=$($p.ProcessId)"
        }
        catch { }
    }
}

function Start-BobiverseMootWrapper {
    $mid = Get-BobTrayMachineId
    if ($mid) {
        $task = "_Watch-Bobiverse-$mid"
        try {
            Start-ScheduledTask -TaskName $task -ErrorAction Stop
            Write-TrayLog "started scheduled task $task"
            return
        }
        catch { }
    }
    $ps = (Get-Command powershell.exe).Source
    $wrapId = Join-Path $RepoRoot ("tools\_Watch-Bobiverse-{0}.ps1" -f $mid)
    $wrap = Join-Path $RepoRoot 'tools\_Watch-Bobiverse.ps1'
    $file = $null
    if ($mid -and (Test-Path $wrapId)) { $file = $wrapId }
    elseif (Test-Path $wrap) { $file = $wrap }
    elseif (Test-Path $watchBobiverse) { $file = $watchBobiverse }
    if (-not $file) {
        Write-TrayLog 'no Watch-Bobiverse wrapper to start'
        return
    }
    Write-TrayLog "starting moot wrapper $file"
    Start-Process -FilePath $ps `
        -ArgumentList @('-NoProfile', '-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass', '-File', $file) `
        -WorkingDirectory $RepoRoot -WindowStyle Hidden | Out-Null
}

function Select-BobTraySingleWatcher {
    # Idempotent tray start: keep ONE watcher (oldest root process), stop duplicates.
    # A hit whose parent is also a hit is the same watcher tree (wrapper -> inner), not a duplicate.
    param([object[]]$Hits, [string]$Label)
    $all = @($Hits | Where-Object { $null -ne $_ })
    if ($all.Count -eq 0) { return $null }
    $ids = @{}
    foreach ($h in $all) { $ids[[int]$h.ProcessId] = $true }
    $roots = @($all | Where-Object { -not $ids.ContainsKey([int]$_.ParentProcessId) } | Sort-Object CreationDate, ProcessId)
    if ($roots.Count -eq 0) { $roots = @($all | Sort-Object CreationDate, ProcessId) }
    $keep = $roots[0]
    foreach ($extra in @($roots | Select-Object -Skip 1)) {
        try {
            Stop-Process -Id ([int]$extra.ProcessId) -Force -ErrorAction SilentlyContinue
            Write-TrayLog ('{0}: stopped duplicate pid={1} (keeping pid={2})' -f $Label, $extra.ProcessId, $keep.ProcessId)
        }
        catch { }
    }
    return $keep
}

function Start-IrcWatcher {
    # PS 5.1: a one-element array returned from Test-BobiverseWatcherUp unrolls to a bare
    # CimInstance whose .Count is $null, so "$hits.Count -gt 0" was false and every tray
    # (re)start spawned a SECOND Watch-Bobiverse ear. Always wrap in @(...).
    $hits = @(Test-BobiverseWatcherUp)
    if ($hits.Count -gt 0) {
        $keep = Select-BobTraySingleWatcher -Hits $hits -Label 'irc watcher'
        Write-TrayLog ('irc watcher: reuse existing Watch-Bobiverse pid={0}' -f $keep.ProcessId)
        return
    }
    Start-BobiverseMootWrapper
}

function Get-BobTrayIrcNick {
    $mid = $env:BOB_MACHINE_ID
    if (-not $mid) {
        try {
            if (Get-Command Get-BobMachineId -ErrorAction SilentlyContinue) {
                $mid = Get-BobMachineId
            }
        }
        catch { }
    }
    if (-not $mid) { $mid = $env:COMPUTERNAME }
    $mid = ([string]$mid).Trim().ToLowerInvariant()
    if (-not $mid) { $mid = 'unknown' }
    return ('bob-{0}' -f $mid)
}

function Wait-BobTrayIrcOutboxDrained {
    # FR #453: poll until outbox no longer contains Marker (irc_agent accepted/sent it).
    param(
        [Parameter(Mandatory)][string]$OutboxPath,
        [Parameter(Mandatory)][string]$Marker,
        [int]$TimeoutSec = 30,
        [int]$PollMs = 250
    )
    $deadline = [datetime]::UtcNow.AddSeconds([Math]::Max(1, $TimeoutSec))
    while ([datetime]::UtcNow -lt $deadline) {
        if (-not (Test-Path -LiteralPath $OutboxPath)) {
            return [pscustomobject]@{ ok = $true; reason = 'missing' }
        }
        $raw = ''
        try { $raw = [IO.File]::ReadAllText($OutboxPath) } catch { }
        if ([string]::IsNullOrWhiteSpace($raw)) {
            return [pscustomobject]@{ ok = $true; reason = 'empty' }
        }
        if ($raw.IndexOf($Marker, [StringComparison]::Ordinal) -lt 0) {
            return [pscustomobject]@{ ok = $true; reason = 'absent' }
        }
        Start-Sleep -Milliseconds ([Math]::Max(50, $PollMs))
    }
    return [pscustomobject]@{ ok = $false; reason = 'timeout' }
}

function Wait-BobTrayIrcAgentStopped {
    # After quit.request, prefer agent exit before force-kill (FR #453).
    param([int]$TimeoutSec = 10, [int]$PollMs = 250)
    $deadline = [datetime]::UtcNow.AddSeconds([Math]::Max(1, $TimeoutSec))
    while ([datetime]::UtcNow -lt $deadline) {
        $hits = @(Test-IrcAgentUp)
        if ($hits.Count -eq 0) {
            return [pscustomobject]@{ ok = $true; reason = 'stopped' }
        }
        Start-Sleep -Milliseconds ([Math]::Max(50, $PollMs))
    }
    return [pscustomobject]@{ ok = $false; reason = 'timeout' }
}

function Write-BobTrayIrcDepartureAnnounce {
    # agentic_irc #250 / FR #453: announce on #bobiverse BEFORE quit/disconnect.
    # Stale outbox backlog can bury the line for minutes; archive then write ONLY
    # the departure PRIVMSG so irc_agent drains it before PART/QUIT.
    param(
        [ValidateSet('Exit', 'Restart')]
        [string]$Reason = 'Exit',
        [string]$IrcHome,
        [int]$DrainTimeoutSec = 30
    )
    if (-not $IrcHome) { return [pscustomobject]@{ ok = $false; error = 'no_home' } }
    try {
        $nick = Get-BobTrayIrcNick
        $outbox = Join-Path $IrcHome 'outbox.txt'
        $msg = '{0}: tray {1} - logging off IRC (graceful PART/QUIT)' -f $nick, $Reason
        $line = 'PRIVMSG #bobiverse :{0}' -f $msg
        if (Test-Path -LiteralPath $outbox) {
            $len = 0
            try { $len = ([IO.FileInfo]$outbox).Length } catch { }
            if ($len -gt 0) {
                $stamp = [datetime]::UtcNow.ToString('yyyyMMdd-HHmmss')
                $bak = Join-Path $IrcHome ("outbox.bak-depart-{0}.txt" -f $stamp)
                try {
                    [IO.File]::Copy($outbox, $bak, $true)
                    Write-TrayLog ('irc departure archived outbox ({0} bytes) -> {1}' -f $len, $bak)
                }
                catch {
                    Write-TrayLog ('irc departure outbox archive failed: ' + $_.Exception.Message)
                }
            }
        }
        [IO.File]::WriteAllText($outbox, $line + "`n", (New-Object System.Text.UTF8Encoding $false))
        Write-TrayLog ('irc departure announce: {0}' -f $msg)
        $drain = Wait-BobTrayIrcOutboxDrained -OutboxPath $outbox -Marker $line -TimeoutSec $DrainTimeoutSec
        if (-not $drain.ok) {
            Write-TrayLog ('irc departure announce drain timeout ({0}s) - continuing quit' -f $DrainTimeoutSec)
        }
        else {
            Write-TrayLog ('irc departure announce drained ({0})' -f $drain.reason)
        }
        return [pscustomobject]@{ ok = [bool]$drain.ok; line = $line; drain = $drain }
    }
    catch {
        Write-TrayLog ('irc departure announce failed: ' + $_.Exception.Message)
        return [pscustomobject]@{ ok = $false; error = $_.Exception.Message }
    }
}

function Request-BobTrayIrcLogout {
    # CAST IRON (Simon 2026-09-27): closing systray must log off bob IRC account.
    # agentic_irc #250 / FR #453: announce + drain FIRST, then quit.request, wait
    # for irc_agent stop, then Stop-BobiverseMoot. Never kill before announce flush.
    # FR #2943: prefer the *service* ear home (InstallRoot\home) so LocalSystem ircBob
    # drains the PRIVMSG / sees agent.quit.request — profile .bobiverse is orphaned.
    # Use $ircHome - $HOME/$home is a read-only automatic variable in PowerShell.
    param(
        [ValidateSet('Exit', 'Restart')]
        [string]$Reason = 'Exit',
        [switch]$SkipAnnounce
    )
    $ircHome = $null
    try {
        $commonWatch = $null
        if ($RepoRoot) {
            $commonWatch = Join-Path $RepoRoot 'scripts\Bobiverse-Common.ps1'
            if (-not (Test-Path -LiteralPath $commonWatch)) {
                $commonWatch = Join-Path (Split-Path $RepoRoot -Parent) 'common\scripts\Bobiverse-Common.ps1'
            }
        }
        if ($commonWatch -and (Test-Path -LiteralPath $commonWatch) -and -not (Get-Command Get-BobiverseEarServiceHome -ErrorAction SilentlyContinue)) {
            . $commonWatch
        }
        if (Get-Command Get-BobiverseEarServiceHome -ErrorAction SilentlyContinue) {
            $ircHome = [string](Get-BobiverseEarServiceHome -ServiceName 'ircBob' -InstallRoot $RepoRoot)
        }
    }
    catch { }
    if (-not $ircHome -and $RepoRoot) {
        $cand = Join-Path $RepoRoot 'home'
        if (Test-Path -LiteralPath $cand) { $ircHome = $cand }
    }
    if (-not $ircHome) {
        try {
            if (Get-Command Get-BobIrcHome -ErrorAction SilentlyContinue) {
                $ircHome = Get-BobIrcHome
            }
        }
        catch { }
    }
    if (-not $ircHome) {
        $ircHome = Join-Path $env:USERPROFILE '.bobiverse'
    }
    if ($ircHome -and (Test-Path -LiteralPath $ircHome)) {
        if (-not $SkipAnnounce) {
            Write-BobTrayIrcDepartureAnnounce -Reason $Reason -IrcHome $ircHome | Out-Null
        }
        try {
            $quitPath = Join-Path $ircHome 'agent.quit.request'
            Set-Content -LiteralPath $quitPath -Value ('tray-{0} {1:o}' -f $Reason.ToLowerInvariant(), [datetime]::UtcNow) -Encoding ascii
            Write-TrayLog ("irc logout: wrote {0}" -f $quitPath)
            $stopped = Wait-BobTrayIrcAgentStopped -TimeoutSec 10
            if ($stopped.ok) {
                Write-TrayLog 'irc logout: bobiverse irc_agent stopped after quit.request'
            }
            else {
                Write-TrayLog 'irc logout: irc_agent still up after quit.wait - Stop-BobiverseMoot will force'
            }
        }
        catch {
            Write-TrayLog ('irc logout quit.request failed: ' + $_.Exception.Message)
        }
    }
    try { Stop-BobiverseMoot } catch {
        Write-TrayLog ('irc logout Stop-BobiverseMoot: ' + $_.Exception.Message)
    }
}

function Restart-BobTrayWatcher {
    # CAST IRON: Restart uses the SAME bootstrap as Start (Start-BobFleetTray -ForceNew).
    # No separate Restart shortcut. No LLM.
    $script:trayExitReason = 'Restart'
    Write-TrayLog 'Restart: Start-BobFleetTray -ForceNew (same bootstrap as Start Menu)'
    try {
        if (Get-Command Write-BobTrayLifecycleEvent -ErrorAction SilentlyContinue) {
            Write-BobTrayLifecycleEvent -Event 'exit' -Fields @{ reason = 'Restart'; via = 'TipForm-Restart' }
        }
    } catch { }
    try {
        $script:notifyIcon.ShowBalloonTip(8000, 'Bob Systray', 'Restarting (bootstrap + tidy)...', [System.Windows.Forms.ToolTipIcon]::Info)
    }
    catch { }
    # Log off IRC before this process dies (replacement will rejoin).
    # agentic_irc #250: same graceful announce+quit path as Exit (not a raw kill).
    try { Request-BobTrayIrcLogout -Reason Restart } catch { Write-TrayLog ('restart irc logout: ' + $_.Exception.Message) }
    $startTray = Join-Path $RepoRoot 'tools\Start-BobFleetTray.ps1'
    $ps = (Get-Command powershell.exe).Source
    if (Test-Path -LiteralPath $startTray) {
        # FR #5111: TipForm Restart must not restart ircBob; ear-only is Restart-BobEar.
        Start-Process -FilePath $ps `
            -ArgumentList @('-NoProfile', '-STA', '-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass', '-File', $startTray, '-RepoRoot', $RepoRoot, '-ForceNew', '-SkipServiceRestart') `
            -WorkingDirectory $RepoRoot -WindowStyle Hidden | Out-Null
    }
    else {
        Write-TrayLog 'Restart: Start-BobFleetTray.ps1 missing'
    }
    $ctx.ExitThread()
}

function Start-JobsWatcher {
    # Same PS 5.1 unroll bug as Start-IrcWatcher: wrap in @(...) so one existing
    # Watch-BobJobs is reused instead of spawning a duplicate on every tray start.
    $hits = @(Test-JobsWatcherUp)
    if ($hits.Count -gt 0) {
        $keep = Select-BobTraySingleWatcher -Hits $hits -Label 'jobs watcher'
        $script:jobsPid = [int]$keep.ProcessId
        $script:jobsOwned = $false
        return
    }
    # t784u: Watch-BobJobs.ps1 is not shipped in the bob MSI / vendored tray. Without this guard the tray spawned a hidden
    # powershell for the missing file every 30 s (MarchHare 2026-10-02 12:16Z log: 'started Watch-BobJobs pid=...' x N).
    if (-not (Test-Path -LiteralPath $watchJobs)) {
        if (-not $script:jobsMissingLogged) { Write-TrayLog "Watch-BobJobs.ps1 not installed ($watchJobs); not starting it"; $script:jobsMissingLogged = $true }
        return
    }
    $p = Start-Process -FilePath (Get-Command powershell.exe).Source `
        -ArgumentList @('-NoProfile', '-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass', '-File', $watchJobs) `
        -WorkingDirectory $RepoRoot -WindowStyle Hidden -PassThru
    $script:jobsPid = $p.Id
    $script:jobsOwned = $true
    Write-TrayLog "started Watch-BobJobs pid=$($p.Id)"
}

function Set-Attention([string[]]$alerts) {
    $script:lastAlerts = @($alerts)
    $script:attention = $true
    $script:attentionSeq = [int64]$script:attentionSeq + 1
    $text = ($alerts | Select-Object -First 1)
    if ($text.Length -gt 60) { $text = $text.Substring(0, 60) }
    Clear-BobNativeTip
    Write-TrayLog ($alerts -join ' | ')
}

function Update-Hover {
    param(
        [switch]$SkipUi,
        # FR #9150 / #9149: paint TipForm/NotifyIcon from run\tray-status.json only (no Get-BobTrayHover).
        [switch]$FromSnapshot
    )
    try {
        if ($FromSnapshot) {
            $path = Join-Path $RepoRoot 'run\tray-status.json'
            if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return }
            $raw = [IO.File]::ReadAllText($path, (New-Object System.Text.UTF8Encoding $false))
            $model = $raw | ConvertFrom-Json
            if (-not $model) { return }
            $script:hoverTitle = [string]$model.title
            if (-not $script:hoverTitle) { $script:hoverTitle = Get-BobTrayTitle -MachineId $env:BOB_MACHINE_ID }
            $script:hoverBody = [string]$model.body
            $pct = $null
            try {
                if ($model.remaining_pct -ne $null -and [string]$model.remaining_pct -ne '') {
                    $pct = [int]$model.remaining_pct
                }
            } catch { $pct = $null }
            $script:remainingPct = $pct
            $paint = Get-BobTrayBarPaint -RemainingPct $script:remainingPct -BarWidth 392
            $script:alertKind = Get-BobTrayAlertKind -Alerts $script:lastAlerts -RemainingPct $script:remainingPct
            $short = [string]$model.short
            if (-not $short) { $short = [string]$script:hoverTitle }
            if ($script:attention) { $short = '! ' + $short }
            if ($short.Length -gt 63) { $short = $short.Substring(0, 63) }
            $script:notifyTipText = $short
            if ($SkipUi) { return }
            Clear-BobNativeTip
            if ($script:titleLabel) {
                $script:titleLabel.Text = $script:hoverTitle
                if ($script:alertLabel) {
                    $script:alertLabel.Text = ('alert: {0}' -f $script:alertKind)
                }
                if (-not $script:attention -and -not $paint.pulse -and $notify.Icon -ne $iconIdle) {
                    $notify.Icon = $iconIdle
                }
            }
            return
        }
        $h = Get-BobTrayHover
        $script:hoverBody = [string]$h.body
        # FR #345: list each watch seat separately (nick + slot) on tooltip body
        try {
            $slotHelpers = Join-Path $RepoRoot 'tools\Bob-WatchSeatSlot.ps1'
            if (-not (Test-Path -LiteralPath $slotHelpers)) {
                $slotHelpers = Join-Path $PSScriptRoot 'Bob-WatchSeatSlot.ps1'
            }
            if (Test-Path -LiteralPath $slotHelpers) {
                . $slotHelpers
                $seatLines = @()
                foreach ($s in @(Get-BobWatchLiveSeatSummaries -Kind all)) {
                    $seatLines += ('seat {0}/{1}: {2}' -f $s.kind, $s.slot, $(if ($s.nick) { $s.nick } else { '(starting)' }))
                }
                if ($seatLines.Count -gt 0) {
                    $script:hoverBody = ($script:hoverBody + "`r`n" + ($seatLines -join "`r`n")).Trim()
                }
            }
        }
        catch { }
        $script:hoverTitle = [string]$h.title
        if (-not $script:hoverTitle) { $script:hoverTitle = Get-BobTrayTitle -MachineId $env:BOB_MACHINE_ID }
        if ($null -eq $h.remaining_pct -or $h.remaining_pct -eq '') { $script:remainingPct = $null }
        else { $script:remainingPct = [int]$h.remaining_pct }
        $script:lastFuelSnapshot = [pscustomobject]@{
            machine               = $(if ($h.machine) { [string]$h.machine } else { $null })
            remaining_pct         = $script:remainingPct
            machines              = @($h.machines)
            cursor_pools          = @($h.cursor_pools)
            account_remaining_pct = $h.account_remaining_pct
        }
        $paint = Get-BobTrayBarPaint -RemainingPct $script:remainingPct -BarWidth 392
        $script:alertKind = Get-BobTrayAlertKind -Alerts $script:lastAlerts -RemainingPct $script:remainingPct
        $short = [string]$h.short
        if ($script:attention) { $short = '! ' + $short }
        if ($short.Length -gt 63) { $short = $short.Substring(0, 63) }
        $script:notifyTipText = $short
        # t828u/t832u: bob-status.exe / bob-tray.exe paint from this snapshot (dashboard only, plus the tray's hover text + attention state).
        try {
            if (Get-Command Write-BobTrayStatusSnapshot -ErrorAction SilentlyContinue) {
                $snapModel = New-BobTrayStatusModel -Hover $h -AlertKind $script:alertKind -Alerts @($script:lastAlerts) -Version (Get-BobTrayProductVersionLabel) -Machine ([string]$env:BOB_MACHINE_ID) -Title $script:hoverTitle `
                    -Short $script:notifyTipText -Attention ([bool]$script:attention) -AttentionSeq ([int64]$script:attentionSeq) -Pulse ([bool]$paint.pulse)
                [void](Write-BobTrayStatusSnapshot -Root $RepoRoot -Model $snapModel)
            }
        }
        catch { Write-TrayLog ('status snapshot error: ' + $_.Exception.Message) }
        # FR #4142: headless engine (bob-tray.exe owns icon) — skip TipForm / NotifyIcon paint.
        if ($SkipUi) { return }
        Clear-BobNativeTip
        if ($script:titleLabel) {
            $script:titleLabel.Text = $script:hoverTitle
            if ($script:jobsLabel) { $script:jobsLabel.Text = $(if ($h.jobs_text) { [string]$h.jobs_text } else { '' }) }
            if ($null -eq $h.account_remaining_pct -or [string]$h.account_remaining_pct -eq '') {
                if ($null -ne $h.account_overspend_pct) {
                    # Format-BobCursorAccountLabel will pick tip/overspend when RemainingPct empty
                }
            }
            # FR #6317 / MRB #6321: pass hover-formatted Copilot line + bar (Format-BobCopilotPoolLine is module-private).
            $copilotBarPct = $null
            try { if ($h.copilot_bar -and $h.copilot_bar.known) { $copilotBarPct = [int]$h.copilot_bar.pct } } catch { $copilotBarPct = $null }
            Rebuild-BobTrayTiles -Machines @($h.machines) -CursorPools @($h.cursor_pools) -AccountName $h.account_name -AccountPct $h.account_remaining_pct -AccountLabel $h.account_label -AccountReset $h.account_reset_label -AccountOverageGbp $h.account_overage_gbp -ChairChannels @($h.chair_channels) -CopilotPool $h.copilot_pool -CopilotLine ([string]$h.copilot_line) -CopilotBarPct $copilotBarPct -CopilotTaskLines @($h.copilot_task_lines) -OpencodeLine $h.opencode_line -OpencodeFree $h.opencode_free -OpencodeGo $h.opencode_go -OpencodeWindows $h.opencode_windows -OpencodeWindowLines @($h.opencode_window_lines) -DigestPoolRows @($h.digest_pools)
            if ($script:alertLabel) {
                $script:alertLabel.Text = ('alert: {0}' -f $script:alertKind)
                $yAlert = 40
                if ($script:tileHost) { $yAlert = $script:tileHost.Bottom + 8 }
                $script:alertLabel.Location = New-Object System.Drawing.Point 14, $yAlert
            }
            Update-BobTrayVersionLabelLayout
            if ((Test-BobTrayTipVisible) -and $script:alertLabel) {
                $bottom = $script:alertLabel.Bottom
                if ($script:versionLabel -and $script:versionLabel.Bottom -gt $bottom) { $bottom = $script:versionLabel.Bottom }
                $script:tip.Height = [Math]::Max(110, $bottom + 16)
            }
            if (-not $script:attention -and -not $paint.pulse -and $notify.Icon -ne $iconIdle) {
                $notify.Icon = $iconIdle
            }
        }
    }
    catch {
        Write-TrayLog ("hover error: " + $_.Exception.Message)
        # FR #7693: a null colour is handled before this catch. Anything else still reports.
        try {
            if (Get-Command Invoke-BobMustReportFailure -ErrorAction SilentlyContinue) {
                Invoke-BobMustReportFailure -Component 'tray' -Site 'tray.hover' -Exception $_.Exception | Out-Null
            }
        }
        catch { }
    }
}

function Clear-Attention {
    $script:attention = $false
    $script:flashOn = $false
    $notify.Icon = $iconIdle
    Update-Hover
}

function Clear-BobNativeTip {
    try {
        $flags = [Reflection.BindingFlags]'NonPublic,Instance'
        $w = $notify.GetType().GetField('window', $flags)
        $id = $notify.GetType().GetField('id', $flags)
        if (-not $w -or -not $id) { $notify.Text = ' '; return }
        $nw = $w.GetValue($notify)
        if (-not $nw) { $notify.Text = ' '; return }
        $hwnd = $nw.Handle
        $uid = [uint32]$id.GetValue($notify)
        [BobTrayUi.Shell]::ClearNotifyTip($hwnd, $uid)
        [BobTrayUi.Shell]::HideTooltipWindows()
        $notify.Text = ''
    }
    catch {
        try { $notify.Text = '' } catch { try { $notify.Text = ' ' } catch { } }
        try { [BobTrayUi.Shell]::HideTooltipWindows() } catch { }
    }
}

function Hide-BobTrayCard {
    # FR #9186: clear TopMost tip so ContextMenuStrip is not painted underneath (visible=False).
    $script:cardClosed = $true
    try {
        if (Test-BobTrayTipAlive) {
            try { $script:tip.TopMost = $false } catch { }
            $hidden = $false
            try { $hidden = [bool]$script:tip.TryHide() } catch { }
            if (-not $hidden) {
                try { if ($script:tip.Visible) { $script:tip.Hide() } } catch { }
            }
            try {
                if ($script:tip.Visible) {
                    $script:tip.Visible = $false
                    Write-TrayLog 'TipHiddenForMenu force Visible=false'
                }
            } catch { }
        }
    }
    catch {
        Write-TrayLog ('tip hide error: ' + $_.Exception.Message)
    }
    Clear-BobNativeTip
}

function Close-BobTrayStatusWindows {
    # FR #9154 / #9163: drop a focus-stealing bob-status before the context menu opens.
    foreach ($pr in @(Get-Process -Name 'bob-status' -ErrorAction SilentlyContinue)) {
        try { [void]$pr.CloseMainWindow() } catch { }
    }
}

function Set-BobTrayMenuItemsEnabled {
    # FR #9163: delay-enable items after Opening so a focus-steal close does not fire ItemClicked.
    param(
        $Menu,
        [bool]$Enabled
    )
    if (-not $Menu) { return }
    foreach ($it in @($Menu.Items)) {
        if (-not $it) { continue }
        if ($it -is [System.Windows.Forms.ToolStripSeparator]) { continue }
        try { $it.Enabled = $Enabled } catch { }
    }
}

function Clear-BobTrayMenuOpenIfHidden {
    <#
    FR #9163: Cancel AppFocusChange left Closed unfired and sticky bobTrayMenuOpen=true
    with an invisible strip (StatusSkipped / icon no click). Clear the flag when the
    menu is not Visible. Returns $true when the sticky flag was cleared.
    #>
    param($Menu)
    if (-not $script:bobTrayMenuOpen) { return $false }
    $vis = $false
    try {
        if ($Menu -and $Menu.PSObject.Properties.Name -contains 'Visible') {
            $vis = [bool]$Menu.Visible
        }
    } catch { $vis = $false }
    if ($vis) { return $false }
    $script:bobTrayMenuOpen = $false
    Write-TrayLog 'click-diag MenuFlagCleared'
    return $true
}

function Get-BobTrayForegroundProcessLog {
    # FR #9154 / #9163: optional diag on MenuClosing (hwnd / pid / name). Best-effort.
    try {
        Add-Type -Namespace BobTrayFg -Name Native -MemberDefinition @'
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
'@ -ErrorAction SilentlyContinue | Out-Null
        $h = [BobTrayFg.Native]::GetForegroundWindow()
        if ($h -eq [IntPtr]::Zero) { return 'fg=none' }
        $fgPid = [uint32]0
        [void][BobTrayFg.Native]::GetWindowThreadProcessId($h, [ref]$fgPid)
        $n = '?'
        try { $n = (Get-Process -Id ([int]$fgPid) -ErrorAction Stop).ProcessName } catch { }
        return ('fg hwnd={0} pid={1} name={2}' -f $h, $fgPid, $n)
    } catch {
        return ('fg error={0}' -f $_.Exception.Message)
    }
}

# t795u: Status is THE default action of the icon: the menu item (bold = default), left click and double click all run it.
function Invoke-BobTrayStatus {
    # FR #9163: clear sticky menu-open when the strip is already gone; then gate if still open.
    try { [void](Clear-BobTrayMenuOpenIfHidden -Menu $script:bobTrayContextMenu) } catch { }
    if ($menu -and -not $menu.Visible) { $script:menuOpenSticky = $false }
    if ($script:bobTrayMenuOpen) {
        Write-TrayLog 'status skipped: menu open (FR #9163)'
        return
    }
    # FR #9165: while bob-tray.exe is clickfix-parked, TipForm owns Status (skip windowless bob-status risk).
    # FR #9170: do not Update-Hover here (STA Wait-Job starved the old Enabled=false arm / StatusSkipped).
    if ((Get-Command Test-BobTrayClickFixParkPresent -ErrorAction SilentlyContinue) -and (Test-BobTrayClickFixParkPresent -Root $RepoRoot)) {
        Write-TrayLog 'status: park present; TipForm card (FR #9165/#9170)'
        Show-BobTrayCard -Reason 'click'
        return
    }
    # t828u: Status is a compiled exe (instant, single-instance, reads the snapshot the engine Update-Hover writes). The in-process card is the fallback
    # when tools\bob-status.exe is not installed or (FR #9165) stays windowless. TipForm paints from last poll (FR #9170).
    if ((Get-Command Start-BobTrayDialog -ErrorAction SilentlyContinue) -and (Start-BobTrayDialog -Root $RepoRoot -Name 'status')) { return }
    Write-TrayLog 'status: TipForm card fallback (FR #9165/#9170 no Update-Hover)'
    Show-BobTrayCard -Reason 'click'
}

# t804u: the ntsa logo badge shown by Acknowledge is assets\ntsa-gut-logo.png (Simon's avatar: braided red/orange/blue/green lines over
# green ">ntsa" on black; shipped in the repo, the pack and the work-tree sync). If the file is missing or unreadable the dialog simply
# has no picture; nothing is drawn in its place.
$script:ntsaGutLogoPath = Join-Path $RepoRoot 'assets\ntsa-gut-logo.png'


# FR #6149: fuel-family logos (original Bobiverse badges under assets\fuel-logos).
$script:bobFuelLogoRoot = Join-Path $RepoRoot 'assets\fuel-logos'
$script:bobFuelLogoCache = @{}

function Get-BobTrayFuelLogoFallbackText {
    param([Parameter(Mandatory)][string]$Family)
    switch -Regex ([string]$Family.ToLowerInvariant()) {
        '^(cursor|cu)$' { return 'Cu' }
        '^(xai|grok|grok-chat|grok_chat|x-?ai)$' { return 'xAI' }
        '^(opencode|oc)$' { return 'OC' }
        '^(copilot|gh|github)$' { return 'Gh' }
        default { return ([string]$Family).Substring(0, [Math]::Min(3, ([string]$Family).Length)) }
    }
}

function Get-BobTrayFuelLogoPath {
    param([Parameter(Mandatory)][string]$Family)
    $key = switch -Regex ([string]$Family.ToLowerInvariant()) {
        '^(cursor|cu)$' { 'cursor' }
        '^(xai|grok|grok-chat|grok_chat|x-?ai)$' { 'xai' }
        '^(opencode|oc)$' { 'opencode' }
        '^(copilot|gh|github)$' { 'copilot' }
        default { return $null }
    }
    if (-not $key) { return $null }
    $root = $script:bobFuelLogoRoot
    if (-not $root) { $root = Join-Path $RepoRoot 'assets\fuel-logos' }
    return (Join-Path $root ($key + '.png'))
}

function Get-BobTrayFuelLogoImage {
    param([Parameter(Mandatory)][string]$Family)
    $path = Get-BobTrayFuelLogoPath -Family $Family
    if (-not $path) { return $null }
    if ($script:bobFuelLogoCache.ContainsKey($path)) {
        return $script:bobFuelLogoCache[$path]
    }
    $img = $null
    if (Test-Path -LiteralPath $path) {
        try {
            $bytes = [IO.File]::ReadAllBytes($path)
            $ms = New-Object System.IO.MemoryStream(,$bytes)
            $img = [System.Drawing.Image]::FromStream($ms)
            # Keep stream alive with image via clone
            $clone = New-Object System.Drawing.Bitmap $img
            $img.Dispose(); $ms.Dispose()
            $img = $clone
        } catch {
            Write-TrayLog ('fuel logo load failed ' + $path + ': ' + $_.Exception.Message)
            $img = $null
        }
    } else {
        Write-TrayLog ('fuel logo missing: ' + $path)
    }
    $script:bobFuelLogoCache[$path] = $img
    return $img
}

# FR #7693: loaded once so a missing TitleColor never hits a typed Color parameter.
if (-not (Get-Command Resolve-BobTrayDrawingColor -ErrorAction SilentlyContinue)) {
    $bobTrayColorHelper = Join-Path $PSScriptRoot 'BobTrayDrawingColor.ps1'
    if (Test-Path -LiteralPath $bobTrayColorHelper) { . $bobTrayColorHelper }
}

function Add-BobTrayFuelFamilyRow {
    param(
        [int]$X,
        [int]$Y,
        [Parameter(Mandatory)][string]$Family,
        [string]$Title,
        [string]$RightText,
        $TitleColor
    )
    $icon = $null
    try { $icon = Get-BobTrayFuelLogoImage -Family $Family } catch { $icon = $null }
    $label = if ($Title) { $Title } else { $Family }
    if (-not $icon) {
        $fb = Get-BobTrayFuelLogoFallbackText -Family $Family
        $label = ('[{0}] {1}' -f $fb, $label)
    }
    return (Add-BobTraySectionHeader -X $X -Y $Y -Title $label -Icon $icon -RightText $RightText -TitleColor $TitleColor)
}


function Get-BobTrayLogoImage {
    if (Test-Path -LiteralPath $script:ntsaGutLogoPath) {
        try {
            $bytes = [IO.File]::ReadAllBytes($script:ntsaGutLogoPath)
            return [System.Drawing.Image]::FromStream((New-Object System.IO.MemoryStream (, $bytes)))
        }
        catch { Write-TrayLog ('logo load failed ' + $script:ntsaGutLogoPath + ': ' + $_.Exception.Message) }
    }
    else { Write-TrayLog ('logo missing: ' + $script:ntsaGutLogoPath) }
    return $null
}

# Acknowledge: clears the alert and shows the ntsa gut logo badge, "by Simon Barnett", and every installed product.
function Show-BobTrayAbout {
    # t828u: compiled exe first (opens at once, scans installs on its own thread, single-instance); the in-process dialog below is the fallback.
    if ((Get-Command Start-BobTrayDialog -ErrorAction SilentlyContinue) -and (Start-BobTrayDialog -Root $RepoRoot -Name 'about')) {
        Write-TrayLog 'about dialog: bob-about.exe started'
        return
    }
    try {
        if ($script:aboutForm -and -not $script:aboutForm.IsDisposed) {
            $script:aboutForm.Activate()
            $script:aboutForm.BringToFront()
            return
        }
        $rows = @(Get-BobInstallInfo -RepoRoot $RepoRoot)
        $text = Format-BobInstallInfo -Rows $rows
        $mid = [string]$env:BOB_MACHINE_ID
        $logPath = Join-Path $env:USERPROFILE '.grok\long-running-background-tasks\watch_bob_tray.log'
        $form = New-Object System.Windows.Forms.Form
        $form.Text = 'Bobiverse systray - about'
        $form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedDialog
        $form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
        $form.ClientSize = New-Object System.Drawing.Size 580, 440
        $form.MaximizeBox = $false
        $form.MinimizeBox = $false
        $form.TopMost = $true
        try { $form.Icon = $iconIdle } catch { }
        $logo = New-Object System.Windows.Forms.PictureBox
        $logo.Image = Get-BobTrayLogoImage
        $logo.BackColor = [System.Drawing.Color]::Black
        $logo.SizeMode = [System.Windows.Forms.PictureBoxSizeMode]::Zoom
        $logo.Location = New-Object System.Drawing.Point 16, 16
        $logo.Size = New-Object System.Drawing.Size 96, 96
        $title = New-Object System.Windows.Forms.Label
        $title.Text = 'Bobiverse systray'
        $title.Font = New-Object System.Drawing.Font 'Segoe UI', 15, ([System.Drawing.FontStyle]::Bold)
        $title.AutoSize = $true
        $title.Location = New-Object System.Drawing.Point 128, 16
        $by = New-Object System.Windows.Forms.Label
        $by.Text = 'by Simon Barnett'
        $by.Font = New-Object System.Drawing.Font 'Segoe UI', 11
        $by.AutoSize = $true
        $by.Location = New-Object System.Drawing.Point 130, 52
        $ver = New-Object System.Windows.Forms.Label
        $ver.Text = ((Get-BobTrayProductVersionLabel) + '    machine: ' + $(if ($mid) { $mid } else { $env:COMPUTERNAME.ToLowerInvariant() }))
        $ver.Font = New-Object System.Drawing.Font 'Segoe UI', 9
        $ver.AutoSize = $true
        $ver.Location = New-Object System.Drawing.Point 130, 84
        $agents = New-Object System.Windows.Forms.Label
        $agents.Name = 'agentBuildVersions'
        $agents.Text = ('plan {0}{1}priority {2}' -f (Get-BobTrayPlanVersion), [Environment]::NewLine, (Get-BobTrayPriorityVersion))
        $agents.Font = New-Object System.Drawing.Font 'Segoe UI', 9
        $agents.AutoSize = $true
        $agents.Location = New-Object System.Drawing.Point 130, 104
        $box = New-Object System.Windows.Forms.TextBox
        $box.Multiline = $true
        $box.ReadOnly = $true
        $box.ScrollBars = [System.Windows.Forms.ScrollBars]::Vertical
        $box.Font = New-Object System.Drawing.Font 'Consolas', 9
        $box.Text = $text
        $box.Location = New-Object System.Drawing.Point 16, 148
        $box.Size = New-Object System.Drawing.Size 548, 256
        $logs = New-Object System.Windows.Forms.Button
        $logs.Text = 'Show logs'
        $logs.Location = New-Object System.Drawing.Point 350, 398
        $logs.Size = New-Object System.Drawing.Size 100, 23
        $logs.Add_Click({
            # FR #8677 / BOB-09 / FR #9261: tray watch log (top-level Open log removed)
            if (Test-Path -LiteralPath $logPath) { Start-Process notepad.exe $logPath }
        })
        # FR #9264 / BOB-TRAY-UI-04: OpenCode keys on About (TipForm is primary; PS fallback mirrors the button).
        $keys = New-Object System.Windows.Forms.Button
        $keys.Name = 'opencodeKeys'
        $keys.Text = 'OpenCode keys'
        $keys.Location = New-Object System.Drawing.Point 230, 398
        $keys.Size = New-Object System.Drawing.Size 110, 23
        $keys.Add_Click({
            param($sender, $e)
            try {
                $cms = New-Object System.Windows.Forms.ContextMenuStrip
                $set = $cms.Items.Add('Set key...')
                $set.Add_Click({
                    # $RepoRoot defaults to bob/tray (parent of tools); helper lives at bob/scripts or install scripts/.
                    $helperCandidates = @(
                        (Join-Path $RepoRoot '..\scripts\Write-BobOpencodeGoApiKey.ps1'),
                        (Join-Path $RepoRoot 'scripts\Write-BobOpencodeGoApiKey.ps1'),
                        (Join-Path $RepoRoot 'bob\scripts\Write-BobOpencodeGoApiKey.ps1')
                    )
                    $helper = $null
                    foreach ($cand in $helperCandidates) {
                        $full = [IO.Path]::GetFullPath($cand)
                        if (Test-Path -LiteralPath $full) { $helper = $full; break }
                    }
                    if ($helper) {
                        # Quote -File path for spaces (Windows PowerShell 5.1 Start-Process ArgumentList).
                        $fileArg = '"{0}"' -f $helper
                        # Do not -Wait: keep About/tray UI responsive while the key prompt runs.
                        Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File', $fileArg)
                    } else {
                        [System.Windows.Forms.MessageBox]::Show('Write-BobOpencodeGoApiKey.ps1 not found.', 'OpenCode keys')
                    }
                }.GetNewClosure())
                $keysDir = Join-Path $RepoRoot 'config\opencode-keys'
                $selected = ''
                $selFile = Join-Path $keysDir 'selected.txt'
                if (Test-Path -LiteralPath $selFile) { $selected = (Get-Content -LiteralPath $selFile -ErrorAction SilentlyContinue | Select-Object -First 1) }
                if (Test-Path -LiteralPath $keysDir) {
                    Get-ChildItem -LiteralPath $keysDir -Filter '*.apikey' -ErrorAction SilentlyContinue | ForEach-Object {
                        $lab = [IO.Path]::GetFileNameWithoutExtension($_.Name)
                        $mark = if ($lab -eq $selected) { ' (selected)' } else { '' }
                        $mi = $cms.Items.Add(('Select {0}{1}' -f $lab, $mark))
                        $capture = $lab
                        $mi.Add_Click({
                            if (-not (Test-Path -LiteralPath $keysDir)) { New-Item -ItemType Directory -Path $keysDir -Force | Out-Null }
                            try {
                                Set-Content -LiteralPath (Join-Path $keysDir 'selected.txt') -Value $capture -Encoding ASCII -ErrorAction Stop
                                [System.Windows.Forms.MessageBox]::Show(('Selected OpenCode key ''{0}''.' -f $capture), 'OpenCode keys')
                            } catch {
                                [System.Windows.Forms.MessageBox]::Show(
                                    ('Could not select OpenCode key ''{0}'': {1}' -f $capture, $_.Exception.Message),
                                    'OpenCode keys'
                                )
                            }
                        }.GetNewClosure())
                    }
                }
                $rem = $cms.Items.Add('Remove key...')
                $rem.Add_Click({
                    if (-not (Test-Path -LiteralPath $keysDir)) {
                        [System.Windows.Forms.MessageBox]::Show('No labelled OpenCode keys on this box.', 'OpenCode keys')
                        return
                    }
                    $labs = @(Get-ChildItem -LiteralPath $keysDir -Filter '*.apikey' -ErrorAction SilentlyContinue | ForEach-Object { [IO.Path]::GetFileNameWithoutExtension($_.Name) })
                    if ($labs.Count -eq 0) {
                        [System.Windows.Forms.MessageBox]::Show('No labelled OpenCode keys on this box.', 'OpenCode keys')
                        return
                    }
                    $pick = $labs[0]
                    if ($labs.Count -gt 1) {
                        $pick = $labs | Out-GridView -Title 'Remove OpenCode key' -OutputMode Single
                        if (-not $pick) { return }
                    } else {
                        $dr = [System.Windows.Forms.MessageBox]::Show(('Remove OpenCode key ''{0}''?' -f $pick), 'OpenCode keys', 'OKCancel', 'Warning')
                        if ($dr -ne 'OK') { return }
                    }
                    try {
                        Remove-Item -LiteralPath (Join-Path $keysDir ($pick + '.apikey')) -Force -ErrorAction Stop
                        if ($selected -eq $pick) {
                            Remove-Item -LiteralPath $selFile -Force -ErrorAction SilentlyContinue
                        }
                        [System.Windows.Forms.MessageBox]::Show(('Removed OpenCode key ''{0}''.' -f $pick), 'OpenCode keys')
                    } catch {
                        [System.Windows.Forms.MessageBox]::Show(
                            ('Could not remove OpenCode key ''{0}'': {1}' -f $pick, $_.Exception.Message),
                            'OpenCode keys'
                        )
                    }
                }.GetNewClosure())
                # Use click sender so the menu still anchors after Show-BobTrayAbout returns.
                $anchor = if ($sender) { $sender } else { $keys }
                $cms.Show($anchor, (New-Object System.Drawing.Point 0, $anchor.Height))
            } catch {
                Write-TrayLog ('about opencode keys menu error: ' + $_.Exception.Message)
            }
        }.GetNewClosure())
        $ok = New-Object System.Windows.Forms.Button
        $ok.Text = 'Close'
        $ok.Location = New-Object System.Drawing.Point 474, 398
        $ok.Add_Click({ $script:aboutForm.Close() })
        foreach ($c in @($logo, $title, $by, $ver, $agents, $box, $keys, $logs, $ok)) { $form.Controls.Add($c) }
        $form.AcceptButton = $ok
        $form.Add_FormClosed({ $script:aboutForm = $null })
        $form.Add_Shown({ $box.Select(0, 0); $ok.Focus() })
        $script:aboutForm = $form
        $form.Show()
        Write-TrayLog ('about dialog shown: ' + $rows.Count + ' install folder(s)')
    }
    catch { Write-TrayLog ('about dialog error: ' + $_.Exception.Message) }
}

# Close every dialog the tray owns: the pools card and the about dialog. Never throws.
function Close-BobTrayDialogs {
    # t828u: the compiled dialogs belong to this install: close the ones started from <root>\tools.
    try {
        foreach ($pr in @(Get-Process -Name 'bob-about', 'bob-status' -ErrorAction SilentlyContinue)) {
            try { if ($pr.Path -and $pr.Path.StartsWith((Join-Path $RepoRoot 'tools'), [StringComparison]::OrdinalIgnoreCase)) { [void]$pr.CloseMainWindow(); if (-not $pr.WaitForExit(500)) { $pr.Kill() } } } catch { }
        }
    } catch { }
    try { if ($script:aboutForm -and -not $script:aboutForm.IsDisposed) { $script:aboutForm.Close(); $script:aboutForm.Dispose() } } catch { }
    $script:aboutForm = $null
    try {
        if (Test-BobTrayTipAlive) {
            try { [void]$script:tip.TryHide() } catch { try { $script:tip.Hide() } catch { } }
            $script:tip.Dispose()
        }
    }
    catch { }
    $script:tip = $null
}

# t798u / FR #9034 / FR #9146: Exit. 1) close dialogs + dispose the icon immediately, 2) leave the UI loop.
# Never stop ircBob — the ear is a machine service, not a TipForm child (matches Restart -SkipServiceRestart).
# Under #9011 park (bob-tray.exe.clickfix/false/true-park present): short suppress (5m, Exit-park) so Watch can recover TipForm.
function Invoke-BobTrayExit {
    $script:trayExitReason = 'Exit'
    $parked = $false
    try {
        if (Get-Command Test-BobTrayExeParked -ErrorAction SilentlyContinue) {
            $parked = [bool](Test-BobTrayExeParked -Root $RepoRoot)
        }
    } catch { $parked = $false }
    if ($parked) {
        Write-TrayLog 'Exit: park TipForm close dialogs, dispose icon, exit UI (ircBob left running; suppress 5m; FR #9146)'
        try {
            if (Get-Command Set-BobTrayWatchdogSuppress -ErrorAction SilentlyContinue) {
                Set-BobTrayWatchdogSuppress -Reason 'Exit-park' -TtlMinutes 5
            }
            if (Get-Command Write-BobTrayLifecycleEvent -ErrorAction SilentlyContinue) {
                Write-BobTrayLifecycleEvent -Event 'exit' -Fields @{ reason = 'Exit'; via = 'TipForm-Exit-park'; ircBob = 'left-running'; park = $true }
            }
        } catch { }
    } else {
        Write-TrayLog 'Exit: close dialogs, dispose icon, exit UI (ircBob left running; FR #9034)'
        # FR #1642: intentional Exit suppresses the unexpected-exit watchdog relaunch (default 1440m).
        try {
            if (Get-Command Set-BobTrayWatchdogSuppress -ErrorAction SilentlyContinue) {
                Set-BobTrayWatchdogSuppress -Reason 'Exit'
            }
            if (Get-Command Write-BobTrayLifecycleEvent -ErrorAction SilentlyContinue) {
                Write-BobTrayLifecycleEvent -Event 'exit' -Fields @{ reason = 'Exit'; via = 'TipForm-Exit'; ircBob = 'left-running' }
            }
        } catch { }
    }
    [void](Invoke-BobTrayExitSequence `
            -CloseDialogs { Close-BobTrayDialogs } `
            -DisposeIcon { $notify.Visible = $false; $notify.Dispose() } `
            -ExitUi { $ctx.ExitThread() })
}

function Get-BobTrayCursorHelpTooltip {
    return (Get-BobTrayCursorGroupHelpTooltip -GroupId '')
}

function Get-BobTrayDeployedSourceShortSha {
    # FR #6924: prefer MANIFEST.json, else provenance.txt, else HOTPATCH/BUILD commit.
    param([string]$Root = $RepoRoot)
    function Get-BobTrayShortShaToken([string]$Raw) {
        $s = ([string]$Raw).Trim()
        if ($s -notmatch '^[0-9a-fA-F]{7,40}$') { return '' }
        return $s.ToLowerInvariant().Substring(0, 7)
    }
    function Get-BobTrayShaFromJson([string]$Path) {
        if (-not (Test-Path -LiteralPath $Path)) { return '' }
        try {
            $obj = Get-Content -LiteralPath $Path -Raw -ErrorAction Stop | ConvertFrom-Json
            foreach ($k in @('source_commit', 'workflow_commit', 'commit', 'hotpatch_commit', 'sha')) {
                $got = Get-BobTrayShortShaToken ([string]$obj.$k)
                if ($got) { return $got }
            }
        }
        catch { }
        return ''
    }
    function Get-BobTrayShaFromProvenance([string]$Path) {
        if (-not (Test-Path -LiteralPath $Path)) { return '' }
        $source = ''; $workflow = ''; $commit = ''
        try {
            foreach ($line in @(Get-Content -LiteralPath $Path -ErrorAction Stop)) {
                if (-not $line) { continue }
                $eq = $line.IndexOf('=')
                if ($eq -le 0) { continue }
                $k = $line.Substring(0, $eq).Trim().ToLowerInvariant()
                $tok = Get-BobTrayShortShaToken ($line.Substring($eq + 1))
                if (-not $tok) { continue }
                switch ($k) {
                    'source_commit' { if (-not $source) { $source = $tok } }
                    'workflow_commit' { if (-not $workflow) { $workflow = $tok } }
                    'commit' { if (-not $commit) { $commit = $tok } }
                }
            }
        }
        catch { }
        if ($source) { return $source }
        if ($workflow) { return $workflow }
        return $commit
    }
    $tools = Join-Path $Root 'tools'
    try {
        if ([IO.Path]::GetFileName($Root) -eq 'tools') { $tools = $Root }
    } catch { }
    # FR #7300: tray footer reads the tray component MANIFEST (tools\), never a differing root MANIFEST.
    $exe = Get-BobTrayShaFromJson (Join-Path $tools 'MANIFEST.json')
    if (-not $exe) { $exe = Get-BobTrayShaFromProvenance (Join-Path $tools 'provenance.txt') }
    if ($exe) { return $exe }
    $scripts = Get-BobTrayShaFromJson (Join-Path $Root 'MANIFEST.json')
    if (-not $scripts) { $scripts = Get-BobTrayShaFromProvenance (Join-Path $Root 'provenance.txt') }
    if (-not $scripts) { $scripts = Get-BobTrayShaFromJson (Join-Path $Root 'HOTPATCH.json') }
    if (-not $scripts) { $scripts = Get-BobTrayShaFromJson (Join-Path $Root 'BUILD.json') }
    return $scripts
}

function Get-BobTrayPlanVersion {
    param([string]$Root = $RepoRoot)
    $vf = Join-Path $Root 'plan\VERSION'
    if (Test-Path -LiteralPath $vf) {
        try {
            $v = ([string](Get-Content -LiteralPath $vf -TotalCount 1 -ErrorAction Stop)).Trim()
            if ($v) {
                $sha = ''
                $bj = Join-Path $Root 'plan\BUILD.json'
                if (Test-Path -LiteralPath $bj) {
                    try {
                        $b = Get-Content -LiteralPath $bj -Raw -ErrorAction Stop | ConvertFrom-Json
                        $c = ([string]$b.commit).Trim()
                        if ($c -match '^[0-9a-fA-F]{7,40}$') { $sha = $c.Substring(0, 7).ToLowerInvariant() }
                    } catch { }
                }
                if ($sha) { return ('{0} ({1})' -f $v, $sha) }
                return $v
            }
        } catch { }
    }
    $bob = Get-BobTrayProductVersionLabel
    if ($bob -and $bob -ne 'unknown') {
        if ($bob.StartsWith('bob ')) { $bob = $bob.Substring(4) }
        return ($bob.Trim() + ' (via bob)')
    }
    return 'unknown'
}

function Get-BobTrayPriorityVersion {
    param([string]$Root = $RepoRoot, [string[]]$AiRoots = $null)
    if ($null -eq $AiRoots) {
        # When BOB_AI_ROOT is set, search only that root (tests + operator pin).
        if ($env:BOB_AI_ROOT) {
            $AiRoots = @([string]$env:BOB_AI_ROOT)
        } else {
            $AiRoots = @()
            try { $AiRoots += (Split-Path -Parent $Root) } catch { }
            $AiRoots += @('C:\ai', 'D:\ai')
        }
    }
    $names = @('priority-agent', 'priority-mcp')
    $seen = @{}
    foreach ($ai in $AiRoots) {
        if (-not $ai) { continue }
        foreach ($n in $names) {
            $dir = Join-Path $ai $n
            $key = $dir.ToLowerInvariant()
            if ($seen.ContainsKey($key)) { continue }
            $seen[$key] = $true
            $vf = Join-Path $dir 'VERSION'
            if (Test-Path -LiteralPath $vf) {
                try {
                    $v = ([string](Get-Content -LiteralPath $vf -TotalCount 1 -ErrorAction Stop)).Trim()
                    if ($v) { return $v }
                } catch { }
            }
            foreach ($exe in @('PriorityAgent.exe', 'priority-agent.exe')) {
                $ep = Join-Path $dir $exe
                if (Test-Path -LiteralPath $ep) {
                    try {
                        $pv = [string](Get-Item -LiteralPath $ep).VersionInfo.ProductVersion
                        if ($pv.Trim()) { return $pv.Trim() }
                    } catch { }
                }
            }
        }
    }
    return 'not installed'
}

function Get-BobTrayProductVersionLabel {

    # FR #6924: MSI VERSION + optional deployed short SHA; re-read on every TipForm paint.
    $ver = [string]$env:BOBIVERSE_BOB_VERSION
    if (-not $ver.Trim()) {
        foreach ($cand in @(
                (Join-Path $RepoRoot 'VERSION'),
                (Join-Path $RepoRoot 'src\VERSION'),
                (Join-Path (Split-Path $RepoRoot -Parent) 'bob\VERSION'),
                ([string]$env:BOB_AI_ROOT + '\bob\VERSION')   # t780u (was a hard-coded C:\ai\bob; Start-BobTray sets BOB_AI_ROOT)
            )) {
            if ($cand -and (Test-Path -LiteralPath $cand)) {
                try {
                    $ver = ([string](Get-Content -LiteralPath $cand -TotalCount 1 -ErrorAction Stop)).Trim()
                    if ($ver) { break }
                }
                catch { }
            }
        }
    }
    if (-not $ver.Trim()) { $ver = 'unknown' }
    $sha = Get-BobTrayDeployedSourceShortSha -Root $RepoRoot
    if ($sha) { return ('bob {0} ({1})' -f $ver.Trim(), $sha) }
    return ('bob {0}' -f $ver.Trim())
}

function Update-BobTrayVersionLabelLayout {
    if (-not $script:versionLabel -or -not $script:tip) { return }
    $script:versionLabel.Text = (Get-BobTrayProductVersionLabel)
    $y = 40
    if ($script:alertLabel) { $y = $script:alertLabel.Top }
    elseif ($script:tileHost) { $y = $script:tileHost.Bottom + 8 }
    # Right-align inside tip card (width 420, ~14px inset).
    $script:versionLabel.Location = New-Object System.Drawing.Point 14, $y
    try {
        $need = [int]$script:versionLabel.PreferredSize.Width
        $x = [Math]::Max(14, 420 - 14 - $need)
        $script:versionLabel.Location = New-Object System.Drawing.Point $x, $y
    }
    catch { }
}

function Format-BobTrayCursorOverspendLine {
    param($OverageGbp)
    if ($null -eq $OverageGbp -or [string]$OverageGbp -eq '') { return $null }
    $v = [double]$OverageGbp
    if ($v -le 0) { return $null }
    return ('overspend {0}{1:N2}' -f [char]0x00A3, $v)
}

function Invoke-BobTrayOpenGithubUrl {
    param([string]$Url)
    if (-not (Get-Command Test-BobTrayDigestGithubUrl -ErrorAction SilentlyContinue)) { return }
    if (-not (Test-BobTrayDigestGithubUrl $Url)) { return }
    try { Start-Process -FilePath $Url | Out-Null } catch { }
}

# FR #11418: digest worker / task rows become LinkLabel spans (helpers in Get-BobTrayHover.ps1).
function Add-BobTrayDigestTextLines {
    param(
        [int]$X,
        [int]$Y,
        [System.Drawing.Font]$Font,
        [string[]]$Lines
    )
    $yOut = $Y
    $rows = @($Lines | Where-Object { $_ })
    if ($rows.Count -eq 0) { return $yOut }
    foreach ($ln in $rows) {
        $segs = @(Split-BobTrayDigestLinkSegments -Line ([string]$ln))
        $row = New-Object System.Windows.Forms.FlowLayoutPanel
        $row.AutoSize = $true
        $row.AutoSizeMode = 'GrowAndShrink'
        $row.FlowDirection = 'LeftToRight'
        $row.WrapContents = $false
        $row.BackColor = [System.Drawing.Color]::Transparent
        $row.Margin = New-Object System.Windows.Forms.Padding 0
        $row.Padding = New-Object System.Windows.Forms.Padding 0
        $row.Location = New-Object System.Drawing.Point $X, $yOut
        foreach ($seg in $segs) {
            $t = [string]$seg.text
            if (-not $t) { continue }
            $url = [string]$seg.url
            if ($url) {
                $ll = New-Object System.Windows.Forms.LinkLabel
                $ll.AutoSize = $true
                $ll.Font = $Font
                $ll.LinkColor = [System.Drawing.Color]::FromArgb(88, 166, 255)
                $ll.ActiveLinkColor = [System.Drawing.Color]::FromArgb(121, 184, 255)
                $ll.VisitedLinkColor = $ll.LinkColor
                $ll.BackColor = [System.Drawing.Color]::Transparent
                $ll.Text = $t
                $ll.Margin = New-Object System.Windows.Forms.Padding 0
                $ll.Links.Add(0, $t.Length, $url) | Out-Null
                $ll.Add_LinkClicked({
                    param($s, $e)
                    try {
                        $u = [string]$e.Link.LinkData
                        Invoke-BobTrayOpenGithubUrl -Url $u
                    }
                    catch { }
                })
                $row.Controls.Add($ll)
            }
            else {
                $lb = New-Object System.Windows.Forms.Label
                $lb.AutoSize = $true
                $lb.Font = $Font
                $lb.ForeColor = $fg
                $lb.BackColor = [System.Drawing.Color]::Transparent
                $lb.Text = $t
                $lb.Margin = New-Object System.Windows.Forms.Padding 0
                $row.Controls.Add($lb)
            }
        }
        $script:tileHost.Controls.Add($row)
        $yOut += [Math]::Max(16, $row.Height + 2)
    }
    return $yOut
}

function Add-BobTraySectionHeader {
    param(
        [int]$X,
        [int]$Y,
        [string]$Title,
        [System.Drawing.Image]$Icon,
        [switch]$WithHelp,
        $Agent,
        [string]$RightText,
        $RightColor,
        $TitleColor
    )
    $iconW = 0
    if ($Icon) {
        $pic = New-Object System.Windows.Forms.PictureBox
        $pic.Image = $Icon
        $pic.SizeMode = [System.Windows.Forms.PictureBoxSizeMode]::Zoom
        $pic.Size = New-Object System.Drawing.Size 18, 18
        $pic.BackColor = [System.Drawing.Color]::Transparent
        $pic.Location = New-Object System.Drawing.Point $X, ($Y + 1)
        if ($Agent) {
            $pic.Cursor = [System.Windows.Forms.Cursors]::Hand
            $pic.Tag = $Agent
            $pic.Add_Click({ param($s, $e) Invoke-BobTrayAgent $s.Tag })
        }
        $script:tileHost.Controls.Add($pic)
        $iconW = 22
    }
    $nm = New-Object System.Windows.Forms.Label
    $nm.AutoSize = $true
    $nm.Font = New-Object System.Drawing.Font 'Segoe UI Semibold', 9.5
    # FR #7693: null or missing TitleColor keeps $fg. A real colour is applied as given.
    $titlePaint = Resolve-BobTrayDrawingColor -Color $TitleColor
    if ($null -ne $titlePaint) { $nm.ForeColor = $titlePaint }
    else { $nm.ForeColor = $fg }
    $nm.BackColor = [System.Drawing.Color]::Transparent
    $nm.Text = $Title
    $nm.Location = New-Object System.Drawing.Point ($X + $iconW), $Y
    if ($Agent) {
        $nm.Cursor = [System.Windows.Forms.Cursors]::Hand
        $nm.Tag = $Agent
        $nm.Add_Click({ param($s, $e) Invoke-BobTrayAgent $s.Tag })
    }
    $script:tileHost.Controls.Add($nm)
    if ($WithHelp) {
        $helpX = ($X + $iconW) + $nm.PreferredWidth + 6
        $help = New-Object System.Windows.Forms.Label
        $help.AutoSize = $true
        $help.Text = '?'
        $help.Font = New-Object System.Drawing.Font 'Segoe UI Semibold', 9
        $help.ForeColor = $muted
        $help.BackColor = [System.Drawing.Color]::Transparent
        $help.Cursor = [System.Windows.Forms.Cursors]::Hand
        $help.Location = New-Object System.Drawing.Point $helpX, ($Y + 1)
        $script:tileHost.Controls.Add($help)
        Set-BobTrayHelpTip -Control $help -Text (Get-BobTrayCursorHelpTooltip)
    }
    if ($RightText) {
        $rt = New-Object System.Windows.Forms.Label
        $rt.AutoSize = $true
        $rt.Font = New-Object System.Drawing.Font 'Segoe UI Semibold', 9
        $rightPaint = Resolve-BobTrayDrawingColor -Color $RightColor
        if ($null -ne $rightPaint) { $rt.ForeColor = $rightPaint }
        else { $rt.ForeColor = [System.Drawing.Color]::FromArgb(248, 81, 73) }
        $rt.BackColor = [System.Drawing.Color]::Transparent
        $rt.Text = $RightText
        # Right-align inside the tile host (392px), not past the TipForm edge.
        $hostW = 392
        if ($script:tileHost -and $script:tileHost.ClientSize.Width -gt 40) {
            $hostW = $script:tileHost.ClientSize.Width
        }
        $textW = [System.Windows.Forms.TextRenderer]::MeasureText(
            $RightText,
            $rt.Font,
            [System.Drawing.Size]::Empty,
            [System.Windows.Forms.TextFormatFlags]::NoPadding
        ).Width
        $x = [Math]::Max(0, $hostW - $textW - 2)
        $rt.Location = New-Object System.Drawing.Point $x, $Y
        $script:tileHost.Controls.Add($rt)
    }
    return ($Y + 22)
}

function Set-BobTrayHelpTip {
    param($Control, [string]$Text)
    if (-not $Control -or -not $Text) { return }
    if (-not $script:bobTrayHelpTip) {
        $script:bobTrayHelpTip = New-Object System.Windows.Forms.ToolTip
        $script:bobTrayHelpTip.ShowAlways = $true
        $script:bobTrayHelpTip.UseAnimation = $false
        $script:bobTrayHelpTip.UseFading = $false
        $script:bobTrayHelpTip.InitialDelay = 200
        $script:bobTrayHelpTip.ReshowDelay = 100
        $script:bobTrayHelpTip.AutoPopDelay = 30000
        $script:bobTrayHelpTip.IsBalloon = $false
    }
    $script:bobTrayHelpTip.SetToolTip($Control, $Text)
    $Control.Tag = $Text
    $Control.Add_MouseHover({
            param($s, $e)
            try {
                $tip = [string]$s.Tag
                if ($tip -and $script:bobTrayHelpTip) {
                    $script:bobTrayHelpTip.Show($tip, $s, 0, $s.Height, 30000)
                }
            } catch { }
        })
    $Control.Add_MouseLeave({
            param($s, $e)
            try { if ($script:bobTrayHelpTip) { $script:bobTrayHelpTip.Hide($s) } } catch { }
        })
}

function Add-BobTrayUsageRow {
    param(
        [int]$X,
        [int]$Y,
        [string]$Heading,
        $RemainingPct,
        [int]$BarWidth,
        [System.Drawing.Image]$Icon,
        $HeadingColor,
        [string]$HelpText
    )
    $nameFont = New-Object System.Drawing.Font 'Segoe UI Semibold', 9
    $iconW = 0
    if ($Icon) {
        $pic = New-Object System.Windows.Forms.PictureBox
        $pic.Image = $Icon
        $pic.SizeMode = [System.Windows.Forms.PictureBoxSizeMode]::CenterImage
        $pic.Size = New-Object System.Drawing.Size 16, 16
        $pic.BackColor = [System.Drawing.Color]::Transparent
        $pic.Location = New-Object System.Drawing.Point $X, ($Y + 2)
        $script:tileHost.Controls.Add($pic)
        $iconW = 20
    }
    # FR #7378: paint only the [stale] token red; rest keeps normal fg (never whole-heading red).
    $parts = $null
    if (Get-Command Split-BobTrayStaleHeading -ErrorAction SilentlyContinue) {
        $parts = Split-BobTrayStaleHeading -Heading $Heading
    } else {
        $tok = '[stale]'
        $h = [string]$Heading
        $i = $h.IndexOf($tok, [System.StringComparison]::Ordinal)
        if ($i -lt 0) {
            $parts = [pscustomobject]@{ Prefix = $h; HasStale = $false; Suffix = ''; Token = $tok }
        } else {
            $parts = [pscustomobject]@{
                Prefix   = $h.Substring(0, $i)
                HasStale = $true
                Suffix   = $h.Substring($i + $tok.Length)
                Token    = $tok
            }
        }
    }
    $staleColor = [System.Drawing.Color]::FromArgb(248, 81, 73)
    try {
        if (Get-Command Get-BobTrayStaleForeColorArgb -ErrorAction SilentlyContinue) {
            $rgb = @(Get-BobTrayStaleForeColorArgb)
            if ($rgb.Count -ge 3) {
                $staleColor = [System.Drawing.Color]::FromArgb([int]$rgb[0], [int]$rgb[1], [int]$rgb[2])
            }
        }
    } catch { }
    # HeadingColor is ignored when [stale] is present (token-only red). Non-stale rows may still tint.
    $baseFg = $fg
    if (-not $parts.HasStale -and $null -ne $HeadingColor) { $baseFg = $HeadingColor }
    $curX = $X + $iconW
    $nm = New-Object System.Windows.Forms.Label
    $nm.AutoSize = $true
    $nm.Font = $nameFont
    $nm.ForeColor = $baseFg
    $nm.BackColor = [System.Drawing.Color]::Transparent
    $nm.Text = [string]$parts.Prefix
    $nm.Location = New-Object System.Drawing.Point $curX, $Y
    $script:tileHost.Controls.Add($nm)
    $curX = $curX + [Math]::Max(0, [int]$nm.PreferredWidth)
    if ($parts.HasStale) {
        $st = New-Object System.Windows.Forms.Label
        $st.AutoSize = $true
        $st.Font = $nameFont
        $st.ForeColor = $staleColor
        $st.BackColor = [System.Drawing.Color]::Transparent
        $st.Text = [string]$parts.Token
        $st.Location = New-Object System.Drawing.Point $curX, $Y
        $script:tileHost.Controls.Add($st)
        $curX = $curX + [Math]::Max(0, [int]$st.PreferredWidth)
        if ($parts.Suffix) {
            $suf = New-Object System.Windows.Forms.Label
            $suf.AutoSize = $true
            $suf.Font = $nameFont
            $suf.ForeColor = $baseFg
            $suf.BackColor = [System.Drawing.Color]::Transparent
            $suf.Text = [string]$parts.Suffix
            $suf.Location = New-Object System.Drawing.Point $curX, $Y
            $script:tileHost.Controls.Add($suf)
            $curX = $curX + [Math]::Max(0, [int]$suf.PreferredWidth)
        }
    }
    if ($HelpText) {
        $helpX = $curX + 6
        $help = New-Object System.Windows.Forms.Label
        $help.AutoSize = $true
        $help.Text = '?'
        $help.Font = New-Object System.Drawing.Font 'Segoe UI Semibold', 9
        $help.ForeColor = $muted
        $help.BackColor = [System.Drawing.Color]::Transparent
        $help.Cursor = [System.Windows.Forms.Cursors]::Hand
        $help.Location = New-Object System.Drawing.Point $helpX, ($Y + 1)
        $script:tileHost.Controls.Add($help)
        Set-BobTrayHelpTip -Control $help -Text $HelpText
    }
    $barY = $Y + 20
    $barX = $X + $iconW
    $bar = New-Object System.Windows.Forms.Panel
    $bar.Location = New-Object System.Drawing.Point $barX, $barY
    $bar.Size = New-Object System.Drawing.Size $BarWidth, 10
    $bar.BackColor = $bg
    $bar.Tag = $RemainingPct
    $bar.Visible = $true
    $bar.Add_Paint({
            param($s, $e)
            $p = Get-BobTrayBarPaint -RemainingPct $s.Tag -BarWidth $s.Width
            $g = $e.Graphics
            $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
            $track = New-Object System.Drawing.SolidBrush ([System.Drawing.Color]::FromArgb(48, 54, 61))
            $pathT = New-Object System.Drawing.Drawing2D.GraphicsPath
            Add-RoundRect $pathT 0 0 $s.Width 10 5
            $g.FillPath($track, $pathT)
            if ($p.known -and $p.show_fill -and $null -ne $p.fill_width -and $p.fill_width -gt 0) {
                $col = [System.Drawing.Color]::FromArgb([int]$p.fill_r, [int]$p.fill_g, [int]$p.fill_b)
                $fill = New-Object System.Drawing.SolidBrush $col
                $pathF = New-Object System.Drawing.Drawing2D.GraphicsPath
                Add-RoundRect $pathF 1 1 $p.fill_width 8 4
                $g.FillPath($fill, $pathF)
                $pathF.Dispose(); $fill.Dispose()
            }
            $pathT.Dispose(); $track.Dispose()
        })
    $script:tileHost.Controls.Add($bar)
    return ($barY + 14)
}

function Rebuild-BobTrayTiles {
    # FR #4938 / FR #5032: TipForm shows per-machine Grok pool rows (no 'Grok accounts' heading).
    # Obsolete Cursor spending-group bars (high cost / Low cost foreach) stay removed.
    # FR #7243 / #7326: digest-driven fleet families (OpenCode go + Copilot). xAI weekly is per-shop.
    param($Machines, $CursorPools, $AccountName, $AccountPct, $AccountLabel, $AccountReset, $AccountOverageGbp, $ChairChannels, $CopilotPool, $CopilotLine = '', $CopilotBarPct = $null, $CopilotTaskLines = @(), $OpencodeLine = '', $OpencodeFree = $null, $OpencodeGo = $null, $OpencodeWindows = $null, $OpencodeWindowLines = @(), $DigestPoolRows = @())
    if (-not $script:tileHost) { return }

    # Format everything first so a throw never leaves a cleared host.
    $y = 0
    $jobFont = New-Object System.Drawing.Font 'Segoe UI', 9
    $grokAgent = $null
    foreach ($a in Get-BobTrayAgentDefs) {
        if ($a.kind -eq 'grok') { $grokAgent = $a }
    }
    $grokIcon = $null
    if ($grokAgent) {
        try { $grokIcon = Get-BobTrayAgentImage -Agent $grokAgent -Installed (Test-BobTrayAgentInstalled $grokAgent) } catch { }
    }

    # Build into a staging panel, then swap - never Controls.Clear on the live host
    # while the TipForm is visible (that flashed a blank "new" dialog on poll).
    $stage = New-Object System.Windows.Forms.Panel
    $stage.Location = $script:tileHost.Location
    $stage.Width = $script:tileHost.Width
    $stage.BackColor = $bg
    $stage.AutoScroll = $false
    Enable-BobDoubleBuffer -Control $stage
    $oldHost = $script:tileHost
    $script:tileHost = $stage
    try {
        # #42: ChanServ-registered channels ARE the machine rows (one per digest roster id).
        # FR #4938: Cursor spending-group bars removed after account unification.
        # FR #5032: no "Grok accounts" heading --- every row is a Grok pool; optional overspend only.
        # FR #6149: fuel-family logos (text fallback when asset missing).
        # FR #7326: xAI weekly is the shop-channel block (not a fleet Cursor meter).
        $sharedTitle = 'xAI weekly'
        $ocRight = $null
        $ocTitle = 'OpenCode'
        try {
            $free = $null; $go = $null
            foreach ($m in @($Machines)) {
                if (-not $m -or -not $m.pcent) { continue }
                $pc = $m.pcent
                if ($null -eq $free -and $pc.'opencode-free' -ne $null -and [string]$pc.'opencode-free' -ne '') { $free = [int]$pc.'opencode-free' }
                if ($null -eq $go -and $pc.'opencode-go' -ne $null -and [string]$pc.'opencode-go' -ne '') { $go = [int]$pc.'opencode-go' }
            }
            if ($null -ne $free -or $null -ne $go) {
                $parts = @()
                if ($null -ne $free) { $parts += ('free {0}%' -f $free) }
                if ($null -ne $go) { $parts += ('go {0}%' -f $go) }
                $ocTitle = ('OpenCode - {0}' -f ($parts -join ' | '))
                if ($null -ne $go) { $ocRight = ('{0}%' -f $go) }
                elseif ($null -ne $free) { $ocRight = ('{0}%' -f $free) }
            }
        } catch { }
        # FR #6147: always format Free + Go windows. Null windows still draw bars as n/a.
        $ocLine = [string]$OpencodeLine
        $ocWinLines = @($OpencodeWindowLines)
        $ocBars = @()
        if (Get-Command Format-BobOpencodeWindowLines -ErrorAction SilentlyContinue) {
            try {
                $pack = Format-BobOpencodeWindowLines -FreePct $OpencodeFree -Windows $OpencodeWindows
                if ($pack.summary) { $ocLine = [string]$pack.summary }
                $ocWinLines = @()
                if ($pack.free_heading) { $ocWinLines += [string]$pack.free_heading }
                if ($pack.window_lines) { $ocWinLines += @($pack.window_lines) }
                if ($pack.bars) { $ocBars = @($pack.bars) }
                if ($null -ne $pack.go_remaining) { $ocRight = ('{0}%' -f [int]$pack.go_remaining) }
            } catch { }
        }
        if (-not $ocLine) {
            try { $ocLine = Format-BobOpencodePoolLine -FreePct $OpencodeFree -GoPct $OpencodeGo -Windows $OpencodeWindows } catch { $ocLine = '' }
        }
        if (-not $ocLine) { $ocLine = 'OpenCode  go n/a' }
        if ($ocBars.Count -eq 0 -and $ocWinLines.Count -eq 0) {
            $ocWinLines = @('go rolling - n/a', 'go weekly - n/a', 'go monthly - n/a')
        }
        # FR #6301: section title is OpenCode only (fuel detail lives in window rows).
        $ocTitle = 'OpenCode'
        $y = Add-BobTrayFuelFamilyRow -X 0 -Y $y -Family 'opencode' -Title $ocTitle -RightText $ocRight
        if ($ocBars.Count -gt 0) {
            foreach ($b in @($ocBars)) {
                if (-not $b) { continue }
                $barPct = $null
                try { if ($b.known) { $barPct = [int]$b.pct } } catch { $barPct = $null }
                $y = Add-BobTrayUsageRow -X 18 -Y $y -Heading ([string]$b.heading) -RemainingPct $barPct -BarWidth 336 -Icon $null
            }
        } else {
            foreach ($wl in @($ocWinLines)) {
                if (-not $wl) { continue }
                $y = Add-BobTraySectionHeader -X 18 -Y $y -Title ([string]$wl)
            }
        }
        $overLine = Format-BobTrayCursorOverspendLine -OverageGbp $AccountOverageGbp
        $overColor = [System.Drawing.Color]::FromArgb(248, 81, 73)
        if ($overLine) {
            $y = Add-BobTraySectionHeader -X 0 -Y $y -Title '' -Icon $grokIcon -Agent $grokAgent `
                -RightText $overLine -RightColor $overColor
        }
        # FR #5172 / FR #6148 / FR #6149 / FR #6301 / FR #6317:
        # Copilot like OpenCode rows: family header (no RightText), then left-aligned
        # 'Copilot - <text>' UsageRow + remaining bar. FR #7299: [stale] paints red.
        # Prefer hover-supplied line/bar (exported Get-BobTrayHover). Module-private
        # Format-BobCopilotPoolLine is invisible outside BobBridge (MRB #6321 FAIL).
        $copilotLine = [string]$CopilotLine
        if (-not $copilotLine) {
            try { $copilotLine = Format-BobCopilotPoolLine -Pool $CopilotPool } catch { }
        }
        if (-not $copilotLine) { $copilotLine = 'Copilot - unknown' }
        $copilotBar = $CopilotBarPct
        if ($null -eq $copilotBar) {
            try { $copilotBar = Get-BobCopilotMeterBarPct -Pool $CopilotPool } catch { $copilotBar = $null }
        }
        $y = Add-BobTrayFuelFamilyRow -X 0 -Y $y -Family 'copilot' -Title 'Copilot'
        # FR #7299: stale label in red (exact [stale] / unlimited [stale]).
        $copilotHeadingColor = $null
        if ($copilotLine -match '\[stale\]') {
            $copilotHeadingColor = [System.Drawing.Color]::FromArgb(248, 81, 73)
        }
        $y = Add-BobTrayUsageRow -X 18 -Y $y -Heading $copilotLine -RemainingPct $copilotBar -BarWidth 336 -Icon $null -HeadingColor $copilotHeadingColor

        # FR #9750: job lines once under Copilot pool UsageRow (digest.copilot.tasks).
        $ctLines = @($CopilotTaskLines | Where-Object { $_ })
        if ($ctLines.Count -gt 0) {
            $y = Add-BobTrayDigestTextLines -X (18 + 14) -Y $y -Font $jobFont -Lines $ctLines
            $y += 6
        }
        # FR #7326: extra digest pools; skip Go/Copilot already painted; never paint Cursor / Grok chat / OpenCode free.
        $skipIds = @{
            'grok-build' = $true; 'grok-chat' = $true; 'opencode-go' = $true; 'copilot' = $true
            'cursor' = $true; 'opencode-free' = $true; 'cursor-models' = $true
        }
        foreach ($drow in @($DigestPoolRows)) {
            if (-not $drow) { continue }
            $did = ''
            try { $did = [string]$drow.id } catch { }
            if ($did -and $skipIds.ContainsKey($did)) { continue }
            $fam = 'xai'
            try { if ($drow.family) { $fam = [string]$drow.family } } catch { }
            $ttl = [string]$drow.label
            if (-not $ttl) { $ttl = $did }
            $y = Add-BobTrayFuelFamilyRow -X 0 -Y $y -Family $fam -Title $ttl -RightText $null
            $barPct = $null
            $neverStale = $false
            try { if ($drow.never_stale) { $neverStale = [bool]$drow.never_stale } } catch { }
            try { if ($drow.known) { $barPct = [int]$drow.remaining_pct } } catch { $barPct = $null }
            if ($neverStale -and $null -eq $barPct) { $barPct = 100 }
            $rowStale = $false
            try { if ($drow.stale) { $rowStale = [bool]$drow.stale } } catch { }
            $heading = [string]$drow.heading
            if ($rowStale -or ($heading -match '\[stale\]')) {
                $staleColor = [System.Drawing.Color]::FromArgb(248, 81, 73)
                $y = Add-BobTrayUsageRow -X 18 -Y $y -Heading $heading -RemainingPct $barPct -BarWidth 336 -Icon $null -HeadingColor $staleColor
            } else {
                $y = Add-BobTrayUsageRow -X 18 -Y $y -Heading $heading -RemainingPct $barPct -BarWidth 336 -Icon $null
            }
        }
        $indent = 18
        $y = Add-BobTrayFuelFamilyRow -X 0 -Y $y -Family 'xai' -Title $sharedTitle -RightText $null
        $shownMachines = @{}
        foreach ($m in @($Machines)) {
            if (-not $m) { continue }
            $id = [string]$m.id
            $resolved = $null
            try { $resolved = Get-BobCanonicalMachineId $id } catch { $resolved = $id }
            if (-not $resolved) { continue }
            # v0.1.19 (#79): one row per CANONICAL machine, whatever alias the source row carried.
            if ($shownMachines.ContainsKey([string]$resolved)) { continue }
            $shownMachines[[string]$resolved] = $true
            $id = ([string]$resolved).ToUpperInvariant()
            $title = $id
            try {
                if ($null -ne $m.seat_target -and [int]$m.seat_target -eq 0) { $title = ('{0} - seats off' -f $id) }
            } catch { }
            $y = Add-BobTrayFuelFamilyRow -X 0 -Y $y -Family 'xai' -Title $title -RightText $null
            $pct = $m.remaining_pct
            $fuelStale = $false
            try { if ($m.fuel_stale) { $fuelStale = [bool]$m.fuel_stale } } catch { }
            # FR #6285: prefer pool_heading from Format-BobTrayXaiWeeklyRow (digest xai_weekly).
            $seat = [string]$m.seat_label
            if (-not $seat) { $seat = [string]$m.seat_email }
            $prov = ''
            $win = ''
            $dir = ''
            try { if ($m.provider) { $prov = [string]$m.provider } } catch { }
            try { if ($m.window) { $win = [string]$m.window } } catch { }
            try { if ($m.direction) { $dir = [string]$m.direction } } catch { }
            $usedP = $null
            $acct = ''
            $srcMeter = ''
            $absReset = ''
            try { if ($null -ne $m.used_pct -and [string]$m.used_pct -ne '') { $usedP = $m.used_pct } } catch { }
            try { if ($m.meter_account) { $acct = [string]$m.meter_account } } catch { }
            try { if ($m.meter_source) { $srcMeter = [string]$m.meter_source } } catch { }
            try { if ($m.period_end_absolute) { $absReset = [string]$m.period_end_absolute } } catch { }
            $machHeading = $null
            try { if ($m.pool_heading) { $machHeading = [string]$m.pool_heading } } catch { }
            if (-not $machHeading) {
                if (Get-Command Format-BobPeerPoolHeading -ErrorAction SilentlyContinue) {
                    $machHeading = Format-BobPeerPoolHeading -MachineId $id -SeatLabel $seat -RemainingPct $pct `
                        -ResetLabel $(if ($m.reset_label) { [string]$m.reset_label } else { '' }) -FuelStale $fuelStale `
                        -Provider $prov -Window $win -Direction $dir -UsedPct $usedP -Account $acct `
                        -PeriodEnd $absReset -Source $srcMeter
                } else {
                    $pctLabel = $null
                    if (-not $fuelStale -and $null -ne $pct -and [string]$pct -ne '') { $pctLabel = ('{0}%' -f [int]$pct) }
                    $nameHeading = $id
                    if ($seat) { $nameHeading = ('{0}  -  {1}' -f $id, $seat) }
                    $machHeading = $nameHeading
                    if ($pctLabel) { $machHeading = ('{0} ({1})' -f $nameHeading, $pctLabel) }
                    if ($fuelStale) { $machHeading = ('{0} [stale]' -f $machHeading) }
                    if ($m.reset_label -and ($pctLabel -or $fuelStale)) {
                        $machHeading = ('{0} - {1}' -f $machHeading, [string]$m.reset_label)
                    }
                }
            }
            $rowPct = $null
            try {
                if ($null -ne $m.PSObject.Properties['bar_pct']) { $rowPct = $m.bar_pct }
                else { $rowPct = if ($fuelStale) { $null } else { $pct } }
            } catch { $rowPct = if ($fuelStale) { $null } else { $pct } }
            $xaiHeadingColor = $null
            if ($fuelStale -or ([string]$machHeading -match '\[stale\]')) {
                $xaiHeadingColor = [System.Drawing.Color]::FromArgb(248, 81, 73)
            }
            $y = Add-BobTrayUsageRow -X $indent -Y $y -Heading $machHeading `
                -RemainingPct $rowPct -BarWidth 354 -Icon $null -HeadingColor $xaiHeadingColor
            if ($null -ne $pct -and -not $fuelStale -and [int]$pct -le 0) {
                # FR #5032: exhausted pool -> red alert cue on the TipForm row.
                try {
                    $alert = New-Object System.Windows.Forms.Label
                    $alert.AutoSize = $true
                    $alert.Font = $jobFont
                    $alert.ForeColor = [System.Drawing.Color]::FromArgb(248, 81, 73)
                    $alert.BackColor = [System.Drawing.Color]::Transparent
                    $alert.Text = 'out of tokens'
                    $alert.Location = New-Object System.Drawing.Point ($indent + 14), $y
                    $script:tileHost.Controls.Add($alert)
                    $y += 16
                } catch { }
            }
            # v0.1.18: ONE line per worker process on this machine, "{irc nick}: {doing|idle}".
            $wLines = @($m.worker_lines | Where-Object { $_ })
            if ($wLines.Count -eq 0) { $y += 4; continue }
            $y = Add-BobTrayDigestTextLines -X ($indent + 14) -Y $y -Font $jobFont -Lines $wLines
            $y += 6
        }
        $script:tileHost.Height = [Math]::Max(10, $y)
    }
    catch {
        $script:tileHost = $oldHost
        try { $stage.Dispose() } catch { }
        throw
    }

    # Atomic swap on the TipForm: add stage, remove old - live card never empty.
    try {
        if ($script:tip -and -not $script:tip.IsDisposed) {
            $idx = $script:tip.Controls.GetChildIndex($oldHost)
            $script:tip.Controls.Add($stage)
            if ($idx -ge 0) { $script:tip.Controls.SetChildIndex($stage, $idx) }
            $script:tip.Controls.Remove($oldHost)
        }
        try { $oldHost.Dispose() } catch { }
    }
    catch {
        $script:tileHost = $oldHost
        try { $stage.Dispose() } catch { }
        Write-TrayLog ('tile swap error: ' + $_.Exception.Message)
    }
}

$bg = [System.Drawing.Color]::FromArgb(22, 27, 34)
$fg = [System.Drawing.Color]::FromArgb(230, 237, 243)
$muted = [System.Drawing.Color]::FromArgb(139, 148, 158)
$script:tip = $null

function Initialize-BobTrayTipForm {
    if (Test-BobTrayTipAlive) { return }
    if ($script:tip) {
        try { $script:tip.Dispose() } catch { }
        $script:tip = $null
    }
    $script:tip = New-Object BobTrayUi.TipForm
    $script:tip.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::None
    $script:tip.ControlBox = $false
    $script:tip.ShowInTaskbar = $false
    $script:tip.TopMost = $true
    $script:tip.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
    $script:tip.BackColor = $bg
    $script:tip.Padding = New-Object System.Windows.Forms.Padding 14
    $script:tip.Width = 420
    Enable-BobDoubleBuffer -Control $script:tip
    $script:titleLabel = New-Object System.Windows.Forms.Label
    $script:titleLabel.AutoSize = $true
    $script:titleLabel.Font = New-Object System.Drawing.Font 'Segoe UI Semibold', 11
    $script:titleLabel.ForeColor = $fg
    $script:titleLabel.Text = $script:hoverTitle
    $script:titleLabel.Location = New-Object System.Drawing.Point 14, 12
    $script:closeBtn = New-Object System.Windows.Forms.Label
    $script:closeBtn.AutoSize = $true
    $script:closeBtn.Text = 'X'
    $script:closeBtn.Font = New-Object System.Drawing.Font 'Segoe UI Semibold', 10
    $script:closeBtn.ForeColor = $muted
    $script:closeBtn.Cursor = [System.Windows.Forms.Cursors]::Hand
    $script:closeBtn.Location = New-Object System.Drawing.Point 392, 10
    $script:closeBtn.Add_Click({ Hide-BobTrayCard })
    $script:barCaption = New-Object System.Windows.Forms.Label
    $script:barCaption.AutoSize = $true
    $script:barCaption.Font = New-Object System.Drawing.Font 'Segoe UI', 8.5
    $script:barCaption.ForeColor = $muted
    $script:barCaption.Text = 'Weekly remaining  n/a'
    $script:barCaption.Location = New-Object System.Drawing.Point 14, 40
    $script:barCaption.Visible = $false
    $script:barPanel = New-Object System.Windows.Forms.Panel
    $script:barPanel.Location = New-Object System.Drawing.Point 14, 62
    $script:barPanel.Size = New-Object System.Drawing.Size 392, 10
    $script:barPanel.BackColor = $bg
    $script:barPanel.Visible = $false
    $script:jobsLabel = New-Object System.Windows.Forms.Label
    $script:jobsLabel.AutoSize = $true
    $script:jobsLabel.MaximumSize = New-Object System.Drawing.Size 392, 0
    $script:jobsLabel.Font = New-Object System.Drawing.Font 'Segoe UI', 9
    $script:jobsLabel.ForeColor = $fg
    $script:jobsLabel.Location = New-Object System.Drawing.Point 14, 62
    $script:jobsLabel.Text = ''
    $script:jobsLabel.Visible = $false
    $script:tileHost = New-Object System.Windows.Forms.Panel
    $script:tileHost.Location = New-Object System.Drawing.Point 14, 38
    $script:tileHost.Size = New-Object System.Drawing.Size 392, 10
    $script:tileHost.BackColor = $bg
    Enable-BobDoubleBuffer -Control $script:tileHost
    $script:alertLabel = New-Object System.Windows.Forms.Label
    $script:alertLabel.AutoSize = $true
    $script:alertLabel.Font = New-Object System.Drawing.Font 'Segoe UI', 8
    $script:alertLabel.ForeColor = $muted
    $script:alertLabel.Location = New-Object System.Drawing.Point 14, 86
    $script:alertLabel.Text = 'alert: none'
    $script:versionLabel = New-Object System.Windows.Forms.Label
    $script:versionLabel.AutoSize = $true
    $script:versionLabel.Font = New-Object System.Drawing.Font 'Segoe UI', 8
    $script:versionLabel.ForeColor = $muted
    $script:versionLabel.Text = (Get-BobTrayProductVersionLabel)
    $script:versionLabel.Location = New-Object System.Drawing.Point 300, 86
    $script:tip.Controls.Add($script:titleLabel)
    $script:tip.Controls.Add($script:closeBtn)
    $script:tip.Controls.Add($script:barCaption)
    $script:tip.Controls.Add($script:barPanel)
    $script:tip.Controls.Add($script:jobsLabel)
    $script:tip.Controls.Add($script:tileHost)
    $script:tip.Controls.Add($script:alertLabel)
    $script:tip.Controls.Add($script:versionLabel)
    $script:tip.Add_Shown({
            if (Test-BobTrayTipAlive -and $script:alertLabel) {
                Update-BobTrayVersionLabelLayout
                $script:tip.Height = [Math]::Max($script:alertLabel.Bottom, $(if ($script:versionLabel) { $script:versionLabel.Bottom } else { 0 })) + 16
            }
        })
}

Initialize-BobTrayTipForm

function Get-BobTrayScreenWorkingAreas {
    # FR #9178: all Screen.WorkingArea rects for TipOnScreenCheck / MenuBounds.
    $areas = @()
    try {
        foreach ($s in [System.Windows.Forms.Screen]::AllScreens) {
            $wa = $s.WorkingArea
            $areas += [pscustomobject]@{
                X      = [int]$wa.X
                Y      = [int]$wa.Y
                Width  = [int]$wa.Width
                Height = [int]$wa.Height
                Right  = [int]($wa.X + $wa.Width)
                Bottom = [int]($wa.Y + $wa.Height)
            }
        }
    }
    catch { }
    return $areas
}

function Write-BobTrayUiDiag {
    <#
      FR #9178: screens / cursor / iconRect / tip / menu bounds for off-screen diagnosis.
    #>
    param([string]$Site = 'UiDiag')
    try {
        $pt = [System.Windows.Forms.Cursor]::Position
        $screens = @()
        foreach ($a in @(Get-BobTrayScreenWorkingAreas)) {
            $screens += ('{0},{1} {2}x{3}' -f $a.X, $a.Y, $a.Width, $a.Height)
        }
        $icon = $script:iconRectCache
        $iconS = if ($icon) {
            ('{0},{1} {2}x{3}' -f [int]$icon.X, [int]$icon.Y, [int]$icon.Width, [int]$icon.Height)
        }
        else { 'null' }
        $tipS = 'none'
        try {
            if ($script:tip -and -not $script:tip.IsDisposed) {
                $hwnd = if ($script:tip.IsHandleCreated) { $script:tip.Handle } else { 0 }
                $tipS = ('hwnd={0} vis={1} loc={2},{3} size={4}x{5}' -f $hwnd, [bool]$script:tip.Visible, $script:tip.Left, $script:tip.Top, $script:tip.Width, $script:tip.Height)
            }
        }
        catch { $tipS = 'err' }
        $menuS = 'none'
        try {
            if ($menu) {
                $b = $menu.Bounds
                $menuS = ('vis={0} bounds={1},{2} {3}x{4}' -f [bool]$menu.Visible, $b.X, $b.Y, $b.Width, $b.Height)
            }
        }
        catch { $menuS = 'err' }
        Write-TrayLog ("UiDiag site=$Site cursor=$($pt.X),$($pt.Y) screens=[$($screens -join '; ')] iconRect=$iconS tip=$tipS menu=$menuS")
    }
    catch {
        Write-TrayLog ("UiDiag site=$Site error: " + $_.Exception.Message)
    }
}

function Test-BobTrayTipOnScreen {
    # FR #9178 TipOnScreenCheck: tip bounds must intersect some WorkingArea.
    param($TipForm = $script:tip)
    try {
        if (-not $TipForm -or $TipForm.IsDisposed) { return $false }
        $rect = [pscustomobject]@{
            X = [int]$TipForm.Left; Y = [int]$TipForm.Top
            Width = [int]$TipForm.Width; Height = [int]$TipForm.Height
        }
        if (Get-Command Test-BobTrayRectIntersectsAny -ErrorAction SilentlyContinue) {
            return [bool](Test-BobTrayRectIntersectsAny -Rect $rect -Areas (Get-BobTrayScreenWorkingAreas))
        }
        $pt = New-Object System.Drawing.Point ([int]$TipForm.Left), ([int]$TipForm.Top)
        $work = [System.Windows.Forms.Screen]::FromPoint($pt).WorkingArea
        return ($TipForm.Left -lt ($work.Right - 8) -and ($TipForm.Left + $TipForm.Width) -gt ($work.Left + 8) `
            -and $TipForm.Top -lt ($work.Bottom - 8) -and ($TipForm.Top + $TipForm.Height) -gt ($work.Top + 8))
    }
    catch { return $false }
}

function Move-BobTrayTipToCursor {
    # FR #9178 TipRelocateCursor when TipOnScreenCheck fails after ShowParkedAt.
    param([string]$Reason = 'TipRelocateCursor')
    try {
        if (-not (Test-BobTrayTipAlive)) { return $false }
        $pt = [System.Windows.Forms.Cursor]::Position
        $work = [System.Windows.Forms.Screen]::FromPoint($pt).WorkingArea
        $place = $null
        if (Get-Command Get-BobTrayCursorTipPlacement -ErrorAction SilentlyContinue) {
            $place = Get-BobTrayCursorTipPlacement -TipWidth $script:tip.Width -TipHeight $script:tip.Height `
                -Cursor $pt -WorkArea $work
        }
        else {
            $place = Get-BobTrayTipPlacement -TipWidth $script:tip.Width -TipHeight $script:tip.Height `
                -IconRect $null -Cursor $pt -WorkArea $work -AlreadyVisible $false
        }
        Write-TrayLog ("TipRelocateCursor reason=$Reason to=$($place.x),$($place.y) src=$($place.source)")
        [void]$script:tip.ShowParkedAt([int]$place.x, [int]$place.y)
        return $true
    }
    catch {
        Write-TrayLog ("TipRelocateCursor error: " + $_.Exception.Message)
        return $false
    }
}

function Show-BobTrayCard {
    param([string]$Reason = 'click')
    try {
        # Click / Status only. No hover events. Stay parked until X.
        if ($Reason -ne 'click') { return }
        # FR #9170: clear sticky when strip is not Visible (never StatusSkipped).
        if ($menu -and -not $menu.Visible) { $script:menuOpenSticky = $false }
        # FR #9163: tip ShowParkedAt TOPMOST must not run while the menu is open.
        try { [void](Clear-BobTrayMenuOpenIfHidden -Menu $script:bobTrayContextMenu) } catch { }
        if ($script:bobTrayMenuOpen) {
            Write-TrayLog 'tip skipped: menu open (FR #9163)'
            return
        }
        $script:cardClosed = $false
        if (-not (Test-BobTrayTipAlive)) {
            Initialize-BobTrayTipForm
            Write-TrayLog 'tip recreated after dispose'
        }
        if (Test-BobTrayTipVisible) { return }
        Clear-BobNativeTip
        try { $script:iconRectCache = Get-BobNotifyIconRect $notify } catch { }
        # Paint from the last poll. Do not Get-BobTrayHover here: peer DNS/UNC
        # would freeze the UI and the native "P+ idle" tip would win.
        $bottom = 110
        if ($script:jobsLabel) { $bottom = $script:jobsLabel.Bottom }
        if ($script:tileHost) { $bottom = $script:tileHost.Bottom }
        if ($script:alertLabel) { $bottom = $script:alertLabel.Bottom }
        Update-BobTrayVersionLabelLayout
        if ($script:versionLabel -and $script:versionLabel.Bottom -gt $bottom) { $bottom = $script:versionLabel.Bottom }
        $script:tip.Height = [Math]::Max(110, $bottom + 16)
        # Park once on click. Stay in that place until X. No hideTip.
        if (-not (Test-BobTrayTipVisible)) {
            $pt = [System.Windows.Forms.Cursor]::Position
            $work = [System.Windows.Forms.Screen]::FromPoint($pt).WorkingArea
            # FR #9178: still gather ScreenAreas for TipOnScreenCheck / UiDiag.
            $screenAreas = @(Get-BobTrayScreenWorkingAreas)
            # FR #9186: always cursor-forced tip (iconRect empty-Left was still src=icon / irBad false).
            $iconForDiag = $script:iconRectCache
            $irBad = $true
            if ($null -ne $iconForDiag -and (Get-Command Test-BobTrayIconRectUsable -ErrorAction SilentlyContinue)) {
                $irBad = -not [bool](Test-BobTrayIconRectUsable $iconForDiag)
            }
            elseif ($null -ne $iconForDiag -and (Get-Command ConvertTo-BobTrayRect -ErrorAction SilentlyContinue)) {
                $irBad = ($null -eq (ConvertTo-BobTrayRect $iconForDiag))
            }
            $place = $null
            if (Get-Command Get-BobTrayCursorTipPlacement -ErrorAction SilentlyContinue) {
                $place = Get-BobTrayCursorTipPlacement -TipWidth $script:tip.Width -TipHeight $script:tip.Height `
                    -Cursor $pt -WorkArea $work
            }
            else {
                # IconRect $null + ScreenAreas kept for FR #9178 wiring pin when cursor helper missing.
                $place = Get-BobTrayTipPlacement -TipWidth $script:tip.Width -TipHeight $script:tip.Height `
                    -IconRect $null -Cursor $pt -WorkArea $work -AlreadyVisible $false `
                    -ScreenAreas $screenAreas
            }
            if ($place.source -eq 'cursor') { $place = [pscustomobject]@{ x = $place.x; y = $place.y; source = 'cursor-forced'; moved = $place.moved } }
            $iconS = if ($iconForDiag) {
                ('{0},{1} w={2} h={3}' -f $iconForDiag.X, $iconForDiag.Y, $iconForDiag.Width, $iconForDiag.Height)
            } else { 'null' }
            Write-TrayLog ("TipPlace src=$($place.source) xy=$($place.x),$($place.y) tip=$($script:tip.Width)x$($script:tip.Height) irBad=$irBad iconRect=$iconS ScreenAreas=$($screenAreas.Count)")
            $script:tip.Location = New-Object System.Drawing.Point ([int]$place.x), ([int]$place.y)
            $shown = $false
            try {
                $shown = [bool]$script:tip.ShowParkedAt([int]$place.x, [int]$place.y)
            }
            catch {
                Write-TrayLog ("tip ShowParkedAt error reason=${Reason}: " + $_.Exception.Message)
                if ($_.Exception.Message -match 'disposed') {
                    try { if ($script:tip) { $script:tip.Dispose() } } catch { }
                    $script:tip = $null
                    if (-not $script:tipRecreating) {
                        $script:tipRecreating = $true
                        try { Show-BobTrayCard -Reason 'click' }
                        finally { $script:tipRecreating = $false }
                    }
                    return
                }
            }
            # FR #9178 TipOnScreenCheck / TipRelocateCursor after show.
            if ((Test-BobTrayTipVisible) -and -not (Test-BobTrayTipOnScreen)) {
                Write-TrayLog 'TipOnScreenCheck fail; TipRelocateCursor'
                [void](Move-BobTrayTipToCursor -Reason 'TipOnScreenCheck')
            }
            # Do not call Form.Show() after ShowParkedAt - that is a second dialog.
            if (-not (Test-BobTrayTipVisible)) {
                $handle = $false
                $loc = '?'
                try {
                    $handle = $script:tip.IsHandleCreated
                    $loc = "$($script:tip.Left),$($script:tip.Top)"
                }
                catch { }
                Write-TrayLog ("tip show fail reason=$Reason visible=false handle=$handle loc=$loc src=$($place.source) parked=$shown")
            }
            else {
                Write-TrayLog ("tip show ok reason=$Reason src=$($place.source) loc=$($script:tip.Left),$($script:tip.Top) size=$($script:tip.Width)x$($script:tip.Height)")
            }
            try { Write-BobTrayUiDiag -Site 'after-tip-show' } catch { }
        }
    }
    catch {
        Write-TrayLog ("tip show error reason=${Reason}: " + $_.Exception.Message)
        if ($_.Exception.Message -match 'disposed') {
            try { if ($script:tip) { $script:tip.Dispose() } } catch { }
            $script:tip = $null
        }
    }
}

function Get-BobTrayWorkerAgentChoices {
    <#
      Workers submenu rows from bob-worker.exe --list-agents.
      FR #9262 / BOB-TRAY-UI-02: no Automatic/auto row; Grok/Cursor/OpenCode Free|Paid (FR #9588).
      Explicit rows come only from that JSON.
      An older exe with no --list-agents does not get a guessed OpenCode launch.
      The child is killed at 8s. read_fuel can otherwise block for 90s.
    #>
    param([string]$InstallRoot = $RepoRoot, [switch]$Refresh)
    $fallbackReason = 'this bob-worker.exe has no --list-agents; rebuild to choose an agent'
    $missingReason = 'bob-worker.exe not found'
    # FR #6301: start entries carry no fuel/quota prose (empty reason).
    $unknownReason = ''
    $fallback = @(
        [ordered]@{ id = 'grok'; label = 'Grok'; available = $false; installed = $false; reason = $fallbackReason; fuel_state = 'known' }
        [ordered]@{ id = 'cursor'; label = 'Cursor'; available = $false; installed = $false; reason = $fallbackReason; fuel_state = 'known' }
        [ordered]@{ id = 'opencode'; label = 'Open Code'; available = $false; installed = $false; reason = $fallbackReason; fuel_state = 'known' }
    )
    $missing = @(
        [ordered]@{ id = 'grok'; label = 'Grok'; available = $false; installed = $false; reason = $missingReason; fuel_state = 'known' }
        [ordered]@{ id = 'cursor'; label = 'Cursor'; available = $false; installed = $false; reason = $missingReason; fuel_state = 'known' }
        [ordered]@{ id = 'opencode'; label = 'Open Code'; available = $false; installed = $false; reason = $missingReason; fuel_state = 'known' }
    )
    $unknown = @(
        [ordered]@{ id = 'grok'; label = 'Grok'; available = $true; installed = $true; reason = $unknownReason; fuel_state = 'unknown' }
        [ordered]@{ id = 'cursor'; label = 'Cursor'; available = $true; installed = $true; reason = $unknownReason; fuel_state = 'unknown' }
        [ordered]@{ id = 'opencode'; label = 'Open Code'; available = $true; installed = $true; reason = $unknownReason; fuel_state = 'unknown' }
    )
    $exe = Join-Path $InstallRoot 'worker\bob-worker.exe'
    if (-not (Test-Path -LiteralPath $exe)) {
        if ($Refresh) { return $null }
        return $missing
    }
    $outFile = Join-Path $env:TEMP ('bob-list-agents-' + [guid]::NewGuid().ToString('n') + '.txt')
    $errFile = $outFile + '.err'
    $p = $null
    try {
        # File redirect, then WaitForExit. The call operator would block the runspace for the whole fuel read.
        $argList = @('--list-agents', '--install-root', ('"{0}"' -f $InstallRoot))
        if ($Refresh) { $argList += '--refresh-fuel' }
        $waitMs = 30000
        if ($Refresh) { $waitMs = 60000 }
        $p = Start-Process -FilePath $exe -ArgumentList $argList -PassThru -WindowStyle Hidden -RedirectStandardOutput $outFile -RedirectStandardError $errFile
        if (-not $p.WaitForExit($waitMs)) {
            try { $p.Kill() } catch { }
            # A refresh that dies keeps the list already shown. The timeout stub list
            # marks every agent installed and clickable, which would hide a real miss.
            if ($Refresh) { return $null }
            return $unknown
        }
        $raw = ''
        if (Test-Path -LiteralPath $outFile) { $raw = [string](Get-Content -LiteralPath $outFile -Raw -ErrorAction SilentlyContinue) }
        $errText = ''
        if (Test-Path -LiteralPath $errFile) { $errText = [string](Get-Content -LiteralPath $errFile -Raw -ErrorAction SilentlyContinue) }
        $exitCode = 0
        try { $exitCode = [int]$p.ExitCode } catch { $exitCode = 0 }
        if ($exitCode -eq 2 -and ($errText -match 'unrecognized arguments') -and ($errText -match '--list-agents')) {
            if ($Refresh) { return $null }
            return $fallback
        }
        $line = ($raw -split "`r?`n" | Where-Object { $_.Trim().StartsWith('{') } | Select-Object -Last 1)
        if (-not $line) { if ($Refresh) { return $null }; return $unknown }
        $obj = $line | ConvertFrom-Json
        if (-not $obj.agents) { if ($Refresh) { return $null }; return $unknown }
        if (-not $Refresh -and $obj.refresh) {
            # MRB #6231: a killed refresh returns $null. A synthetic all-unknown
            # list would mark missing and exhausted agents clickable. Keep the
            # first lookup unless the refresh returned a real reading.
            $again = @(Get-BobTrayWorkerAgentChoices -InstallRoot $InstallRoot -Refresh | Where-Object { $_ -and $_.id })
            # FR #6301: unknown-fuel stub rows use fuel_state=unknown + empty reason.
            # A real reading sets fuel_state=known (even when reason is empty).
            $nonAuto = @($again | Where-Object { [string]$_.id -ne 'auto' })
            $unknownFuel = @($nonAuto | Where-Object {
                    $fs = [string]$_.fuel_state
                    $rs = [string]$_.reason
                    ($fs -eq 'unknown') -or ($rs -like 'fuel unknown (not exhausted)*')
                }).Count
            $refreshUnknown = (
                $again.Count -eq 0 -or
                ($nonAuto.Count -ge 3 -and $unknownFuel -ge 3)
            )
            if (-not $refreshUnknown) {
                # FR #9262: never surface Automatic/auto in Workers menu rows.
                return @($again | Where-Object { [string]$_.id -ne 'auto' })
            }
        }
        # FR #9262 / BOB-TRAY-UI-02: list-agents may still emit auto for engine fill; menu omits it.
        return @($obj.agents | Where-Object { [string]$_.id -ne 'auto' })
    }
    catch {
        # Malformed JSON or a Start-Process throw on refresh must not replace
        # the first list with the disabled rebuild rows. Timeout already returns $null.
        if ($Refresh) { return $null }
        return $unknown
    }
    finally {
        if ($p) { try { $p.Dispose() } catch { } }
        Remove-Item -LiteralPath $outFile, $errFile -Force -ErrorAction SilentlyContinue
    }
}


function Resolve-BobTrayWeightsAgentRow {
    # FR #9586: live GET /bob/v1/models first; BOB_MODELS_CATALOG / -CatalogPath fixture fallback only.
    param(
        [Parameter(Mandatory)][string]$AgentName,
        [string]$CatalogPath
    )
    $want = ([string]$AgentName).Trim()
    if (-not $want) { return $null }
    $fixture = $CatalogPath
    if ([string]::IsNullOrWhiteSpace($fixture)) {
        $fixture = [Environment]::GetEnvironmentVariable('BOB_MODELS_CATALOG')
    }
    if (Get-Command Get-BobModelsWebhookAgentRow -ErrorAction SilentlyContinue) {
        try {
            $live = Get-BobModelsWebhookAgentRow -AgentId $want
            if ($live) { return $live }
        } catch { }
        if (-not [string]::IsNullOrWhiteSpace($fixture) -and (Test-Path -LiteralPath $fixture)) {
            try {
                $fromFile = Get-BobModelsWebhookAgentRow -AgentId $want -FixturePath $fixture
                if ($fromFile) { return $fromFile }
            } catch { }
        }
    }
    # Offline / no BobBridge export: read catalog file directly (fixture tests).
    if ([string]::IsNullOrWhiteSpace($fixture) -or -not (Test-Path -LiteralPath $fixture)) { return $null }
    try { $doc = Get-Content -Raw -LiteralPath $fixture | ConvertFrom-Json } catch { return $null }
    $wantLc = $want.ToLowerInvariant()
    foreach ($row in @($doc.agents)) {
        if (-not $row) { continue }
        $id = ''
        if ($row.PSObject.Properties.Name -contains 'agent') { $id = [string]$row.agent }
        elseif ($row.PSObject.Properties.Name -contains 'id') { $id = [string]$row.id }
        elseif ($row.PSObject.Properties.Name -contains 'name') { $id = [string]$row.name }
        if ($id.Trim().ToLowerInvariant() -eq $wantLc) { return $row }
    }
    return $null
}

function Get-BobTrayWeightsLaunchField {
    # FR #9586: model|context|effort from Weights row (live GET + catalog fallback).
    param(
        [Parameter(Mandatory)][string]$AgentName,
        [Parameter(Mandatory)][string]$Field,
        [string]$CatalogPath
    )
    $row = Resolve-BobTrayWeightsAgentRow -AgentName $AgentName -CatalogPath $CatalogPath
    if (-not $row) { return '' }
    $name = ([string]$Field).Trim().ToLowerInvariant()
    if (-not $name) { return '' }
    try {
        if ($row.PSObject.Properties.Name -contains $name) {
            return ([string]$row.$name).Trim()
        }
    } catch { }
    return ''
}

function Get-BobTrayGrokWebhookModel {
    # FR #8725 / BOB-17 + FR #9586: Grok model from Weights (live GET, catalog fallback).
    param([string]$CatalogPath)
    return (Get-BobTrayWeightsLaunchField -AgentName 'Grok' -Field 'model' -CatalogPath $CatalogPath)
}

function Get-BobTrayOpencodeWebhookModel {
    # FR #8732 / BOB-30 + FR #9586: named Opencode row model from Weights (live GET, catalog fallback).
    param([string]$CatalogPath, [string]$AgentName)
    if ([string]::IsNullOrWhiteSpace($AgentName)) { return '' }
    return (Get-BobTrayWeightsLaunchField -AgentName $AgentName -Field 'model' -CatalogPath $CatalogPath)
}

function Update-BobTrayWorkerAgentsMenu {
    param($MenuItem, $Rows)
    if (-not $MenuItem) { return }
    if ($null -eq $Rows) { $Rows = @(Get-BobTrayWorkerAgentChoices) }
    $MenuItem.DropDownItems.Clear()
    foreach ($row in @($Rows)) {
        $id = [string]$row.id
        # FR #9262 / BOB-TRAY-UI-02: skip Automatic/auto even if list-agents still emits it.
        if ($id -eq 'auto') { continue }
        $label = [string]$row.label
        $reason = [string]$row.reason
        $text = if ($reason) { '{0} - {1}' -f $label, $reason } else { $label }
        $available = $false
        try { $available = [bool]$row.available } catch { $available = $false }
        # FR #9588: OpenCode Free / OpenCode Paid are top-level Workers siblings (was FR #9263 submenu).
        if ($id -eq 'opencode') {
            # FR #8728 / BOB-31 + FR #9267: install assets\ then bob\tray\assets\.
            $ocIcon = Join-Path $RepoRoot 'assets\opencode-favicon.ico'
            if (-not (Test-Path -LiteralPath $ocIcon)) {
                $ocIcon = Join-Path $RepoRoot 'bob\tray\assets\opencode-favicon.ico'
            }
            Write-TrayLog ('Workers Open Code: favicon ' + $ocIcon)
            foreach ($slot in @('free', 'paid')) {
                $slotLabel = if ($slot -eq 'free') { 'OpenCode Free' } else { 'OpenCode Paid' }
                $child = New-Object System.Windows.Forms.ToolStripMenuItem $slotLabel
                $child.Tag = ('opencode|{0}' -f $slot)
                $child.Enabled = $available
                if (Test-Path -LiteralPath $ocIcon) {
                    try { $child.Image = (New-Object System.Drawing.Icon($ocIcon)).ToBitmap() }
                    catch { Write-TrayLog ('Workers Open Code favicon failed: ' + $_.Exception.Message) }
                } else {
                    Write-TrayLog ('menu-icon MISSING file=opencode-favicon.ico path=' + $ocIcon)
                }
                $child.Add_Click({
                        param($sender, $e)
                        $picked = ''
                        if ($sender) { $picked = [string]$sender.Tag }
                        if ($picked -notlike 'opencode|*') { return }
                        # Parse slot from Tag (avoid foreach closure on $slot / $Matches).
                        $ocSlot = if ($picked.EndsWith('|paid')) { 'paid' } else { 'free' }
                        if (Test-BobTrayOpenCodePaidExhausted -InstallRoot $RepoRoot) {
                            Show-BobTrayOpenCodePaidExhaustedDialog
                            return
                        }
                        # FR #9586: Weights SoT is live GET /bob/v1/models (catalog = fixture fallback).
                        $catalog = [Environment]::GetEnvironmentVariable('BOB_MODELS_CATALOG')
                        $rowAgent = if ($ocSlot -eq 'free') { 'Opencode-Free' } else { 'Opencode' }
                        $webhook = Get-BobTrayWeightsLaunchField -AgentName $rowAgent -Field 'model' -CatalogPath $catalog
                        $ocContext = Get-BobTrayWeightsLaunchField -AgentName $rowAgent -Field 'context' -CatalogPath $catalog
                        $ocEffort = Get-BobTrayWeightsLaunchField -AgentName $rowAgent -Field 'effort' -CatalogPath $catalog
                        $ocModel = if ($ocSlot -eq 'paid') { 'opencode-go/deepseek-v4-pro' } else { 'opencode/deepseek-v4.1-flash-free' }
                        if (-not [string]::IsNullOrWhiteSpace($webhook)) { $ocModel = $webhook }
                        Write-TrayLog ('workers-opencode slot=' + $ocSlot)
                        Write-TrayLog ('Workers Open Code: webhook model ' + $ocModel + ' context=' + $ocContext + ' effort=' + $ocEffort + ' agent ' + $rowAgent + ' source=models-webhook')
                        Write-TrayLog ('workers-opencode model=' + $ocModel)
                        Write-TrayLog 'Workers Open Code: opencode CLI start'
                        Start-BobTrayWorkerExe -Mode 'agent' -Agent 'opencode' -Model $ocModel -Context $ocContext -Effort $ocEffort -Trigger 'workers-opencode'
                    })
                [void]$MenuItem.DropDownItems.Add($child)
            }
            Write-TrayLog 'Workers Open Code: top-level Free|Paid (FR #9588)'
            continue
        }
        $item = New-Object System.Windows.Forms.ToolStripMenuItem $text
        $item.Tag = $id
        if ($id -eq 'grok') {
            # FR #8723 / BOB-19 + FR #9267: install assets\ then bob\tray\assets\.
            $grokIcon = Join-Path $RepoRoot 'assets\grok-favicon.ico'
            if (-not (Test-Path -LiteralPath $grokIcon)) {
                $grokIcon = Join-Path $RepoRoot 'bob\tray\assets\grok-favicon.ico'
            }
            Write-TrayLog ('Workers Grok: favicon ' + $grokIcon)
            if (Test-Path -LiteralPath $grokIcon) {
                try { $item.Image = (New-Object System.Drawing.Icon($grokIcon)).ToBitmap() }
                catch { Write-TrayLog ('Workers Grok favicon failed: ' + $_.Exception.Message) }
            } else {
                Write-TrayLog ('menu-icon MISSING file=grok-favicon.ico path=' + $grokIcon)
            }
        }
        $available = $false
        try { $available = [bool]$row.available } catch { $available = $false }
        $item.Enabled = $available
        # FR #8717 / BOB-24: Workers > Cursor shows the cursor.com favicon.
        if ($id -eq 'cursor') {
            $fav = Join-Path $PSScriptRoot '..\assets\menu-favicons\cursor.com.ico'
            $favOk = '0'
            if (Test-Path -LiteralPath $fav) {
                try {
                    $favIcon = New-Object System.Drawing.Icon $fav
                    $item.Image = $favIcon.ToBitmap()
                    $favIcon.Dispose()
                    $favOk = '1'
                } catch { $favOk = '0' }
            }
            Write-TrayLog ("worker-favicon id=cursor path={0} ok={1}" -f $fav, $favOk)
        }
        # Sender is the clicked item. An empty tag must not start Automatic.
        $item.Add_Click({
                param($sender, $e)
                $picked = ''
                if ($sender) { $picked = [string]$sender.Tag }
                if (-not $picked) {
                    Write-TrayLog 'agents menu click missing tag; not starting'
                    return
                }
                if ($picked -eq 'auto') {
                    Start-BobTrayWorkerExe -Mode 'agent' -Agent '' -Trigger 'menu'
                }
                elseif ($picked -eq 'grok') {
                    # FR #8726 / BOB-18: empty local Grok fuel shows a dialog and does not start.
                    $fuelPath = $env:BOB_GROK_FUEL_FILE
                    if (-not $fuelPath) { $fuelPath = Join-Path $RepoRoot 'run\grok-fuel.json' }
                    if (Test-Path -LiteralPath $fuelPath) {
                        $doc = Get-Content -LiteralPath $fuelPath -Raw
                        if ($doc -match '"remaining_pct"\s*:\s*(-?\d+)' -and [int]$Matches[1] -le 0) {
                            Write-TrayLog 'workers-grok dialog-quit reason=no-tokens'
                            try {
                                [void][System.Windows.Forms.MessageBox]::Show(
                                    'No tokens on this box. Grok will quit.',
                                    'Bobiverse - Grok',
                                    [System.Windows.Forms.MessageBoxButtons]::OK,
                                    [System.Windows.Forms.MessageBoxIcon]::Warning)
                            } catch { }
                            return
                        }
                    }
                    # FR #8727 / BOB-16: Workers > Grok starts the Grok CLI seat.
                    Write-TrayLog 'Workers Grok: grok CLI start'
                    # FR #8725 / BOB-17 + FR #9586: live GET /bob/v1/models Weights row.
                    $catalog = [Environment]::GetEnvironmentVariable('BOB_MODELS_CATALOG')
                    $model = Get-BobTrayWeightsLaunchField -AgentName 'Grok' -Field 'model' -CatalogPath $catalog
                    $context = Get-BobTrayWeightsLaunchField -AgentName 'Grok' -Field 'context' -CatalogPath $catalog
                    $effort = Get-BobTrayWeightsLaunchField -AgentName 'Grok' -Field 'effort' -CatalogPath $catalog
                    Write-TrayLog ('Workers Grok: webhook model ' + $model + ' context=' + $context + ' effort=' + $effort + ' source=models-webhook')
                    if ($context) { Write-TrayLog ('workers-grok context-not-passed unsupported-by-cli context=' + $context) }
                    if ([string]::IsNullOrWhiteSpace($model)) {
                        Write-TrayLog 'workers-grok refuse reason=weights-model-missing'
                        try {
                            [void][System.Windows.Forms.MessageBox]::Show(
                                'Weights has no Grok model (GET /bob/v1/models). Save Weights, then try again.',
                                'Bobiverse',
                                [System.Windows.Forms.MessageBoxButtons]::OK,
                                [System.Windows.Forms.MessageBoxIcon]::Warning)
                        } catch { }
                        return
                    }
                    Start-BobTrayWorkerExe -Mode 'agent' -Agent 'grok' -Trigger 'workers-grok' -Model $model -Context $context -Effort $effort
                }
                elseif ($picked -match '^opencode\|(free|paid)$') {
                    $ocSlot = $Matches[1]
                    if ($ocSlot -eq 'paid') { Write-TrayLog 'workers-opencode slot=paid' }
                    else { Write-TrayLog 'workers-opencode slot=free' }
                    $catalog = [Environment]::GetEnvironmentVariable('BOB_MODELS_CATALOG')
                    $rowAgent = if ($ocSlot -eq 'free') { 'Opencode-Free' } else { 'Opencode' }
                    $ocModel = Get-BobTrayWeightsLaunchField -AgentName $rowAgent -Field 'model' -CatalogPath $catalog
                    $ocContext = Get-BobTrayWeightsLaunchField -AgentName $rowAgent -Field 'context' -CatalogPath $catalog
                    $ocEffort = Get-BobTrayWeightsLaunchField -AgentName $rowAgent -Field 'effort' -CatalogPath $catalog
                    Write-TrayLog ('Workers Open Code: webhook model ' + $ocModel + ' context=' + $ocContext + ' effort=' + $ocEffort + ' agent ' + $rowAgent + ' source=models-webhook')
                    if ([string]::IsNullOrWhiteSpace($ocModel)) {
                        Write-TrayLog 'workers-opencode refuse reason=weights-model-missing'
                        return
                    }
                    Write-TrayLog ('workers-opencode model=' + $ocModel)
                    Write-TrayLog 'Workers Open Code: opencode CLI start'
                    Start-BobTrayWorkerExe -Mode 'agent' -Agent 'opencode' -Model $ocModel -Context $ocContext -Effort $ocEffort -Trigger 'workers-opencode'
                }
                elseif ($picked -eq 'cursor') {
                    # FR #9586: Cursor Weights row from live GET /bob/v1/models.
                    $catalog = [Environment]::GetEnvironmentVariable('BOB_MODELS_CATALOG')
                    $curModel = Get-BobTrayWeightsLaunchField -AgentName 'Cursor' -Field 'model' -CatalogPath $catalog
                    $curContext = Get-BobTrayWeightsLaunchField -AgentName 'Cursor' -Field 'context' -CatalogPath $catalog
                    $curEffort = Get-BobTrayWeightsLaunchField -AgentName 'Cursor' -Field 'effort' -CatalogPath $catalog
                    Write-TrayLog ('Workers Cursor: webhook model ' + $curModel + ' context=' + $curContext + ' effort=' + $curEffort + ' source=models-webhook')
                    Start-BobTrayWorkerExe -Mode 'agent' -Agent 'cursor' -Model $curModel -Context $curContext -Effort $curEffort -Trigger 'menu'
                }
                else {
                    Start-BobTrayWorkerExe -Mode 'agent' -Agent $picked -Trigger 'menu'
                }
            })
        [void]$MenuItem.DropDownItems.Add($item)
    }
}

function Start-BobTrayWorkerAgentsRefresh {
    param($MenuItem)
    # One probe at a time, off the WinForms thread. The click handler stays on the UI thread.
    if ($script:bobTrayAgentsBusy) { return }
    $script:bobTrayAgentsBusy = $true
    $rootCopy = [string]$RepoRoot
    $rs = [runspacefactory]::CreateRunspace()
    $rs.Open()
    $ps = [powershell]::Create()
    $ps.Runspace = $rs
    $def = ${function:Get-BobTrayWorkerAgentChoices}.ToString()
    [void]$ps.AddScript({
            param($InstallRoot, $Definition)
            Set-Item -Path function:Get-BobTrayWorkerAgentChoices -Value ([scriptblock]::Create($Definition))
            return @(Get-BobTrayWorkerAgentChoices -InstallRoot $InstallRoot)
        }).AddArgument($rootCopy).AddArgument($def)
    $handle = $ps.BeginInvoke()
    $timer = New-Object System.Windows.Forms.Timer
    $timer.Interval = 250
    $script:bobTrayAgentsProbe = [pscustomobject]@{
        Ps = $ps; Rs = $rs; Handle = $handle; Timer = $timer; Menu = $MenuItem
    }
    $timer.Add_Tick({
            $probe = $script:bobTrayAgentsProbe
            if (-not $probe -or -not $probe.Handle.IsCompleted) { return }
            $probe.Timer.Stop()
            $rows = $null
            try { $rows = @($probe.Ps.EndInvoke($probe.Handle)) } catch { $rows = $null }
            try { $probe.Ps.Dispose() } catch { }
            try { $probe.Rs.Close(); $probe.Rs.Dispose() } catch { }
            $script:bobTrayAgentsBusy = $false
            $script:bobTrayAgentsProbe = $null
            if ($rows) { Update-BobTrayWorkerAgentsMenu $probe.Menu $rows }
        })
    $timer.Start()
}

$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = $iconIdle
$notify.Visible = $false
$notify.Text = ''
$menu = New-Object System.Windows.Forms.ContextMenuStrip
$miStatus = $menu.Items.Add('Status')
$miStatus.Font = New-Object System.Drawing.Font($miStatus.Font, [System.Drawing.FontStyle]::Bold)   # t795u: bold = the default item
# FR #8713 / BOB-06: Agents{Plan,Priority,Jeeves}; Workers hold CLI starts (was Agents seed).
$miAgents = New-Object System.Windows.Forms.ToolStripMenuItem('Agents')
[void]$menu.Items.Add($miAgents)
$miPlan = New-Object System.Windows.Forms.ToolStripMenuItem('Plan')
# FR #8689 / #9267 / #9587: Plan GANTT at menu build (16x16); loud MISSING.
$planGantt = Join-Path $RepoRoot 'assets\plan-gantt.ico'
if (-not (Test-Path -LiteralPath $planGantt)) {
    $planGantt = Join-Path $RepoRoot 'bob\tray\assets\plan-gantt.ico'
}
Write-TrayLog ('Plan: GANTT icon ' + $planGantt)
if (Test-Path -LiteralPath $planGantt) {
    try {
        # PNG-in-ICO (plan-v1.0.7). Icon.ToBitmap paints garbage; decode the PNG frame.
        $planBytes = [IO.File]::ReadAllBytes($planGantt)
        $planPng = $null
        if ($planBytes.Length -ge 22 -and $planBytes[2] -eq 1) {
            $planCount = [BitConverter]::ToUInt16($planBytes, 4)
            $best = -1; $bestScore = [int]::MaxValue
            for ($i = 0; $i -lt $planCount; $i++) {
                $entry = 6 + ($i * 16)
                $w = $planBytes[$entry]; if ($w -eq 0) { $w = 256 }
                $score = $(if ($w -ge 16) { $w - 16 } else { 1000 + (16 - $w) })
                if ($score -lt $bestScore) { $bestScore = $score; $best = $i }
            }
            if ($best -ge 0) {
                $entry = 6 + ($best * 16)
                $len = [BitConverter]::ToInt32($planBytes, $entry + 8)
                $off = [BitConverter]::ToInt32($planBytes, $entry + 12)
                if ($len -gt 8 -and ($off + $len) -le $planBytes.Length -and $planBytes[$off] -eq 0x89 -and $planBytes[$off+1] -eq 0x50) {
                    $ms = New-Object IO.MemoryStream(,$planBytes[$off..($off+$len-1)])
                    $src = [System.Drawing.Image]::FromStream($ms)
                    $planPng = New-Object System.Drawing.Bitmap 16, 16
                    $g = [System.Drawing.Graphics]::FromImage($planPng)
                    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                    $g.Clear([System.Drawing.Color]::Transparent)
                    $g.DrawImage($src, 0, 0, 16, 16)
                    $g.Dispose(); $src.Dispose(); $ms.Dispose()
                }
            }
        }
        if ($planPng) { $miPlan.Image = $planPng }
        else {
            $planIcon = New-Object System.Drawing.Icon $planGantt, 16, 16
            $miPlan.Image = $planIcon.ToBitmap()
            $planIcon.Dispose()
        }
    } catch {
        Write-TrayLog ('Plan GANTT icon failed: ' + $_.Exception.Message)
        Write-TrayLog ('menu-icon MISSING file=plan-gantt.ico path=' + $planGantt)
    }
} else {
    Write-TrayLog ('menu-icon MISSING file=plan-gantt.ico path=' + $planGantt)
}
$miPriority = New-Object System.Windows.Forms.ToolStripMenuItem('Priority')
# FR #9269 / BOB-TRAY-UI-08 + BOB-54 + FR #9267: vendor\priority then assets\priority.ico.
$priorityIco = Join-Path $RepoRoot 'vendor\priority\priority.ico'
if (-not (Test-Path -LiteralPath $priorityIco)) {
    $priorityIco = Join-Path $RepoRoot 'assets\priority.ico'
}
if (-not (Test-Path -LiteralPath $priorityIco)) {
    $priorityIco = Join-Path $RepoRoot 'bob\tray\assets\priority.ico'
}
if (Test-Path -LiteralPath $priorityIco) {
    try {
        $priorityIcon = New-Object System.Drawing.Icon $priorityIco, 16, 16
        $miPriority.Image = $priorityIcon.ToBitmap()
        $priorityIcon.Dispose()
        Write-TrayLog ('priority-icon path=' + $priorityIco)
    }
    catch {
        Write-TrayLog ('priority-icon failed: ' + $_.Exception.Message)
    }
} else {
    Write-TrayLog ('menu-icon MISSING file=priority.ico path=' + $priorityIco)
}
$miJeeves = New-Object System.Windows.Forms.ToolStripMenuItem('Jeeves')
# FR #9270 / #9587: butler helper may live beside Watch, under tools\, or bob\tray\tools\.
$butlerHelperCandidates = @(
    (Join-Path $PSScriptRoot 'BobTrayJeevesButler.ps1'),
    (Join-Path $RepoRoot 'tools\BobTrayJeevesButler.ps1'),
    (Join-Path $RepoRoot 'bob\tray\tools\BobTrayJeevesButler.ps1')
)
foreach ($butlerHelper in $butlerHelperCandidates) {
    if (Test-Path -LiteralPath $butlerHelper) { . $butlerHelper; break }
}
$butler = $null
if (Get-Command Resolve-BobTrayJeevesButlerIcon -ErrorAction SilentlyContinue) {
    $butler = Resolve-BobTrayJeevesButlerIcon -RepoRoot $RepoRoot
}
if ($butler -and (Test-Path -LiteralPath $butler)) {
    try {
        $ico = New-Object System.Drawing.Icon $butler, 16, 16
        $miJeeves.Image = $ico.ToBitmap()
        $ico.Dispose()
        Write-TrayLog ('jeeves-icon path={0} source=https://bob.ntsa.uk/jeeves/assets/jeeves-butler.ico' -f $butler)
        Write-TrayLog ('menu-icon file=jeeves-butler.ico path=' + $butler + ' ok=1')
    } catch {
        Write-TrayLog ('jeeves-icon failed: ' + $_.Exception.Message)
        Write-TrayLog ('menu-icon MISSING file=jeeves-butler.ico path=' + $butler)
    }
} else {
    Write-TrayLog ('menu-icon MISSING file=jeeves-butler.ico path=' + [string]$butler)
}
[void]$miAgents.DropDownItems.Add($miPlan)
[void]$miAgents.DropDownItems.Add($miPriority)
[void]$miAgents.DropDownItems.Add($miJeeves)
$miWorkers = New-Object System.Windows.Forms.ToolStripMenuItem('Workers')
[void]$menu.Items.Add($miWorkers)
# Do not call --list-agents here. Engine mode never shows this menu; a fuel read can take 90s.
# FR #9262 / BOB-TRAY-UI-02: Workers seed has no Automatic/auto row.
Update-BobTrayWorkerAgentsMenu $miWorkers @(
    [ordered]@{ id = 'grok'; label = 'Grok'; available = $true; installed = $true; reason = '' }
    [ordered]@{ id = 'cursor'; label = 'Cursor'; available = $true; installed = $true; reason = '' }
    [ordered]@{ id = 'opencode'; label = 'Open Code'; available = $true; installed = $true; reason = '' }
)
$miWorkers.Add_DropDownOpening({
        if (Get-Command Test-BobTrayEngineMode -ErrorAction SilentlyContinue) {
            if (Test-BobTrayEngineMode) { return }
        }
        Start-BobTrayWorkerAgentsRefresh $miWorkers
    })
$miWeights = $menu.Items.Add('Weights')
$miAbout = $menu.Items.Add('About')
# FR #9261 / BOB-TRAY-UI-01: no top-level Open log (About Show logs opens the tray log).
[void]$menu.Items.Add('-')
# FR #8706 / BOB-07 (operator 2026-11-24): Exit > Restart / Reload Engine / --- / Exit (TipForm).
$miExitMenu = New-Object System.Windows.Forms.ToolStripMenuItem('Exit')
[void]$menu.Items.Add($miExitMenu)
$miRestart = New-Object System.Windows.Forms.ToolStripMenuItem('Restart')
$miReloadEngine = New-Object System.Windows.Forms.ToolStripMenuItem('Reload Engine')
$miExit = New-Object System.Windows.Forms.ToolStripMenuItem('Exit')
[void]$miExitMenu.DropDownItems.Add($miRestart)
[void]$miExitMenu.DropDownItems.Add($miReloadEngine)
[void]$miExitMenu.DropDownItems.Add('-')
[void]$miExitMenu.DropDownItems.Add($miExit)
$notify.ContextMenuStrip = $menu

# FR #9170: timestamp arm (items stay enabled; never bulk enabled=false).
# FR #9163: never Cancel Closing; Opening cleans tip/status. FR #9169: NotifyIconRebound.
# FR #9178: UiDiag + MenuForceShowAtCursor when strip bounds miss every WorkingArea.
$script:bobTrayMenuOpen = $false
$script:bobTrayContextMenu = $menu
$menu.Add_Opening({
        $script:bobTrayMenuOpen = $true
        Write-TrayLog 'click-diag MenuOpening'
        # FR #9186: hide TopMost tip before menu.Show so strip is not visible=False under tip.
        try { Hide-BobTrayCard } catch { }
        try {
            if ((Test-BobTrayTipAlive) -and (Test-BobTrayTipVisible)) {
                try { $script:tip.TopMost = $false } catch { }
                try { [void]$script:tip.TryHide() } catch { }
                try { $script:tip.Visible = $false } catch { }
                Write-TrayLog 'TipHiddenForMenu Opening retry'
            }
            else {
                Write-TrayLog 'TipHiddenForMenu Opening ok'
            }
        } catch { }
        try { Close-BobTrayStatusWindows } catch { }
        try { Write-BobTrayUiDiag -Site 'MenuOpening' } catch { }
    })
$menu.Add_Opened({
        $script:menuArmUntilUtc = [datetime]::UtcNow.AddMilliseconds([int]$script:menuArmMs)
        $script:menuOpenSticky = $true
        Write-TrayLog ("click-diag MenuOpened arm-ts ms=$($script:menuArmMs)")
        try {
            Write-BobTrayUiDiag -Site 'MenuOpened'
            $b = $menu.Bounds
            $onScreen = $true
            if (Get-Command Test-BobTrayRectIntersectsAny -ErrorAction SilentlyContinue) {
                $onScreen = [bool](Test-BobTrayRectIntersectsAny -Rect $b -Areas (Get-BobTrayScreenWorkingAreas))
            }
            if (-not $onScreen) {
                $pt = [System.Windows.Forms.Cursor]::Position
                Write-TrayLog ("MenuForceShowAtCursor from bounds={0},{1} {2}x{3} to={4},{5}" -f $b.X, $b.Y, $b.Width, $b.Height, $pt.X, $pt.Y)
                $menu.Show($pt)
                try { Write-BobTrayUiDiag -Site 'MenuForceShowAtCursor' } catch { }
            }
            else {
                Write-TrayLog ("MenuBounds ok={0},{1} {2}x{3}" -f $b.X, $b.Y, $b.Width, $b.Height)
            }
        }
        catch {
            Write-TrayLog ('MenuOpened UiDiag: ' + $_.Exception.Message)
        }
    })
$menu.Add_Closing({
        param($s, $e)
        $reason = $e.CloseReason
        $fg = ''
        try { $fg = Get-BobTrayForegroundProcessLog } catch { $fg = '' }
        Write-TrayLog ('click-diag MenuClosing reason={0} {1}' -f $reason, $fg)
        # CAST IRON FR #9163: do not set $e.Cancel for AppFocusChange (or any reason).
    })
$menu.Add_Closed({
        $script:bobTrayMenuOpen = $false
        $script:menuOpenSticky = $false
        Write-TrayLog 'click-diag MenuClosed'
        # FR #9169: soft rebind Shell_NotifyIcon after MenuClosed so a dead/ghost
        # registration recovers without needing an explorer recycle first.
        try {
            if ($notify -and -not $notify.IsDisposed) {
                $notify.Visible = $false
                $notify.Visible = $true
                Write-TrayLog 'click-diag NotifyIconRebound'
            }
        } catch { }
    })
$notify.Add_MouseDown({
        param($s, $e)
        Write-TrayLog ('click-diag MouseDown {0}' -f $e.Button)
        try { [void](Clear-BobTrayMenuOpenIfHidden -Menu $script:bobTrayContextMenu) } catch { }
        # FR #9178: refresh iconRect + UiDiag on click (stale rect after explorer recycle).
        try { $script:iconRectCache = Get-BobNotifyIconRect $notify } catch { }
        try { Write-BobTrayUiDiag -Site ('MouseDown-' + [string]$e.Button) } catch { }
    })
$notify.Add_MouseUp({
        param($s, $e)
        Write-TrayLog ('click-diag MouseUp {0}' -f $e.Button)
    })

$miStatus.Add_Click({ Invoke-BobTrayStatus })
# FR #9587: Plan GANTT icon applied at Agents menu build (above); click only here.
$miPlan.Add_Click({
        $fuel = [Environment]::GetEnvironmentVariable('BOB_PLAN_FUEL_FILE')
        if ([string]::IsNullOrWhiteSpace($fuel)) {
            $fuel = Join-Path $env:LOCALAPPDATA 'Bobiverse\plan-fuel.json'
        }
        if (Test-BobTrayPlanFuelEmpty -FuelPath $fuel) {
            Write-TrayLog ('Plan: no tokens; quit ' + $fuel)
            [void][System.Windows.Forms.MessageBox]::Show(
                'Plan: this box has no tokens. The Plan seat will quit instead of starting without fuel.',
                'Plan - no tokens',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Warning)
            return
        }
        Start-BobTrayPlanExe
    })
# FR #8698 / BOB-52: Priority no-token gate before Start-BobTrayPriorityExe (mirror Plan BOB-46).
$miPriority.Add_Click({
        $fuel = [Environment]::GetEnvironmentVariable('BOB_PRIORITY_FUEL_FILE')
        if ([string]::IsNullOrWhiteSpace($fuel)) {
            $fuel = Join-Path $env:LOCALAPPDATA 'Bobiverse\priority-fuel.json'
        }
        if (Test-BobTrayPriorityFuelEmpty -FuelPath $fuel) {
            Write-TrayLog ('Priority: no tokens; quit ' + $fuel)
            [void][System.Windows.Forms.MessageBox]::Show(
                'Priority: this box has no tokens. PriorityAgent will quit instead of starting without fuel.',
                'Priority - no tokens',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Warning)
            return
        }
        Start-BobTrayPriorityExe
    })
$miJeeves.Add_Click({
        if (-not (Test-BobTrayJeevesDrive)) {
            Write-TrayLog 'Jeeves: J: map missing; quit'
            [void][System.Windows.Forms.MessageBox]::Show(
                'J: is not mapped. Jeeves will not start.',
                'Bob - Jeeves',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Warning)
            return
        }
        $fuelPath = $env:BOB_JEEVES_FUEL_FILE
        if (-not $fuelPath) { $fuelPath = Join-Path $RepoRoot 'run\jeeves-fuel.json' }
        if (Test-Path -LiteralPath $fuelPath) {
            $doc = Get-Content -LiteralPath $fuelPath -Raw
            if ($doc -match '"remaining_pct"\s*:\s*(-?\d+)' -and [int]$Matches[1] -le 0) {
                Write-TrayLog 'jeeves dialog-quit reason=no-tokens'
                try {
                    [void][System.Windows.Forms.MessageBox]::Show(
                        'No tokens on this box. Jeeves will quit.',
                        'Bobiverse - Jeeves',
                        [System.Windows.Forms.MessageBoxButtons]::OK,
                        [System.Windows.Forms.MessageBoxIcon]::Warning)
                } catch { }
                return
            }
        }
        $jModel = Get-BobTrayWeightsLaunchField -AgentName 'Jeeves' -Field 'model'
        $jContext = Get-BobTrayWeightsLaunchField -AgentName 'Jeeves' -Field 'context'
        $jEffort = Get-BobTrayWeightsLaunchField -AgentName 'Jeeves' -Field 'effort'
        Write-TrayLog ("jeeves-models webhook model=$jModel context=$jContext effort=$jEffort source=models-webhook")
        if (-not $jModel) {
            Write-TrayLog 'jeeves refuse reason=weights-model-missing'
            [void][System.Windows.Forms.MessageBox]::Show(
                'Weights has no Jeeves model (GET /bob/v1/models). Save Weights, then try again.',
                'Bob - Jeeves',
                [System.Windows.Forms.MessageBoxButtons]::OK,
                [System.Windows.Forms.MessageBoxIcon]::Warning)
            return
        }
        if ($jContext) { Write-TrayLog ("jeeves-models context-not-passed unsupported-by-cli context=$jContext") }
        Write-TrayLog 'jeeves-dag lazy root=J:\.grok\skills'
        Write-TrayLog 'jeeves-mcp path=J:\.grok\skills'
        Write-TrayLog 'cwd J:'
        Start-BobTrayJeevesExe
    })
$miWeights.Add_Click({
        Write-TrayLog 'Weights: menu click (BOB-06 tree; form is BOB-12/13)'
        [void][System.Windows.Forms.MessageBox]::Show(
            'Weights binds to the models webhook in later BOB slices (BOB-12/13).',
            'Bob — Weights',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Information)
    })
$miAbout.Add_Click({
        Clear-Attention
        Show-BobTrayAbout
    })
$ctx = New-Object System.Windows.Forms.ApplicationContext
# FR #8706 / BOB-07: Exit submenu handlers (Restart=host, Reload Engine=tray-cmd reload).
# Fold FR #9170 arm-ts + FR #9163 confirm from main.
$miRestart.Add_Click({ Restart-BobTrayWatcher })
$miReloadEngine.Add_Click({
        # TipForm: request host engine reload via tray-cmd (bob-tray.exe TakeReload).
        try {
            $run = Join-Path $RepoRoot 'run'
            if (-not (Test-Path -LiteralPath $run)) { New-Item -ItemType Directory -Path $run -Force | Out-Null }
            Set-Content -LiteralPath (Join-Path $run 'tray-cmd.txt') -Value 'reload' -Encoding ascii
            Write-TrayLog 'Reload Engine: wrote tray-cmd reload'
        } catch { Write-TrayLog ('Reload Engine: ' + $_.Exception.Message) }
    })
$miExit.Add_Click({
        # FR #9170: ignore Exit inside the timestamp arm window (items stay enabled; no grey menu).
        if ([datetime]::UtcNow -lt $script:menuArmUntilUtc) {
            Write-TrayLog 'Exit ignored reason=menu-arm-ts'
            return
        }
        # FR #9163: confirm Exit so an accidental ItemClicked after focus-steal does not kill Watch.
        $ans = [System.Windows.Forms.MessageBox]::Show(
            'Exit TipForm Watch? ircBob stays running.',
            'Bobiverse - Exit',
            [System.Windows.Forms.MessageBoxButtons]::YesNo,
            [System.Windows.Forms.MessageBoxIcon]::Question)
        if ($ans -eq [System.Windows.Forms.DialogResult]::Yes) {
            Invoke-BobTrayExit
        }
    })
$notify.Add_MouseClick({
        param($s, $e)
        Write-TrayLog ('click-diag MouseClick {0}' -f $e.Button)
        try { [void](Clear-BobTrayMenuOpenIfHidden -Menu $script:bobTrayContextMenu) } catch { }
        if ($e.Button -eq [System.Windows.Forms.MouseButtons]::Left) {
            if ($script:attention) { Clear-Attention }
            # FR #9195: left-click shows pool card/dialog (Invoke-BobTrayStatus -> Show-BobTrayCard); no BalloonTip proof.
            # FR #9170: dismiss stuck ContextMenuStrip then show TipForm (was StatusSkipped while Visible).
            if (($menu -and $menu.Visible) -or $script:menuOpenSticky) {
                Write-TrayLog 'StatusMenuDismiss'
                try { $menu.Close() } catch { }
                $script:menuOpenSticky = $false
            }
            Invoke-BobTrayStatus
        }
    })
$notify.Add_MouseDoubleClick({
        param($s, $e)
        if ($e.Button -eq [System.Windows.Forms.MouseButtons]::Left) { Invoke-BobTrayStatus }
    })

$flash = New-Object System.Windows.Forms.Timer
$flash.Interval = 450
$flash.Add_Tick({
        try {
            if (-not $script:attention) { return }
            $script:flashOn = -not $script:flashOn
            $notify.Icon = $(if ($script:flashOn) { $iconAlertA } else { $iconAlertB })
        }
        catch [System.Management.Automation.PipelineStoppedException] { return }
        catch { }
    })

function Update-BobTrayWatchDigestPools {
    # FR #9046: bob-tray.exe owns the 60s digest-pools timer. When that exe is parked,
    # Watch is the only poll, so tray-digest-pools.json must refresh from here.
    # Do not wait on the UI thread. Skip while the previous helper is still running.
    try {
        if ($script:digestPoolsProc -and -not $script:digestPoolsProc.HasExited) { return }
    } catch { $script:digestPoolsProc = $null }
    $now = [datetime]::UtcNow
    if ($script:digestPoolsAt -and (($now - $script:digestPoolsAt).TotalSeconds -lt 55)) { return }
    $scriptPath = Join-Path $RepoRoot 'tools\Update-BobTrayDigestPools.ps1'
    if (-not (Test-Path -LiteralPath $scriptPath)) {
        $alt = Join-Path $PSScriptRoot 'Update-BobTrayDigestPools.ps1'
        if (Test-Path -LiteralPath $alt) { $scriptPath = $alt } else { return }
    }
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $ps)) { $ps = 'powershell.exe' }
    $script:digestPoolsAt = $now
    try {
        $script:digestPoolsProc = Start-Process -FilePath $ps -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $scriptPath, '-Root', $RepoRoot
        ) -WorkingDirectory $RepoRoot -WindowStyle Hidden -PassThru
    } catch {
        Write-TrayLog ('digest pools refresh: ' + $_.Exception.Message)
    }
}

$poll = New-Object System.Windows.Forms.Timer
$poll.Interval = [Math]::Max(5000, $PollSec * 1000)
$poll.Add_Tick({
        # FR #4142: re-entrancy + timing; headless engine skips TipForm UI and duplicate digest work.
        if ($script:pollBusy) { return }
        $script:pollBusy = $true
        try { $poll.Stop() } catch { }
        try {
            Invoke-BobTrayTimedTick -Name 'poll' -Body {
                # FR #7579: stamp engine.alive before any step that can block; log each step.
                Write-BobTrayEngineCycleLog -Root $RepoRoot -Message 'cycle-start name=poll'
                [void](Write-BobTrayEngineAliveStamp -Dir $script:startWorkerDir)
                # FR #8971: seat paint file stays fresh even when the digest GET is slow.
                if (Get-Command Update-BobTrayStatusHeartbeat -ErrorAction SilentlyContinue) {
                    [void](Update-BobTrayStatusHeartbeat -Root $RepoRoot)
                }
                $engine = [bool](Test-BobTrayEngineMode)
                if (-not $engine) {
                    Write-BobTrayEngineCycleLog -Root $RepoRoot -Message 'step-start name=clear-grok-session'
                    $swS = [System.Diagnostics.Stopwatch]::StartNew()
                    try { Clear-BobTrayGrokSessionDirs } catch { }
                    $swS.Stop()
                    Write-BobTrayEngineCycleLog -Root $RepoRoot -Message ('step-end name=clear-grok-session sec={0:n2}' -f $swS.Elapsed.TotalSeconds)
                }
                # FR #7594 / #11032: jobs-watcher warm step + bounded WMI (bare CIM blew the 45s budget).
                $jw = Invoke-BobTrayWarmEngineStep -Name 'jobs-watcher' -Root $RepoRoot -TimeoutSec ([int]$script:BobTrayEngineStepTimeoutSec) -ArgumentList @($RepoRoot, $watchJobs) -Body {
                    param($Root, $WatchJobsPath)
                    $rows = @(Get-BobWin32ProcessRows -TimeoutSec 8)
                    $hits = @($rows | Where-Object {
                            $_.CommandLine -and
                            $_.CommandLine -match 'Watch-BobJobs\.ps1' -and
                            $_.CommandLine -notmatch '(?i)-Once\b'
                        })
                    if ($hits.Count -gt 0) {
                        $keep = $hits[0]
                        try {
                            if ($hits.Count -gt 1) {
                                for ($i = 1; $i -lt $hits.Count; $i++) {
                                    try { Stop-Process -Id ([int]$hits[$i].ProcessId) -Force -ErrorAction SilentlyContinue } catch { }
                                }
                            }
                        } catch { }
                        return [pscustomobject]@{ pid = [int]$keep.ProcessId; owned = $false; action = 'existing' }
                    }
                    if (-not (Test-Path -LiteralPath $WatchJobsPath)) {
                        return [pscustomobject]@{ pid = 0; owned = $false; action = 'missing' }
                    }
                    $p = Start-Process -FilePath (Get-Command powershell.exe).Source `
                        -ArgumentList @('-NoProfile', '-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass', '-File', $WatchJobsPath) `
                        -WorkingDirectory $Root -WindowStyle Hidden -PassThru
                    return [pscustomobject]@{ pid = [int]$p.Id; owned = $true; action = 'started' }
                }
                if ($jw.ok -and $jw.output) {
                    try {
                        if ([int]$jw.output.pid -gt 0) { $script:jobsPid = [int]$jw.output.pid }
                        $script:jobsOwned = [bool]$jw.output.owned
                        if ([string]$jw.output.action -eq 'missing' -and -not $script:jobsMissingLogged) {
                            Write-TrayLog ("Watch-BobJobs.ps1 not installed ($watchJobs); not starting it")
                            $script:jobsMissingLogged = $true
                        }
                        elseif ([string]$jw.output.action -eq 'started') {
                            Write-TrayLog ("started Watch-BobJobs pid=$($jw.output.pid)")
                        }
                    } catch { }
                }
                $alerts = @()
                # FR #7660: warm runspace, 45s budget. BobBridge is imported once, not per poll.
                # FR #8518: do not call Get-BobTrayWarmEngineShell bare on the UI thread —
                # Import-Module hang had no step timeout. First WarmEngineStep acquires the shell.
                # FR #9208: park-Watch-only must observe seat drops (compiled ObserveWorkerSeats absent).
                try {
                    if (Get-Command Invoke-BobTrayObserveWorkerSeats -ErrorAction SilentlyContinue) {
                        $midObs = $MachineId
                        if (-not $midObs) { $midObs = $env:BOB_MACHINE_ID }
                        if ($midObs) {
                            $obs = Invoke-BobTrayObserveWorkerSeats -MachineId ([string]$midObs)
                            # FR #9226: log drop OR healed orphans (always-scan after tray restart).
                            if ($obs.Dropped -or [int]$obs.Handled -gt 0) {
                                Write-TrayLog ('FR #9226 seat-observe was={0} now={1} dropped={2} handled={3} giveups={4}' -f $obs.Was, $obs.Now, $obs.Dropped, $obs.Handled, $obs.Giveups)
                            }
                        }
                    }
                } catch {
                    Write-TrayLog ('FR #9208 observe seats: ' + $_.Exception.Message)
                }
                $sa = Invoke-BobTrayWarmEngineStep -Name 'stall-alerts' -Root $RepoRoot -TimeoutSec ([int]$script:BobTrayEngineStepTimeoutSec) -ArgumentList @($RepoRoot, $seen, [int]$StallSec, [int]$HeartbeatStaleSec) -Body {
                    param($Root, $Seen, $StallSecArg, $HeartbeatStaleSecArg)
                    $list = @(Get-BobStallAlerts -Seen $Seen -StallSec ([int]$StallSecArg) -HeartbeatStaleSec ([int]$HeartbeatStaleSecArg))
                    return [pscustomobject]@{ Alerts = $list; Seen = $Seen }
                }
                if ($sa.ok -and $sa.output) {
                    try { $alerts = @($sa.output.Alerts) } catch { $alerts = @() }
                    try { if ($sa.output.Seen) { $seen = $sa.output.Seen } } catch { }
                }
                # FR #9462: durable online_zero_workers alert from digest/report (TipForm Agents; no silent auto-start).
                try {
                    if (Get-Command Get-BobTrayOnlineZeroWorkerAlerts -ErrorAction SilentlyContinue) {
                        $ozOfferable = 0
                        try { $ozOfferable = [int](Get-BobTrayCachedOfferableCount) } catch { $ozOfferable = 0 }
                        $ozMachines = $null
                        try {
                            $repPath = $null
                            if (Get-Command Get-BobIrcHome -ErrorAction SilentlyContinue) {
                                $repPath = Join-Path (Get-BobIrcHome) 'bob-peers\_report-digest.json'
                            }
                            if ($repPath -and (Test-Path -LiteralPath $repPath)) {
                                $repDoc = Get-Content -LiteralPath $repPath -Raw -ErrorAction Stop | ConvertFrom-Json
                                if ($repDoc -and $repDoc.machines) { $ozMachines = $repDoc.machines }
                                if ($repDoc -and $repDoc.queue -and $null -ne $repDoc.queue.offerable_count) {
                                    $ozOfferable = [int]$repDoc.queue.offerable_count
                                }
                            }
                        } catch { }
                        if (-not $ozMachines -and $script:lastFuelSnapshot -and $script:lastFuelSnapshot.machines) {
                            $ozMachines = $script:lastFuelSnapshot.machines
                        }
                        $ozAlerts = @(Get-BobTrayOnlineZeroWorkerAlerts -Machines $ozMachines -OfferableCount $ozOfferable)
                        if ($ozAlerts.Count -gt 0) {
                            $alerts = @($alerts) + @($ozAlerts)
                            Write-TrayLog ('FR #9462 online_zero_workers alerts=' + ($ozAlerts -join ' | '))
                        }
                        # FR #9471: HealEngine storm stamp -> TipForm alert (no silent startworker recovery gap).
                        if (Get-Command Get-BobTrayEngineStormAlert -ErrorAction SilentlyContinue) {
                            $stormAlert = Get-BobTrayEngineStormAlert -Root $RepoRoot
                            if ($stormAlert) {
                                $alerts = @($alerts) + @($stormAlert)
                                Write-TrayLog ('FR #9471 ' + $stormAlert)
                            }
                        }
                        if (Get-Command Get-BobTrayEngineWakeAlert -ErrorAction SilentlyContinue) {
                            $wakeAlert = Get-BobTrayEngineWakeAlert -Root $RepoRoot
                            if ($wakeAlert) {
                                $alerts = @($alerts) + @($wakeAlert)
                                Write-TrayLog ('FR #9513 ' + $wakeAlert)
                            }
                        }
                    }
                } catch {
                    Write-TrayLog ('FR #9462 online_zero_workers: ' + $_.Exception.Message)
                }
                if ($alerts.Count -gt 0) {
                    $stallFr = Get-BobStallFrIntake -Alert ([string]$alerts[0])
                    Write-TrayLog ('stall-fr repo=' + $stallFr.Repo + ' title=' + $stallFr.Title)
                    # BOB-43: intervene so offerable work can move (nudge under-cap fill cooldown).
                    # FR #9462 / #3180: online_zero_workers is TipForm Agents only — skip auto intervene/fill nudge.
                    $ozOnly = $true
                    foreach ($a in @($alerts)) {
                        if ($a -and ($a -notmatch 'online_zero_workers|engine_restart_storm|engine_stale_wake')) { $ozOnly = $false; break }
                    }
                    # FR #10560: monitoring stall path must not nudge under-cap fill while fuel-hold.
                    $suppressAutoIntervene = $false
                    if (Get-Command Test-BobTrayBlocksAutoSeatStart -ErrorAction SilentlyContinue) {
                        try { $suppressAutoIntervene = [bool](Test-BobTrayBlocksAutoSeatStart -Root $RepoRoot) } catch { $suppressAutoIntervene = $false }
                    }
                    if (-not $ozOnly -and -not $suppressAutoIntervene -and (Get-Command Invoke-BobQueueIntervene -ErrorAction SilentlyContinue)) {
                        $qi = Invoke-BobQueueIntervene -Alerts $alerts -StartWorkerDir $script:startWorkerDir
                        if ($qi.Intervened) { Write-TrayLog $qi.LogLine }
                    }
                }
                if ($alerts.Count -gt 0 -and -not $engine) { Set-Attention $alerts }
                elseif ($alerts.Count -gt 0 -and $engine) {
                    # Exe owns the icon; still record alerts in log / lastAlerts without NotifyIcon flash.
                    $script:lastAlerts = $alerts
                    Write-TrayLog ('engine stall alerts: ' + ($alerts -join ' | '))
                }
                # FR #1553 / #4142: ThreadPool owns worker-sync + digest. TipForm (#9011 park)
                # must not Wait-Job Get-BobTrayHover on the WinForms STA (FR #9150 / #9149).
                if (-not $engine) {
                    # FR #9046: exe timer is absent while bob-tray.exe is parked.
                    try { Update-BobTrayWatchDigestPools } catch { }
                    Write-BobTrayEngineCycleLog -Root $RepoRoot -Message 'step-skip name=worker-sync reason=tipform-ui-threadpool'
                    Write-BobTrayEngineCycleLog -Root $RepoRoot -Message 'step-skip name=update-hover reason=tipform-ui-snapshot'
                    # Off-thread snapshot refresh (trayHoverTimer); UI only paints last snapshot.
                    try { Update-Hover -FromSnapshot } catch { Write-TrayLog ('update-hover-ui: ' + $_.Exception.Message) }
                }
                else {
                    # FR #4142 / #7579: data-only hover/snapshot for bob-tray.exe with timeout.
                    # FR #7660: same warm runspace as stall-alerts, still the 45s budget.
                    # FR #8404: keep the digest GET inside the 45s step budget.
                    # Set the cap in this runspace. Invoke-BobTrayWarmEngineStep calls
                    # $ps.Stop() on timeout, which skips finally inside the child body.
                    $prevDigestTimeout = $env:BOB_DIGEST_HTTP_TIMEOUT_SEC
                    $env:BOB_DIGEST_HTTP_TIMEOUT_SEC = '8'
                    try {
                    [void](Invoke-BobTrayWarmEngineStep -Name 'update-hover-engine' -Root $RepoRoot -TimeoutSec ([int]$script:BobTrayEngineStepTimeoutSec) -ArgumentList @($RepoRoot) -Body {
                        param($Root)
                        # FR #10333: same as startup (FR #8884) — WMI live-grok + peer-peek can
                        # exceed the 45s engine step; digest + local store feed the tray snapshot.
                        $h = Get-BobTrayHover -LocalOnly
                        if (Get-Command Write-BobTrayStatusSnapshot -ErrorAction SilentlyContinue -and $h) {
                            # FR #9462: keep online_zero_workers alert durable on tray-status.json (TipForm/Status paint).
                            $merged = @()
                            try {
                                if ($h.online_zero_alerts) { $merged = @($h.online_zero_alerts) }
                            } catch { $merged = @() }
                            $merged = @($merged | Where-Object { $_ } | Select-Object -Unique)
                            $kind = 'none'
                            try {
                                if (Get-Command Get-BobTrayAlertKind -ErrorAction SilentlyContinue) {
                                    $kind = Get-BobTrayAlertKind -Alerts $merged -RemainingPct $h.remaining_pct
                                }
                            } catch { $kind = 'none' }
                            $attn = ($merged.Count -gt 0)
                            $model = New-BobTrayStatusModel -Hover $h -AlertKind $kind -Alerts $merged -Version '' -Machine ([string]$env:BOB_MACHINE_ID) -Title ([string]$h.title) -Short ([string]$h.short) -Attention $attn -AttentionSeq 0 -Pulse $false
                            [void](Write-BobTrayStatusSnapshot -Root $Root -Model $model)
                        }
                    })
                    }
                    finally {
                        if ([string]::IsNullOrEmpty($prevDigestTimeout)) {
                            Remove-Item Env:\BOB_DIGEST_HTTP_TIMEOUT_SEC -ErrorAction SilentlyContinue
                        }
                        else {
                            $env:BOB_DIGEST_HTTP_TIMEOUT_SEC = $prevDigestTimeout
                        }
                        # FR #8518: poll continues after warm-step timeout/abandon; refresh alive stamp.
                        try { [void](Write-BobTrayEngineAliveStamp -Dir $script:startWorkerDir) } catch { }
                    }
                }
                # CAST IRON: local Cursor (pcent + overspend) + xAI weekly -> digest webhook.
                # FR #4142 / #9150 / #9149: TipForm and engine both use trayDigestTimer (non-UI).
                # Never Write-BobIrcStatus on the WinForms poll — it freezes ContextMenuStrip.
                if (-not $engine) {
                    Write-BobTrayEngineCycleLog -Root $RepoRoot -Message 'step-skip name=digest-status reason=tipform-ui-threadpool'
                }
                Write-BobTrayEngineCycleLog -Root $RepoRoot -Message 'cycle-end name=poll'
            }
        }
        catch [System.Management.Automation.PipelineStoppedException] { return }
        catch {
            Write-TrayLog ("poll error: " + $_.Exception.Message)
            try {
                if (Get-Command Report-BobDeterministicException -ErrorAction SilentlyContinue) {
                    Report-BobDeterministicException -Site 'Watch-BobTray.poll' -Exception $_.Exception -ScriptPath $PSCommandPath | Out-Null
                }
            }
            catch { }
        }
        finally {
            $script:pollBusy = $false
            try { $poll.Start() } catch { }
        }
    })


# FR #1553: ThreadPool (non-UI) 10s timer — TipForm workers keep updating even when the
# WinForms poll is stuck inside Get-BobTrayHover peer DNS/UNC.
# Event Action runs in its own runspace: re-dot BobTrayDialogs each tick.
$script:trayWorkerSyncTimer = New-Object System.Timers.Timer
$script:trayWorkerSyncTimer.Interval = 10000
$script:trayWorkerSyncTimer.AutoReset = $true
$script:trayWorkerSyncTimer.SynchronizingObject = $null
$script:trayWorkerSyncMsg = [pscustomobject]@{
    Root    = $RepoRoot
    Dialogs = (Join-Path $RepoRoot 'tools\BobTrayDialogs.ps1')
}
$script:trayWorkerSyncSub = Register-ObjectEvent -InputObject $script:trayWorkerSyncTimer -EventName Elapsed -Action {
    try {
        $msg = $Event.MessageData
        if (-not $msg -or -not $msg.Root) { return }
        if ($msg.Dialogs -and (Test-Path -LiteralPath $msg.Dialogs)) { . $msg.Dialogs }
        if (Get-Command Sync-BobTrayStatusWorkersFromDigest -ErrorAction SilentlyContinue) {
            [void](Sync-BobTrayStatusWorkersFromDigest -Root ([string]$msg.Root) -TimeoutSec 8)
        }
    }
    catch {
        # FR #5052 must-report (worker digest sync timer)
        try {
            $hf = Join-Path ([string]$msg.Root) 'src\Private\Invoke-BobMustReportFailure.ps1'
            if (Test-Path -LiteralPath $hf) { . $hf }
            if (Get-Command Invoke-BobMustReportFailure -ErrorAction SilentlyContinue) {
                Invoke-BobMustReportFailure -Component 'tray' -Site 'trayWorkerSyncTimer' -Exception $_.Exception
            }
        }
        catch { Write-TrayLog ('FR #5052 worker-sync report: ' + $_.Exception.Message) }
    }
} -MessageData $script:trayWorkerSyncMsg
$script:trayWorkerSyncTimer.Start()

# FR #9150 / #9149: TipForm hover snapshot refresh off the WinForms STA (no Wait-Job).
# Engine mode keeps update-hover-engine on the poll warm step; this timer is TipForm-only.
$script:trayHoverTimer = New-Object System.Timers.Timer
$script:trayHoverTimer.Interval = [Math]::Max(5000, $PollSec * 1000)
$script:trayHoverTimer.AutoReset = $true
$script:trayHoverTimer.SynchronizingObject = $null
$script:trayHoverBusy = $false
$script:trayHoverMsg = [pscustomobject]@{
    Root    = $RepoRoot
    Dialogs = (Join-Path $RepoRoot 'tools\BobTrayDialogs.ps1')
    Tools   = $PSScriptRoot
    Psd1    = (Join-Path $RepoRoot 'src\BobBridge.psd1')
    Engine  = [bool](Test-BobTrayEngineMode)
}
$script:trayHoverSub = Register-ObjectEvent -InputObject $script:trayHoverTimer -EventName Elapsed -Action {
    if ($script:trayHoverBusy) { return }
    $script:trayHoverBusy = $true
    try {
        $msg = $Event.MessageData
        if (-not $msg -or -not $msg.Root) { return }
        if ($msg.Engine) { return }
        if ($msg.Dialogs -and (Test-Path -LiteralPath $msg.Dialogs)) {
            try { . $msg.Dialogs } catch { }
        }
        if ($msg.Psd1 -and (Test-Path -LiteralPath $msg.Psd1)) {
            try { Import-Module $msg.Psd1 -Force } catch { }
        }
        if (-not (Get-Command Get-BobTrayHover -ErrorAction SilentlyContinue)) { return }
        $h = Get-BobTrayHover
        if ($h -and (Get-Command Write-BobTrayStatusSnapshot -ErrorAction SilentlyContinue) -and (Get-Command New-BobTrayStatusModel -ErrorAction SilentlyContinue)) {
            $model = New-BobTrayStatusModel -Hover $h -AlertKind 'none' -Alerts @() -Version '' `
                -Machine ([string]$env:BOB_MACHINE_ID) -Title ([string]$h.title) -Short ([string]$h.short) `
                -Attention $false -AttentionSeq 0 -Pulse $false
            [void](Write-BobTrayStatusSnapshot -Root ([string]$msg.Root) -Model $model)
        }
    }
    catch {
        try {
            $root = if ($Event.MessageData) { [string]$Event.MessageData.Root } else { '' }
            $hf = Join-Path $root 'src\Private\Invoke-BobMustReportFailure.ps1'
            if ($root -and (Test-Path -LiteralPath $hf)) { . $hf }
            if (Get-Command Invoke-BobMustReportFailure -ErrorAction SilentlyContinue) {
                Invoke-BobMustReportFailure -Component 'tray' -Site 'trayHoverTimer' -Exception $_.Exception
            }
        } catch { }
    }
    finally {
        $script:trayHoverBusy = $false
    }
} -MessageData $script:trayHoverMsg
$script:trayHoverTimer.Start()

# FR #4142 / FR #5032 / FR #9150 / FR #9198: ThreadPool digest heartbeat --- Write-BobIrcStatus
# off the WinForms UI for TipForm and engine. Event Action re-loads helpers each tick.
# Flat scripts\Write-BobIrcStatus.ps1 is NOT shipped; Write-BobIrcStatus lives in tray src.
# FR #9198: Action runspace has no parent BobBridge --- Import-Module so Get-ThisMachineId
# (and other Public helpers Write-BobIrcStatus needs) resolve; re-dot alone is not enough.
$script:trayDigestTimer = New-Object System.Timers.Timer
$script:trayDigestTimer.Interval = [Math]::Max(5000, $PollSec * 1000)
$script:trayDigestTimer.AutoReset = $true
$script:trayDigestTimer.SynchronizingObject = $null
$script:trayDigestMsg = [pscustomobject]@{
    Root     = $RepoRoot
    Dialogs  = (Join-Path $RepoRoot 'tools\BobTrayDialogs.ps1')
    Common   = (Join-Path $RepoRoot 'scripts\Bobiverse-Common.ps1')
    IrcPs    = (Join-Path $RepoRoot 'src\Private\Get-BobIrc.ps1')
    StatusPs = (Join-Path $RepoRoot 'scripts\Write-BobIrcStatus.ps1')
    Psd1     = (Join-Path $RepoRoot 'src\BobBridge.psd1')
}
$script:trayDigestSub = Register-ObjectEvent -InputObject $script:trayDigestTimer -EventName Elapsed -Action {
    try {
        $msg = $Event.MessageData
        if (-not $msg -or -not $msg.Root) { return }
        # FR #5032: Action scope has no parent functions --- re-dot every tick.
        if ($msg.Dialogs -and (Test-Path -LiteralPath $msg.Dialogs)) {
            try { . $msg.Dialogs } catch { }
        }
        # FR #9198 / trayHoverTimer pattern: Import BobBridge when Public helpers missing.
        # Dotting Get-BobIrc alone defines Write-BobIrcStatus but not Get-ThisMachineId.
        if ($msg.Psd1 -and (Test-Path -LiteralPath $msg.Psd1)) {
            if (-not (Get-Command Get-ThisMachineId -ErrorAction SilentlyContinue) -or
                -not (Get-Command Write-BobIrcStatus -ErrorAction SilentlyContinue)) {
                try { Import-Module $msg.Psd1 -Force } catch { }
            }
        }
        # FR #9150: run for TipForm and engine (UI poll no longer posts digest).
        if (-not (Get-Command Write-BobIrcStatus -ErrorAction SilentlyContinue)) {
            if ($msg.StatusPs -and (Test-Path -LiteralPath $msg.StatusPs)) {
                try { . $msg.StatusPs } catch { }
            }
            if (-not (Get-Command Write-BobIrcStatus -ErrorAction SilentlyContinue) -and $msg.IrcPs -and (Test-Path -LiteralPath $msg.IrcPs)) {
                try { . $msg.IrcPs } catch { }
            }
            if (-not (Get-Command Write-BobIrcStatus -ErrorAction SilentlyContinue) -and $msg.Common -and (Test-Path -LiteralPath $msg.Common)) {
                try { . $msg.Common } catch { }
            }
        }
        if (-not (Get-Command Write-BobIrcStatus -ErrorAction SilentlyContinue)) {
            try {
                $logDir = Join-Path $msg.Root 'logs'
                if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
                Add-Content -LiteralPath (Join-Path $logDir 'tray-lifecycle.log') `
                    -Value ('{0} WARN trayDigestTimer: Write-BobIrcStatus missing in Action scope' -f [datetime]::UtcNow.ToString('o')) `
                    -Encoding utf8
            } catch { }
            return
        }
        try {
            Write-BobIrcStatus | Out-Null
        } catch {
            # FR #5050: log + intake (deduped) — never swallow digest webhook errors.
            try {
                $logDir = Join-Path $msg.Root 'logs'
                if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
                Add-Content -LiteralPath (Join-Path $logDir 'tray-lifecycle.log') `
                    -Value ('{0} WARN trayDigestTimer Write-BobIrcStatus: {1}' -f [datetime]::UtcNow.ToString('o'), $_.Exception.Message) `
                    -Encoding utf8
            } catch { Write-TrayLog ('FR #5052 digest log: ' + $_.Exception.Message) }
            try {
                $hf = Join-Path ([string]$msg.Root) 'src\Private\Invoke-BobMustReportFailure.ps1'
                if (Test-Path -LiteralPath $hf) { . $hf }
                if (Get-Command Invoke-BobMustReportFailure -ErrorAction SilentlyContinue) {
                    Invoke-BobMustReportFailure -Component 'tray' -Site 'trayDigestTimer.Write-BobIrcStatus' -Exception $_.Exception
                }
            } catch { Write-TrayLog ('FR #5052 digest report: ' + $_.Exception.Message) }
        }
    }
    catch {
        try {
            $root = if ($Event.MessageData -and $Event.MessageData.Root) { [string]$Event.MessageData.Root } else { $null }
            if ($root) {
                $logDir = Join-Path $root 'logs'
                if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
                Add-Content -LiteralPath (Join-Path $logDir 'tray-lifecycle.log') `
                    -Value ('{0} WARN trayDigestTimer: {1}' -f [datetime]::UtcNow.ToString('o'), $_.Exception.Message) `
                    -Encoding utf8
            }
        } catch { }
    }
} -MessageData $script:trayDigestMsg
$script:trayDigestTimer.Start()

# t810u: remote "!startworker" - consume the ear's queued requests (the ear runs in session 0 and cannot open a window).
# FR #2697: heartbeat is NOT on this WinForms timer — the 30s $poll tick blocks the UI thread for 7-11s and
# starved tray.alive past the ear's staleness limit. Queue/cmd stay here; alive moves to System.Timers.Timer below.
$script:startWorkerDir = Get-BobTrayStartWorkerDir -Root $RepoRoot
$startWorkerTimer = New-Object System.Windows.Forms.Timer
$startWorkerTimer.Interval = 2000
$startWorkerTimer.Add_Tick({
        # FR #4142: re-entrancy + per-tick timing (queue + engine.alive stamp).
        if ($script:startWorkerBusy) { return }
        $script:startWorkerBusy = $true
        try { $startWorkerTimer.Stop() } catch { }
        try {
            Invoke-BobTrayTimedTick -Name 'startworker' -Body {
                try {
                    # FR #4136 / #4317: stamp at the START of the tick so a slow queue still advances
                    # the heartbeat; if the UI thread hangs mid-queue the stamp freezes and HealEngine
                    # restarts after MaxAge. Writing only after the queue left a hung queue looking dead
                    # forever when the post-queue line never ran (and leftover pre-start stamps caused
                    # false kill storms — see EngineAliveStamp.IsStale FR #4317).
                    # FR #7579: shared helper (also used at poll start + ThreadPool heartbeat).
                    [void](Write-BobTrayEngineAliveStamp -Dir $script:startWorkerDir)
                    # FR #9240: Launch gets trigger from the queue (auto-start vs startworker).
                    [void](Invoke-BobTrayStartWorkerQueue -Dir $script:startWorkerDir `
                            -Root $RepoRoot `
                            -Launch {
                                param($mode, $agent, $model, $trigger)
                                $t = if ($trigger) { [string]$trigger } else { 'startworker' }
                                Start-BobTrayWorkerExe -Mode $mode -Agent $agent -Model $model -Quiet -Trigger $t
                            } `
                            -Log { param($m) Write-TrayLog $m })
                    # FR #8429: zero agent seats on an online tray, seats not off.
                    # One fill up to the hard cap, then a stamp so the next tick does not stack reqs.
                    # FR #9142 / #9240: honour empty-online.disabled; skip when grok=0 and no viable opencode free (#9023).
                    try {
                        $blockAutoFill = $false
                        if (Get-Command Test-BobTrayBlocksAutoSeatStart -ErrorAction SilentlyContinue) {
                            try { $blockAutoFill = [bool](Test-BobTrayBlocksAutoSeatStart -Root $RepoRoot) } catch { $blockAutoFill = $false }
                        } elseif (Get-Command Test-BobTraySeatsOff -ErrorAction SilentlyContinue) {
                            try { $blockAutoFill = [bool](Test-BobTraySeatsOff) } catch { $blockAutoFill = $false }
                        }
                        if ($blockAutoFill -and -not $script:fr10560AutoSkipLogged) {
                            $script:fr10560AutoSkipLogged = $true
                            Write-TrayLog ('empty-online skip: auto seats blocked bridge={0} (FR #10560)' -f (Get-BobTrayBridgeHome))
                        }
                        if (-not $blockAutoFill) {
                            $seatsOff = $false
                            if (Get-Command Test-BobTraySeatsOff -ErrorAction SilentlyContinue) {
                                try { $seatsOff = [bool](Test-BobTraySeatsOff) } catch { $seatsOff = $false }
                            }
                            $pending = @(Get-ChildItem -LiteralPath $script:startWorkerDir -Filter 'req-*.json' -File -ErrorAction SilentlyContinue).Count
                            $procs = @(Get-CimInstance Win32_Process -Filter "Name like 'bob-worker%'" -ErrorAction SilentlyContinue |
                                    Select-Object ProcessId, ParentProcessId, Name, CommandLine)
                            # MRB #8445: CapRefusal union (roots + uncovered IRC markers), not Measure alone.
                            $liveN = [int](Get-BobTrayAgentSeatUnionCount -Procs $procs)
                            $stamp = Join-Path $script:startWorkerDir 'empty-fill.txt'
                            $cool = $false
                            if (Test-Path -LiteralPath $stamp) {
                                $age = ([datetime]::UtcNow - (Get-Item -LiteralPath $stamp).LastWriteTimeUtc).TotalSeconds
                                if ($age -ge 0 -and $age -lt 60) { $cool = $true }
                            }
                            # BOB-43: fresh queue-intervene.nudge clears under-cap cooldown.
                            $nudge = Join-Path $script:startWorkerDir 'queue-intervene.nudge'
                            if (Test-Path -LiteralPath $nudge) {
                                $nage = ([datetime]::UtcNow - (Get-Item -LiteralPath $nudge).LastWriteTimeUtc).TotalSeconds
                                if ($nage -ge 0 -and $nage -lt 120) { $cool = $false }
                            }
                            # FR #9142 / #9195: honour empty-online.disabled.
                            $emptyDisabled = $false
                            if (Get-Command Test-BobTrayEmptyOnlineDisabled -ErrorAction SilentlyContinue) {
                                try { $emptyDisabled = [bool](Test-BobTrayEmptyOnlineDisabled -Root $RepoRoot) } catch { $emptyDisabled = $true }
                            }
                            $fill = Get-BobTrayEmptyOnlineFillCount -LiveAgents $liveN -PendingReqs $pending -SeatsOff $seatsOff -Cooldown $cool -Cap ([int]$script:BobTrayHardMaxWorkers) -Disabled $emptyDisabled

                            if ($fill -gt 0) {
                                # FR #9000 / #9142: pin opencode free when grok remaining is known 0; else skip no-fuel.
                                $choice = [pscustomobject]@{ agent = ''; slot = ''; skip = $false; reason = '' }
                                if (Get-Command Get-BobTrayEmptyOnlineFillAgentChoice -ErrorAction SilentlyContinue) {
                                    try { $choice = Get-BobTrayEmptyOnlineFillAgentChoice -Root $RepoRoot } catch { }
                                }
                                if ($choice.skip) {
                                    Set-Content -LiteralPath $stamp -Value ([datetime]::UtcNow.ToString('o')) -Encoding ASCII
                                    $why = if ($choice.reason) { [string]$choice.reason } else { 'no-fuel' }
                                    Write-TrayLog ('empty-online skip: {0}' -f $why)
                                } else {
                                $now = [int][double]::Parse((Get-Date -Date ([datetime]::UtcNow) -UFormat %s))
                                for ($i = 0; $i -lt $fill; $i++) {
                                    $rid = 'empty-{0}-{1}' -f $now, $i
                                    $bodyHash = @{ id = $rid; mode = 'agent'; by = 'tray'; kind = 'auto'; ts = $now; expires = ($now + 120) }
                                    if ($choice.agent) {
                                        $bodyHash.agent = [string]$choice.agent
                                        if ($choice.slot) { $bodyHash.slot = [string]$choice.slot }
                                    }
                                    $body = $bodyHash | ConvertTo-Json -Compress
                                    Set-Content -LiteralPath (Join-Path $script:startWorkerDir ('req-' + $rid + '.json')) -Value $body -Encoding ASCII
                                }
                                Set-Content -LiteralPath $stamp -Value ([datetime]::UtcNow.ToString('o')) -Encoding ASCII
                                $agentLog = if ($choice.agent) { [string]$choice.agent } else { 'auto' }
                                $slotLog = if ($choice.slot) { [string]$choice.slot } else { '-' }
                                Write-TrayLog ('empty-online fill reqs={0} agent={1} slot={2}' -f $fill, $agentLog, $slotLog)
                                }
                            }
                            # FR #8890: 1 of cap while offerable work remains. One req, same cooldown stamp.
                            if ($fill -eq 0) {
                                $offerable = [int](Get-BobTrayCachedOfferableCount)
                                $under = Get-BobTrayUnderCapFillCount -LiveAgents $liveN -PendingReqs $pending -SeatsOff $seatsOff -Cooldown $cool -Cap ([int]$script:BobTrayHardMaxWorkers) -Offerable $offerable -Disabled $emptyDisabled
                                if ($under -gt 0) {
                                    $choice = [pscustomobject]@{ agent = ''; slot = ''; skip = $false; reason = '' }
                                    if (Get-Command Get-BobTrayEmptyOnlineFillAgentChoice -ErrorAction SilentlyContinue) {
                                        try { $choice = Get-BobTrayEmptyOnlineFillAgentChoice -Root $RepoRoot } catch { }
                                    }
                                    if ($choice.skip) {
                                        Set-Content -LiteralPath $stamp -Value ([datetime]::UtcNow.ToString('o')) -Encoding ASCII
                                        $why = if ($choice.reason) { [string]$choice.reason } else { 'no-fuel' }
                                        Write-TrayLog ('under-cap skip: {0}' -f $why)
                                    } else {
                                    $now = [int][double]::Parse((Get-Date -Date ([datetime]::UtcNow) -UFormat %s))
                                    $rid = 'undercap-{0}' -f $now
                                    $bodyHash = @{ id = $rid; mode = 'agent'; by = 'tray'; kind = 'auto'; ts = $now; expires = ($now + 120) }
                                    if ($choice.agent) {
                                        $bodyHash.agent = [string]$choice.agent
                                        if ($choice.slot) { $bodyHash.slot = [string]$choice.slot }
                                    }
                                    $body = $bodyHash | ConvertTo-Json -Compress
                                    Set-Content -LiteralPath (Join-Path $script:startWorkerDir ('req-' + $rid + '.json')) -Value $body -Encoding ASCII
                                    Set-Content -LiteralPath $stamp -Value ([datetime]::UtcNow.ToString('o')) -Encoding ASCII
                                    $agentLog = if ($choice.agent) { [string]$choice.agent } else { 'auto' }
                                    Write-TrayLog ('under-cap fill live={0} offerable={1} agent={2}' -f $liveN, $offerable, $agentLog)
                                    }
                                }
                            }
                        }
                    } catch { Write-TrayLog ('empty-online fill: ' + $_.Exception.Message) }
                    # FR #5059: elevated recycle of a named seat (stop+verify, then start)
                    if (Get-Command Invoke-BobTrayRecycleSeatQueue -ErrorAction SilentlyContinue) {
                        $rsDir = Get-BobTrayRecycleSeatDir -Root $RepoRoot
                        [void](Invoke-BobTrayRecycleSeatQueue -Root $RepoRoot -Dir $rsDir `
                                -Launch { param($seatNick, $kind, $model) Start-BobTrayWorkerExe -Mode 'agent' -Agent $kind -Model $model -Quiet -Restore -Trigger 'restore-after-recycle' -SeatId $seatNick } `
                                -Log { param($m) Write-TrayLog $m })
                    }
                    if (Test-BobTrayEngineMode) {
                        [void](Invoke-BobTrayExeCommands -Root $RepoRoot `
                                -OnAck { Clear-Attention } -OnExit { Invoke-BobTrayExit } -OnRestart { Restart-BobTrayWatcher } `
                                -ParentGone {
                                    $restored = $null
                                    if (Get-Command Restore-BobTrayExeFromClickfixPark -ErrorAction SilentlyContinue) {
                                        $restored = Restore-BobTrayExeFromClickfixPark -Root $RepoRoot
                                    }
                                    if ($restored) { Write-TrayLog 'FR #9044 restored bob-tray.exe from clickfix-park (park kept)' }
                                    Write-TrayLog 'engine: bob-tray.exe is gone - leaving without IRC logout (the next tray start reuses the watchers)'
                                    [Environment]::Exit(0)
                                })
                    }
                }
                catch [System.Management.Automation.PipelineStoppedException] { return }
                catch { Write-TrayLog ('startworker queue: ' + $_.Exception.Message) }
            }
        }
        finally {
            $script:startWorkerBusy = $false
            try { $startWorkerTimer.Start() } catch { }
        }
    })

# FR #2697: ThreadPool (non-UI) 2s heartbeat — tray.alive keeps ticking while WinForms $poll is stuck in digest/hover.
$script:trayAliveTimer = New-Object System.Timers.Timer
$script:trayAliveTimer.Interval = 2000
$script:trayAliveTimer.AutoReset = $true
$script:trayAliveTimer.SynchronizingObject = $null
$script:trayAliveMsg = [pscustomobject]@{
    Root = $RepoRoot
    Dir  = $script:startWorkerDir
}
$script:trayAliveSub = Register-ObjectEvent -InputObject $script:trayAliveTimer -EventName Elapsed -Action {
    # FR #5145 / #5346: share-safe write via Write-BobTrayAlive (races with bob-tray.exe).
    # Do not Set-Content here. Sharing miss is not a crash — never must-report / intake.
    # FR #7579: advance engine.alive on ThreadPool too (poll UI hang must not freeze HealEngine).
    # FR #7601: always write engine.alive here with raw File I/O --- event runspaces often
    # lack script helpers, and a hung first hover must not freeze HealEngine's stamp.
    try {
        $msg = $Event.MessageData
        $dir = if ($msg -and $msg.Dir) { [string]$msg.Dir } else { [string]$msg }
        if (-not $dir) { return }
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        try {
            $ef = Join-Path $dir 'engine.alive'
            $ebytes = [Text.Encoding]::ASCII.GetBytes(('{0} pid={1}' -f [datetime]::UtcNow.ToString('o'), $PID))
            $efs = [IO.File]::Open($ef, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::Write,
                [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete)
            try { $efs.SetLength(0); $efs.Write($ebytes, 0, $ebytes.Length); $efs.Flush() } finally { $efs.Dispose() }
        } catch { }
        if (Get-Command Write-BobTrayAlive -ErrorAction SilentlyContinue) {
            [void](Write-BobTrayAlive -Dir $dir)
            if (Get-Command Write-BobTrayEngineAliveStamp -ErrorAction SilentlyContinue) {
                [void](Write-BobTrayEngineAliveStamp -Dir $dir)
            }
            return
        }
        $f = Join-Path $dir 'tray.alive'
        $bytes = [Text.Encoding]::ASCII.GetBytes(('{0} pid={1}' -f [datetime]::UtcNow.ToString('o'), $PID))
        $fs = [IO.File]::Open($f, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::Write,
            [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete)
        try { $fs.SetLength(0); $fs.Write($bytes, 0, $bytes.Length); $fs.Flush() } finally { $fs.Dispose() }
    }
    catch {
        # FR #5346: next 2s tick retries. Do not Invoke-BobMustReportFailure for a share miss.
    }
} -MessageData $script:trayAliveMsg
$script:trayAliveTimer.Start()

$pulse = New-Object System.Windows.Forms.Timer
$pulse.Interval = 60000
$pulseOff = New-Object System.Windows.Forms.Timer
$pulseOff.Interval = 700
$pulseOff.Add_Tick({
        try {
            $pulseOff.Stop()
            if (-not $script:attention) { $notify.Icon = $iconIdle }
        }
        catch [System.Management.Automation.PipelineStoppedException] { return }
        catch { }
    })
$pulse.Add_Tick({
        try {
            if ($script:attention) { return }
            $paint = Get-BobTrayBarPaint -RemainingPct $script:remainingPct
            if (-not $paint.pulse) { return }
            $notify.Icon = $iconContext
            $pulseOff.Stop(); $pulseOff.Start()
        }
        catch [System.Management.Automation.PipelineStoppedException] { return }
        catch { }
    })

# Exception hooks registered at script start (before Controls). Do not call
# SetUnhandledExceptionMode again here - it fails after NotifyIcon/TipForm exist.

# FR #7601 / #4317 / #7579: seed engine.alive + tray-status.json BEFORE the first hover/digest
# fetch. A hung Invoke-WebRequest on startup must not leave HealEngine with a stale stamp.
[void](Write-BobTrayStartupWatchdogSeed -Dir $script:startWorkerDir -Root $RepoRoot)

try { Clear-BobTrayGrokSessionDirs } catch { }
Start-JobsWatcher
try { Start-IrcWatcher } catch { Write-TrayLog ('irc watcher: ' + $_.Exception.Message) }
# FR #7601: first hover under timed step (same as poll) so a hung digest cannot block tray-up.
# Data/snapshot in a job; TipForm paint stays on this thread after the step returns or times out.
[void](Invoke-BobTrayEngineStep -Name 'startup-update-hover' -Root $RepoRoot -TimeoutSec ([int]$script:BobTrayEngineStepTimeoutSec) -ArgumentList @($RepoRoot, $PSScriptRoot) -Body {
    param($Root, $Tools)
    # FR #8973: do not Import-Module -Force in this job. That import exceeded the 45s
    # step and filed engine-step.startup-update-hover. The startup seed already wrote
    # tray-status.json. The poll step owns the first real hover.
    # FR #8884: when hover is already loaded, refresh with -LocalOnly only.
    if (-not (Get-Command Get-BobTrayHover -ErrorAction SilentlyContinue)) { return }
    $dialogs = Join-Path $Tools 'BobTrayDialogs.ps1'
    if (Test-Path -LiteralPath $dialogs) { . $dialogs }
    $h = Get-BobTrayHover -LocalOnly
    if (Get-Command Write-BobTrayStatusSnapshot -ErrorAction SilentlyContinue -and $h) {
        $model = New-BobTrayStatusModel -Hover $h -AlertKind 'none' -Alerts @() -Version '' -Machine ([string]$env:BOB_MACHINE_ID) -Title ([string]$h.title) -Short ([string]$h.short) -Attention $false -AttentionSeq 0 -Pulse $false
        [void](Write-BobTrayStatusSnapshot -Root $Root -Model $model)
    }
})
# Do not call bare Update-Hover here: Get-BobTrayHover can hang past TimeoutSec under PS 5.1
# (FR #7601). Poll's timed update-hover step refreshes TipForm/snapshot after tray-up.
# First digest heartbeat immediately (then every PollSec).
try {
    if (Get-Command Write-BobIrcStatus -ErrorAction SilentlyContinue) { Write-BobIrcStatus | Out-Null }
}
catch { Write-TrayLog ('digest startup: ' + $_.Exception.Message) }
# TipForm handle only on click - startup CreateHandle caused hover stub.
if (Get-Command Restore-BobTrayExeFromClickfixPark -ErrorAction SilentlyContinue) {
    $restoredExe = Restore-BobTrayExeFromClickfixPark -Root $RepoRoot
    if ($restoredExe) { Write-TrayLog 'FR #9044 restored bob-tray.exe from clickfix-park (park kept)' }
}
if (Test-BobTrayEngineMode) { Write-TrayLog 'engine mode: bob-tray.exe owns the icon and the menu (this process is headless)'; [void](Write-BobTrayEngineEnv -Root $RepoRoot) }
else { $notify.Visible = $true }
# FR #4142: headless engine — do not thrash NotifyIcon flash/pulse on a hidden icon.
if (-not (Test-BobTrayEngineMode)) {
    $flash.Start()
    $pulse.Start()
}
$poll.Start()
# FR #2697: seed immediately; trayAliveTimer keeps tray.alive fresh.
[void](Write-BobTrayAlive -Dir $script:startWorkerDir)
# FR #4317 / #7579 / #7601: refresh engine.alive at tray-up (primary seed already ran before first hover).
[void](Write-BobTrayEngineAliveStamp -Dir $script:startWorkerDir)
$startWorkerTimer.Start()
Write-TrayLog 'tray up'
# FR #9280: leave the startup seed "starting" as soon as the engine message loop is up,
# even when the first hover/digest step timed out. Card must not stay on starting forever.
try {
    if ((Get-Command Write-BobTrayStatusSnapshot -ErrorAction SilentlyContinue) -and (Get-Command New-BobTrayStatusModel -ErrorAction SilentlyContinue)) {
        $mid = [string]$env:BOB_MACHINE_ID
        $ver = ''
        try { if (Get-Command Get-BobTrayProductVersionLabel -ErrorAction SilentlyContinue) { $ver = Get-BobTrayProductVersionLabel } } catch { }
        $upModel = New-BobTrayStatusModel -Hover $null -AlertKind 'none' -Alerts @() -Version $ver `
            -Machine $mid -Title 'Bob' -Short 'Bob: engine up' -Attention $false -AttentionSeq 0 -Pulse $false
        [void](Write-BobTrayStatusSnapshot -Root $RepoRoot -Model $upModel)
    }
} catch { }
try {
    if (Get-Command Write-BobTrayLifecycleEvent -ErrorAction SilentlyContinue) {
        Write-BobTrayLifecycleEvent -Event 'tray-up' -Fields @{ via = $(if (Test-BobTrayEngineMode) { 'engine' } else { 'Watch-BobTray' }) }
    }
} catch { }
[System.Windows.Forms.Application]::Run($ctx)
$poll.Stop(); $flash.Stop(); $pulse.Stop(); $pulseOff.Stop(); $startWorkerTimer.Stop()
try {
    if ($script:trayAliveTimer) { $script:trayAliveTimer.Stop(); $script:trayAliveTimer.Dispose() }
    if ($script:trayAliveSub) { Unregister-Event -SourceIdentifier $script:trayAliveSub.Name -ErrorAction SilentlyContinue; Remove-Job $script:trayAliveSub -Force -ErrorAction SilentlyContinue }
}
catch { }
try {
    if ($script:trayWorkerSyncTimer) { $script:trayWorkerSyncTimer.Stop(); $script:trayWorkerSyncTimer.Dispose() }
    if ($script:trayWorkerSyncSub) { Unregister-Event -SourceIdentifier $script:trayWorkerSyncSub.Name -ErrorAction SilentlyContinue; Remove-Job $script:trayWorkerSyncSub -Force -ErrorAction SilentlyContinue }
}
catch { }
try {
    if ($script:trayHoverTimer) { $script:trayHoverTimer.Stop(); $script:trayHoverTimer.Dispose() }
    if ($script:trayHoverSub) { Unregister-Event -SourceIdentifier $script:trayHoverSub.Name -ErrorAction SilentlyContinue; Remove-Job $script:trayHoverSub -Force -ErrorAction SilentlyContinue }
}
catch { }
try {
    if ($script:trayDigestTimer) { $script:trayDigestTimer.Stop(); $script:trayDigestTimer.Dispose() }
    if ($script:trayDigestSub) { Unregister-Event -SourceIdentifier $script:trayDigestSub.Name -ErrorAction SilentlyContinue; Remove-Job $script:trayDigestSub -Force -ErrorAction SilentlyContinue }
}
catch { }
try { Remove-Item -LiteralPath (Join-Path $script:startWorkerDir 'tray.alive') -Force -ErrorAction SilentlyContinue } catch { }
# FR #1642: always record process exit reason (Exit/Restart already logged; else unexpected).
$finalReason = if ([string]$script:trayExitReason) { [string]$script:trayExitReason } else { 'unexpected' }
try {
    if (Get-Command Write-BobTrayLifecycleEvent -ErrorAction SilentlyContinue) {
        Write-BobTrayLifecycleEvent -Event 'process-exit' -Fields @{ reason = $finalReason }
    }
} catch { }
# Exit path (menu Exit/Restart already announced+logout). Idempotent; skip second announce.
# t798u / FR #9034 / FR #9146: TipForm Exit leaves ircBob running; slow logout/kill is only for Restart and external stops.
if ($script:trayExitReason -ne 'Exit') {
    try { Request-BobTrayIrcLogout -Reason Exit -SkipAnnounce } catch { Write-TrayLog ('final irc logout: ' + $_.Exception.Message) }
}
if (Test-BobTrayTipAlive) {
    try { [void]$script:tip.TryHide() } catch { try { $script:tip.Hide() } catch { } }
    try { $script:tip.Dispose() } catch { }
}
$script:tip = $null
$notify.Visible = $false
$notify.Dispose()
if ($script:jobsOwned -and $script:jobsPid) {
    try { Stop-Process -Id $script:jobsPid -Force -ErrorAction SilentlyContinue } catch { }
}


