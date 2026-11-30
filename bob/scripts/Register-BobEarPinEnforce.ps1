#Requires -Version 5.1
<#
.SYNOPSIS
  Register BobEarPinEnforce scheduled task (SYSTEM, every minute) - FR #10606.
.DESCRIPTION
  Replaces the flamingo ops bridge schtask. Runs Enforce-BobEarPin.ps1 only while
  config\ear-pin.marker is present. Pass -Unregister to remove the task.
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',
    [switch]$Unregister
)

$ErrorActionPreference = 'Stop'
$TaskName = 'BobEarPinEnforce'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$enforce = Join-Path $scriptDir 'Enforce-BobEarPin.ps1'
if (-not (Test-Path -LiteralPath $enforce -PathType Leaf)) {
    throw "missing Enforce-BobEarPin.ps1: $enforce"
}
if (-not $InstallRoot) {
    $InstallRoot = Split-Path -Parent $scriptDir
}
try { $InstallRoot = [IO.Path]::GetFullPath($InstallRoot) } catch { }

if ($Unregister) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "INFO unregistered $TaskName (FR #10606)"
    exit 0
}

$arg = '-NoProfile -ExecutionPolicy Bypass -File "{0}" -InstallRoot "{1}"' -f $enforce, $InstallRoot
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arg
$principal = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration ([TimeSpan]::MaxValue)
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 5)

Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
Register-ScheduledTask -TaskName $TaskName -Action $action -Principal $principal -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host ("INFO registered {0} interval=1m runAs=SYSTEM install={1} (FR #10606)" -f $TaskName, $InstallRoot)