#Requires -Version 5.1
# AIRC-HIDE-01 / FR #9129; AIRC-CS-06 / FR #11051: status targets .NET SCM name (#11049).
# start | stop | restart stay on fleet Python Airc; status queries AircNet after hide (#11024).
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
    [Parameter(ParameterSetName = 'Run')]
    [string]$QueryName = '',
    [Parameter(ParameterSetName = 'SelfTest')]
    [switch]$SelfTest
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ServiceName = 'Airc'
# FR #11049 / AIRC-CS-01: default .NET OWN_PROCESS SCM name (ServiceCli.DefaultServiceName).
$AircDotNetStatusServiceName = 'AircNet'

$commonBoot = Join-Path $PSScriptRoot 'Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $commonBoot)) {
    $installGuess = Split-Path -Parent $PSScriptRoot
    if ($installGuess) {
        $commonBoot = Join-Path $installGuess 'common\scripts\Bobiverse-Common.ps1'
        if (-not (Test-Path -LiteralPath $commonBoot)) {
            $commonBoot = Join-Path (Split-Path -Parent $installGuess) 'common\scripts\Bobiverse-Common.ps1'
        }
    }
}
if (Test-Path -LiteralPath $commonBoot) { . $commonBoot }
$scm = ''
if (Get-Command Resolve-BobiverseServiceScmScript -ErrorAction SilentlyContinue) {
    $scm = Resolve-BobiverseServiceScmScript -ScriptsDir $PSScriptRoot
}
if (-not $scm) {
    $scm = Join-Path $PSScriptRoot 'Invoke-BobiverseServiceScm.ps1'
    if (-not (Test-Path -LiteralPath $scm)) {
        $scm = Join-Path (Split-Path -Parent $PSScriptRoot) 'common\scripts\Invoke-BobiverseServiceScm.ps1'
    }
    if (-not (Test-Path -LiteralPath $scm)) {
        $scm = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\scripts\Invoke-BobiverseServiceScm.ps1'
    }
}
if (-not $scm -or -not (Test-Path -LiteralPath $scm)) {
    throw "missing Invoke-BobiverseServiceScm.ps1 ($scm)"
}
$runSelfTest = [bool]$SelfTest
. $scm
$SelfTest = $runSelfTest

function Get-AircServiceState {
    param(
        [switch]$ForceSystem,
        [string]$Name = 'Airc',
        [int]$TimeoutSec = 90
    )
    $cmdletDenied = Test-BobiverseServiceCmdletDenied -Name $Name
    if (-not $cmdletDenied -and -not $ForceSystem) {
        try {
            $st = (Get-Service -Name $Name -ErrorAction Stop).Status.ToString().ToUpperInvariant()
            return [pscustomobject]@{ State = $st; Via = 'get-service'; ExitCode = 0 }
        } catch {
            # fall through to sc (hidden service may look missing to Get-Service; FR #11024)
        }
    }
    $r = Get-BobiverseServiceScState -Name $Name -ForceSystem:$ForceSystem -TimeoutSec $TimeoutSec
    if ($r.State -eq 'ACCESS_DENIED' -and $r.Via -eq 'direct') {
        $r = Get-BobiverseServiceScState -Name $Name -ForceSystem -TimeoutSec $TimeoutSec
    }
    return [pscustomobject]@{ State = $r.State; Via = $r.Via; ExitCode = $r.ExitCode }
}

function Invoke-AircServiceControlAction {
    param(
        [Parameter(Mandatory)][ValidateSet('start', 'stop')][string]$Verb,
        [switch]$ForceSystem,
        [switch]$DryRun,
        [string]$ServiceName = 'Airc',
        [int]$TimeoutSec = 90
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
    Assert ($ServiceName -eq 'Airc') $true 'locked-fleet-name'
    Assert ($AircDotNetStatusServiceName -eq 'AircNet') $true 'locked-dotnet-status-name'
    Assert ($AircDotNetStatusServiceName -notmatch 'PLACEHOLDER|TODO|TBD') $true 'dotnet-name-not-placeholder'
    Assert ($t -match '\$AircDotNetStatusServiceName') $true 'dotnet-status-constant'
    Assert ($t -match '\$qName\s*=') $true 'status-uses-dotnet-default'
    Assert ($t -match '\$AircDotNetStatusServiceName') $true 'status-dotnet-constant'
    Assert (Test-BobiverseScAccessDenied -Out 'denied' -ExitCode 5) $true 'denied-helper'
    if ($fail -gt 0) { exit 1 }
    Write-Host 'SELFTEST OK'
    exit 0
}

if ($SelfTest) {
    Invoke-AircServiceControlSelfTest
    return
}

# FR #11411 / FR #2928 parity: Import-BobiverseAircFleetServiceControl dot-sources this
# script; default Action=status would call exit and abort Install-Airc before helpers load.
if ($MyInvocation.InvocationName -eq '.') {
    return
}

$act = $Action.ToLowerInvariant()
switch ($act) {
    'status' {
        if ($DryRun) {
            Write-Output ("dry-run status {0}" -f $AircDotNetStatusServiceName)
            exit 0
        }
        $qName = if ($QueryName) { $QueryName } else { $AircDotNetStatusServiceName }
        $s = Get-AircServiceState -ForceSystem:$ForceSystem -Name $qName
        if ($s.State -eq 'UNKNOWN' -and [int]$s.ExitCode -eq 5) {
            $s = [pscustomobject]@{ State = 'ACCESS_DENIED'; Via = $s.Via; ExitCode = 5 }
        }
        if ($s.State -eq 'MISSING') { exit 2 }
        Write-Output ("{0} via={1}" -f $s.State, $s.Via)
        if ($s.State -eq 'ACCESS_DENIED') { exit 5 }
        exit 0
    }
    'start' {
        $rc = Invoke-AircServiceControlAction -Verb 'start' -ForceSystem:$ForceSystem -DryRun:$DryRun -TimeoutSec $TimeoutSec
        exit $rc
    }
    'stop' {
        $rc = Invoke-AircServiceControlAction -Verb 'stop' -ForceSystem:$ForceSystem -DryRun:$DryRun -TimeoutSec $TimeoutSec
        exit $rc
    }
    'restart' {
        $null = Invoke-AircServiceControlAction -Verb 'stop' -ForceSystem:$ForceSystem -DryRun:$DryRun -TimeoutSec $TimeoutSec
        $deadline = [datetime]::UtcNow.AddSeconds($TimeoutSec)
        while ([datetime]::UtcNow -lt $deadline) {
            $st = Get-AircServiceState -ForceSystem:$ForceSystem -TimeoutSec $TimeoutSec
            if ($st.State -eq 'STOPPED' -or $st.State -eq 'MISSING') { break }
            Start-Sleep -Milliseconds 500
        }
        $rc = Invoke-AircServiceControlAction -Verb 'start' -ForceSystem:$ForceSystem -DryRun:$DryRun -TimeoutSec $TimeoutSec
        exit $rc
    }
    default {
        throw "bad action $Action"
    }
}