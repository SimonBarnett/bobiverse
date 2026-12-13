#Requires -Version 5.1
<#
.SYNOPSIS
  Start a single webhooks.exe (or bobcallback) listener on :7700 (FR #14552).

.DESCRIPTION
  Named mutex Global\JeevesHttpOnlyWebhooks. Extra webhooks.exe / python
  bobcallback processes that already listen on the port are stopped before
  this instance binds. Reclaims empty/stale digest.lock on start.
#>
[CmdletBinding()]
param(
    [string]$Bind = '127.0.0.1',
    [int]$Port = 7700,
    [string]$DigestHome = '',
    [string]$WebhooksExe = '',
    [string]$Python = 'python',
    [string]$ScriptPath = ''
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $DigestHome) {
    $DigestHome = $env:BOB_DIGEST_HOME
}
if (-not $DigestHome) {
    $DigestHome = Join-Path $env:USERPROFILE '.bobiverse'
}
$createdNew = $false
$mutex = New-Object System.Threading.Mutex($true, 'Global\JeevesHttpOnlyWebhooks', [ref]$createdNew)
if (-not $createdNew) {
    Write-Host 'INFO JeevesHttpOnlyWebhooks already running (mutex held); skip second start'
    exit 0
}
try {
    $lock = Join-Path $DigestHome 'digest.lock'
    if (Test-Path -LiteralPath $lock) {
        $age = (Get-Date).ToUniversalTime() - (Get-Item -LiteralPath $lock).LastWriteTimeUtc
        if ($age.TotalSeconds -gt 30) {
            Remove-Item -LiteralPath $lock -Force -ErrorAction SilentlyContinue
            Write-Host 'INFO reclaimed stale digest.lock'
        }
    }
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object {
            $owning = $_.OwningProcess
            if (-not $owning) { return }
            $p = Get-Process -Id $owning -ErrorAction SilentlyContinue
            if (-not $p) { return }
            $n = [string]$p.Name
            if ($n -match '^(webhooks|python|pythonw)$') {
                Write-Host ("INFO stopping extra listener pid={0} name={1}" -f $owning, $n)
                Stop-Process -Id $owning -Force -ErrorAction SilentlyContinue
            }
        }
    Start-Sleep -Seconds 1
    if (-not $WebhooksExe) {
        $cand = @(
            (Join-Path $here '..\webhooks\webhooks.exe'),
            (Join-Path $here '..\webhooks.exe')
        )
        foreach ($c in $cand) {
            if (Test-Path -LiteralPath $c) { $WebhooksExe = [IO.Path]::GetFullPath($c); break }
        }
    }
    if ($WebhooksExe -and (Test-Path -LiteralPath $WebhooksExe)) {
        $p = Start-Process -FilePath $WebhooksExe -ArgumentList @('--digest-home', $DigestHome, '--bind', $Bind, '--port', "$Port") -PassThru -WindowStyle Hidden
        Write-Host ("INFO started webhooks.exe pid={0}" -f $p.Id)
        Wait-Process -Id $p.Id
        exit $p.ExitCode
    }
    if (-not $ScriptPath) {
        $ScriptPath = Join-Path $here '..\..\common\scripts\bobcallback.py'
        if (-not (Test-Path -LiteralPath $ScriptPath)) {
            $ScriptPath = Join-Path $here 'bobcallback.py'
        }
    }
    $p = Start-Process -FilePath $Python -ArgumentList @('-u', $ScriptPath, '--home', $DigestHome, '--bind', $Bind, '--port', "$Port") -PassThru -WindowStyle Hidden
    Write-Host ("INFO started bobcallback pid={0}" -f $p.Id)
    Wait-Process -Id $p.Id
    exit $p.ExitCode
}
finally {
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
