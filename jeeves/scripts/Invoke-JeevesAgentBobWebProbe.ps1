<#
.SYNOPSIS
  Off-chair web probe named by harvest #11851 (FR #11857).
.DESCRIPTION
  Runs webhooks_up_with_chair in its own powershell process. The monitor
  runner calls exit, which would end the caller if this script used the
  call operator. The child process keeps that exit inside the probe.
#>
$ErrorActionPreference = 'Stop'
$runner = Join-Path $PSScriptRoot 'Invoke-JeevesMonitorCheck.ps1'
if (-not (Test-Path -LiteralPath $runner)) {
    Write-Output '{"check":"webhooks_up_with_chair","ok":false,"error":"missing runner"}'
    $global:JeevesAgentBobWebProbeExit = 2
    return
}
$exe = (Get-Command powershell.exe -ErrorAction Stop).Source
$p = Start-Process -FilePath $exe -ArgumentList @(
    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $runner,
    '-Check', 'webhooks_up_with_chair'
) -Wait -PassThru -NoNewWindow
$global:JeevesAgentBobWebProbeExit = [int]$p.ExitCode
$startedAsFile = $false
foreach ($arg in @([Environment]::GetCommandLineArgs())) {
    if ($arg -eq '-File') { $startedAsFile = $true; break }
}
if ($startedAsFile) { exit $p.ExitCode }
