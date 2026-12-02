#Requires -Version 5.1
# t794u/t798u: tray lifecycle helpers (dot-sourced by Watch-BobTray.ps1 and Start-BobFleetTray.ps1). ASCII-only for PS 5.1.
# The tray never updates anything: the ircBob service (Start-Bob -> Update-BobiverseService / work-tree sync) does the update.

function Test-BobTrayServiceName {
    param([string]$Name)
    return [bool]($Name -match '^[A-Za-z0-9_.-]{1,64}$')
}

function Start-BobTrayDetached {
    # Start a hidden, windowless process and return IMMEDIATELY (fire and forget: never waited for, never read from).
    # -Launcher is for tests; the default is [Diagnostics.Process]::Start with CreateNoWindow.
    param([Parameter(Mandatory)][string]$FilePath, [string]$Arguments = '', [scriptblock]$Launcher = $null)
    if ($Launcher) { return (& $Launcher $FilePath $Arguments) }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FilePath
    $psi.Arguments = $Arguments
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
    $p = [System.Diagnostics.Process]::Start($psi)
    if ($p) { return [int]$p.Id }
    return 0
}

function Stop-BobTrayService {
    # Fire and forget: `sc.exe stop <name>` in its own process. We do not wait for the service to finish stopping.
    param([string]$ServiceName = 'ircBob', [scriptblock]$Launcher = $null)
    if (-not (Test-BobTrayServiceName $ServiceName)) { return 0 }
    $sc = Join-Path $env:SystemRoot 'System32\sc.exe'
    return (Start-BobTrayDetached -FilePath $sc -Arguments ('stop {0}' -f $ServiceName) -Launcher $Launcher)
}

function Restart-BobTrayService {
    # Detached helper (stop, wait for STOPPED, start) so the caller never blocks on the service.
    param([string]$ServiceName = 'ircBob', [string]$ToolsDir = '', [scriptblock]$Launcher = $null)
    if (-not (Test-BobTrayServiceName $ServiceName)) { return 0 }
    if (-not $ToolsDir) { $ToolsDir = $PSScriptRoot }
    $helper = Join-Path $ToolsDir 'Invoke-BobTrayServiceControl.ps1'
    if (-not (Test-Path -LiteralPath $helper) -and -not $Launcher) { return 0 }
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $argLine = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" -Action Restart -ServiceName {1}' -f $helper, $ServiceName
    return (Start-BobTrayDetached -FilePath $ps -Arguments $argLine -Launcher $Launcher)
}

function Invoke-BobTrayExitSequence {
    <#
      Exit order (t798u / FR #9034): 1 close every dialog and dispose the tray icon IMMEDIATELY,
      2 exit the UI loop. TipForm Exit must NOT stop ircBob (ear is a machine service).
      -StopService is optional for legacy callers; when omitted or $null the step is skipped.
      Each step is isolated: a failing step never skips the next.
      Returns the names of the steps in the order they ran.
    #>
    param(
        [Parameter(Mandatory)][scriptblock]$CloseDialogs,
        [Parameter(Mandatory)][scriptblock]$DisposeIcon,
        [Parameter(Mandatory)][scriptblock]$ExitUi,
        [scriptblock]$StopService = $null
    )
    $ran = New-Object System.Collections.Generic.List[string]
    $steps = @(
        @('close-dialogs', $CloseDialogs),
        @('dispose-icon', $DisposeIcon),
        @('exit-ui', $ExitUi)
    )
    # FR #9034: do not stop ircBob on TipForm Exit; optional legacy StopService only when passed.
    if ($null -ne $StopService) {
        $steps += ,@('stop-service', $StopService)
    }
    foreach ($step in $steps) {
        $ran.Add([string]$step[0])
        try { & $step[1] } catch { }
    }
    return $ran.ToArray()
}

function Get-BobTrayLifecycleDir {
    $dir = Join-Path $env:LOCALAPPDATA 'Bobiverse'
    New-Item -ItemType Directory -Force -Path $dir -ErrorAction SilentlyContinue | Out-Null
    return $dir
}

function Write-BobTrayLifecycleEvent {
    # FR #1636 / #1642: append one JSON line to %LOCALAPPDATA%\Bobiverse\tray-lifecycle.log
    param(
        [Parameter(Mandatory)][string]$Event,
        [hashtable]$Fields = @{}
    )
    try {
        $dir = Get-BobTrayLifecycleDir
        $line = [ordered]@{
            ts    = (Get-Date).ToUniversalTime().ToString('o')
            event = $Event
            pid   = $PID
            user  = $env:USERNAME
        }
        foreach ($k in @($Fields.Keys)) { $line[$k] = $Fields[$k] }
        Add-Content -LiteralPath (Join-Path $dir 'tray-lifecycle.log') -Value (($line | ConvertTo-Json -Compress)) -Encoding utf8
    }
    catch { }
}

function Get-BobTrayWatchdogSuppressPath {
    return (Join-Path (Get-BobTrayLifecycleDir) 'tray-watchdog.suppress')
}

function Set-BobTrayWatchdogSuppress {
    # Intentional TipForm Exit: watchdog must not relaunch until cleared or TTL expires (FR #1642).
    param([string]$Reason = 'Exit', [int]$TtlMinutes = 1440)
    try {
        $path = Get-BobTrayWatchdogSuppressPath
        $doc = @{
            ts           = (Get-Date).ToUniversalTime().ToString('o')
            reason       = $Reason
            pid          = $PID
            ttl_minutes  = $TtlMinutes
            until        = (Get-Date).ToUniversalTime().AddMinutes($TtlMinutes).ToString('o')
        }
        Set-Content -LiteralPath $path -Value ($doc | ConvertTo-Json -Compress) -Encoding utf8
        Write-BobTrayLifecycleEvent -Event 'watchdog-suppress' -Fields @{ reason = $Reason; ttlMinutes = $TtlMinutes }
    }
    catch { }
}

function Clear-BobTrayWatchdogSuppress {
    try {
        $path = Get-BobTrayWatchdogSuppressPath
        if (Test-Path -LiteralPath $path) {
            Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
            Write-BobTrayLifecycleEvent -Event 'watchdog-suppress-clear' -Fields @{}
        }
    }
    catch { }
}

function Test-BobTrayWatchdogSuppressed {
    param([datetime]$Now = (Get-Date).ToUniversalTime())
    $path = Get-BobTrayWatchdogSuppressPath
    if (-not (Test-Path -LiteralPath $path)) { return $false }
    try {
        $raw = Get-Content -LiteralPath $path -Raw -ErrorAction Stop
        $doc = $raw | ConvertFrom-Json
        $until = [datetime]::Parse([string]$doc.until, $null, [System.Globalization.DateTimeStyles]::RoundtripKind)
        if ($until.Kind -eq [DateTimeKind]::Unspecified) { $until = [DateTime]::SpecifyKind($until, [DateTimeKind]::Utc) }
        return ($Now -lt $until.ToUniversalTime())
    }
    catch {
        return $true
    }
}

function Test-BobTrayExeParked {
    # FR #9011 / #9146: bob-tray.exe renamed aside while Watch TipForm owns the icon
    # (clickfix-park / clickfalse-park / clicktrue-park). TipForm Exit under park must
    # use a short watchdog suppress so Watch can recover TipForm within minutes.
    param([string]$Root)
    if (-not $Root) { return $false }
    $tools = Join-Path $Root 'tools'
    foreach ($name in @('bob-tray.exe.clickfix-park', 'bob-tray.exe.clickfalse-park', 'bob-tray.exe.clicktrue-park')) {
        if ([IO.File]::Exists((Join-Path $tools $name))) { return $true }
    }
    return $false
}

function Test-BobTrayIntentionalExeParkPresent {
    # FR #9199: clickfalse/clicktrue park means TipForm Watch owns the UI.
    # Sync/ForceNew/hotpatch must not leave a live tools\bob-tray.exe beside it.
    # Distinct from bob-tray.exe.clickfix-park (FR #9044 restore-when-missing).
    param([string]$Root)
    if (-not $Root) { return $false }
    $tools = Join-Path $Root 'tools'
    foreach ($leaf in @('bob-tray.exe.clickfalse-park', 'bob-tray.exe.clicktrue-park')) {
        if ([IO.File]::Exists((Join-Path $tools $leaf))) { return $true }
    }
    return $false
}

function Remove-BobTrayLiveExeWhileParked {
    # FR #9199: if intentional park is present and live bob-tray.exe exists, remove the live exe.
    # Keeps the park file. Safe no-op when not parked or live already absent.
    param([string]$Root)
    $out = [pscustomobject]@{ Parked = $false; Removed = $false; Live = $null; Park = $null }
    if (-not $Root) { return $out }
    $tools = Join-Path $Root 'tools'
    $live = Join-Path $tools 'bob-tray.exe'
    $out.Live = $live
    if (-not (Test-BobTrayIntentionalExeParkPresent -Root $Root)) { return $out }
    $out.Parked = $true
    foreach ($leaf in @('bob-tray.exe.clickfalse-park', 'bob-tray.exe.clicktrue-park')) {
        $p = Join-Path $tools $leaf
        if ([IO.File]::Exists($p)) { $out.Park = $p; break }
    }
    if (-not [IO.File]::Exists($live)) { return $out }
    try {
        [IO.File]::Delete($live)
        $out.Removed = -not [IO.File]::Exists($live)
    } catch {
        try {
            Remove-Item -LiteralPath $live -Force -ErrorAction Stop
            $out.Removed = -not [IO.File]::Exists($live)
        } catch {
            $out.Removed = $false
        }
    }
    return $out
}

function Test-BobTrayProcessHasSeatChildren {
    # FR #9205: true when ParentProcessId has a child whose CommandLine looks like a TipForm seat
    # (bob-worker.exe / bob_worker.py / seat-wrapper). Killing that parent drops OpenCode seats.
    param([Parameter(Mandatory)][int]$ParentProcessId)
    if ($ParentProcessId -le 0) { return $false }
    try {
        $kids = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
                [int]$_.ParentProcessId -eq $ParentProcessId -and $_.CommandLine -and (
                    $_.CommandLine -match '(?i)bob-worker\.exe' -or
                    $_.CommandLine -match '(?i)bob_worker\.py' -or
                    $_.CommandLine -match '(?i)seat-wrapper' -or
                    $_.CommandLine -match '(?i)opencode.*seat' -or
                    ($_.Name -match '(?i)^bob-worker')
                )
            })
        return ($kids.Count -gt 0)
    } catch {
        return $false
    }
}

function Stop-BobTrayProcessesProtectingSeats {
    # FR #9205: stop bob-tray.exe processes only when they do not parent live TipForm seats.
    # Prefer file-delete of staged exe (Remove-BobTrayLiveExeWhileParked) over kill while seats run.
    param([string]$Root = '')
    $out = [pscustomobject]@{ Killed = 0; SkippedForSeats = 0; Examined = 0 }
    $procs = @()
    try { $procs = @(Get-Process -Name 'bob-tray' -ErrorAction SilentlyContinue) } catch { $procs = @() }
    foreach ($pr in $procs) {
        $out.Examined++
        # Never assign $pid / $PID --- automatic read-only in WinPS 5.1 (MRB #9206 FAIL).
        $trayPid = 0
        try { $trayPid = [int]$pr.Id } catch { continue }
        if ($trayPid -le 0) { continue }
        if (Test-BobTrayProcessHasSeatChildren -ParentProcessId $trayPid) {
            $out.SkippedForSeats++
            continue
        }
        try {
            Stop-Process -Id $trayPid -Force -ErrorAction SilentlyContinue
            $out.Killed++
        } catch { }
    }
    return $out
}

function Restore-BobTrayExeFromClickfixPark {
    # FR #9044: tools\bob-tray.exe missing while tools\bob-tray.exe.clickfix-park remains.
    # Test-Path is falsely False on that dotted name. File.Copy restores the live exe and keeps the park.
    # FR #9199: never restore (or keep) live when clickfalse/clicktrue intentional park is present.
    param([string]$Root)
    if (-not $Root) { return $null }
    $tools = Join-Path $Root 'tools'
    $live = Join-Path $tools 'bob-tray.exe'
    $park = Join-Path $tools 'bob-tray.exe.clickfix-park'
    if (Test-BobTrayIntentionalExeParkPresent -Root $Root) {
        [void](Remove-BobTrayLiveExeWhileParked -Root $Root)
        return $null
    }
    if ([IO.File]::Exists($live)) { return $live }
    if (-not [IO.File]::Exists($park)) { return $null }
    try {
        [IO.File]::Copy($park, $live, $false)
    } catch {
        return $null
    }
    if ([IO.File]::Exists($live) -and [IO.File]::Exists($park)) { return $live }
    return $null
}


function Get-BobTrayPriorProcessHits {
    <#
      FR #9509: Start-BobTray / ForceNew prior sweep must not hang forever on
      Get-CimInstance Win32_Process (same CIM class that stalls prior-clean on
      marchhare). Use EnumerationOptions.Timeout, then non-CIM Get-Process
      bob-tray fallback so ForceNew can still kill a stuck TipForm.
      FR #10559: exclude $PID and ancestor chain; match only host-shaped tray
      processes (not unrelated shells that mention tray script names).
    #>
    param(
        [int]$TimeoutSec = 8,
        [int]$ExcludePid = 0,
        [string]$InstallRoot = '',
        [object[]]$Procs = @()
    )
    if ($ExcludePid -le 0) { $ExcludePid = $PID }
    $toolsPrefix = ''
    if ($InstallRoot) {
        try { $toolsPrefix = [IO.Path]::GetFullPath((Join-Path $InstallRoot 'tools')) } catch { $toolsPrefix = Join-Path $InstallRoot 'tools' }
    }
    function Test-BobTrayPriorHostShape {
        param([string]$Cmd, [string]$Name, [string]$Exe)
        $n = [string]$Name
        if ($n -ieq 'bob-tray.exe') {
            if (-not $toolsPrefix) { return $true }
            if (-not $Exe) { return $true }
            return $Exe.StartsWith($toolsPrefix, [StringComparison]::OrdinalIgnoreCase)
        }
        if (-not $Cmd) { return $false }
        if ($Cmd -match '(?i)(^|[\\/])bob-tray\.exe(\s|$|")') { return $true }
        if ($Cmd -match '(?i)\b(powershell|pwsh)\b' -and $Cmd -match '(?i)(-File|-f)\s+("([^"]+)"|[^\s]+)') {
            $fileArg = $Matches[3]
            if (-not $fileArg) { $fileArg = $Matches[2] }
            $fileArg = $fileArg.Trim().Trim('"').TrimEnd()
            if ($fileArg -match 'Watch-BobTray\.ps1\s*$') { return $true }
            if ($fileArg -match '_Watch-BobTray-.+\.ps1\s*$') { return $true }
            if ($fileArg -match 'Start-BobTray\.ps1\s*$') { return $true }
        }
        # conhost.exe hosts hidden powershell -File Start-BobTray.ps1 (Start-BobTrayInteractive).
        if ($n -ieq 'conhost.exe' -and $Cmd -match '(?i)(-File|-f)\s+("([^"]+)"|[^\s]+)') {
            $fileArg = $Matches[3]
            if (-not $fileArg) { $fileArg = $Matches[2] }
            $fileArg = $fileArg.Trim().Trim('"').TrimEnd()
            if ($fileArg -match 'Start-BobTray\.ps1\s*$') { return $true }
        }
        return $false
    }
    function Get-BobTrayAncestorExcludeSet {
        param([object[]]$Rows, [int]$RootPid, [int]$MaxDepth = 64)
        $exclude = New-Object 'System.Collections.Generic.HashSet[int]'
        [void]$exclude.Add($RootPid)
        if (-not $Rows -or $Rows.Count -eq 0) { return $exclude }
        $byPid = @{}
        foreach ($r in $Rows) {
            $rowPid = 0
            try { $rowPid = [int]$r.ProcessId } catch { continue }
            if ($rowPid -le 0) { continue }
            $pp = 0
            try { $pp = [int]$r.ParentProcessId } catch { $pp = 0 }
            $byPid[$rowPid] = $pp
        }
        $cur = $RootPid
        $depth = 0
        while ($depth -lt $MaxDepth) {
            if (-not $byPid.ContainsKey($cur)) { break }
            $parent = $byPid[$cur]
            if ($parent -le 0 -or $exclude.Contains($parent)) { break }
            [void]$exclude.Add($parent)
            $cur = $parent
            $depth++
        }
        return $exclude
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
                    ProcessId       = [int]$mo['ProcessId']
                    ParentProcessId = [int]$mo['ParentProcessId']
                    Name            = [string]$mo['Name']
                    CommandLine     = [string]$mo['CommandLine']
                    ExecutablePath  = [string]$mo['ExecutablePath']
                }
            }
        } catch { $snapshot = @() }
    }
    $exclude = Get-BobTrayAncestorExcludeSet -Rows $snapshot -RootPid $ExcludePid
    foreach ($row in $snapshot) {
        $procId = 0
        try { $procId = [int]$row.ProcessId } catch { continue }
        if ($exclude.Contains($procId)) { continue }
        $cmd = [string]$row.CommandLine
        $name = [string]$row.Name
        $exe = [string]$row.ExecutablePath
        if (Test-BobTrayPriorHostShape -Cmd $cmd -Name $name -Exe $exe) {
            $src = if ($Procs -and $Procs.Count -gt 0) { 'synthetic' } else { 'wmi-timed' }
            $hits.Add([pscustomobject]@{ ProcessId = $procId; Name = $name; CommandLine = $cmd; ExecutablePath = $exe; Source = $src })
        }
    }
    if ($hits.Count -gt 0 -or ($Procs -and $Procs.Count -gt 0)) { return @($hits.ToArray()) }
    # Non-CIM fallback: Name only (no CommandLine). Enough to unblock ForceNew when WMI hangs/times out empty.
    try {
        foreach ($p in @(Get-Process -Name 'bob-tray' -ErrorAction SilentlyContinue)) {
            if ($exclude.Contains([int]$p.Id)) { continue }
            # WinPS 5.1: try/catch is not a valid hashtable-value expression (blocks ForceNew after #9528).
            $exePath = ''
            try { $exePath = [string]$p.Path } catch { $exePath = '' }
            if ($toolsPrefix -and $exePath -and -not $exePath.StartsWith($toolsPrefix, [StringComparison]::OrdinalIgnoreCase)) { continue }
            $hits.Add([pscustomobject]@{
                    ProcessId      = [int]$p.Id
                    Name           = 'bob-tray.exe'
                    CommandLine    = ''
                    ExecutablePath = $exePath
                    Source         = 'get-process'
                })
        }
    } catch { }
    return @($hits.ToArray())
}

function Get-BobTrayStaleSilentReaperProcessIds {
    <#
      FR #12126 / #12130: bob-tray processes born before a pre-sync ForceNew still run the in-memory SilentProcessReaper
      without Start-Bob.ps1 exempt until they exit (receipts #12115 pid 44520, #12126 pid 47472, #12130 pid 33112, #12136 pid 24520, #12144 pid 22104 flamingo; class #12122).
    #>
    param([Parameter(Mandatory)][datetime]$NotBeforeUtc)
    $stale = New-Object System.Collections.Generic.List[int]
    foreach ($p in @(Get-Process -Name 'bob-tray' -ErrorAction SilentlyContinue)) {
        try {
            if ($p.StartTime.ToUniversalTime() -lt $NotBeforeUtc) {
                $stale.Add([int]$p.Id)
            }
        } catch { }
    }
    return @($stale.ToArray())
}

function Wait-BobTraySilentWatchdogForceNewSettle {
    <#
      FR #12122 / #12126 / #12130: after pre-sync ForceNew the old bob-tray can coexist with the new tray and still reap
      Start-Bob.ps1 for up to ~180s (SilentProcessReaper.SilentSec). Pulse stdout and wait until no stale bob-tray
      remains (receipts #12115 pid 44520, #12122 pid 41892, #12126 pid 47472, #12130 pid 33112, #12146 pid 13616 flamingo).
      remains (receipts #12115 pid 44520, #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12506 pid 27692, #12647 pid 19020 flamingo).
      remains (receipts #12115 pid 44520, #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12506 pid 27692, #12647 pid 19020, #12655 pid 44820 flamingo).
      remains (receipts #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12506 pid 27692 flamingo).
      remains (receipts #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12155 pid 44048, #12323 pid 27744 flamingo).
      remains (receipts #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12168 pid 33244, #12228 pid 36212 flamingo).
      remains (receipts #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12155 pid 44048, #12168 pid 33244 flamingo).
      remains (receipts #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12155 pid 44048 flamingo).
    #>
    param(
        [Parameter(Mandatory)][datetime]$NotBeforeUtc,
        [int]$TimeoutSec = 195,
        [string]$LogTag = 'FR #12130'
    )
    if ($TimeoutSec -lt 15) { $TimeoutSec = 15 }
    if ($TimeoutSec -gt 240) { $TimeoutSec = 240 }
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSec)
    $beatSec = 30
    while ([DateTime]::UtcNow -lt $deadline) {
        $stale = @(Get-BobTrayStaleSilentReaperProcessIds -NotBeforeUtc $NotBeforeUtc)
        if ($stale.Count -eq 0) {
            $freshPid = 0
            foreach ($p in @(Get-Process -Name 'bob-tray' -ErrorAction SilentlyContinue)) {
                try {
                    if ($p.StartTime.ToUniversalTime() -ge $NotBeforeUtc) {
                        $freshPid = [int]$p.Id
                        break
                    }
                } catch { }
            }
            if ($freshPid -gt 0) {
                Write-Host ("INFO {0} pre-sync tray settle ok fresh_pid={1}" -f $LogTag, $freshPid)
            } else {
                Write-Host ("INFO {0} pre-sync tray settle ok no stale reaper" -f $LogTag)
            }
            return $true
        }
        foreach ($sid in $stale) {
            $skip = $false
            if (Get-Command Test-BobTrayProcessHasSeatChildren -ErrorAction SilentlyContinue) {
                try { $skip = [bool](Test-BobTrayProcessHasSeatChildren -ParentProcessId $sid) } catch { $skip = $false }
            }
            if ($skip) {
                Write-Host ("INFO {0} pre-sync tray settle skip stop stale pid={1} (seat children)" -f $LogTag, $sid)
                continue
            }
            try {
                Stop-Process -Id $sid -Force -ErrorAction SilentlyContinue
                Write-Host ("INFO {0} pre-sync tray settle stop stale pid={1}" -f $LogTag, $sid)
            } catch { }
        }
        $remain = [Math]::Max(0, [int]($deadline - [DateTime]::UtcNow).TotalSeconds)
        Write-Host ("INFO {0} pre-sync tray settle wait stale={1} remain={2}s (silent-watchdog heartbeat)" -f $LogTag, ($stale -join ','), $remain)
        $sleep = [Math]::Min($beatSec, [Math]::Max(1, $remain))
        Start-Sleep -Seconds $sleep
    }
    return $false
}

function Get-BobTraySilentWatchdogPinNewestUtc {
    <#
      FR #12136: newest mtime among silent-watchdog pins used by ForceNewIfStale (receipt #12136 pid 24520 flamingo).
      FR #12146 / #12168 / #12228: when a stale bob-tray with TipForm seats cannot be stopped, pre-sync settle times out
      but the in-memory SilentProcessReaper can still reap this NSSM Start-Bob wrapper (receipts #12146 pid 13616, #12168 pid 33244,
      #12228 pid 36212 flamingo). Pulse stdout until the 180s quiet window clears while old trays with seats remain,
      or when a live tray skipped ForceNew but still hosts a stale in-memory reaper (FR #12168 / #12228).
    #>
    param([Parameter(Mandatory)][string]$InstallRoot)
    if (-not (Get-Command Get-BobiverseRepoPath -ErrorAction SilentlyContinue)) { return $null }
    $trayBin = Join-Path $InstallRoot 'tools\bob-tray.exe'
    $pinNewest = $null
    $seenPin = @{}
    foreach ($rel in @(
            'bob/scripts/Start-Bob.ps1',
            'common/scripts/silent_process_watchdog.py',
            'common/scripts/Bobiverse-Common.ps1',
            'bob/tray/tools/BobTrayLifecycle.ps1',
            'bob/tray/dialogs/SilentProcessReaper.cs',
            'scripts/Start-Bob.ps1',
            'scripts/silent_process_watchdog.py',
            'scripts/Bobiverse-Common.ps1',
            'tools/BobTrayLifecycle.ps1',
            'dialogs/SilentProcessReaper.cs')) {
        $pp = Get-BobiverseRepoPath -Root $InstallRoot -Rel $rel
        if (-not (Test-Path -LiteralPath $pp)) { continue }
        $ppKey = [string](Resolve-Path -LiteralPath $pp).Path
        if ($seenPin.ContainsKey($ppKey)) { continue }
        $seenPin[$ppKey] = $true
        $m = (Get-Item -LiteralPath $pp).LastWriteTimeUtc
        if (-not $pinNewest -or $m -gt $pinNewest) { $pinNewest = $m }
    }
    if (Test-Path -LiteralPath $trayBin) {
        try {
            $trayMtime = (Get-Item -LiteralPath $trayBin).LastWriteTimeUtc
            if (-not $pinNewest -or $trayMtime -gt $pinNewest) { $pinNewest = $trayMtime }
        } catch { }
    }
    return $pinNewest
}

function Wait-BobStartNssmSilentWatchdogSafePulse {
    <#
      FR #12146 / #12506 / #12647 / #12655: when a stale bob-tray with TipForm seats cannot be stopped, pre-sync settle times out
      but the in-memory SilentProcessReaper can still reap this NSSM Start-Bob wrapper (receipts #12146 pid 13616,
      #12506 pid 27692, #12647 pid 19020, #12655 pid 44820 flamingo). Pulse stdout until the quiet window clears while old trays with
      seats remain, or when settle ok but a live tray is still present until sync heartbeat begins (#12506 / #12647 / #12655).
      FR #12146 / #12506 / #12647: when a stale bob-tray with TipForm seats cannot be stopped, pre-sync settle times out
      #12506 pid 27692, #12647 pid 19020 flamingo). Pulse stdout until the quiet window clears while old trays with
      seats remain, or when settle ok but a live tray is still present until sync heartbeat begins (#12506 / #12647).
      FR #12146 / #12506: when a stale bob-tray with TipForm seats cannot be stopped, pre-sync settle times out
      #12506 pid 27692 flamingo). Pulse stdout until the quiet window clears while old trays with seats remain, or
      when settle ok but a live tray is still present until sync heartbeat begins (#12506).
      FR #12146: when a stale bob-tray with TipForm seats cannot be stopped, pre-sync settle times out
      #12155 pid 44048, #12323 pid 27744 flamingo). Pulse stdout until the 180s quiet window clears while old trays
      with seats remain, when a live tray skipped ForceNew (FR #12155), or whenever any bob-tray is still up during
      pre-sync (FR #12323).
      FR #12146 / #12155 / #12168: when a stale bob-tray with TipForm seats cannot be stopped, pre-sync settle times out
      but the in-memory SilentProcessReaper can still reap this NSSM Start-Bob wrapper (receipts #12146 pid 13616, #12155 pid 44048,
      #12168 pid 33244 flamingo). Pulse stdout until the 180s quiet window clears while old trays with seats remain,
      or when a live tray skipped ForceNew but still hosts a stale in-memory reaper (FR #12155 / #12168).
      but the in-memory SilentProcessReaper can still reap this NSSM Start-Bob wrapper (receipts #12146 pid 13616,
      #12155 pid 44048 flamingo). Pulse stdout until the 180s quiet window clears while old trays with seats remain,
      or when a live tray skipped ForceNew but still hosts a stale in-memory reaper (FR #12155).
    #>
    param(
        [int]$PulseSec = 25,
        [int]$TotalSec = 185,
        [string]$LogTag = 'FR #12146 pre-sync'
    )
    if ($PulseSec -lt 5) { $PulseSec = 5 }
    if ($TotalSec -lt 30) { $TotalSec = 30 }
    if ($TotalSec -gt 240) { $TotalSec = 240 }
    $deadline = [DateTime]::UtcNow.AddSeconds($TotalSec)
    while ([DateTime]::UtcNow -lt $deadline) {
        $remain = [Math]::Max(0, [int]($deadline - [DateTime]::UtcNow).TotalSeconds)
        Write-Host ("INFO {0} nssm Start-Bob silent-watchdog safe-pulse remain={1}s" -f $LogTag, $remain)
        $sleep = [Math]::Min($PulseSec, [Math]::Max(1, $remain))
        Start-Sleep -Seconds $sleep
    }
}

function Invoke-BobTrayRecompileSilentReaperIfBehindBinary {
    <#
      FR #12303 / FR #12333: compile bob-tray.exe when SilentProcessReaper.cs on disk is newer than tools\bob-tray.exe.
      ForceNew alone keeps the old in-memory reaper (receipts #12303 marchhare pid 20648; #12333 flamingo pid 50184
      class #12091/#12106 Start-Bob pre-sync ForceNew without recompile).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$LogTag = 'FR #12333'
    )
    if (-not (Get-Command Get-BobiverseRepoPath -ErrorAction SilentlyContinue)) { return $false }
    $trayBin = Join-Path $InstallRoot 'tools\bob-tray.exe'
    if (-not (Test-Path -LiteralPath $trayBin)) { return $false }
    $reaperCs = $null
    foreach ($relCs in @('bob/tray/dialogs/SilentProcessReaper.cs', 'dialogs/SilentProcessReaper.cs')) {
        $csPath = Get-BobiverseRepoPath -Root $InstallRoot -Rel $relCs
        if (Test-Path -LiteralPath $csPath) {
            $reaperCs = $csPath
            break
        }
    }
    if (-not $reaperCs) { return $false }
    try {
        $csUtc = (Get-Item -LiteralPath $reaperCs).LastWriteTimeUtc
        $exeUtc = (Get-Item -LiteralPath $trayBin).LastWriteTimeUtc
        if ($csUtc -le $exeUtc) { return $false }
    } catch { return $false }
    $bd = Join-Path $InstallRoot 'scripts\Build-BobDialogs.ps1'
    if (-not (Test-Path -LiteralPath $bd)) {
        $bd = Get-BobiverseRepoPath -Root $InstallRoot -Rel 'bob/scripts/Build-BobDialogs.ps1'
    }
    if (-not (Test-Path -LiteralPath $bd)) { return $false }
    $dlgDir = Join-Path $InstallRoot 'dialogs'
    if (-not (Test-Path -LiteralPath $dlgDir)) {
        $dlgDir = Split-Path -Parent $reaperCs
    }
    try {
        [void](& $bd -RepoRoot $InstallRoot -OutDir (Join-Path $InstallRoot 'tools') -SourceDir $dlgDir)
        Write-Host ("INFO {0} compiled bob-tray.exe (SilentProcessReaper.cs newer than tray binary)" -f $LogTag)
        return $true
    } catch {
        Write-Host ("WARN {0} reaper recompile: {1}" -f $LogTag, $_.Exception.Message)
        return $false
    }
}

# FR #12153 pid 51320 flamingo.
function Invoke-BobTraySilentWatchdogForceNewIfStale {
    <#
      FR #12069 / #12072 / #12091 / #12106 / #12109 / #12122 / #12144 / #12333: ForceNew bob-tray when the live tray process started before the
      newest on-disk silent-watchdog pin (Start-Bob.ps1, silent_process_watchdog.py, SilentProcessReaper.cs, BobTrayLifecycle.ps1,
      Bobiverse-Common.ps1, bob-tray.exe), or when SilentProcessReaper.cs is newer than tools\bob-tray.exe while a live tray is present.
      Sync-BobiverseFromRepo calls this after pull; Start-Bob.ps1 dots the newest lifecycle helper then calls this
      before out-of-process sync so a stale reaper cannot kill the NSSM wrapper (receipts #12106 / #12107 / #12109 / #12122 / #12126 / #12130 / #12136 / #12144 flamingo).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$LogTag = 'FR #12069'
    )
    $trayBin = Join-Path $InstallRoot 'tools\bob-tray.exe'
    $fleetStart = Join-Path $InstallRoot 'tools\Start-BobFleetTray.ps1'
    if (-not (Test-Path -LiteralPath $trayBin)) { return $false }
    if (-not (Test-Path -LiteralPath $fleetStart)) { return $false }
    if (Get-Command Test-BobTrayIntentionalExeParkPresent -ErrorAction SilentlyContinue) {
        if (Test-BobTrayIntentionalExeParkPresent -Root $InstallRoot) { return $false }
    }
    if (-not (Get-Command Get-BobTrayPriorProcessHits -ErrorAction SilentlyContinue)) { return $false }
    if (-not (Get-Command Get-BobiverseRepoPath -ErrorAction SilentlyContinue)) { return $false }
    $pinNewest = Get-BobTraySilentWatchdogPinNewestUtc -InstallRoot $InstallRoot
    if (-not $pinNewest) { return $false }
    $trayMtime = $null
    try {
        $trayMtime = (Get-Item -LiteralPath $trayBin).LastWriteTimeUtc
    } catch { }
    $reaperBehindBinary = $false
    if ($trayMtime) {
        foreach ($relCs in @('bob/tray/dialogs/SilentProcessReaper.cs', 'dialogs/SilentProcessReaper.cs')) {
            $csPath = Get-BobiverseRepoPath -Root $InstallRoot -Rel $relCs
            if (-not (Test-Path -LiteralPath $csPath)) { continue }
            try {
                $csUtc = (Get-Item -LiteralPath $csPath).LastWriteTimeUtc
                # FR #12091 / #12106: young tray process with pre-exempt in-memory reaper while cs hotpatch landed without recompile.
                if ($csUtc -gt $trayMtime) {
                    $reaperBehindBinary = $true
                    break
                }
            } catch { }
        }
    }
    $staleTray = $false
    foreach ($hit in @(Get-BobTrayPriorProcessHits -InstallRoot $InstallRoot)) {
        $tpid = 0
        try { $tpid = [int]$hit.ProcessId } catch { continue }
        if ($tpid -le 4) { continue }
        try {
            $born = (Get-Process -Id $tpid -ErrorAction Stop).StartTime.ToUniversalTime()
            if ($born -lt $pinNewest) {
                $staleTray = $true
                break
            }
        } catch { }
    }
    if ($reaperBehindBinary -and -not $staleTray) {
        $hits91 = @(Get-BobTrayPriorProcessHits -InstallRoot $InstallRoot)
        if ($hits91.Count -gt 0) { $staleTray = $true }
    }
    if (-not $staleTray) { return $false }
    # FR #12333: pre-sync ForceNew must not spawn another binary missing Start-Bob service exempt (flamingo pid 50184).
    if ($reaperBehindBinary) {
        [void](Invoke-BobTrayRecompileSilentReaperIfBehindBinary -InstallRoot $InstallRoot -LogTag $LogTag)
    }
    & $fleetStart -RepoRoot $InstallRoot -ForceNew -SkipTidy -SkipServiceRestart
    $why = if ($reaperBehindBinary) {
        'SilentProcessReaper.cs newer than bob-tray.exe on disk'
    } else {
        'live tray older than silent-watchdog pins on disk'
    }
    Write-Host ("INFO {0} tray ForceNew ({1})" -f $LogTag, $why)
    return $true
}

function Test-BobTrayProcessPresent {
    # True when bob-tray.exe or Watch-BobTray / seat-wrapper is alive (FR #1642 watchdog).
    # FR #2585: Name -eq bob-tray.exe is enough (ExecutablePath may be null); already-running
    # duplicate exits must not look like a missing tray to the watchdog.
    # FR #3909: Get-Process bob-tray first - Win32_Process CIM can take ~1 minute on a busy box
    # and made the Interactive BobiverseTrayWatchdog host look hung (blank console steal focus).
    param([string]$InstallRoot = '')
    if (@(Get-Process -Name 'bob-tray' -ErrorAction SilentlyContinue).Count -gt 0) { return $true }
    $root = [string]$InstallRoot
    if (-not $root) { $root = [string]$env:BOB_AI_ROOT }
    $toolsPrefix = ''
    if ($root) {
        $bobRoot = if ((Split-Path -Leaf $root) -ieq 'bob') { $root } else { Join-Path $root 'bob' }
        try { $toolsPrefix = [IO.Path]::GetFullPath((Join-Path $bobRoot 'tools')) } catch { $toolsPrefix = Join-Path $bobRoot 'tools' }
    }
    if (Get-Command Get-BobTrayPriorProcessHits -ErrorAction SilentlyContinue) {
        return (@(Get-BobTrayPriorProcessHits -TimeoutSec 8 -ExcludePid $PID -InstallRoot $root).Count -gt 0)
    }
    $hits = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
            ($_.CommandLine -and (
                $_.CommandLine -match 'Watch-BobTray\.ps1' -or
                $_.CommandLine -match '_Watch-BobTray-[^\s"]+\.ps1' -or
                $_.CommandLine -match '(?i)bob-tray\.exe'
            )) -or (
                $_.Name -eq 'bob-tray.exe' -and (
                    -not $toolsPrefix -or
                    -not $_.ExecutablePath -or
                    $_.ExecutablePath.StartsWith($toolsPrefix, [StringComparison]::OrdinalIgnoreCase)
                )
            )
        })
    return ($hits.Count -gt 0)
}