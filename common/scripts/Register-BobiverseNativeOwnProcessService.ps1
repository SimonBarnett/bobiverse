#Requires -Version 5.1
# AIRC-HIDE-02 / FR #9130: register SERVICE_WIN32_OWN_PROCESS via sc.exe (no nssm install/set).
[CmdletBinding()]
param(
    [Parameter(ParameterSetName = 'SelfTest')]
    [switch]$SelfTest
)

Set-StrictMode -Version Latest

function Import-BobiverseNativeServiceScmIfNeeded {
    if (Get-Command Invoke-BobiverseServiceScConfig -ErrorAction SilentlyContinue) { return }
    $candidates = @(
        (Join-Path $PSScriptRoot 'Invoke-BobiverseServiceScm.ps1'),
        (Join-Path $PSScriptRoot '..\common\scripts\Invoke-BobiverseServiceScm.ps1'),
        (Join-Path $PSScriptRoot '..\..\common\scripts\Invoke-BobiverseServiceScm.ps1')
    )
    foreach ($p in $candidates) {
        if ($p -and (Test-Path -LiteralPath $p)) {
            . $p
            return
        }
    }
}

function Get-BobiverseNativeServiceImagePath {
    param([Parameter(Mandatory)][string]$Name)
    if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { return '' }
    $k = "HKLM:\SYSTEM\CurrentControlSet\Services\$Name"
    if (-not (Test-Path -LiteralPath $k)) { return '' }
    try {
        return [string](Get-ItemProperty -LiteralPath $k -Name ImagePath -ErrorAction Stop).ImagePath
    } catch {
        return ''
    }
}

function Test-BobiverseServiceHostedByNssm {
    param([Parameter(Mandatory)][string]$Name)
    $img = Get-BobiverseNativeServiceImagePath -Name $Name
    if (-not $img) { return $false }
    $leaf = [System.IO.Path]::GetFileName(($img -split '\s+', 2)[0].Trim('"'))
    return ($leaf -ieq 'nssm.exe')
}

function Wait-BobiverseNativeServiceHostGone {
    <# FR #11730: own-process host must be stopped before sc delete; failure-restart must not count as gone. #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [string]$HostExePath = '',
        [int]$TimeoutSeconds = 45
    )
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        $qx = & sc.exe queryex $Name 2>&1 | Out-String
        if ($qx -match 'STATE\s*:\s*4\s+RUNNING') {
            Start-Sleep -Milliseconds 500
            continue
        }
        $hostGone = $true
        if ($HostExePath) {
            $procs = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
                    $_.Path -and ($_.Path -ieq $HostExePath)
                })
            if ($procs.Count -gt 0) { $hostGone = $false }
        } elseif ($qx -match 'PID\s*:\s*(\d+)') {
            if ([int]$Matches[1] -gt 0) { $hostGone = $false }
        }
        if ($hostGone) { return $true }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    return $false
}

function Remove-BobiverseServiceScOnly {
    <# Stop/delete without nssm (native or sc fallback). #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [int]$TimeoutSeconds = 45,
        # FR #11730: upgrade keeps the SCM entry. sc delete leaves the key while a handle is open, and sc create then returns 1072/1073.
        [switch]$KeepService
    )
    if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { throw 'bad service name' }
    $svc = Get-Service -Name $Name -ErrorAction SilentlyContinue
    # FR #11689: hidden Airc (Services.msc SDDL) is invisible to Get-Service but the SCM key remains. sc create then returns 1073.
    $key = "HKLM:\SYSTEM\CurrentControlSet\Services\$Name"
    $registered = [bool]$svc -or (Test-Path -LiteralPath $key)
    if (-not $registered) {
        if (Get-Command Test-BobiverseServiceDeletePending -ErrorAction SilentlyContinue) {
            if (Test-BobiverseServiceDeletePending -Name $Name) {
                throw "service $Name delete pending"
            }
        }
        Write-Host "INFO service $Name absent"
        return
    }
    $hostExe = ''
    $img = Get-BobiverseNativeServiceImagePath -Name $Name
    if ($img) { $hostExe = ($img -split '\s+', 2)[0].Trim('"') }
    Write-Host "INFO clearing failure actions for $Name (FR #11730)"
    $null = & sc.exe failure $Name reset= 0 actions= "" 2>&1
    Write-Host "INFO stopping $Name (native sc path)"
    $null = & sc.exe stop $Name 2>&1
    Start-Sleep -Seconds 2
    if (-not (Wait-BobiverseNativeServiceHostGone -Name $Name -HostExePath $hostExe -TimeoutSeconds $TimeoutSeconds)) {
        throw "service $Name host process still running after stop ($TimeoutSeconds s)"
    }
    if ($KeepService) {
        Write-Host "INFO stopped $Name; keeping SCM entry (FR #11730)"
        return
    }
    $null = & sc.exe delete $Name 2>&1
    if (Get-Command Wait-BobiverseServiceGone -ErrorAction SilentlyContinue) {
        if (-not (Wait-BobiverseServiceGone -Name $Name -TimeoutSeconds $TimeoutSeconds)) {
            throw "service $Name still present after sc delete ($TimeoutSeconds s)"
        }
    }
    Write-Host "INFO removed service $Name"
}

function Register-BobiverseNativeOwnProcessService {
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string]$BinaryPath,
        [Parameter(Mandatory)][string]$Arguments,
        [string]$DisplayName = '',
        [string]$Description = '',
        [ValidateSet('auto', 'demand', 'disabled')][string]$Start = 'auto',
        [string]$Account = 'LocalSystem',
        [int[]]$FailureRestartDelaysMs = @(5000, 5000, 10000),
        [int]$FailureResetSec = 86400
    )
    if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { throw 'bad service name' }
    if (-not (Test-Path -LiteralPath $BinaryPath)) { throw "missing binary $BinaryPath" }
    $exe = (Resolve-Path -LiteralPath $BinaryPath).Path
    $argLine = ([string]$Arguments).Trim()
    $binPath = '"' + $exe + '"'
    if ($argLine) { $binPath += ' ' + $argLine }
    $key = "HKLM:\SYSTEM\CurrentControlSet\Services\$Name"
    $existed = (Test-Path -LiteralPath $key) -or [bool](Get-Service -Name $Name -ErrorAction SilentlyContinue)
    $startWord = switch ($Start) {
        'demand' { 'demand' }
        'disabled' { 'disabled' }
        default { 'auto' }
    }
    $disp = if ($DisplayName) { $DisplayName } else { $Name }
    if ($existed) {
        # FR #11730: 3.0.2477 cleared failure actions and stopped, then sc delete left the key for 45s.
        Remove-BobiverseServiceScOnly -Name $Name -KeepService
        Import-BobiverseNativeServiceScmIfNeeded
        if (-not (Get-Command Invoke-BobiverseServiceScConfig -ErrorAction SilentlyContinue)) {
            throw 'Invoke-BobiverseServiceScConfig missing (FR #11757)'
        }
        $cfg = Invoke-BobiverseServiceScConfig -Name $Name -BinPath $binPath -Start $Start `
            -DisplayName $disp -Account $Account -TimeoutSec 45
        Write-Host ("INFO FR #11730 sc config existing $Name via={0}" -f $cfg.Via)
    } else {
        Remove-BobiverseServiceScOnly -Name $Name
        $createArgs = @('create', $Name, 'binPath=', $binPath, 'start=', $startWord, 'DisplayName=', $disp)
        if ($Account -ieq 'LocalSystem') {
            $createArgs += @('obj=', 'LocalSystem')
        }
        & sc.exe @createArgs | Out-String | ForEach-Object { if ($_.Trim()) { Write-Host $_ } }
        if ($LASTEXITCODE -ne 0) { throw "sc create $Name failed ($LASTEXITCODE)" }
    }
    if ($Description) {
        & sc.exe description $Name $Description 2>&1 | Out-Null
    }
    $actions = ($FailureRestartDelaysMs | ForEach-Object { "restart/$_" }) -join '/'
    & sc.exe failure $Name reset= $FailureResetSec actions= $actions 2>&1 | Out-Null
    Write-Host "INFO FR #9130 native SCM registered $Name binPath=$exe"
    $img = Get-BobiverseNativeServiceImagePath -Name $Name
    if (-not $img) { throw "native register: ImagePath missing for $Name" }
    if ($img -match '(?i)nssm\.exe') { throw "native register: ImagePath still nssm for $Name" }
}

function Register-BobiverseNativeOwnProcessServiceSelfTest {
    $fail = 0
    function Assert([bool]$ok, [string]$name) {
        if (-not $ok) { Write-Host "FAIL $name"; $script:fail++ }
    }
    Assert ($null -ne (Get-Command Register-BobiverseNativeOwnProcessService -ErrorAction SilentlyContinue)) 'fn-exists'
    Assert ($null -ne (Get-Command Remove-BobiverseServiceScOnly -ErrorAction SilentlyContinue)) 'remove-fn'
    Assert ($null -ne (Get-Command Test-BobiverseServiceHostedByNssm -ErrorAction SilentlyContinue)) 'nssm-test-fn'
    if ($fail -gt 0) { exit 1 }
    Write-Host 'SELFTEST OK'
    exit 0
}

# FR #11780: dot-sourcing inside Import-BobiverseNativeServiceScmIfNeeded defines
# Invoke-BobiverseServiceScConfig only in that function. The command is gone on
# return, and Register then throws "missing". Load the helper in this scope.
if ($MyInvocation.InvocationName -eq '.') {
    foreach ($scmPath in @(
        (Join-Path $PSScriptRoot 'Invoke-BobiverseServiceScm.ps1'),
        (Join-Path $PSScriptRoot '..\common\scripts\Invoke-BobiverseServiceScm.ps1'),
        (Join-Path $PSScriptRoot '..\..\common\scripts\Invoke-BobiverseServiceScm.ps1')
    )) {
        if ($scmPath -and (Test-Path -LiteralPath $scmPath)) {
            . $scmPath
            break
        }
    }
}

if ($SelfTest) {
    Register-BobiverseNativeOwnProcessServiceSelfTest
    return
}

if ($MyInvocation.InvocationName -ne '.') {
    Write-Error 'Dot-source Register-BobiverseNativeOwnProcessService.ps1 or run -SelfTest.'
}