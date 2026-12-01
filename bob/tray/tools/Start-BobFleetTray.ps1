#Requires -Version 5.1
# Bob Systray launcher (Start Menu / Desktop shortcut target).
# t794u: the tray does NOT update anything. Updating is the ircBob service's job (Start-Bob -> Update-BobiverseService / work-tree
# sync). Starting the tray RESTARTS the ircBob service (detached, never waited for), so a tray start also picks up a pending update.
# Prefer tools\_Watch-BobTray-<machineId>.ps1 (sets BOB_MACHINE_ID + IRC home).
# ASCII-only for Windows PowerShell 5.1 UTF-8 no BOM.
[CmdletBinding()]
param(
    [string]$RepoRoot,
    [switch]$ForceNew,
    [switch]$SkipUpdate,            # accepted and ignored: older launchers still pass it (the tray has no update logic any more)
    [switch]$SkipServiceRestart,    # tests / service-driven recycles: do not restart ircBob
    [string]$ServiceName = 'ircBob',
    [switch]$SkipTidy,
    [switch]$WhatIf
)

$ErrorActionPreference = 'Stop'
if (-not $RepoRoot) { $RepoRoot = Split-Path $PSScriptRoot -Parent }
# FR #2585: normalize so bob-tray.exe mutex key matches (no trailing slash / odd path forms).
$RepoRoot = [IO.Path]::GetFullPath($RepoRoot).TrimEnd('\', '/')

function Get-BobSystrayMachineId {
    $mid = ([string]$env:BOB_MACHINE_ID).Trim()
    if ($mid) { return $mid.ToLowerInvariant() }
    try {
        Import-Module (Join-Path $RepoRoot 'src\BobBridge.psd1') -Force -ErrorAction SilentlyContinue
        if (Get-Command Get-ThisMachineId -ErrorAction SilentlyContinue) {
            $m = [string](Get-ThisMachineId)
            if ($m) { return $m.ToLowerInvariant() }
        }
    }
    catch { }
    $hn = $env:COMPUTERNAME
    if ($hn -match '(?i)marchhare') { return 'marchhare' }
    if ($hn -match '(?i)flamingo') { return 'flamingo' }
    if ($hn -match '(?i)ce-priority|dev1') { return 'ce-priority-dev1' }
    # #42: any other host = its own lowercased machine name (no hardcoded fleet).
    if ($hn) { return $hn.ToLowerInvariant() }
    return $null
}

function Ensure-BobSystraySeatWrapper {
    param([string]$Root, [string]$MachineId)
    $wrap = Join-Path $Root ("tools\_Watch-BobTray-{0}.ps1" -f $MachineId)
    $ircHome = Join-Path $env:USERPROFILE '.bobiverse'
    $bridge = Join-Path $env:USERPROFILE '.grok\bob-bridge'
    $trayPath = Join-Path $Root 'tools\Watch-BobTray.ps1'
    $lines = @(
        '# DO NOT EDIT - per-machine wrapper from Start-BobFleetTray / Install-BobFleet.'
        '$ErrorActionPreference = "Continue"'
        'Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {'
        '  $_.CommandLine -and [int]$_.ProcessId -ne $PID -and ('
        '    $_.CommandLine -match ''(-File|-f)\s+"?[^"\s]*Watch-BobTray\.ps1'' -or'
        '    $_.CommandLine -match ''(-File|-f)\s+"?[^"\s]*_Watch-BobTray-[^\s"]+\.ps1'''
        '  )'
        '} | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } catch { } }'
        'Start-Sleep -Milliseconds 600'
        # FR #2669: single-quoted path assigns (no backslash doubling). PS "..." treats \ as literal.
        ('$env:BOB_IRC_HOME = ''{0}''' -f ($ircHome -replace '''', ''''''))
        ('$env:BOB_HOME = ''{0}''' -f ($ircHome -replace '''', ''''''))
        ('$env:BOB_MACHINE_ID = ''{0}''' -f ($MachineId -replace '''', ''''''))
        ('$env:BOB_BRIDGE_HOME = ''{0}''' -f ($bridge -replace '''', ''''''))
        ('& ''{0}''' -f ($trayPath -replace '''', ''''''))
    )
    $needWrite = $true
    if (Test-Path -LiteralPath $wrap) {
        $cur = Get-Content -LiteralPath $wrap -Raw -ErrorAction SilentlyContinue
        # Rewrite when path/id change, old broad kill filter, OR FR #2669 doubled-backslash env assigns.
        $hasDoubledEnv = $cur -and ($cur -match '=[ ]*"[A-Za-z]:\\\\' -or $cur -match "=[ ]*'[A-Za-z]:\\\\")
        if ($cur -and -not $hasDoubledEnv -and $cur -match [regex]::Escape($trayPath) -and $cur -match [regex]::Escape($MachineId) `
                -and $cur -match '\(-File\|-f\)' -and $cur -notmatch 'CommandLine -match "Watch-BobTray"') {
            $needWrite = $false
        }
    }
    if ($needWrite) {
        [IO.File]::WriteAllLines($wrap, $lines, [Text.UTF8Encoding]::new($false))
    }
    return $wrap
}

function Get-BobSystrayTrayExe {
    # t832u: the compiled tray (icon + menu + clicks). When present it IS the systray; the PowerShell tray script runs as its hidden engine.
    # FR #9044: un-park bob-tray.exe.clickfix-park when the live exe is the only thing missing.
    # FR #9199: intentional clickfalse/clicktrue park => Watch-only (never return/start live bob-tray.exe).
    param([string]$Root)
    $life = Join-Path $Root 'tools\BobTrayLifecycle.ps1'
    if (-not (Get-Command Restore-BobTrayExeFromClickfixPark -ErrorAction SilentlyContinue)) {
        if (Test-Path -LiteralPath $life) { . $life }
    }
    if (Get-Command Test-BobTrayIntentionalExeParkPresent -ErrorAction SilentlyContinue) {
        if (Test-BobTrayIntentionalExeParkPresent -Root $Root) {
            if (Get-Command Remove-BobTrayLiveExeWhileParked -ErrorAction SilentlyContinue) {
                [void](Remove-BobTrayLiveExeWhileParked -Root $Root)
            }
            return $null
        }
    }
    if (Get-Command Restore-BobTrayExeFromClickfixPark -ErrorAction SilentlyContinue) {
        return Restore-BobTrayExeFromClickfixPark -Root $Root
    }
    $p = Join-Path $Root 'tools\bob-tray.exe'
    if ([IO.File]::Exists($p)) { return $p }
    return $null
}

function Get-BobSystrayTrayProcesses {
    # Match bare Watch-BobTray.ps1 AND seat wrappers (_Watch-BobTray-marchhare.ps1).
    # Wrapper CommandLine does not contain "Watch-BobTray.ps1", so a strict .ps1
    # suffix miss made ForceNew leave ghosts and "failed to stay up" false-fail.
    # FR #2585: match bob-tray.exe by Name (ExecutablePath is often null on CIM) or CommandLine.
    # FR #9509: prefer timed prior helper (no bare Get-CimInstance hang on marchhare-class CIM stalls).
    # FR #10559: fallback mirrors Get-BobTrayPriorProcessHits host-shaped + ancestor rules.
    param([string]$Root = '')
    if (-not $Root) { $Root = $RepoRoot }
    if (Get-Command Get-BobTrayPriorProcessHits -ErrorAction SilentlyContinue) {
        return @(Get-BobTrayPriorProcessHits -TimeoutSec 8 -ExcludePid $PID -InstallRoot $Root)
    }
    $toolsPrefix = ''
    try { $toolsPrefix = [IO.Path]::GetFullPath((Join-Path $Root 'tools')) } catch { $toolsPrefix = Join-Path $Root 'tools' }
    function Test-BobSystrayPriorHostShape {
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
        }
        return $false
    }
    function Get-BobSystrayAncestorExcludeSet {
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
    try {
        $scope = New-Object System.Management.ManagementScope
        $query = New-Object System.Management.ObjectQuery 'SELECT ProcessId, ParentProcessId, Name, CommandLine, ExecutablePath FROM Win32_Process'
        $opt = New-Object System.Management.EnumerationOptions
        $opt.Timeout = [TimeSpan]::FromSeconds(8)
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
    } catch { }
    $exclude = Get-BobSystrayAncestorExcludeSet -Rows $snapshot -RootPid $PID
    foreach ($row in $snapshot) {
        $procId = 0
        try { $procId = [int]$row.ProcessId } catch { continue }
        if ($exclude.Contains($procId)) { continue }
        $cmd = [string]$row.CommandLine
        $name = [string]$row.Name
        $exe = [string]$row.ExecutablePath
        if (Test-BobSystrayPriorHostShape -Cmd $cmd -Name $name -Exe $exe) {
            $hits.Add([pscustomobject]@{
                    ProcessId = $procId; Name = $name; CommandLine = $cmd; ExecutablePath = $exe
                })
        }
    }
    if ($hits.Count -eq 0) {
        try {
            foreach ($p in @(Get-Process -Name 'bob-tray' -ErrorAction SilentlyContinue)) {
                if ($exclude.Contains([int]$p.Id)) { continue }
                $exePath = ''
                try { $exePath = [string]$p.Path } catch { $exePath = '' }
                if ($toolsPrefix -and $exePath -and -not $exePath.StartsWith($toolsPrefix, [StringComparison]::OrdinalIgnoreCase)) { continue }
                $hits.Add([pscustomobject]@{
                        ProcessId = [int]$p.Id; Name = 'bob-tray.exe'; CommandLine = ''; ExecutablePath = $exePath
                    })
            }
        } catch { }
    }
    return @($hits.ToArray())
}

function Invoke-BobSystrayTidy {
    # CAST IRON (Simon 2026-09-27): start/restart MUST
    # 1) close prior agent sessions (Stop-BobSystrayPriorAgents)
    # 2) tidy leftover session powershell/python/node
    # 3) sweep orphan NotifyIcons (ghost tray icons)
    param([string]$Root)
    $psExe = (Get-Command powershell.exe).Source
    $stopAgents = Join-Path $Root 'tools\Stop-BobSystrayPriorAgents.ps1'
    if (Test-Path -LiteralPath $stopAgents) {
        Write-Output 'tidy: Stop-BobSystrayPriorAgents'
        try {
            & $psExe -NoProfile -ExecutionPolicy Bypass -File $stopAgents 2>&1 | ForEach-Object { Write-Output $_ }
        }
        catch {
            Write-Warning ("tidy prior agents failed: {0}" -f $_.Exception.Message)
        }
    }
    else {
        Write-Warning "tidy: missing $stopAgents"
    }
    $cleanup = Join-Path $Root 'tools\Cleanup-OrphanAgents.ps1'
    if (Test-Path -LiteralPath $cleanup) {
        Write-Output 'tidy: Cleanup-OrphanAgents'
        try {
            & $psExe -NoProfile -ExecutionPolicy Bypass -File $cleanup 2>&1 | ForEach-Object { Write-Output $_ }
        }
        catch {
            Write-Warning ("tidy cleanup failed: {0}" -f $_.Exception.Message)
        }
    }
    else {
        Write-Warning "tidy: missing $cleanup"
    }
    $icons = Join-Path $Root 'tools\Clear-BobOrphanNotifyIcons.ps1'
    if (Test-Path -LiteralPath $icons) {
        Write-Output 'tidy: Clear-BobOrphanNotifyIcons'
        try {
            # FR #9169: HealLadder escalates to explorer recycle when toolbars=0.
            $clearOut = & $psExe -NoProfile -ExecutionPolicy Bypass -File $icons -HealLadder 2>&1
            $clearOut | ForEach-Object { Write-Output $_ }
        }
        catch {
            Write-Warning ("tidy notify icons failed: {0}" -f $_.Exception.Message)
        }
    }
    else {
        Write-Warning "tidy: missing $icons"
    }
}

# FR #2928: dot-source (tests loading Ensure-BobSystraySeatWrapper) must define
# functions only. Never reach Invoke-BobSystrayTidy / Stop-BobSystrayPriorAgents /
# Cleanup-OrphanAgents / tray start - that kills Grok Bot and every python/pwsh.
if ($MyInvocation.InvocationName -eq '.') {
    return
}

$tray = Join-Path $RepoRoot 'tools\Watch-BobTray.ps1'
if (-not (Test-Path -LiteralPath $tray)) {
    throw "missing $tray"
}

# FR #10559: load lifecycle helper before the first tray process census (not only before ForceNew stop loop).
$lifeFnEarly = Join-Path $RepoRoot 'tools\BobTrayLifecycle.ps1'
if ((Test-Path -LiteralPath $lifeFnEarly) -and -not (Get-Command Get-BobTrayPriorProcessHits -ErrorAction SilentlyContinue)) {
    . $lifeFnEarly
}

$hits = @(Get-BobSystrayTrayProcesses)

if ($ForceNew -and $hits.Count -gt 0) {
    # FR #453 / FR #2943: announce into the *service* ear home (InstallRoot\home) that
    # LocalSystem ircBob drains - not %USERPROFILE%\.bobiverse (orphan undrained outbox).
    try {
        $commonFn = Join-Path $RepoRoot 'scripts\Bobiverse-Common.ps1'
        if (-not (Test-Path -LiteralPath $commonFn)) {
            $commonFn = Join-Path (Split-Path $RepoRoot -Parent) 'common\scripts\Bobiverse-Common.ps1'
        }
        if ((Test-Path -LiteralPath $commonFn) -and -not (Get-Command Get-BobiverseEarServiceHome -ErrorAction SilentlyContinue)) {
            . $commonFn
        }
        $ircHomeFn = ''
        if (Get-Command Get-BobiverseEarServiceHome -ErrorAction SilentlyContinue) {
            $ircHomeFn = [string](Get-BobiverseEarServiceHome -ServiceName $ServiceName -InstallRoot $RepoRoot)
        }
        if (-not $ircHomeFn) {
            $candHome = Join-Path $RepoRoot 'home'
            if (Test-Path -LiteralPath $candHome) { $ircHomeFn = $candHome }
        }
        if (-not $ircHomeFn) {
            # Last resort only when install home is missing (dev / unset).
            $ircHomeFn = Join-Path $env:USERPROFILE '.bobiverse'
        }
        New-Item -ItemType Directory -Force -Path $ircHomeFn | Out-Null
        if (Test-Path -LiteralPath $ircHomeFn) {
            $midFn = Get-BobSystrayMachineId
            if (-not $midFn) { $midFn = 'unknown' }
            $nickFn = 'Bob-{0}' -f $midFn
            $msgFn = '{0}: tray Restart - logging off IRC (graceful PART/QUIT)' -f $nickFn
            $lineFn = 'PRIVMSG #bobiverse :{0}' -f $msgFn
            $obFn = Join-Path $ircHomeFn 'outbox.txt'
            $needAnnounce = $true
            if (Test-Path -LiteralPath $obFn) {
                $curOb = ''
                try { $curOb = [IO.File]::ReadAllText($obFn) } catch { }
                if ($curOb -and $curOb.IndexOf('logging off IRC', [StringComparison]::OrdinalIgnoreCase) -ge 0) {
                    $needAnnounce = $false
                }
            }
            # FR #9496: process match only. Never treat Get-Service ircBob=Running alone as
            # ear-up - nssm can report Running with zero bob-ear.exe / irc_agent children.
            $agentStillUp = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
                    $_.CommandLine -and (
                        ($_.CommandLine -match 'irc_agent\.py' -and $_.CommandLine -match 'bobiverse') -or
                        ($_.CommandLine -match 'bob-ear\.exe') -or
                        ($_.Name -match '(?i)^bob-ear')
                    )
                }).Count -gt 0
            # Skip if Restart already logged out (agent gone) - avoid orphan announce for next join.
            if ($needAnnounce -and $agentStillUp) {
                if (Test-Path -LiteralPath $obFn) {
                    $lenFn = 0
                    try { $lenFn = ([IO.FileInfo]$obFn).Length } catch { }
                    if ($lenFn -gt 0) {
                        $bakFn = Join-Path $ircHomeFn ('outbox.bak-depart-forcenew-{0}.txt' -f [datetime]::UtcNow.ToString('yyyyMMdd-HHmmss'))
                        try { [IO.File]::Copy($obFn, $bakFn, $true) } catch { }
                    }
                }
                [IO.File]::WriteAllText($obFn, $lineFn + "`n", [Text.UTF8Encoding]::new($false))
                Write-Output ('irc departure announce (ForceNew home={0}): {1}' -f $ircHomeFn, $msgFn)
                $deadlineFn = [datetime]::UtcNow.AddSeconds(20)
                while ([datetime]::UtcNow -lt $deadlineFn) {
                    if (-not (Test-Path -LiteralPath $obFn)) { break }
                    $rawFn = ''
                    try { $rawFn = [IO.File]::ReadAllText($obFn) } catch { }
                    if ([string]::IsNullOrWhiteSpace($rawFn) -or $rawFn.IndexOf($lineFn, [StringComparison]::Ordinal) -lt 0) { break }
                    Start-Sleep -Milliseconds 250
                }
                Start-Sleep -Seconds 1
            }
        }
    }
    catch {
        Write-Warning ("ForceNew IRC departure announce failed: {0}" -f $_.Exception.Message)
    }
    # FR #9205: do not kill tray/Watch PIDs that still parent TipForm OpenCode seats.
    $lifeFn = Join-Path $RepoRoot 'tools\BobTrayLifecycle.ps1'
    if ((Test-Path -LiteralPath $lifeFn) -and -not (Get-Command Test-BobTrayProcessHasSeatChildren -ErrorAction SilentlyContinue)) {
        . $lifeFn
    }
    $keptForSeats = @()
    foreach ($h in $hits) {
        $killPid = 0
        try { $killPid = [int]$h.ProcessId } catch { continue }
        if ((Get-Command Test-BobTrayProcessHasSeatChildren -ErrorAction SilentlyContinue) -and
            (Test-BobTrayProcessHasSeatChildren -ParentProcessId $killPid)) {
            Write-Output ("FR #9205 skip ForceNew kill pid={0} (parents TipForm seats)" -f $killPid)
            $keptForSeats += $h
            continue
        }
        try { Stop-Process -Id $killPid -Force -ErrorAction SilentlyContinue } catch { }
    }
    Start-Sleep -Milliseconds 800
    if ($keptForSeats.Count -gt 0) {
        $hits = @($keptForSeats)
    } else {
        $hits = @()
    }
}

# Always tidy on start/restart (after ForceNew kill so dead tray is not "kept").
if (-not $SkipTidy -and -not $WhatIf) {
    Invoke-BobSystrayTidy -Root $RepoRoot
    $hits = @(Get-BobSystrayTrayProcesses)
}

if ($hits.Count -gt 0 -and -not $ForceNew) {
    $keep = $hits | Sort-Object CreationDate | Select-Object -First 1
    $flagDir = Join-Path $env:USERPROFILE '.grok\bob-fleet'
    New-Item -ItemType Directory -Force -Path $flagDir | Out-Null
    Set-Content -LiteralPath (Join-Path $flagDir 'show-tip.req') -Value ((Get-Date).ToUniversalTime().ToString('o')) -Encoding utf8
    Write-Output ("Bob Systray already running pid={0}" -f $keep.ProcessId)
    exit 0
}

if ($WhatIf) {
    Write-Output 'would-tidy-and-start-tray'
    exit 0
}

# t794u: starting the systray restarts the service (fire and forget: a detached helper stops, waits for STOPPED, starts).
if (-not $SkipServiceRestart -and ([string]$env:BOBIVERSE_NO_SERVICE_RESTART).Trim() -ne '1') {
    $lifecycle = Join-Path $PSScriptRoot 'BobTrayLifecycle.ps1'
    if (Test-Path -LiteralPath $lifecycle) {
        . $lifecycle
        $svcPid = Restart-BobTrayService -ServiceName $ServiceName -ToolsDir $PSScriptRoot
        Write-Output ('restarting service {0} (detached helper pid={1})' -f $ServiceName, $svcPid)
    }
    else { Write-Warning "missing $lifecycle - ircBob not restarted" }
}

$mid = Get-BobSystrayMachineId
if (-not $mid) {
    Write-Warning 'BOB_MACHINE_ID unresolved - starting Watch-BobTray without seat wrapper'
    $launch = $tray
}
else {
    $env:BOB_MACHINE_ID = $mid
    $launch = Ensure-BobSystraySeatWrapper -Root $RepoRoot -MachineId $mid
    Write-Output ("using seat wrapper {0}" -f $launch)
}

$ps = (Get-Command powershell.exe).Source
$trayExe = Get-BobSystrayTrayExe -Root $RepoRoot
if ($trayExe) {
    # t832u: start the compiled tray (it starts the hidden engine itself); same job-object breakaway as below.
    # FR #2585: do not embed quotes inside Start-Process ArgumentList values (became part of --root).
    $exeArgs = '--root "{0}"' -f $RepoRoot
    if ($mid) { $exeArgs += (' --machine {0}' -f $mid) }
    $createdExe = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = ('"{0}" {1}' -f $trayExe, $exeArgs); CurrentDirectory = $RepoRoot }
    if (-not ($createdExe -and [int]$createdExe.ReturnValue -eq 0)) {
        $spArgs = @('--root', $RepoRoot)
        if ($mid) { $spArgs += @('--machine', $mid) }
        Start-Process -FilePath $trayExe -ArgumentList $spArgs -WorkingDirectory $RepoRoot | Out-Null
    }
    Start-Sleep -Seconds 2
    $aliveExe = @(Get-BobSystrayTrayProcesses)
    if ($aliveExe.Count -eq 0) { throw ('bob-tray.exe failed to stay up after start ({0})' -f $trayExe) }
    Write-Output ('Bob Systray (bob-tray.exe) started pid={0} count={1}' -f $aliveExe[0].ProcessId, $aliveExe.Count)
    exit 0
}
# Win32_Process.Create breaks away from agent/console job objects. Start-Process
# -PassThru children die when the launching job closes (Grok Build shells, etc.).
$argLine = '-NoProfile -STA -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}"' -f $launch
$cmdLine = '"{0}" {1}' -f $ps, $argLine
$created = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine      = $cmdLine
    CurrentDirectory = $RepoRoot
}
$launcherPid = 0
if ($created -and [int]$created.ReturnValue -eq 0 -and $created.ProcessId) {
    $launcherPid = [int]$created.ProcessId
}
else {
    # Fallback for hosts that block WMI process create.
    $proc = Start-Process -FilePath $ps -ArgumentList @(
        '-NoProfile', '-STA', '-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass',
        '-File', $launch
    ) -WorkingDirectory $RepoRoot -WindowStyle Hidden -PassThru
    if ($proc) { $launcherPid = [int]$proc.Id }
}

Start-Sleep -Seconds 2
# Second icon sweep: Explorer drops ghosts from the ForceNew kill once the new tray is up.
# FR #9169: HealLadder recycles explorer when the first pass still reports toolbars=0.
if (-not $SkipTidy) {
    $icons = Join-Path $RepoRoot 'tools\Clear-BobOrphanNotifyIcons.ps1'
    if (Test-Path -LiteralPath $icons) {
        try {
            & $ps -NoProfile -ExecutionPolicy Bypass -File $icons -HealLadder | Out-Null
        }
        catch { }
    }
}
$alive = @(Get-BobSystrayTrayProcesses)
if ($alive.Count -eq 0) {
    throw ("Watch-BobTray failed to stay up after start (launcherPid={0} launch={1})" -f $launcherPid, $launch)
}
Write-Output ("Bob Systray started trayPid={0} count={1}" -f $alive[0].ProcessId, $alive.Count)
exit 0
