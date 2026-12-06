#Requires -Version 5.1
<#
.SYNOPSIS
  Launch Bob-{MachineId} ear (NSSM ircBob). Self-update check then bob-ear.exe (FR #1481) or irc_agent.py.
.NOTES
  Issue #3: use --channel (not --channels); load Ergo PASS from MSI config\ergo.password.
  Do not pass -Python via NSSM AppParameters (spaces break quoting) - resolve here.
  FR #1481: prefer scripts\bob-ear.exe (self-contained); fall back to python -u irc_agent.py for repo/dev trees.
  FR #7233: exe vs python is not chosen by file mtime; BOB_EAR_PYTHON=1 forces python.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$MachineId,
    [string]$BobHome = '',
    [string]$Python = '',
    [string]$InstallRoot = '',
    # Ergo host the ear connects to. Passed EXPLICITLY on the irc_agent command line (v0.1.20): a process whose
    # command line has no --host is indistinguishable from a stray agent to the tray/watch process matchers,
    # which killed the ear every ~30 s (ionos 06:32-06:51, the repeated "+h" grants). Install-Bob.ps1 bakes it.
    [string]$IrcHost = ''
)

$ErrorActionPreference = 'Stop'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
. (Join-Path $scriptDir 'Bobiverse-Common.ps1')

$MachineId = ($MachineId -replace '[^A-Za-z0-9_-]+', '-').Trim('-_').ToLowerInvariant()
$nick = "Bob-$MachineId"
if (-not $InstallRoot) { $InstallRoot = Split-Path -Parent $scriptDir }
if ($InstallRoot) {
    # FR #12209 / #13196: NSSM AppParameters may pass C:\ai\bob\. which breaks LiteralPath binds.
    $InstallRoot = $InstallRoot.Trim().TrimEnd('.', '\', '/')
}
try { $InstallRoot = [IO.Path]::GetFullPath($InstallRoot) } catch { }
if (-not $BobHome) {
    # Prefer profile home when running as a real user; service-local home under LocalSystem (issue #3).
    if (Test-BobiverseIsLocalSystem) {
        $BobHome = Join-Path $InstallRoot 'home'
    } else {
        $BobHome = Join-Path $env:USERPROFILE '.bobiverse'
    }
}
New-Item -ItemType Directory -Force -Path $BobHome | Out-Null

$env:BOB_MACHINE_ID = $MachineId
# Self-update on start: see the v0.1.17 block below (Update-BobiverseService.ps1).

# FR #12247: never fail Start-Bob because console Write-Host hit ENOSPC / IOException.
function Write-BobStartHost {
    param([Parameter(Mandatory = $true)][string]$Message)
    try {
        Write-Host $Message
    } catch {
        try {
            Add-Content -LiteralPath (Join-Path $BobHome 'start-bob.log') -Value $Message -ErrorAction SilentlyContinue
        } catch { }
    }
}

# Flamingo CAST IRON / FR #12247: NSSM BOB_SEAT_TARGET / BOB_CLOUD_SEAT_TARGET > 0
# keeps cloud seats on. Clear stale BOB_CLOUD_DISABLED. Do not delete
# run\cloud-seats.disabled here (ops marker).
$pinnedSeatTarget = 0
foreach ($k in @('BOB_SEAT_TARGET', 'BOB_CLOUD_SEAT_TARGET')) {
    $rawPin = [string](Get-Item -Path "Env:$k" -ErrorAction SilentlyContinue).Value
    if ($rawPin -match '^\d+$' -and [int]$rawPin -gt $pinnedSeatTarget) {
        $pinnedSeatTarget = [int]$rawPin
    }
}
if ($pinnedSeatTarget -gt 0) {
    Remove-Item Env:BOB_CLOUD_DISABLED -ErrorAction SilentlyContinue
    Write-BobStartHost ("INFO cloud-only pin BOB_*SEAT_TARGET={0}; ignore cloud-seats.disabled / BOB_CLOUD_DISABLED" -f $pinnedSeatTarget)
}

# Ergo server PASS from config\ergo.password / home / env (public MSI no longer embeds - issue #4).
[void](Import-BobiverseErgoPassword -InstallRoot $InstallRoot -HomeDir $BobHome)
if (-not $env:BOB_IRC_PASSWORD) {
    Write-BobStartHost 'WARN BOB_IRC_PASSWORD unset - TLS to irc.ntsa.uk will fail without config\ergo.password'
}

# Issue #8: SASL as bob-{machine} so reserved Bob-* nicks get 001 (NickServ account owns the nick).
$nsFile = Join-Path $BobHome 'nickserv.password'
$env:BOB_IRC_SASL_USER = 'bob-' + $MachineId
if (Test-Path -LiteralPath $nsFile) {
    $env:BOB_IRC_SASL_PASSWORD = (Get-Content -LiteralPath $nsFile -Raw).Trim()
    $nsLen = $env:BOB_IRC_SASL_PASSWORD.Length
    Write-Host "INFO SASL user=$($env:BOB_IRC_SASL_USER) from $nsFile (len=$nsLen)"
} else {
    Write-Host "WARN missing $nsFile - reserved nick will fail without BOB_IRC_SASL_PASSWORD"
}

# t781u/t782u start-up update order (dev path first, release path second):
#   1. repo fast-forward: <InstallRoot> is a sparse git work tree (bob + common) -> fetch + ff-only origin/main, flat runtime files
#      recomposed from it (Sync-BobiverseFromRepo.ps1). Never destroys local edits/commits. FR #9508: out-of-process with
#      BOB_START_SYNC_TIMEOUT_SEC (default 90s) so a hung git fetch cannot block bob-ear under nssm. Falls back to the
#      installed version on any failure/timeout. BOBIVERSE_REPO (explicit dev override) syncs from that clone instead.
#   2. release self-update (Update-BobiverseService.ps1): only when a GitHub release is newer than the VERSION now installed (the
#      ff'd tree counts), so the MSI path stays the safety net for boxes where git is unavailable.
#   Opt out of BOTH with BOBIVERSE_NO_UPDATE=1 (FR #6259: trim Process+Machine via Get-BobiverseNoUpdateReason;
#   suppress Sync AND Update invocation before either begins). Release-only opt out: BOB_AUTOUPDATE=0.
function Invoke-BobStartPreSyncSilentWatchdogTrayReload {
    # FR #12153 pid 51320 flamingo (pin-stale pre-sync). FR #12153 pre-sync.
    param([Parameter(Mandatory)][string]$InstallRoot)
    # FR #12060 / #12072 / #12091 / #12104 / #12106 / #12109 / #12122 / #12126 / #12130 / #12136 / #12144 / #12146: stale bob-tray can reap this NSSM wrapper during sync;
    # reload before sync even when no-update suppresses ff/sync (receipts #12060 pid 47640, #12091 pid 47548, #12106 pid 18720, #12107 pid 25952,
    # #12109 pid 30268, #12122 pid 41892, #12115 pid 44520, #12126 pid 47472, #12130 pid 33112, #12136 pid 24520, #12144 pid 22104, #12146 pid 13616 flamingo; class #12072).
    # FR #12072 / #12091 / #12104 / #12106 / #12109 / #12122 / #12130 / #12144 / #12146: stale bob-tray can reap this NSSM wrapper during sync;
    # reload before sync even when no-update suppresses ff/sync (receipts #12091 pid 47548, #12106 pid 18720,
    # #12109 pid 30268, #12122 pid 41892, #12115 pid 44520, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616,
    # #12673 pid 29604 flamingo; class #12072).
    # #12506 pid 27692, #12647 pid 19020 flamingo; class #12072).
    # #12506 pid 27692, #12647 pid 19020, #12655 pid 44820 flamingo; class #12072).
    # #12109 pid 30268, #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12506 pid 27692 flamingo; class #12072).
    # #12109 pid 30268, #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12368 pid 5152 flamingo; class #12072).
    # FR #12072 / #12091 / #12104 / #12106 / #12109 / #12122 / #12130 / #12144 / #12146 / #12155 / #12323: stale bob-tray can reap this NSSM wrapper during sync;
    # #12109 pid 30268, #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12155 pid 44048,
    # #12323 pid 27744 flamingo; class #12072).
    # FR #12072 / #12091 / #12104 / #12106 / #12109 / #12122 / #12130 / #12144 / #12146 / #12333: stale bob-tray can reap this NSSM wrapper during sync;
    # #12109 pid 30268, #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12333 pid 50184 flamingo; class #12072).
    # FR #12072 / #12091 / #12104 / #12106 / #12109 / #12122 / #12130 / #12144 / #12146 / #12168 / #12228: stale bob-tray can reap this NSSM wrapper during sync;
    # #12109 pid 30268, #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12168 pid 33244, #12228 pid 36212 flamingo; class #12072).
    Write-Host 'INFO FR #12144 pre-sync silent-watchdog tray reload begin'
    # FR #12072 / #12091 / #12104 / #12106 / #12109 / #12122 / #12130 / #12146 / #12155 / #12168: stale bob-tray can reap this NSSM wrapper during sync;
    # #12109 pid 30268, #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12155 pid 44048, #12168 pid 33244 flamingo; class #12072).
    # FR #12072 / #12091 / #12104 / #12106 / #12109 / #12122 / #12130 / #12146 / #12155: stale bob-tray can reap this NSSM wrapper during sync;
    # #12109 pid 30268, #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12155 pid 44048 flamingo; class #12072).
    Write-Host 'INFO FR #12146 pre-sync silent-watchdog tray reload begin'
    $preSyncStartedUtc = [DateTime]::UtcNow
    try {
        $life = ''
        if (Get-Command Get-BobTrayLifecycleDotSourcePath -ErrorAction SilentlyContinue) {
            $life = [string](Get-BobTrayLifecycleDotSourcePath -InstallRoot $InstallRoot -ScriptDir $scriptDir)
        }
        if (-not $life) { $life = Join-Path $InstallRoot 'tools\BobTrayLifecycle.ps1' }
        if (Test-Path -LiteralPath $life) {
            . $life
            if (Get-Command Invoke-BobTraySilentWatchdogForceNewIfStale -ErrorAction SilentlyContinue) {
                $forceStartedUtc = $preSyncStartedUtc.AddSeconds(-5)
                $forced = [bool](Invoke-BobTraySilentWatchdogForceNewIfStale -InstallRoot $InstallRoot -LogTag 'FR #12144 pre-sync')
                $settleCutoff = $forceStartedUtc
                $staleByPin = $false
                if (-not $forced -and (Get-Command Get-BobTraySilentWatchdogPinNewestUtc -ErrorAction SilentlyContinue)) {
                    $pinUtc = Get-BobTraySilentWatchdogPinNewestUtc -InstallRoot $InstallRoot
                    if ($pinUtc -and (Get-Command Get-BobTrayStaleSilentReaperProcessIds -ErrorAction SilentlyContinue)) {
                        $staleIds = @(Get-BobTrayStaleSilentReaperProcessIds -NotBeforeUtc $pinUtc)
                        if ($staleIds.Count -gt 0) {
                            $staleByPin = $true
                            $settleCutoff = $pinUtc
                            Write-Host ("INFO FR #12136 pre-sync settle stale_tray={0} pin_utc={1}" -f ($staleIds -join ','), $pinUtc.ToString('o'))
                        }
                    }
                }
                $trayPresent = (@(Get-Process -Name 'bob-tray' -ErrorAction SilentlyContinue).Count -gt 0)
                $needSettle = $forced -or $trayPresent -or $staleByPin
                $settleOk = $true
                if ($needSettle -and (Get-Command Wait-BobTraySilentWatchdogForceNewSettle -ErrorAction SilentlyContinue)) {
                    $settleTag = if ($staleByPin -and -not $forced) { 'FR #12136 pre-sync pin-stale' } else { 'FR #12144 pre-sync' }
                    $settleOk = [bool](Wait-BobTraySilentWatchdogForceNewSettle -NotBeforeUtc $settleCutoff -LogTag $settleTag)
                }
                if (-not $settleOk) {
                    Write-Host 'WARN FR #12144 pre-sync tray settle timed out; stale silent reaper may persist'
                }
                $staleRemain = @()
                if (Get-Command Get-BobTrayStaleSilentReaperProcessIds -ErrorAction SilentlyContinue) {
                    $staleRemain = @(Get-BobTrayStaleSilentReaperProcessIds -NotBeforeUtc $forceStartedUtc)
                }
                # FR #12155: pulse when tray skipped ForceNew; FR #12323: also when ForceNew claimed success but a live tray
                # may still host an in-memory reaper (flamingo receipt storm class #12155).
                $needSafePulse = ((-not $settleOk) -or ($staleRemain.Count -gt 0) -or $trayPresent)
                if ($needSafePulse) {
                    if (Get-Command Wait-BobStartNssmSilentWatchdogSafePulse -ErrorAction SilentlyContinue) {
                        $pulseTag = if ($trayPresent -and -not $forced) {
                            'FR #12155 pre-sync'
                        } elseif ($trayPresent -and $forced) {
                            'FR #12323 pre-sync'
                        } else {
                            'FR #12146 pre-sync'
                        }
                $needSafePulse = ((-not $settleOk) -or ($staleRemain.Count -gt 0)) -or ($trayPresent -and -not $forced)
                        $pulseTag = if ($trayPresent -and -not $forced) { 'FR #12228 pre-sync' } else { 'FR #12146 pre-sync' }
                        $pulseTag = if ($trayPresent -and -not $forced) { 'FR #12168 pre-sync' } else { 'FR #12146 pre-sync' }
                        $pulseTag = if ($trayPresent -and -not $forced) { 'FR #12155 pre-sync' } else { 'FR #12146 pre-sync' }
                        Write-Host ("INFO {0} safe-pulse stale_tray={1} settle_ok={2} forced={3}" -f $pulseTag, ($staleRemain -join ','), $settleOk, $forced)
                        [void](Wait-BobStartNssmSilentWatchdogSafePulse -LogTag $pulseTag)
                    }
                } elseif ($trayPresent -and (Get-Command Wait-BobStartNssmSilentWatchdogSafePulse -ErrorAction SilentlyContinue)) {
                    # FR #12506 / #12647 / #12655: settle can succeed while a live tray still runs a pre-exempt in-memory reaper until sync heartbeat begins.
                    Write-Host 'INFO FR #12506 pre-sync safe-pulse tray_present settle_ok=1 (receipt pids 27692 / 19020 / 44820 flamingo)'
                    # FR #12506 / #12647: settle can succeed while a live tray still runs a pre-exempt in-memory reaper until sync heartbeat begins.
                    Write-Host 'INFO FR #12506 pre-sync safe-pulse tray_present settle_ok=1 (receipt pids 27692 / 19020 flamingo)'
                    # FR #12506: settle can succeed while a live tray still runs a pre-exempt in-memory reaper until sync heartbeat begins.
                    Write-Host 'INFO FR #12506 pre-sync safe-pulse tray_present settle_ok=1 (receipt pid 27692 flamingo)'
                    [void](Wait-BobStartNssmSilentWatchdogSafePulse -LogTag 'FR #12506 pre-sync' -TotalSec 65 -PulseSec 15)
                }
            }
        }
    } catch {
        Write-Host ("WARN FR #12144 tray reload: {0}" -f $_.Exception.Message)
    }
}
Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot
# config\autoupdate.disabled and config\ear-pin.marker pin the installed ear.
# Get-BobiverseNoUpdateReason does not see those, so start-up sync still replaced
# scripts and the frozen exe then exited on a runtime hash mismatch.
$noUpdateReason = Get-BobiverseNoUpdateReason -InstallRoot $InstallRoot
if (-not $noUpdateReason -and (Get-Command Get-BobiverseBobEarInstallRefused -ErrorAction SilentlyContinue)) {
    $noUpdateReason = Get-BobiverseBobEarInstallRefused -InstallRoot $InstallRoot
}
if ($noUpdateReason) {
    Write-Host ("INFO no-update-guard seen=1 effective=1 reason={0} sync=suppressed updater=suppressed" -f $noUpdateReason)
} else {
    Write-Host "INFO no-update-guard seen=0 effective=0 sync=allowed updater=allowed"
    # FR #9508: never call Sync/Update in-process under nssm. A hung git fetch left
    # Start-Bob with zero children while Status=Running (marchhare #9496 class).
    # Out-of-process + WaitForExit + taskkill /T (same spirit as FR #9350/#9435 monitor).
    $syncTimeoutSec = 90
    if ($env:BOB_START_SYNC_TIMEOUT_SEC -match '^\d+$') {
        $syncTimeoutSec = [int]$env:BOB_START_SYNC_TIMEOUT_SEC
    }
    if ($syncTimeoutSec -lt 15) { $syncTimeoutSec = 15 }
    if ($syncTimeoutSec -gt 300) { $syncTimeoutSec = 300 }
    $psExe = (Get-Command powershell.exe -ErrorAction Stop).Source
    function Invoke-BobStartTimedScript {
        param(
            [Parameter(Mandatory)][string]$Label,
            [Parameter(Mandatory)][string]$FilePath,
            [Parameter(Mandatory)][string[]]$ArgumentList
        )
        if ([string]::IsNullOrWhiteSpace($FilePath)) { return }
        if (-not (Test-Path -LiteralPath $FilePath)) { return }
        $outLog = Join-Path $env:TEMP ("bob-start-{0}-{1}.out.log" -f $Label, $PID)
        $errLog = Join-Path $env:TEMP ("bob-start-{0}-{1}.err.log" -f $Label, $PID)
        $argList = @(
            '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
            '-File', $FilePath
        ) + $ArgumentList
        $p = $null
        try {
            $p = Start-Process -FilePath $psExe -ArgumentList $argList `
                -PassThru -NoNewWindow -RedirectStandardOutput $outLog -RedirectStandardError $errLog
            $ms = [Math]::Max(5000, $syncTimeoutSec * 1000)
            # FR #12057: out-of-process sync can run past the silent watchdog threshold while this
            # NSSM wrapper waits with no child stdout visible. Pulse INFO so stale reapers see progress.
            $beatMs = 30000
            $deadline = [DateTime]::UtcNow.AddMilliseconds($ms)
            $timedOut = $false
            while (-not $p.HasExited) {
                if ([DateTime]::UtcNow -ge $deadline) {
                    $timedOut = $true
                    break
                }
                $remainMs = [Math]::Max(1, [int]($deadline - [DateTime]::UtcNow).TotalMilliseconds)
                $slice = [Math]::Min($beatMs, $remainMs)
                if (-not $p.WaitForExit($slice)) {
                    Write-Host ("INFO FR #12057 {0} child pid={1} still running (silent-watchdog heartbeat)" -f $Label, $p.Id)
                }
            }
            if ($timedOut -and -not $p.HasExited) {
                try {
                    if (-not $p.HasExited) {
                        Start-Process -FilePath "$env:SystemRoot\System32\taskkill.exe" `
                            -ArgumentList @('/PID', [string]$p.Id, '/T', '/F') `
                            -Wait -WindowStyle Hidden | Out-Null
                    }
                } catch {
                    try { if (-not $p.HasExited) { $p.Kill() } } catch { }
                }
                Write-Host ("WARN FR #9508 {0} timeout after {1}s; proceeding to bob-ear" -f $Label, $syncTimeoutSec)
            } elseif ($p.ExitCode -ne 0) {
                Write-Host ("WARN FR #9508 {0} exit={1}; proceeding to bob-ear" -f $Label, $p.ExitCode)
            }
        } catch {
            Write-Host ("WARN FR #9508 {0}: {1}" -f $Label, $_.Exception.Message)
        } finally {
            if ($p) { try { $p.Dispose() } catch { } }
        }
    }
    $sync = Join-Path $scriptDir 'Sync-BobiverseFromRepo.ps1'
    Invoke-BobStartTimedScript -Label 'sync-from-repo' -FilePath $sync `
        -ArgumentList @('-Product', 'bob', '-InstallRoot', $InstallRoot)
    # v0.1.17 self-update on service start: token-less GitHub latest-release check; when newer, a DETACHED
    # helper (scheduled task) downloads + sha256-verifies the MSI, replaces the install and rolls back on failure.
    # Never blocks or fails the start. Never touches Ergo. Opt out: BOB_AUTOUPDATE=0 (or BOBIVERSE_NO_UPDATE=1).
    $updater = Join-Path $scriptDir 'Update-BobiverseService.ps1'
    Invoke-BobStartTimedScript -Label 'self-update' -FilePath $updater `
        -ArgumentList @('-Product', 'bob', '-InstallRoot', $InstallRoot, '-ServiceName', 'ircBob')
}

# FR #1481 / MRB #1488: prefer bob-ear.exe *after* sync/self-update so a just-staged exe is seen.
# FR #7233: never compare bob-ear.exe vs bobreport.py mtimes (CI overlay can leave the
# installed exe older). Frozen ears still load install scripts via prefer_install_scripts_path
# (FR #6237). Dev/hotpatch python path: BOB_EAR_PYTHON=1.
. (Join-Path $scriptDir 'Select-BobEarLaunch.ps1')
# FR #10604: BobHome\hotpatch\bob-ear.exe survives sync replacing scripts\bob-ear.exe.
$earPick = Select-BobEarLaunch -ScriptDir $scriptDir -InstallRoot $InstallRoot -BobHome $BobHome
$earExe = [string]$earPick.Path
$useEarExe = [bool]$earPick.UseExe
$agent = Join-Path $scriptDir 'irc_agent.py'
$shop = "#$MachineId"
# FR #3834: Bob ears also JOIN #wonderland (airc client fallback; Jeeves grants +o).
$channel = "#bobiverse,#wonderland,$shop"
if (-not $IrcHost) { $IrcHost = [string]$env:BOB_IRC_HOST }
if (-not $IrcHost) { $IrcHost = 'irc.ntsa.uk' }
$IrcHost = $IrcHost.Trim()
if ($IrcHost -notmatch '^[A-Za-z0-9][A-Za-z0-9.-]*$') { throw "invalid -IrcHost '$IrcHost'" }
# FR #2666: frozen bob-ear.exe resolves __file__ under _MEIPASS (often C:\Windows\Temp).
# Export BOB_INSTALL_ROOT so startworker queue_dir sees InstallRoot\run\startworker (tray.alive)
# even on an older bob-ear.exe that lacks --install-root / frozen-aware resolve. Do not pass
# --install-root here until every live ear accepts that flag (unknown argv aborts start).
$env:BOB_INSTALL_ROOT = $InstallRoot
[void](Set-BobiverseSeatsOffEarLatch -InstallRoot $InstallRoot)

# FR #10558: exponential backoff before relaunch after short-lived ear exits (NSSM supervises).
$shortExitSec = 60
if ($env:BOB_EAR_SHORT_EXIT_S -match '^\d+$') { $shortExitSec = [int]$env:BOB_EAR_SHORT_EXIT_S }
if ($shortExitSec -lt 5) { $shortExitSec = 5 }
$backoffBaseSec = 5
if ($env:BOB_EAR_BACKOFF_BASE_S -match '^\d+$') { $backoffBaseSec = [int]$env:BOB_EAR_BACKOFF_BASE_S }
$backoffCapSec = 300
if ($env:BOB_EAR_BACKOFF_CAP_S -match '^\d+$') { $backoffCapSec = [int]$env:BOB_EAR_BACKOFF_CAP_S }
$logDir = Join-Path $InstallRoot 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$launchStatePath = Join-Path $logDir 'ear-launch-state.json'
function Wait-BobStartSilentWatchdogPulse {
    <#
      FR #12673: NSSM Start-Bob can sit with no redirect past SilentProcessReaper.SilentSec (ear #10558
      backoff up to 300s, or waiting on bob-ear child). Pulse stdout so a stale in-process reaper sees progress.
      Receipt #12673 pid 29604 flamingo (class #12057 / #12146).
    #>
    param(
        [Parameter(Mandatory)][int]$TotalSec,
        [string]$LogTag = 'FR #12673',
        [string]$Label = 'wait'
    )
    if ($TotalSec -le 0) { return }
    $beatSec = 30
    $deadline = [DateTime]::UtcNow.AddSeconds($TotalSec)
    while ([DateTime]::UtcNow -lt $deadline) {
        $remain = [Math]::Max(0, [int]($deadline - [DateTime]::UtcNow).TotalSeconds)
        Write-Host ("INFO {0} {1} silent-watchdog heartbeat remain={2}s" -f $LogTag, $Label, $remain)
        $slice = [Math]::Min($beatSec, [Math]::Max(1, $remain))
        Start-Sleep -Seconds $slice
    }
}

function Wait-BobStartChildProcessSilentWatchdog {
    param(
        [Parameter(Mandatory)][System.Diagnostics.Process]$Process,
        [string]$LogTag = 'FR #12673',
        [string]$Label = 'ear'
    )
    $beatMs = 30000
    while (-not $Process.HasExited) {
        if (-not $Process.WaitForExit($beatMs)) {
            Write-Host ("INFO {0} {1} child pid={2} still running (silent-watchdog heartbeat)" -f $LogTag, $Label, $Process.Id)
        }
    }
}

function Read-EarLaunchState {
    if (-not (Test-Path -LiteralPath $launchStatePath)) { return $null }
    try {
        return (Get-Content -LiteralPath $launchStatePath -Raw -Encoding UTF8 | ConvertFrom-Json)
    } catch {
        Write-Host ("WARN FR #10558 ear-launch-state unreadable: {0}" -f $_.Exception.Message)
        return $null
    }
}
function Write-EarLaunchState {
    param([hashtable]$Fields)
    $obj = [ordered]@{}
    foreach ($k in $Fields.Keys) { $obj[$k] = $Fields[$k] }
    ($obj | ConvertTo-Json -Compress) | Set-Content -LiteralPath $launchStatePath -Encoding UTF8
}
$st = Read-EarLaunchState
if ($st -and $st.backoff_until_utc) {
    try {
        $until = [DateTime]::Parse([string]$st.backoff_until_utc).ToUniversalTime()
        $nowUtc = [DateTime]::UtcNow
        if ($until -gt $nowUtc) {
            $delay = [Math]::Min($backoffCapSec, [int][Math]::Ceiling(($until - $nowUtc).TotalSeconds))
            if ($delay -gt 0) {
                Write-Host ("INFO FR #10558 ear backoff sleep={0}s until={1} n={2} last_exit={3}" -f `
                    $delay, $st.backoff_until_utc, $(if ($st.consecutive_short_exits) { $st.consecutive_short_exits } else { 0 }), $(if ($st.last_exit_code) { $st.last_exit_code } else { '?' }))
                Wait-BobStartSilentWatchdogPulse -TotalSec $delay -Label 'ear-backoff'
            }
        }
    } catch {
        Write-Host ("WARN FR #10558 ear backoff parse failed: {0}" -f $_.Exception.Message)
    }
}

$earArgs = @('--nick', $nick, '--home', $BobHome, '--channel', $channel, '--host', $IrcHost)
# Frozen bob-ear.exe still exits when scripts\bobreport.py drifts from provenance.txt
# (FR #7548). Refresh the runtime_* hashes before launch so a hotpatched script matches.
$provSync = Join-Path $scriptDir 'ear_runtime_provenance.py'
if ((Test-Path -LiteralPath $provSync -PathType Leaf) -and (Test-Path -LiteralPath (Join-Path $scriptDir 'provenance.txt') -PathType Leaf)) {
    $provPy = $null
    try { $provPy = Resolve-BobiversePython } catch { $provPy = $null }
    if ($provPy) {
        & $provPy $provSync --scripts $scriptDir
        if ($LASTEXITCODE -ne 0) {
            Write-Host ("WARN ear runtime provenance sync exit={0}" -f $LASTEXITCODE)
        }
    }
}
if ($useEarExe) {
    # FR #7390: log Select-BobEarLaunch.ps1 hash next to exe sha256 / source=.
    $launcherSha = ''
    try {
        $selPath = Join-Path $scriptDir 'Select-BobEarLaunch.ps1'
        if (Test-Path -LiteralPath $selPath -PathType Leaf) {
            $launcherSha = [string](Get-FileHash -LiteralPath $selPath -Algorithm SHA256).Hash
        }
    } catch { }
    Write-Host ("INFO ear host={0} nick={1} channels={2} via=bob-ear.exe sha256={3} launcher_sha256={4} source={5} version={6} (FR #1481/#7233/#7390)" -f `
        $IrcHost, $nick, $channel, $earPick.Sha256, $(if ([string]::IsNullOrWhiteSpace($launcherSha)) { 'unknown' } else { $launcherSha }), $(if ([string]::IsNullOrWhiteSpace([string]$earPick.SourceCommit)) { 'unknown' } else { $earPick.SourceCommit }), $earPick.ProductVersion)
    $launchStart = [DateTime]::UtcNow
    $earProc = $null
    try {
        $earProc = Start-Process -FilePath $earExe -ArgumentList $earArgs -PassThru -NoNewWindow
        Wait-BobStartChildProcessSilentWatchdog -Process $earProc -Label 'bob-ear'
        $exitCode = $earProc.ExitCode
    } finally {
        if ($earProc) { try { $earProc.Dispose() } catch { } }
    }
    $runtimeS = ([DateTime]::UtcNow - $launchStart).TotalSeconds
    Write-Host ("INFO FR #10558 ear child exit={0} runtime_s={1:N1}" -f $exitCode, $runtimeS)
    # FR #9861: exit 3 means another bob-ear already holds the home mutex.
    # Returning 3 makes NSSM launch another copy, which exits 3 again.
    # Stay in this wrapper and wait for the holder, then take over.
    if ($exitCode -eq 3) {
        $holder = @(Get-Process -Name 'bob-ear' -ErrorAction SilentlyContinue)
        if ($holder.Count -gt 0) {
            Write-Host ("INFO FR #9861 mutex busy; waiting for live bob-ear pid={0}" -f (($holder | Select-Object -ExpandProperty Id) -join ','))
            foreach ($h in $holder) {
                try { Wait-Process -Id $h.Id -ErrorAction SilentlyContinue } catch { }
            }
            $launchStart = [DateTime]::UtcNow
            & $earPick.Path @earArgs
            $exitCode = $LASTEXITCODE
            $runtimeS = ([DateTime]::UtcNow - $launchStart).TotalSeconds
            Write-Host ("INFO FR #10558 ear child exit={0} runtime_s={1:N1}" -f $exitCode, $runtimeS)
        }
    }
    $prevShort = 0
    if ($st -and $st.consecutive_short_exits -match '^\d+$') { $prevShort = [int]$st.consecutive_short_exits }
    if ($runtimeS -ge $shortExitSec) { $prevShort = 0 }
    elseif ($exitCode -ne 0) { $prevShort += 1 }
    $backoffUntil = ''
    if ($prevShort -ge 2) {
        $exp = [Math]::Pow(2, [Math]::Min(10, $prevShort - 2))
        $delay = [int][Math]::Min($backoffCapSec, [Math]::Max($backoffBaseSec, $backoffBaseSec * $exp))
        $backoffUntil = [DateTime]::UtcNow.AddSeconds($delay).ToString('o')
        Write-Host ("INFO FR #10558 ear scheduled backoff delay={0}s n={1}" -f $delay, $prevShort)
    }
    Write-EarLaunchState -Fields @{
        launcher_pid             = $PID
        last_exit_code           = $exitCode
        last_runtime_s           = [Math]::Round($runtimeS, 3)
        consecutive_short_exits  = $prevShort
        backoff_until_utc        = $backoffUntil
        written_utc              = [DateTime]::UtcNow.ToString('o')
    }
    exit $exitCode
}
if (-not $Python) {
    try { $Python = Resolve-BobiversePython } catch { throw 'python.exe missing (and scripts\bob-ear.exe not present; FR #1481)' }
}
if (-not (Test-Path -LiteralPath $agent)) { throw "missing $agent (and bob-ear.exe not present)" }
Write-Host "INFO ear host=$IrcHost nick=$nick channels=$channel via=python irc_agent.py"
$launchStartPy = [DateTime]::UtcNow
$earProcPy = $null
try {
    $earProcPy = Start-Process -FilePath $Python -ArgumentList (@('-u', $agent) + $earArgs) -PassThru -NoNewWindow
    Wait-BobStartChildProcessSilentWatchdog -Process $earProcPy -Label 'python-ear'
    $exitCodePy = $earProcPy.ExitCode
} finally {
    if ($earProcPy) { try { $earProcPy.Dispose() } catch { } }
}
$runtimePy = ([DateTime]::UtcNow - $launchStartPy).TotalSeconds
Write-Host ("INFO FR #10558 ear child exit={0} runtime_s={1:N1}" -f $exitCodePy, $runtimePy)
exit $exitCodePy
