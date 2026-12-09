#Requires -Version 5.1
<#
.SYNOPSIS
  Register BobiverseAircWatchdog scheduled task (SYSTEM) for FR #14171.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$InstallRoot,
    [string]$TaskName = 'BobiverseAircWatchdog',
    [int]$IntervalMinutes = 2
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$watchdog = Join-Path $InstallRoot 'airc\airc-watchdog.exe'
if (-not (Test-Path -LiteralPath $watchdog)) {
    $watchdog = Join-Path $InstallRoot 'airc-watchdog.exe'
}
if (-not (Test-Path -LiteralPath $watchdog)) {
    Write-Host ("WARN FR #14171 airc-watchdog.exe missing under {0}; task not registered" -f $InstallRoot)
    return
}

$tr = ('"{0}" --tick' -f $watchdog)
cmd /c "schtasks /Delete /TN `"$TaskName`" /F >nul 2>&1" | Out-Null
try {
    $action = New-ScheduledTaskAction -Execute $watchdog -Argument '--tick' -WorkingDirectory (Split-Path -Parent $watchdog)
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
        -RepetitionInterval (New-TimeSpan -Minutes ([Math]::Max(1, $IntervalMinutes))) `
        -RepetitionDuration (New-TimeSpan -Days 9999)
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 3) -StartWhenAvailable `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
        -Settings $settings -Principal $principal -Force -ErrorAction Stop | Out-Null
    Write-Host ("INFO Register-ScheduledTask {0} SYSTEM every {1}m exe={2}" -f $TaskName, $IntervalMinutes, $watchdog)
} catch {
    $mo = [Math]::Max(1, $IntervalMinutes)
    $create = cmd /c "schtasks /Create /TN `"$TaskName`" /SC MINUTE /MO $mo /RU SYSTEM /RL HIGHEST /F /TR $tr"
    Write-Host ("INFO schtasks create {0}: {1}" -f $TaskName, (($create | Out-String).Trim()))
}