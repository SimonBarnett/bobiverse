#Requires -Version 5.1
<#
.SYNOPSIS
  FR #11057 / AIRC-CS-08: flamingo cutover from Python/nssm interim Airc to native airc-service-net.exe.
  FR #11290: apply Services.msc hide SDDL after production Airc RUNNING (Install-Airc parity).

.DESCRIPTION
  Keeps service Airc (nssm interim) RUNNING until staging service AircNet reports RUNNING within 30s
  with one OWN_PROCESS PID and no SCM Event 7039, then stops the interim host and re-registers Airc
  as native .NET. Digest #11047 S3 (interim until cutover) and S1 (one PID, no 7039).
#>
[CmdletBinding(DefaultParameterSetName = 'Run')]
param(
    [string]$NetExe = '',
    [string]$InstallRoot = '',
    [string]$StagingServiceName = 'AircNet',
    [string]$ProductionServiceName = 'Airc',
    [int]$RunningTimeoutSec = 30,
    [switch]$WhatIf,
    [switch]$DryRun,
    [Parameter(ParameterSetName = 'SelfTest')]
    [switch]$SelfTest
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
# Sparse / checkout tree: common lives beside airc/, not under airc/ (match Start-AircConsole.ps1).
$installRootGuess = Split-Path -Parent $scriptDir
$commonDir = Join-Path $installRootGuess 'common\scripts'
if (-not (Test-Path -LiteralPath $commonDir)) {
    $bobRoot = Split-Path -Parent (Split-Path -Parent $scriptDir)
    $commonDir = Join-Path $bobRoot 'common\scripts'
}

function Invoke-AircServiceNetCutoverSelfTest {
    $t = Get-Content -LiteralPath $PSCommandPath -Raw -Encoding UTF8
    $fail = 0
    function Assert([bool]$ok, [string]$name) {
        if (-not $ok) { Write-Host "FAIL $name"; $script:fail++ }
    }
    Assert ($t -match 'wait-servicenet-running') 'phase-wait-running'
    Assert ($t -match 'stop-interim-airc') 'phase-stop-interim'
    Assert ($t -match 'Test-BobiverseServiceHostedByNssm') 'nssm-detect'
    Assert ($t -match '7039') 'event-7039'
    Assert ($t -notmatch 'expected one \$ExePath process') 'wait-no-global-exe-count'
    Assert ($t -match 'finally removed staging') 'staging-finally'
    Assert ($StagingServiceName -eq 'AircNet') 'staging-name'
    Assert ($ProductionServiceName -eq 'Airc') 'production-name'
    if ($fail -gt 0) { exit 1 }
    Write-Host 'SELFTEST OK'
    exit 0
}

if ($SelfTest) {
    Invoke-AircServiceNetCutoverSelfTest
    return
}

$commonPs1 = Join-Path $scriptDir 'Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $commonPs1)) { $commonPs1 = Join-Path $commonDir 'Bobiverse-Common.ps1' }
. $commonPs1
$nativeReg = Join-Path $scriptDir 'Register-BobiverseNativeOwnProcessService.ps1'
if (-not (Test-Path -LiteralPath $nativeReg)) {
    $nativeReg = Join-Path $commonDir 'Register-BobiverseNativeOwnProcessService.ps1'
}
if (Test-Path -LiteralPath $nativeReg) { . $nativeReg }
$scmHelper = Join-Path $scriptDir 'Invoke-BobiverseServiceScm.ps1'
if (-not (Test-Path -LiteralPath $scmHelper) -and (Get-Command Resolve-BobiverseServiceScmScript -ErrorAction SilentlyContinue)) {
    $scmHelper = Resolve-BobiverseServiceScmScript -ScriptsDir $scriptDir -InstallRoot $installRootGuess
}
if (-not (Test-Path -LiteralPath $scmHelper)) {
    $scmHelper = Join-Path $commonDir 'Invoke-BobiverseServiceScm.ps1'
}
if (Test-Path -LiteralPath $scmHelper) { . $scmHelper }

$hideSddlPs1 = Join-Path $scriptDir 'Set-BobiverseAircServicesMscHide.ps1'
if (-not (Test-Path -LiteralPath $hideSddlPs1)) {
    $hideSddlPs1 = Join-Path $commonDir 'Set-BobiverseAircServicesMscHide.ps1'
}
if ((Test-Path -LiteralPath $hideSddlPs1) -and -not (Get-Command Set-BobiverseAircServicesMscHide -ErrorAction SilentlyContinue)) {
    . $hideSddlPs1
}

$ctrlPs1 = Join-Path $scriptDir 'Invoke-AircServiceControl.ps1'

function Invoke-AircServiceNetCutoverApplyMscHide {
    param([Parameter(Mandatory)][string]$Name)
    # FR #11290 / AIRC-HIDE-03: match Install-Airc.ps1 after native Airc is RUNNING.
    if (-not (Get-Command Set-BobiverseAircServicesMscHide -ErrorAction SilentlyContinue)) {
        Write-Host "WARN FR #11290 Set-BobiverseAircServicesMscHide not loaded; skip hide"
        return
    }
    Set-BobiverseAircServicesMscHide -Name $Name
    if (-not (Test-BobiverseAircServicesMscHideApplied -Name $Name)) {
        throw "FR #11290 post-hide: sdshow does not match locked hide SDDL for $Name"
    }
    if (Test-Path -LiteralPath $ctrlPs1) {
        $statusOut = & $ctrlPs1 -Action status -QueryName $Name 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0 -or "$statusOut" -notmatch '(?m)^RUNNING via=') {
            throw ("FR #11290 post-hide: helper status must report RUNNING via= (got exit=$LASTEXITCODE raw=" + ($statusOut -replace '\s+', ' ').Trim() + ')')
        }
    }
}

if (-not (Test-BobiverseIsAdmin)) {
    throw 'Invoke-AircServiceNetFlamingoCutover requires elevation (Administrator)'
}

if (-not $InstallRoot) {
    $InstallRoot = Join-Path (Get-BobiverseAiRoot) 'airc'
}
if (-not $NetExe) {
    foreach ($cand in @(
            (Join-Path $InstallRoot 'airc-service-net.exe'),
            (Join-Path $InstallRoot 'airc\airc-service-net.exe')
        )) {
        if ($cand -and (Test-Path -LiteralPath $cand)) { $NetExe = $cand; break }
    }
}
if (-not $NetExe -or -not (Test-Path -LiteralPath $NetExe)) {
    throw 'missing airc-service-net.exe; pass -NetExe or lay the build under install root (FR #11052)'
}
$NetExe = (Resolve-Path -LiteralPath $NetExe).Path

function Get-AircScState {
    param([Parameter(Mandatory)][string]$Name)
    $r = Get-BobiverseServiceScState -Name $Name -ForceSystem -TimeoutSec $RunningTimeoutSec
    return [string]$r.State
}

function Wait-ServiceNetRunning {
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string]$ExePath
    )
    # wait-servicenet-running: RUNNING within 30s, one PID, no Event 7039 (digest #11047 S1).
    $startUtc = [DateTime]::UtcNow
    $deadline = [datetime]::UtcNow.AddSeconds($RunningTimeoutSec)
    $running = $false
    $svcPid = 0
    while ([datetime]::UtcNow -lt $deadline) {
        $qx = & sc.exe queryex $Name 2>&1 | Out-String
        if ($qx -match 'STATE\s*:\s*4\s+RUNNING') {
            $running = $true
            if ($qx -match 'PID\s*:\s*(\d+)') { $svcPid = [int]$Matches[1] }
            break
        }
        Start-Sleep -Milliseconds 500
    }
    if (-not $running) { throw "wait-servicenet-running: $Name not RUNNING within ${RunningTimeoutSec}s" }
    if ($svcPid -le 0) { throw 'wait-servicenet-running: missing PID' }
    $proc = Get-Process -Id $svcPid -ErrorAction Stop
    if (-not $proc.Path) { throw 'wait-servicenet-running: process path unavailable' }
    if ($proc.Path -ine $ExePath) {
        throw ("wait-servicenet-running: PID image mismatch $($proc.Path) expected $ExePath")
    }
    # FR #11258: digest S1 is one OWN_PROCESS PID for this service, not one exe image on the host.
    $evtFilter = @"
<QueryList>
  <Query Id="0" Path="System">
    <Select Path="System">
      *[System[Provider[@Name='Service Control Manager'] and EventID=7039 and TimeCreated[@SystemTime&gt;='$($startUtc.ToString("o"))']]]
    </Select>
  </Query>
</QueryList>
"@
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $evts = Get-WinEvent -FilterXml $evtFilter -ErrorAction SilentlyContinue
    $ErrorActionPreference = $prev
    if ($evts) {
        foreach ($e in $evts) {
            if ($e.Message -match [regex]::Escape($Name)) {
                throw "wait-servicenet-running: Event 7039 for $Name"
            }
        }
    }
    Write-Host ("INFO wait-servicenet-running ok name={0} pid={1}" -f $Name, $svcPid)
}

function Assert-InterimAircRunning {
    if (-not (Get-Command Test-BobiverseServiceHostedByNssm -ErrorAction SilentlyContinue)) {
        throw 'Register-BobiverseNativeOwnProcessService.ps1 not loaded'
    }
    if (-not (Test-BobiverseServiceHostedByNssm -Name $ProductionServiceName)) {
        $img = Get-BobiverseNativeServiceImagePath -Name $ProductionServiceName
        if ($img -and $img -match '(?i)airc-service-net') {
            Write-Host "INFO $ProductionServiceName already native .NET; cutover not required"
            return $false
        }
        throw "FR #11057: $ProductionServiceName is not nssm-hosted interim (digest S3)"
    }
    $st = Get-AircScState -Name $ProductionServiceName
    if ($st -ne 'RUNNING') {
        throw "FR #11057: interim $ProductionServiceName must be RUNNING before cutover (state=$st)"
    }
    Write-Host "INFO interim $ProductionServiceName RUNNING via nssm"
    return $true
}

$needCutover = Assert-InterimAircRunning
if (-not $needCutover) {
    Invoke-AircServiceNetCutoverApplyMscHide -Name $ProductionServiceName
    exit 0
}

$appParams = Get-BobiverseServiceAppParameters -ServiceName $ProductionServiceName
if (-not $appParams) { throw "missing AppParameters for $ProductionServiceName" }
$ircArgs = Get-BobiverseAircServiceNetIrcArgsFromInterim -AppParameters $appParams
$displayName = "airc console (.NET FR #11057)"
$description = 'Native .NET Airc console (AIRC-CS-08 flamingo cutover)'

if ($WhatIf -or $DryRun) {
    Write-Host ("dry-run FR #11057 staging={0} production={1} netExe={2}" -f $StagingServiceName, $ProductionServiceName, $NetExe)
    Write-Host ("dry-run ircArgs={0}" -f ($ircArgs -replace '(?i)password[^"\s]*', 'password=***'))
    exit 0
}

# Stage AircNet beside live nssm Airc (digest S3: interim stays up until .NET RUNNING).
$stagingTouched = $false
try {
    $stageArgs = "--service --service-name $StagingServiceName $ircArgs"
    if (Get-Service -Name $StagingServiceName -ErrorAction SilentlyContinue) {
        Remove-BobiverseServiceScOnly -Name $StagingServiceName
    }
    Register-BobiverseNativeOwnProcessService -Name $StagingServiceName -BinaryPath $NetExe -Arguments $stageArgs `
        -DisplayName ($displayName + ' [staging]') -Description $description -Start demand `
        -FailureRestartDelaysMs @(5000, 5000, 10000)
    $stagingTouched = $true
    $null = Invoke-BobiverseServiceSc -Name $StagingServiceName -Verb start -ForceSystem -TimeoutSec $RunningTimeoutSec
    Wait-ServiceNetRunning -Name $StagingServiceName -ExePath $NetExe

    # stop-interim-airc: only after wait-servicenet-running succeeded.
    Write-Host "INFO stop-interim-airc $ProductionServiceName (staging $StagingServiceName is RUNNING)"
    $nssm = Resolve-BobiverseNssm
    if ($nssm -and (Test-Path -LiteralPath $nssm)) {
        $prevEa = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            & $nssm stop $ProductionServiceName 2>&1 | Out-Null
            Start-Sleep -Seconds 2
            & $nssm remove $ProductionServiceName confirm 2>&1 | Out-Null
        } finally {
            $ErrorActionPreference = $prevEa
        }
    }
    Remove-BobiverseServiceScOnly -Name $ProductionServiceName

    $prodArgs = "--service --service-name $ProductionServiceName $ircArgs"
    Register-BobiverseNativeOwnProcessService -Name $ProductionServiceName -BinaryPath $NetExe -Arguments $prodArgs `
        -DisplayName $displayName -Description $description -Start auto `
        -FailureRestartDelaysMs @(5000, 5000, 10000)
    $null = Invoke-BobiverseServiceSc -Name $ProductionServiceName -Verb start -ForceSystem -TimeoutSec $RunningTimeoutSec
    Wait-ServiceNetRunning -Name $ProductionServiceName -ExePath $NetExe

    if (Test-Path -LiteralPath $ctrlPs1) {
        $stLine = & $ctrlPs1 -Action status
        Write-Host "INFO helper status: $stLine"
        if ($stLine -notmatch '(?i)RUNNING') {
            throw 'Invoke-AircServiceControl did not report RUNNING after cutover (digest S2)'
        }
    }

    Invoke-AircServiceNetCutoverApplyMscHide -Name $ProductionServiceName

    Write-Host 'OK FR #11057 cutover complete (closes #11021 on flamingo S1)'
} finally {
    if ($stagingTouched -and (Get-Service -Name $StagingServiceName -ErrorAction SilentlyContinue)) {
        Remove-BobiverseServiceScOnly -Name $StagingServiceName
        Write-Host "INFO finally removed staging $StagingServiceName"
    }
}
exit 0