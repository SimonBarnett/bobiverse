#Requires -Version 5.1
# AIRC-HIDE-01 / FR #9129: SCM status and start/stop via sc.exe; LocalSystem scheduled
# task when cmdlet or sc.exe returns Access Denied (hidden service DACL).
[CmdletBinding(DefaultParameterSetName = 'Library')]
param(
    [Parameter(ParameterSetName = 'SelfTest')]
    [switch]$SelfTest
)

Set-StrictMode -Version Latest

function ConvertFrom-BobiverseScQueryOutput {
    <# Pure: sc.exe query stdout -> RUNNING|STOPPED|START_PENDING|STOP_PENDING|PAUSED|MISSING|UNKNOWN #>
    param([AllowNull()][string]$Text)
    if (-not $Text) { return 'UNKNOWN' }
    $t = $Text -replace "`r", ''
    if ($t -match '(?i)\b1060\b|service does not exist') { return 'MISSING' }
    if ($t -match '(?i)access is denied') { return 'ACCESS_DENIED' }
    if ($t -match 'STATE\s*:\s*\d+\s+(\w+)') { return $Matches[1].ToUpperInvariant() }
    return 'UNKNOWN'
}

function Test-BobiverseServiceCmdletDenied {
  <# True when Get-Service fails (access denied, or hidden service looks missing - FR #11024). #>
    param([Parameter(Mandatory)][string]$Name)
    if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { return $false }
    try {
        $null = Get-Service -Name $Name -ErrorAction Stop
        return $false
    } catch {
        $msg = $_.Exception.Message
        # Hidden services: Get-Service reports missing though sc/SYSTEM still has LC (FR #11024).
        if ($msg -match '(?i)Cannot find any service|service .* was not found') { return $true }
        if ($msg -match '(?i)access is denied|cannot open .* service') { return $true }
        return $false
    }
}

function Test-BobiverseScAccessDenied {
    param([AllowNull()][string]$Out, [int]$ExitCode = 0)
    if ($ExitCode -eq 5) { return $true }
    if ($Out -and ($Out -match '(?i)access is denied')) { return $true }
    return $false
}

function Invoke-BobiverseScExe {
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][ValidateSet('query', 'start', 'stop')][string]$Verb
    )
    $sc = Join-Path $env:SystemRoot 'System32\sc.exe'
    switch ($Verb) {
        'query' { $raw = & $sc query $Name 2>&1 | Out-String; $rc = $LASTEXITCODE }
        'start' { $raw = & $sc start $Name 2>&1 | Out-String; $rc = $LASTEXITCODE }
        'stop' { $raw = & $sc stop $Name 2>&1 | Out-String; $rc = $LASTEXITCODE }
    }
    return [pscustomobject]@{ ExitCode = $rc; Output = $raw }
}

function Invoke-BobiverseScExeViaSystem {
    <# FR #11757: run arbitrary sc.exe argv as SYSTEM (hidden service DACL). Args via JSON file. #>
    param(
        [Parameter(Mandatory)][string[]]$ScArgs,
        [int]$TimeoutSec = 45
    )
    if (-not $ScArgs -or $ScArgs.Count -lt 1) { throw 'sc args required' }
    $base = if ($env:ProgramData) { $env:ProgramData } else { 'C:\ProgramData' }
    $work = Join-Path $base 'Bobiverse\run\airc-scm-system'
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    $stamp = [Guid]::NewGuid().ToString('N')
    $result = Join-Path $work ("result-{0}.json" -f $stamp)
    $wrapper = Join-Path $work ("run-{0}.ps1" -f $stamp)
    $argsFile = Join-Path $work ("sc-args-{0}.json" -f $stamp)
    $sc = Join-Path $env:SystemRoot 'System32\sc.exe'
    $utf8 = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllText($argsFile, ($ScArgs | ConvertTo-Json -Compress), $utf8)
    $body = @'
param()
$ErrorActionPreference = "Stop"
$sc = "__SC__"
$ArgsFile = "__ARGS__"
$Result = "__RESULT__"
$scArgs = Get-Content -LiteralPath $ArgsFile -Raw -Encoding UTF8 | ConvertFrom-Json
$raw = & $sc @scArgs 2>&1 | Out-String
$rc = $LASTEXITCODE
$iden = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$obj = @{
    exitCode = $rc
    output = $raw
    identity = $iden
    verb = [string]$scArgs[0]
}
$utf8 = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText($Result, ($obj | ConvertTo-Json -Compress), $utf8)
try { Remove-Item -LiteralPath $ArgsFile -Force -ErrorAction SilentlyContinue } catch { }
'@.Replace('__SC__', $sc).Replace('__ARGS__', $argsFile).Replace('__RESULT__', $result)
    [System.IO.File]::WriteAllText($wrapper, $body, $utf8)
    $taskName = 'bobiverse-airc-scm-control'
    $argLine = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}"' -f $wrapper
    try { Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue } catch { }
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $argLine -WorkingDirectory $work
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $limit = New-TimeSpan -Seconds ([Math]::Max($TimeoutSec, 15))
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit $limit -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -Settings $settings -Force | Out-Null
    Start-ScheduledTask -TaskName $taskName
    $deadline = [datetime]::UtcNow.AddSeconds($TimeoutSec)
    while ([datetime]::UtcNow -lt $deadline) {
        if (Test-Path -LiteralPath $result) { break }
        Start-Sleep -Milliseconds 250
    }
    try { Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue } catch { }
    try { Remove-Item -LiteralPath $wrapper -Force -ErrorAction SilentlyContinue } catch { }
    try { Remove-Item -LiteralPath $argsFile -Force -ErrorAction SilentlyContinue } catch { }
    if (-not (Test-Path -LiteralPath $result)) {
        throw "SYSTEM sc $($ScArgs[0]) timed out after ${TimeoutSec}s"
    }
    $parsed = Get-Content -LiteralPath $result -Raw -Encoding UTF8 | ConvertFrom-Json
    try { Remove-Item -LiteralPath $result -Force -ErrorAction SilentlyContinue } catch { }
    return [pscustomobject]@{
        ExitCode = [int]$parsed.exitCode
        Output = [string]$parsed.output
        Identity = [string]$parsed.identity
        Via = 'system'
    }
}

function Invoke-BobiverseServiceScViaSystem {
    <# Run one sc.exe verb as SYSTEM via a short-lived scheduled task. Writes result JSON. #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][ValidateSet('query', 'start', 'stop')][string]$Verb,
        [int]$TimeoutSec = 90
    )
    if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { throw 'bad service name' }
    return Invoke-BobiverseScExeViaSystem -ScArgs @($Verb, $Name) -TimeoutSec $TimeoutSec
}

function Set-BobiverseNativeServiceConfigRegistry {
    <# FR #11757: MSI upgrade when sc config is access-denied but the SCM registry key exists. #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string]$BinPath,
        [ValidateSet('auto', 'demand', 'disabled')][string]$Start = 'auto',
        [string]$DisplayName = '',
        [string]$Account = 'LocalSystem'
    )
    if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { throw 'bad service name' }
    $key = "HKLM:\SYSTEM\CurrentControlSet\Services\$Name"
    if (-not (Test-Path -LiteralPath $key)) { throw "registry key missing for $Name" }
    $startDword = switch ($Start) {
        'demand' { 3 }
        'disabled' { 4 }
        default { 2 }
    }
    Set-ItemProperty -LiteralPath $key -Name ImagePath -Value $BinPath
    Set-ItemProperty -LiteralPath $key -Name Start -Value $startDword -Type DWord
    if ($DisplayName) {
        Set-ItemProperty -LiteralPath $key -Name DisplayName -Value $DisplayName
    }
    if ($Account -ieq 'LocalSystem') {
        Set-ItemProperty -LiteralPath $key -Name ObjectName -Value 'LocalSystem'
    }
    Write-Host "INFO FR #11757 registry configured $Name"
}

function Invoke-BobiverseServiceScConfig {
    <# sc config with SYSTEM retry and registry fallback for hidden services (FR #11757). #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string]$BinPath,
        [ValidateSet('auto', 'demand', 'disabled')][string]$Start = 'auto',
        [string]$DisplayName = '',
        [string]$Account = 'LocalSystem',
        [int]$TimeoutSec = 45
    )
    if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { throw 'bad service name' }
    $startWord = switch ($Start) {
        'demand' { 'demand' }
        'disabled' { 'disabled' }
        default { 'auto' }
    }
    $disp = if ($DisplayName) { $DisplayName } else { $Name }
    $configArgs = @('config', $Name, 'binPath=', $BinPath, 'start=', $startWord, 'DisplayName=', $disp)
    if ($Account -ieq 'LocalSystem') { $configArgs += @('obj=', 'LocalSystem') }
    $sc = Join-Path $env:SystemRoot 'System32\sc.exe'
    $raw = & $sc @configArgs 2>&1 | Out-String
    $rc = $LASTEXITCODE
    if ($rc -eq 0) {
        Write-Host "INFO sc config $Name (direct)"
        return [pscustomobject]@{ ExitCode = 0; Via = 'direct' }
    }
    if (-not (Test-BobiverseScAccessDenied -Out $raw -ExitCode $rc)) {
        throw "sc config $Name failed ($rc)"
    }
    $key = "HKLM:\SYSTEM\CurrentControlSet\Services\$Name"
    try {
        $sys = Invoke-BobiverseScExeViaSystem -ScArgs $configArgs -TimeoutSec $TimeoutSec
        if ($sys.ExitCode -eq 0) {
            Write-Host "INFO sc config $Name via=system"
            return [pscustomobject]@{ ExitCode = 0; Via = 'system' }
        }
        $raw = $sys.Output
        $rc = $sys.ExitCode
    } catch {
        Write-Host ("WARN FR #11757 SYSTEM sc config: {0}" -f $_.Exception.Message)
    }
    if (Test-Path -LiteralPath $key) {
        Set-BobiverseNativeServiceConfigRegistry -Name $Name -BinPath $BinPath -Start $Start `
            -DisplayName $disp -Account $Account
        if (Get-Command Get-BobiverseNativeServiceImagePath -ErrorAction SilentlyContinue) {
            $img = Get-BobiverseNativeServiceImagePath -Name $Name
        } else {
            $img = [string](Get-ItemProperty -LiteralPath $key -Name ImagePath -ErrorAction SilentlyContinue).ImagePath
        }
        if ($img -and ($img -eq $BinPath)) {
            return [pscustomobject]@{ ExitCode = 0; Via = 'registry' }
        }
    }
    throw "sc config $Name failed ($rc)"
}

function Invoke-BobiverseServiceSc {
    <# sc.exe with automatic SYSTEM retry when access is denied. #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][ValidateSet('query', 'start', 'stop')][string]$Verb,
        [switch]$ForceSystem,
        [int]$TimeoutSec = 90
    )
    if ($ForceSystem) {
        return Invoke-BobiverseServiceScViaSystem -Name $Name -Verb $Verb -TimeoutSec $TimeoutSec
    }
  $direct = Invoke-BobiverseScExe -Name $Name -Verb $Verb
    if (Test-BobiverseScAccessDenied -Out $direct.Output -ExitCode $direct.ExitCode) {
        return Invoke-BobiverseServiceScViaSystem -Name $Name -Verb $Verb -TimeoutSec $TimeoutSec
    }
    return [pscustomobject]@{
        ExitCode = $direct.ExitCode
        Output = $direct.Output
        Identity = ''
        Via = 'direct'
    }
}

function Get-BobiverseServiceScState {
    param(
        [Parameter(Mandatory)][string]$Name,
        [switch]$ForceSystem,
        [int]$TimeoutSec = 90
    )
    $r = Invoke-BobiverseServiceSc -Name $Name -Verb 'query' -ForceSystem:$ForceSystem -TimeoutSec $TimeoutSec
    $state = ConvertFrom-BobiverseScQueryOutput -Text $r.Output
    return [pscustomobject]@{
        State = $state
        ExitCode = $r.ExitCode
        Via = $r.Via
        Raw = $r.Output
    }
}

function Invoke-BobiverseServiceScSelfTest {
    $fail = 0
    function Assert([bool]$ok, [string]$name) {
        if (-not $ok) {
            Write-Host "FAIL $name"
            $script:fail++
        }
    }
    Assert (ConvertFrom-BobiverseScQueryOutput -Text "STATE              : 4  RUNNING`n") -eq 'RUNNING' 'parse-running'
    Assert (ConvertFrom-BobiverseScQueryOutput -Text "STATE              : 1  STOPPED") -eq 'STOPPED' 'parse-stopped'
    Assert (ConvertFrom-BobiverseScQueryOutput -Text '[SC] OpenService FAILED 1060') -eq 'MISSING' 'parse-missing'
    Assert (ConvertFrom-BobiverseScQueryOutput -Text 'Access is denied.') -eq 'ACCESS_DENIED' 'parse-denied'
    Assert (Test-BobiverseScAccessDenied -Out 'Access is denied' -ExitCode 0) $true 'denied-text'
    Assert (Test-BobiverseScAccessDenied -Out 'ok' -ExitCode 5) $true 'denied-rc5'
    if ($fail -gt 0) { exit 1 }
    Write-Host 'SELFTEST OK'
    exit 0
}

if ($SelfTest) {
    Invoke-BobiverseServiceScSelfTest
    return
}

if ($MyInvocation.InvocationName -ne '.') {
    Write-Error 'Dot-source Invoke-BobiverseServiceScm.ps1 or run -SelfTest; use Invoke-AircServiceControl.ps1 for service Airc.'
}