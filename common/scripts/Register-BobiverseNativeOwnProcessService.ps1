#Requires -Version 5.1
# AIRC-HIDE-02 / FR #9130: register SERVICE_WIN32_OWN_PROCESS via sc.exe (no nssm install/set).
[CmdletBinding()]
param(
    [Parameter(ParameterSetName = 'SelfTest')]
    [switch]$SelfTest
)

Set-StrictMode -Version Latest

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

function Remove-BobiverseServiceScOnly {
    <# Stop/delete without nssm (native or sc fallback). #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [int]$TimeoutSeconds = 45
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
    Write-Host "INFO stopping $Name (native sc path)"
    # FR #11730: failure restart (5s) brings the host back during sc delete, so the key never leaves and the exe stays locked.
    & sc.exe failure $Name reset= 0 actions= "" 2>&1 | Out-Null
    $null = & sc.exe stop $Name 2>&1
    $stopDeadline = (Get-Date).AddSeconds(20)
    do {
        $q = & sc.exe query $Name 2>&1 | Out-String
        if ($q -match 'STATE\s+:\s+\d+\s+STOPPED' -or $q -match '1060' -or $q -match 'does not exist') { break }
        $qx = & sc.exe queryex $Name 2>&1 | Out-String
        if ($qx -match 'PID\s+:\s+(\d+)') {
            $hostPid = [int]$Matches[1]
            if ($hostPid -gt 0) {
                try { Stop-Process -Id $hostPid -Force -ErrorAction SilentlyContinue } catch { }
            }
        }
        Start-Sleep -Milliseconds 400
    } while ((Get-Date) -lt $stopDeadline)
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
    Remove-BobiverseServiceScOnly -Name $Name
    $startWord = switch ($Start) {
        'demand' { 'demand' }
        'disabled' { 'disabled' }
        default { 'auto' }
    }
    $disp = if ($DisplayName) { $DisplayName } else { $Name }
    $createArgs = @('create', $Name, 'binPath=', $binPath, 'start=', $startWord, 'DisplayName=', $disp)
    if ($Account -ieq 'LocalSystem') {
        $createArgs += @('obj=', 'LocalSystem')
    }
    & sc.exe @createArgs | Out-String | ForEach-Object { if ($_.Trim()) { Write-Host $_ } }
    if ($LASTEXITCODE -ne 0) { throw "sc create $Name failed ($LASTEXITCODE)" }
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

if ($SelfTest) {
    Register-BobiverseNativeOwnProcessServiceSelfTest
    return
}

if ($MyInvocation.InvocationName -ne '.') {
    Write-Error 'Dot-source Register-BobiverseNativeOwnProcessService.ps1 or run -SelfTest.'
}