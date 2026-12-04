#Requires -Version 5.1
<#
.SYNOPSIS
  FR #13199: WinRM helper to Start-ScheduledTask BobDagMcp on walrus (public /mcp bridge).

.DESCRIPTION
  When public GET https://bob.ntsa.uk/mcp returns 502 because the BobDagMcp listener
  on 127.0.0.1:7711 is down, start the ONSTART scheduled task. Does not edit IIS
  web.config (that stays Install-BobWebhooksWalrusWinRm.ps1 -SiYes / FR #11814).

  CAST IRON: never ErgoWalrus / BobIrcd / queue.json. One JSON object on stdout.
  Never prints secrets. CredMan target Bobiverse/UpdateFleet (same as sibling WinRM).
#>
[CmdletBinding()]
param(
    [string]$ComputerName = 'walrus',
    [string]$CredTarget = 'Bobiverse/UpdateFleet',
    [string]$User = 'wonderland\administrator',
    [int]$WinRmTimeoutSec = 120,
    [int]$LocalProbePort = 7711
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

function Write-BobDagMcpWalrusJson {
    param([hashtable]$Obj)
    Write-Output ($Obj | ConvertTo-Json -Compress -Depth 8)
}

$script:CredManTypeReady = $false
function Ensure-BobDagMcpWalrusCredManType {
    if ($script:CredManTypeReady) { return }
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class BobDagMcpWalrusCredMan {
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

function Get-BobDagMcpWalrusPSCredential {
    param([string]$Target, [string]$DefaultUser)
    Ensure-BobDagMcpWalrusCredManType
    $ptr = [IntPtr]::Zero
    $ok = [BobDagMcpWalrusCredMan]::CredRead($Target, [BobDagMcpWalrusCredMan]::CRED_TYPE_GENERIC, 0, [ref]$ptr)
    if (-not $ok -or $ptr -eq [IntPtr]::Zero) {
        $err = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
        throw "CredMan missing target=$Target winerror=$err"
    }
    try {
        $cred = [Runtime.InteropServices.Marshal]::PtrToStructure($ptr, [type][BobDagMcpWalrusCredMan+CREDENTIAL])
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
        [void][BobDagMcpWalrusCredMan]::CredFree($ptr)
    }
}

try {
    $cred = Get-BobDagMcpWalrusPSCredential -Target $CredTarget -DefaultUser $User
}
catch {
    Write-BobDagMcpWalrusJson @{ ok = $false; fr = 13199; error = 'credman'; message = $_.Exception.Message }
    exit 2
}

$session = $null
try {
    $so = New-PSSessionOption -OperationTimeout ($WinRmTimeoutSec * 1000) -IdleTimeout ($WinRmTimeoutSec * 1000)
    $session = New-PSSession -ComputerName $ComputerName -Credential $cred -SessionOption $so -ErrorAction Stop
    $result = Invoke-Command -Session $session -ScriptBlock {
        param($Port)
        $t = Get-ScheduledTask -TaskName 'BobDagMcp' -ErrorAction SilentlyContinue
        if (-not $t) {
            return @{ ok = $false; error = 'no_task'; task_state = $null; local_mcp = $null }
        }
        $action = 'already_running'
        if ($t.State -ne 'Running') {
            Start-ScheduledTask -TaskName 'BobDagMcp'
            Start-Sleep -Seconds 2
            $action = 'schtasks_start'
        }
        $local = @{ http_status = 0; body = ''; error = $null }
        try {
            $r = Invoke-WebRequest -Uri ("http://127.0.0.1:{0}/mcp" -f $Port) -UseBasicParsing -TimeoutSec 8
            $local.http_status = [int]$r.StatusCode
            $local.body = [string]$r.Content
            if ($local.body.Length -gt 160) { $local.body = $local.body.Substring(0, 160) }
        }
        catch {
            $local.error = $_.Exception.Message
            if ($_.Exception.Response) {
                $local.http_status = [int]$_.Exception.Response.StatusCode
            }
        }
        $ok = ($local.http_status -eq 200) -and ($local.body -match '"ok"\s*:\s*true|"tools"')
        return @{
            ok         = [bool]$ok
            action     = $action
            task_state = [string](Get-ScheduledTask -TaskName 'BobDagMcp').State
            local_mcp  = $local
            fr         = 13199
        }
    } -ArgumentList $LocalProbePort

    Write-BobDagMcpWalrusJson (@{
        ok            = [bool]$result.ok
        fr            = 13199
        computer_name = $ComputerName
        result        = $result
    })
    if ($result.ok) { exit 0 }
    exit 1
}
catch {
    Write-BobDagMcpWalrusJson @{ ok = $false; fr = 13199; error = 'winrm'; message = $_.Exception.Message }
    exit 2
}
finally {
    if ($session) { Remove-PSSession $session -ErrorAction SilentlyContinue }
}
