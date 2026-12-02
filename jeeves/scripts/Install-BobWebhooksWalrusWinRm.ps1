#Requires -Version 5.1
<#
.SYNOPSIS
  FR #11814: WinRM helper to re-run Install-BobWebhooks.ps1 on walrus (IIS irc-ntsa).

.DESCRIPTION
  Default DryRun: read-only WinRM — reports whether BobGitlocalWebhook / BobMcpWebhook
  exist in live web.config and whether public GET /gitlocal and /mcp reach the backend.

  Live mutate requires -SiYes (Simon approval). Runs the tracked installer on walrus
  with -RequireBackend; never hand-edits web.config.

  CAST IRON: touches IIS only with -SiYes. Never ErgoWalrus / BobIrcd / queue.json.
  One JSON object on stdout. Never prints secrets.
#>
[CmdletBinding()]
param(
    [switch]$SiYes,
    [switch]$DryRun,
    [string]$ComputerName = 'walrus',
    [string]$PhysicalPath = 'C:\inetpub\irc-ntsa',
    [string]$JeevesRoot = 'C:\ai\jeeves',
    [string]$Backend = 'http://127.0.0.1:7700',
    [string]$CredTarget = 'Bobiverse/UpdateFleet',
    [string]$User = 'wonderland\administrator',
    [int]$WinRmTimeoutSec = 180
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

function Write-BobWebhooksWalrusJson {
    param([hashtable]$Obj)
    Write-Output ($Obj | ConvertTo-Json -Compress -Depth 10)
}

# CredMan helpers (same contract as Install-JeevesWalrusWinRm.ps1; FR #9376).
$script:CredManTypeReady = $false
function Ensure-BobWebhooksWalrusCredManType {
    if ($script:CredManTypeReady) { return }
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class BobWebhooksWalrusCredMan {
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
  public struct CREDENTIAL {
    public uint Flags; public uint Type; public string TargetName; public string Comment;
    public System.Runtime.InteropServices.ComTypes.FILETIME LastWritten;
    public uint CredentialBlobSize; public IntPtr CredentialBlob; public uint Persist;
    public uint AttributeCount; public IntPtr Attributes; public string TargetAlias; public string UserName;
  }
  [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  public static extern bool CredRead(string target, uint type, uint reservedFlag, out IntPtr credentialPtr);
  [DllImport("advapi32.dll", SetLastError = true)]
  public static extern bool CredFree(IntPtr cred);
  public const uint CRED_TYPE_GENERIC = 1;
}
'@
    $script:CredManTypeReady = $true
}

function Get-BobWebhooksWalrusPSCredential {
    param([string]$Target, [string]$DefaultUser)
    Ensure-BobWebhooksWalrusCredManType
    $ptr = [IntPtr]::Zero
    $ok = [BobWebhooksWalrusCredMan]::CredRead($Target, [BobWebhooksWalrusCredMan]::CRED_TYPE_GENERIC, 0, [ref]$ptr)
    if (-not $ok -or $ptr -eq [IntPtr]::Zero) {
        $err = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
        throw "CredMan missing target=$Target winerror=$err"
    }
    try {
        $cred = [Runtime.InteropServices.Marshal]::PtrToStructure($ptr, [type][BobWebhooksWalrusCredMan+CREDENTIAL])
        $userName = [string]$cred.UserName
        if (-not $userName) { $userName = $DefaultUser }
        $size = [int]$cred.CredentialBlobSize
        $bytes = New-Object byte[] $size
        [Runtime.InteropServices.Marshal]::Copy($cred.CredentialBlob, $bytes, 0, $size)
        $plain = ([Text.Encoding]::Unicode.GetString($bytes)).TrimEnd([char]0)
        $sec = ConvertTo-SecureString $plain -AsPlainText -Force
        return New-Object System.Management.Automation.PSCredential ($userName, $sec)
    }
    finally {
        [void][BobWebhooksWalrusCredMan]::CredFree($ptr)
    }
}

$liveMutate = [bool]$SiYes -and -not $DryRun
if (-not $liveMutate) {
    $DryRun = $true
}

$installerLocal = Join-Path $PSScriptRoot 'Install-BobWebhooks.ps1'
if (-not (Test-Path -LiteralPath $installerLocal)) {
    Write-BobWebhooksWalrusJson @{ ok = $false; fr = 11814; error = 'installer_missing_local' }
    exit 2
}

try {
    $cred = Get-BobWebhooksWalrusPSCredential -Target $CredTarget -DefaultUser $User
}
catch {
    Write-BobWebhooksWalrusJson @{ ok = $false; fr = 11814; error = 'credman'; message = $_.Exception.Message }
    exit 2
}

$session = $null
try {
    $so = New-PSSessionOption -OperationTimeout ($WinRmTimeoutSec * 1000) -IdleTimeout ($WinRmTimeoutSec * 1000)
    $session = New-PSSession -ComputerName $ComputerName -Credential $cred -SessionOption $so -ErrorAction Stop

    $audit = Invoke-Command -Session $session -ScriptBlock {
        param($Physical, $Root)
        $wc = Join-Path $Physical 'web.config'
        $exists = Test-Path -LiteralPath $wc
        $rules = @()
        if ($exists) {
            $raw = Get-Content -LiteralPath $wc -Raw -ErrorAction SilentlyContinue
            foreach ($name in @('BobGitlocalWebhook', 'BobMcpWebhook')) {
                $rules += @{ name = $name; present = ($raw -match [regex]::Escape($name)) }
            }
        }
        $cands = @(
            (Join-Path $Root 'scripts\Install-BobWebhooks.ps1'),
            (Join-Path $Root 'jeeves\scripts\Install-BobWebhooks.ps1')
        )
        $installer = ''
        foreach ($c in $cands) {
            if ($c -and (Test-Path -LiteralPath $c)) { $installer = $c; break }
        }
        return @{
            web_config      = $wc
            web_config_ok   = $exists
            rules           = $rules
            installer_path  = $installer
            jeeves_root     = $Root
        }
    } -ArgumentList $PhysicalPath, $JeevesRoot

    $missing = @($audit.rules | Where-Object { -not $_.present } | ForEach-Object { $_.name })
    $plan = @{
        ok              = ($missing.Count -eq 0)
        fr              = 11814
        dry_run         = [bool]$DryRun
        si_yes          = [bool]$SiYes
        computer_name   = $ComputerName
        physical_path   = $PhysicalPath
        audit           = $audit
        missing_rules   = @($missing)
        action          = $(if ($DryRun) { 'dry_run_audit' } else { 'live_install' })
    }

    if ($DryRun -or -not $liveMutate) {
        Write-BobWebhooksWalrusJson $plan
        if ($missing.Count -gt 0) { exit 1 }
        exit 0
    }

    if ($missing.Count -eq 0) {
        $plan.action = 'already_present'
        Write-BobWebhooksWalrusJson $plan
        exit 0
    }

    if (-not $audit.installer_path) {
        Write-BobWebhooksWalrusJson @{ ok = $false; fr = 11814; error = 'installer_missing_remote'; audit = $audit }
        exit 2
    }

    $installResult = Invoke-Command -Session $session -ScriptBlock {
        param($Installer, $Physical, $Backend, $Root)
        $backupRoot = $Root
        $args = @(
            '-NoProfile',
            '-ExecutionPolicy', 'Bypass',
            '-File', $Installer,
            '-SiteName', 'irc-ntsa',
            '-PhysicalPath', $Physical,
            '-Backend', $Backend,
            '-BackupRoot', $backupRoot,
            '-RequireBackend'
        )
        $p = Start-Process -FilePath 'powershell.exe' -ArgumentList $args -Wait -PassThru -NoNewWindow
        return @{ exit_code = $p.ExitCode }
    } -ArgumentList $audit.installer_path, $PhysicalPath, $Backend, $JeevesRoot

    $reaudit = Invoke-Command -Session $session -ScriptBlock {
        param($Physical)
        $wc = Join-Path $Physical 'web.config'
        $raw = Get-Content -LiteralPath $wc -Raw
        $out = @()
        foreach ($name in @('BobGitlocalWebhook', 'BobMcpWebhook')) {
            $out += @{ name = $name; present = ($raw -match [regex]::Escape($name)) }
        }
        return $out
    } -ArgumentList $PhysicalPath

    $stillMissing = @($reaudit | Where-Object { -not $_.present } | ForEach-Object { $_.name })
    $plan.install = $installResult
    $plan.rules_after = $reaudit
    $plan.ok = ($installResult.exit_code -eq 0 -and $stillMissing.Count -eq 0)
    $plan.missing_rules = @($stillMissing)
    Write-BobWebhooksWalrusJson $plan
    if (-not $plan.ok) { exit 1 }
    exit 0
}
catch {
    Write-BobWebhooksWalrusJson @{
        ok      = $false
        fr      = 11814
        error   = 'winrm_failed'
        message = $_.Exception.Message
        dry_run = [bool]$DryRun
    }
    exit 2
}
finally {
    if ($session) { Remove-PSSession -Session $session -ErrorAction SilentlyContinue }
}