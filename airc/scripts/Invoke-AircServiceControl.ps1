#Requires -Version 5.1
# AIRC-HIDE-01 / FR #9129: status | start | stop | restart for service Airc when
# Get-Service would Access Denied after hide SDDL. Never Get-Service-only control.
[CmdletBinding(DefaultParameterSetName = 'Run')]
param(
    [Parameter(ParameterSetName = 'Run', Position = 0)]
    [ValidateSet('status', 'start', 'stop', 'restart')]
    [string]$Action = 'status',
    [Parameter(ParameterSetName = 'Run')]
    [int]$TimeoutSec = 90,
    [Parameter(ParameterSetName = 'Run')]
    [switch]$DryRun,
    [Parameter(ParameterSetName = 'Run')]
    [switch]$ForceSystem,
    [Parameter(ParameterSetName = 'SelfTest')]
    [switch]$SelfTest
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ServiceName = 'Airc'

$scm = Join-Path $PSScriptRoot 'Invoke-BobiverseServiceScm.ps1'
if (-not (Test-Path -LiteralPath $scm)) {
    $scm = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\scripts\Invoke-BobiverseServiceScm.ps1'
}
if (-not (Test-Path -LiteralPath $scm)) { throw "missing Invoke-BobiverseServiceScm.ps1 ($scm)" }
$runSelfTest = [bool]$SelfTest
. $scm
$SelfTest = $runSelfTest

function Get-AircServiceState {
    param([switch]$ForceSystem)
    $cmdletDenied = Test-BobiverseServiceCmdletDenied -Name $ServiceName
    if (-not $cmdletDenied -and -not $ForceSystem) {
        try {
            $st = (Get-Service -Name $ServiceName -ErrorAction Stop).Status.ToString().ToUpperInvariant()
            return [pscustomobject]@{ State = $st; Via = 'get-service'; ExitCode = 0 }
        } catch {
            if ($_.Exception.Message -notmatch '(?i)Cannot find any service|was not found') {
                # fall through to sc
            } else {
                throw $_.Exception.Message
            }
        }
    }
    $r = Get-BobiverseServiceScState -Name $ServiceName -ForceSystem:$ForceSystem -TimeoutSec $TimeoutSec
    if ($r.State -eq 'ACCESS_DENIED' -and $r.Via -eq 'direct') {
        $r = Get-BobiverseServiceScState -Name $ServiceName -ForceSystem -TimeoutSec $TimeoutSec
    }
    return [pscustomobject]@{ State = $r.State; Via = $r.Via; ExitCode = $r.ExitCode }
}

function Invoke-AircServiceControlAction {
    param(
        [Parameter(Mandatory)][ValidateSet('start', 'stop')][string]$Verb,
        [switch]$ForceSystem
    )
    if ($DryRun) {
        Write-Output ("dry-run {0} {1} forceSystem={2}" -f $Verb, $ServiceName, [bool]$ForceSystem)
        return 0
    }
    $cmdletDenied = Test-BobiverseServiceCmdletDenied -Name $ServiceName
    $useSystem = $ForceSystem -or $cmdletDenied
    $r = Invoke-BobiverseServiceSc -Name $ServiceName -Verb $Verb -ForceSystem:$useSystem -TimeoutSec $TimeoutSec
    if (-not $useSystem -and (Test-BobiverseScAccessDenied -Out $r.Output -ExitCode $r.ExitCode)) {
        $r = Invoke-BobiverseServiceSc -Name $ServiceName -Verb $Verb -ForceSystem -TimeoutSec $TimeoutSec
    }
    if ($r.ExitCode -ne 0 -and $Verb -eq 'start' -and ($r.Output -match '(?i)1056|already running')) {
        return 0
    }
    if ($r.ExitCode -ne 0 -and $Verb -eq 'stop' -and ($r.Output -match '(?i)1062|not started')) {
        return 0
    }
    return [int]$r.ExitCode
}

function Invoke-AircServiceControlSelfTest {
    $fail = 0
    function Assert([bool]$ok, [string]$name) {
        if (-not $ok) {
            Write-Host "FAIL $name"
            $script:fail++
        }
    }
    $t = Get-Content -LiteralPath $PSCommandPath -Raw -Encoding UTF8
    Assert ($t -notmatch 'Start-Service\s+Airc') $true 'no-start-service-airc'
    Assert ($t -notmatch 'Stop-Service\s+Airc') $true 'no-stop-service-airc'
    Assert ($t -notmatch 'Restart-Service\s+Airc') $true 'no-restart-service-airc'
    Assert ($t -match 'Invoke-BobiverseServiceSc') $true 'uses-scm-helper'
    Assert ($t -match 'Test-BobiverseServiceCmdletDenied') $true 'detects-cmdlet-denied'
    Assert ($ServiceName -eq 'Airc') $true 'locked-name'
    Assert (Test-BobiverseScAccessDenied -Out 'denied' -ExitCode 5) $true 'denied-helper'
    if ($fail -gt 0) { exit 1 }
    Write-Host 'SELFTEST OK'
    exit 0
}

if ($SelfTest) {
    Invoke-AircServiceControlSelfTest
    return
}

$act = $Action.ToLowerInvariant()
switch ($act) {
    'status' {
        if ($DryRun) {
            Write-Output 'dry-run status Airc'
            exit 0
        }
        $s = Get-AircServiceState -ForceSystem:$ForceSystem
        if ($s.State -eq 'MISSING') { exit 2 }
        Write-Output ("{0} via={1}" -f $s.State, $s.Via)
        if ($s.State -eq 'ACCESS_DENIED') { exit 5 }
        exit 0
    }
    'start' {
        $rc = Invoke-AircServiceControlAction -Verb 'start' -ForceSystem:$ForceSystem
        exit $rc
    }
    'stop' {
        $rc = Invoke-AircServiceControlAction -Verb 'stop' -ForceSystem:$ForceSystem
        exit $rc
    }
    'restart' {
        $null = Invoke-AircServiceControlAction -Verb 'stop' -ForceSystem:$ForceSystem
        $deadline = [datetime]::UtcNow.AddSeconds($TimeoutSec)
        while ([datetime]::UtcNow -lt $deadline) {
            $st = Get-AircServiceState -ForceSystem:$ForceSystem
            if ($st.State -eq 'STOPPED' -or $st.State -eq 'MISSING') { break }
            Start-Sleep -Milliseconds 500
        }
        $rc = Invoke-AircServiceControlAction -Verb 'start' -ForceSystem:$ForceSystem
        exit $rc
    }
    default {
        throw "bad action $Action"
    }
}