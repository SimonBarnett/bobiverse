#Requires -Version 5.1
<#
.SYNOPSIS
  Public launcher for the TipForm Bob systray shipped in the bob MSI.
.DESCRIPTION
  Sets BOB_MACHINE_ID / BOB_BRIDGE_HOME / IRC home, then starts tools\Watch-BobTray.ps1
  under InstallRoot (STA). Companion to the ircBob Windows service --- not a BobFleet task.
.NOTES
  t794u: the tray never updates. Product Sync/ff and the release self-update run only on ircBob service start (Start-Bob).
  Starting the tray (this launcher, the 'Start Systray' shortcut, logon autostart) restarts ircBob via
  Start-BobFleetTray, so a start also applies a pending update. TipForm Exit never stops ircBob
  (FR #9034 / #9146; ear is a machine service). Under #9011 park, Exit uses a 5m watchdog suppress.
  FR #1636: autostart/shortcuts pass -SkipTidy (ForceNew replaces the prior tray only). TipForm Restart
  still tidies seats. FR #9509: prior sweep uses timed Win32_Process + Get-Process bob-tray fallback (no bare CIM hang). Lifecycle lines append to %LOCALAPPDATA%\Bobiverse\tray-lifecycle.log.
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',   # '' = installed root / discovered <ai root>\bob (t780u)
    [string]$ServiceName = 'ircBob',
    [string]$BobHome = '',
    [string]$MachineId = '',
    [switch]$ForceNew,
    # #32 / FR #1636: do not run Stop-BobSystrayPriorAgents (kills grok.exe seats, Grok Bot, Watch-AgentHealth).
    # Also honoured via env BOBIVERSE_NO_TIDY=1 (set by Install-Bob for quiet/MSI installs).
    [switch]$SkipTidy,
    # FR #3987: Install-Bob / MSI CA owns Start-Service ircBob; do not Restart-BobTrayService from the tray child.
    # Also honoured via env BOBIVERSE_NO_SERVICE_RESTART=1.
    [switch]$SkipServiceRestart
)

$ErrorActionPreference = 'Continue'
# FR #1636 / #1642: shared lifecycle writer lives in tools\BobTrayLifecycle.ps1 when composed.
$__life = Join-Path (Split-Path -Parent $PSScriptRoot) 'tools\BobTrayLifecycle.ps1'
if (-not (Test-Path -LiteralPath $__life)) { $__life = Join-Path $PSScriptRoot '..\tray\tools\BobTrayLifecycle.ps1' }
if (Test-Path -LiteralPath $__life) { . $__life }
if (-not (Get-Command Write-BobTrayLifecycleEvent -ErrorAction SilentlyContinue)) {
    function Write-BobTrayLifecycleEvent {
        param([string]$Event, [hashtable]$Fields = @{})
        try {
            $dir = Join-Path $env:LOCALAPPDATA 'Bobiverse'
            New-Item -ItemType Directory -Force -Path $dir | Out-Null
            $line = [ordered]@{
                ts    = (Get-Date).ToUniversalTime().ToString('o')
                event = $Event
                pid   = $PID
                user  = $env:USERNAME
            }
            foreach ($k in $Fields.Keys) { $line[$k] = $Fields[$k] }
            Add-Content -LiteralPath (Join-Path $dir 'tray-lifecycle.log') -Value (($line | ConvertTo-Json -Compress)) -Encoding utf8
        } catch { }
    }
}
# Back-compat alias used by FR #1636 Start-BobTray body.
function Write-BobTrayLifecycle { param([string]$Event, [hashtable]$Fields = @{}); Write-BobTrayLifecycleEvent -Event $Event -Fields $Fields }

# t780u: no hard-coded C:\ai. Installed: this script lives in <install>\scripts, so the install root is its parent. Otherwise the
# <drive>:\ai root is discovered on the fixed disks (Bobiverse-Common.ps1; BOB_AI_ROOT overrides).
if (-not $InstallRoot) {
    $selfRoot = Split-Path -Parent $PSScriptRoot
    $cm = Join-Path $PSScriptRoot 'Bobiverse-Common.ps1'
    if (Test-Path -LiteralPath (Join-Path $selfRoot 'tools\Watch-BobTray.ps1')) { $InstallRoot = $selfRoot }
    elseif (Test-Path -LiteralPath $cm) { . $cm; $InstallRoot = Get-BobiverseProductRoot -Product bob }
    else { $InstallRoot = $selfRoot }
}
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot)
# The tray (vendored Watch-BobTray.ps1) resolves sibling products through BOB_AI_ROOT instead of a baked-in C:\ai.
if (-not $env:BOB_AI_ROOT -and (Split-Path -Leaf $InstallRoot) -ieq 'bob') { $env:BOB_AI_ROOT = Split-Path -Parent $InstallRoot }

$tray = Join-Path $InstallRoot 'tools\Watch-BobTray.ps1'
if (-not (Test-Path -LiteralPath $tray)) {
    # Dev fallback: vendored tree next to scripts\
    $repo = Split-Path -Parent $PSScriptRoot
    $trayDir = Join-Path $repo 'third_party\bob-tray'
    foreach ($cand in @((Join-Path $repo 'tray'), (Join-Path (Split-Path -Parent $repo) 'bob\tray'), $trayDir)) {   # t829u: bob\tray is the first-class source
        if (Test-Path -LiteralPath (Join-Path $cand 'tools\Watch-BobTray.ps1')) { $trayDir = $cand; break }
    }
    $alt = Join-Path $trayDir 'tools\Watch-BobTray.ps1'
    if (Test-Path -LiteralPath $alt) {
        $InstallRoot = [IO.Path]::GetFullPath($trayDir)
        $tray = Join-Path $InstallRoot 'tools\Watch-BobTray.ps1'
    }
}
if (-not (Test-Path -LiteralPath $tray)) {
    Write-Error "missing TipForm tray: $InstallRoot\tools\Watch-BobTray.ps1 (sync/pack bob)"
    exit 1
}

if (-not $MachineId) {
    $MachineId = ([string]$env:BOB_MACHINE_ID).Trim()
}
if (-not $MachineId) {
    $MachineId = ($env:COMPUTERNAME -replace '[^A-Za-z0-9_-]+', '-').Trim('-_').ToLowerInvariant()
} else {
    $MachineId = ($MachineId -replace '[^A-Za-z0-9_-]+', '-').Trim('-_').ToLowerInvariant()
}

if (-not $BobHome) {
    $BobHome = Join-Path $env:USERPROFILE '.bobiverse'
}
$bridge = Join-Path $env:USERPROFILE '.grok\bob-bridge'
New-Item -ItemType Directory -Force -Path $BobHome, $bridge | Out-Null

$env:BOB_MACHINE_ID = $MachineId
$env:BOB_BRIDGE_HOME = $bridge
$env:BOB_IRC_HOME = $BobHome
$env:BOB_HOME = $BobHome
if (-not $env:BOBIVERSE_BOB_VERSION) {
    foreach ($vf in @(
            (Join-Path $InstallRoot 'VERSION'),
            (Join-Path (Split-Path -Parent $PSScriptRoot) 'src\VERSION'),
            (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\VERSION')   # t773u split repo
        )) {
        if ($vf -and (Test-Path -LiteralPath $vf)) {
            $env:BOBIVERSE_BOB_VERSION = ([string](Get-Content -LiteralPath $vf -TotalCount 1)).Trim()
            break
        }
    }
}

# One TipForm only: stop other Watch-BobTray / seat wrappers (and legacy minimal Start-BobTray hosts).
# FR #9509: never bare Get-CimInstance Win32_Process here - hung CIM stalls ForceNew with no bob-tray.exe.
if (-not (Get-Command Get-BobTrayPriorProcessHits -ErrorAction SilentlyContinue)) {
    # Lifecycle may be missing in sparse trees; define a minimal timed+fallback copy (FR #10559 rules).
    function Get-BobTrayPriorProcessHits {
        param([int]$TimeoutSec = 8, [int]$ExcludePid = 0, [string]$InstallRoot = '', [object[]]$Procs = @())
        if ($ExcludePid -le 0) { $ExcludePid = $PID }
        $toolsPrefix = ''
        if ($InstallRoot) {
            try { $toolsPrefix = [IO.Path]::GetFullPath((Join-Path $InstallRoot 'tools')) } catch { $toolsPrefix = Join-Path $InstallRoot 'tools' }
        }
        $hits = New-Object System.Collections.Generic.List[object]
        $snapshot = @()
        if ($Procs -and $Procs.Count -gt 0) {
            $snapshot = @($Procs)
        } else {
            try {
                $scope = New-Object System.Management.ManagementScope
                $query = New-Object System.Management.ObjectQuery 'SELECT ProcessId, ParentProcessId, Name, CommandLine, ExecutablePath FROM Win32_Process'
                $opt = New-Object System.Management.EnumerationOptions
                $opt.Timeout = [TimeSpan]::FromSeconds([Math]::Max(1, $TimeoutSec))
                $opt.ReturnImmediately = $false
                $searcher = New-Object System.Management.ManagementObjectSearcher($scope, $query, $opt)
                foreach ($mo in @($searcher.Get())) {
                    $snapshot += [pscustomobject]@{
                        ProcessId = [int]$mo['ProcessId']; ParentProcessId = [int]$mo['ParentProcessId']
                        Name = [string]$mo['Name']; CommandLine = [string]$mo['CommandLine']; ExecutablePath = [string]$mo['ExecutablePath']
                    }
                }
            } catch { }
        }
        $exclude = New-Object 'System.Collections.Generic.HashSet[int]'
        [void]$exclude.Add($ExcludePid)
        $byPid = @{}
        foreach ($r in $snapshot) {
            $rowPid = 0
            try { $rowPid = [int]$r.ProcessId } catch { continue }
            if ($rowPid -le 0) { continue }
            $pp = 0
            try { $pp = [int]$r.ParentProcessId } catch { $pp = 0 }
            $byPid[$rowPid] = $pp
        }
        $cur = $ExcludePid
        for ($d = 0; $d -lt 64; $d++) {
            if (-not $byPid.ContainsKey($cur)) { break }
            $parent = $byPid[$cur]
            if ($parent -le 0 -or $exclude.Contains($parent)) { break }
            [void]$exclude.Add($parent)
            $cur = $parent
        }
        foreach ($row in $snapshot) {
            $procId = 0
            try { $procId = [int]$row.ProcessId } catch { continue }
            if ($exclude.Contains($procId)) { continue }
            $cmd = [string]$row.CommandLine
            $name = [string]$row.Name
            $exe = [string]$row.ExecutablePath
            $ok = $false
            if ($name -ieq 'bob-tray.exe') {
                if (-not $toolsPrefix -or -not $exe -or $exe.StartsWith($toolsPrefix, [StringComparison]::OrdinalIgnoreCase)) { $ok = $true }
            } elseif ($cmd -match '(?i)\b(powershell|pwsh)\b' -and $cmd -match '(?i)(-File|-f)\s+("([^"]+)"|[^\s]+)') {
                $fileArg = $Matches[3]
                if (-not $fileArg) { $fileArg = $Matches[2] }
                $fileArg = $fileArg.Trim().Trim('"').TrimEnd()
                if ($fileArg -match 'Watch-BobTray\.ps1\s*$' -or $fileArg -match '_Watch-BobTray-.+\.ps1\s*$' -or $fileArg -match 'Start-BobTray\.ps1\s*$') { $ok = $true }
            }
            if ($ok) {
                $hits.Add([pscustomobject]@{ ProcessId = $procId; Name = $name; CommandLine = $cmd; ExecutablePath = $exe; Source = 'wmi-timed' })
            }
        }
        if ($hits.Count -eq 0 -and -not ($Procs -and $Procs.Count -gt 0)) {
            try {
                foreach ($p in @(Get-Process -Name 'bob-tray' -ErrorAction SilentlyContinue)) {
                    if ($exclude.Contains([int]$p.Id)) { continue }
                    $hits.Add([pscustomobject]@{ ProcessId = [int]$p.Id; Name = 'bob-tray.exe'; CommandLine = ''; Source = 'get-process' })
                }
            } catch { }
        }
        return @($hits.ToArray())
    }
}
$prior = @(Get-BobTrayPriorProcessHits -TimeoutSec 8 -ExcludePid $PID -InstallRoot $InstallRoot | Where-Object {
        # Keep Start-BobTray self out even when CommandLine matched loosely.
        -not ($_.CommandLine -and $_.CommandLine -match 'Start-BobTray\.ps1' -and $_.CommandLine -match [regex]::Escape($MyInvocation.MyCommand.Path))
    })
if ($ForceNew -or $prior.Count -gt 0) {
    foreach ($p in $prior) {
        $stopPid = 0
        try { $stopPid = [int]$p.ProcessId } catch { continue }
        if ((Get-Command Test-BobTrayProcessHasSeatChildren -ErrorAction SilentlyContinue) -and
            (Test-BobTrayProcessHasSeatChildren -ParentProcessId $stopPid)) {
            Write-Host ("INFO skip prior tray stop pid={0} (parents TipForm seats, FR #9205)" -f $stopPid)
            continue
        }
        try {
            Stop-Process -Id $stopPid -Force -ErrorAction SilentlyContinue
            Write-Host ("INFO stopped prior tray pid={0} source={1}" -f $p.ProcessId, $(if ($p.Source) { $p.Source } else { 'n/a' }))
        } catch { }
    }
    Start-Sleep -Milliseconds 600
}

# Prefer Start-BobFleetTray when present (tidy + ircBob restart); else Watch-BobTray direct.
$fleetStart = Join-Path $InstallRoot 'tools\Start-BobFleetTray.ps1'
# FR #1642: a fresh start re-arms the unexpected-exit watchdog.
if (Get-Command Clear-BobTrayWatchdogSuppress -ErrorAction SilentlyContinue) { Clear-BobTrayWatchdogSuppress }
if (Test-Path -LiteralPath $fleetStart) {
    $noTidy = $SkipTidy.IsPresent -or ([string]$env:BOBIVERSE_NO_TIDY).Trim() -eq '1'
    $noSvcRestart = $SkipServiceRestart.IsPresent -or ([string]$env:BOBIVERSE_NO_SERVICE_RESTART).Trim() -eq '1'
    if ($noTidy) { Write-Host 'INFO tray start: SkipTidy (seats and Grok Bot are left running)' }
    if ($noSvcRestart) { Write-Host 'INFO tray start: SkipServiceRestart (FR #3987; caller owns ircBob start)' }
    Write-BobTrayLifecycle -Event 'start' -Fields @{
        installRoot = $InstallRoot
        machineId   = $MachineId
        forceNew    = [bool]$ForceNew
        skipTidy    = [bool]$noTidy
        skipServiceRestart = [bool]$noSvcRestart
        via         = 'Start-BobFleetTray'
    }
    & $fleetStart -RepoRoot $InstallRoot -ForceNew:$ForceNew -SkipTidy:$noTidy -SkipServiceRestart:$noSvcRestart
    $code = $LASTEXITCODE
    Write-BobTrayLifecycle -Event 'start-exit' -Fields @{ exitCode = $code; skipTidy = [bool]$noTidy; skipServiceRestart = [bool]$noSvcRestart }
    exit $code
}

Write-BobTrayLifecycle -Event 'start' -Fields @{
    installRoot = $InstallRoot
    machineId   = $MachineId
    forceNew    = [bool]$ForceNew
    skipTidy    = [bool]$SkipTidy
    via         = 'Watch-BobTray-direct'
}
& $tray -RepoRoot $InstallRoot
$code = $LASTEXITCODE
Write-BobTrayLifecycle -Event 'start-exit' -Fields @{ exitCode = $code }
exit $code
