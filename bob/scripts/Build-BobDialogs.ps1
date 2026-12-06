#Requires -Version 5.1
<#
.SYNOPSIS
  Compile the fast tray executables (t828u/t832u): bob-about.exe (Acknowledge), bob-status.exe (Status pools card) and bob-tray.exe (the systray: icon, menu, clicks, hover; hosts both windows in-process).
.DESCRIPTION
  C# WinForms compiled with csc.exe of the .NET Framework 4 that ships with every Windows 10/11 (no SDK, no PyInstaller, no extra
  toolchain on the build OR the target machine). The exes are ~30 KB, load only framework assemblies that are already NGEN'd, and start
  in a fraction of a second (a PyInstaller one-file exe unpacks ~10 MB to %TEMP% on EVERY start, and Python+tkinter adds more).
  Sources: <repo>\bob\tray\dialogs\*.cs (flat tree: <root>\dialogs\*.cs). Output: <OutDir>\bob-about.exe, bob-status.exe.
  Called by Pack-BobiverseRelease.ps1 (stage\tools\) and Sync-BobiverseFromRepo.ps1 (compiles into <install>\tools\ when missing or older than the sources).
.OUTPUTS
  The full paths of the exes built.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$SourceDir = '',
    [string]$SourceCommit = '',   # FR #6924: optional; else WORKFLOW_COMMIT / git HEAD
    [string]$Targets = 'all'      # FR #9763: tray, about, status, all (comma or space separated)
)
$ErrorActionPreference = 'Stop'
$cm = Join-Path $PSScriptRoot 'Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $cm)) { $cm = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\scripts\Bobiverse-Common.ps1' }
. $cm
if (-not $RepoRoot) { $RepoRoot = Get-BobiverseRepoRoot -ScriptDir $PSScriptRoot }
if (-not $SourceDir) {
    $SourceDir = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'third_party\bob-tray\dialogs'   # alias -> bob\tray\dialogs in the split repo
    if (-not (Test-Path -LiteralPath $SourceDir)) { $SourceDir = Join-Path $RepoRoot 'dialogs' }
}
# FR #10103: sparse CI must checkout common\VERSION (Test-BobiverseSplitRepo). Belt: bob\tray\dialogs when legacy alias misses.
$splitDialogs = Join-Path $RepoRoot 'bob\tray\dialogs'
if (-not (Test-Path -LiteralPath (Join-Path $SourceDir 'BobDialogsCommon.cs')) -and (Test-Path -LiteralPath (Join-Path $splitDialogs 'BobDialogsCommon.cs'))) {
    $SourceDir = $splitDialogs
}
if (-not (Test-Path -LiteralPath (Join-Path $SourceDir 'BobDialogsCommon.cs'))) { throw "missing dialog sources in $SourceDir" }

$csc = $null
foreach ($c in @(
        (Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'),
        (Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'))) {
    if (Test-Path -LiteralPath $c) { $csc = $c; break }
}
if (-not $csc) { throw 'csc.exe (.NET Framework 4) not found' }

# Icon / logo: the systray icon is the exe icon; the ntsa badge is embedded so the About window needs no file read.
$assets = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'third_party\bob-tray\assets'
if (-not (Test-Path -LiteralPath $assets)) { $assets = Join-Path $RepoRoot 'assets' }
$splitAssets = Join-Path $RepoRoot 'bob\tray\assets'
if (-not (Test-Path -LiteralPath $assets) -and (Test-Path -LiteralPath $splitAssets)) { $assets = $splitAssets }
$ico = Join-Path $assets 'bob-systray.ico'
$logo = Join-Path $assets 'ntsa-gut-logo.png'
$manifest = Join-Path $SourceDir 'bob-dialogs.manifest'
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$built = @()
$want = @{}
foreach ($tok in ($Targets -split '[,\s]+')) {
    $tok = $tok.Trim().ToLowerInvariant()
    if ($tok) { $want[$tok] = $true }
}
if ($want.Count -eq 0 -or $want.ContainsKey('all')) {
    $want = @{ tray = $true; about = $true; status = $true }
}
foreach ($name in @($want.Keys)) {
    if ($name -notin @('tray', 'about', 'status', 'all')) { throw "unknown -Targets token '$name' (tray, about, status, all)" }
}
$targetOf = @{ 'bob-about.exe' = 'about'; 'bob-status.exe' = 'status'; 'bob-tray.exe' = 'tray' }
foreach ($d in @(
        @{ Exe = 'bob-about.exe';  Srcs = @('BobAbout.cs');  Main = 'BobDialogs.AboutProgram';  Refs = @('System.ServiceProcess.dll') },
        @{ Exe = 'bob-status.exe'; Srcs = @('OpencodePaint.cs', 'BobStatus.cs'); Main = 'BobDialogs.StatusProgram'; Refs = @() },
        # FR #8682 JeevesJMcp + main BOB-37/39/plan/opencode helpers
        @{ Exe = 'bob-tray.exe';   Srcs = @('BobAbout.cs', 'OpencodePaint.cs', 'BobStatus.cs', 'BobModelsClient.cs', 'WeightsForm.cs', 'GrokNoTokenGate.cs', 'JeevesModelsWebhook.cs', 'JeevesNoTokenGate.cs', 'JeevesJMcp.cs', 'JeevesJDrive.cs', 'JeevesLazyDag.cs', 'PlanMcpConfig.cs', 'PlanModelsWebhook.cs', 'OpencodeFreeThenPaid.cs', 'OpenCodePaidExhaustedGate.cs', 'SilentProcessReaper.cs', 'BobTray.cs'); Main = 'BobDialogs.TrayProgram'; Refs = @('System.ServiceProcess.dll', 'System.Management.dll') })) {

    if (-not $want[$targetOf[$d.Exe]]) { continue }
    $out = Join-Path $OutDir $d.Exe
    $tmp = $out + '.new'
    $argv = @('/nologo', '/target:winexe', '/optimize+', '/debug-', '/platform:anycpu', "/out:$tmp",
        '/r:System.dll', '/r:System.Core.dll', '/r:System.Drawing.dll', '/r:System.Windows.Forms.dll', '/r:System.Web.Extensions.dll')
    foreach ($r in $d.Refs) { $argv += "/r:$r" }
    if (Test-Path -LiteralPath $ico) { $argv += "/win32icon:$ico" }
    if (Test-Path -LiteralPath $manifest) { $argv += "/win32manifest:$manifest" }
    if (Test-Path -LiteralPath $logo) { $argv += "/resource:$logo,ntsa-gut-logo.png" }
    $argv += "/main:$($d.Main)"
    $argv += (Join-Path $SourceDir 'BobDialogsCommon.cs')
    $argv += (Join-Path $SourceDir 'CrashHook.cs')
    foreach ($sf in $d.Srcs) { $argv += (Join-Path $SourceDir $sf) }
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $log = & $csc @argv 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($code -ne 0 -or -not (Test-Path -LiteralPath $tmp)) {
        ($log | Select-Object -Last 25) | ForEach-Object { Write-Host "  csc: $_" }
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
        throw "csc failed for $($d.Exe) (exit $code)"
    }
    # A running dialog keeps its exe locked: replace via rename so a rebuild never fails on an open window.
    if (Test-Path -LiteralPath $out) {
        try { Remove-Item -LiteralPath $out -Force -ErrorAction Stop }
        catch { try { Move-Item -LiteralPath $out -Destination ($out + '.old') -Force -ErrorAction Stop } catch { } }
    }
    Move-Item -LiteralPath $tmp -Destination $out -Force
    Write-Host ("INFO built {0} ({1:N0} KB)" -f $out, ((Get-Item -LiteralPath $out).Length / 1KB))
    $built += $out
}

# FR #6924: write MANIFEST.json + provenance next to the install (or OutDir) so the tray label can show short SHA.
try {
    $sha = ([string]$SourceCommit).Trim()
    if (-not $sha) { $sha = ([string]$env:WORKFLOW_COMMIT).Trim() }
    if (-not $sha) { $sha = ([string]$env:BOB_SOURCE_COMMIT).Trim() }
    if (-not $sha -and $RepoRoot) {
        try { $sha = [string](& git -C $RepoRoot rev-parse HEAD 2>$null | Select-Object -First 1) } catch { }
    }
    $sha = $sha.Trim()
    if ($sha -match '^[0-9a-fA-F]{7,40}$') {
        $identityRoot = [IO.Path]::GetFullPath($OutDir)
        if ([string]::Equals([IO.Path]::GetFileName($identityRoot), 'tools', [StringComparison]::OrdinalIgnoreCase)) {
            $parent = [IO.Path]::GetDirectoryName($identityRoot)
            if ($parent) { $identityRoot = $parent }
        }
        $writer = Join-Path $PSScriptRoot 'Write-BobTrayDeployedIdentity.ps1'
        if (-not (Test-Path -LiteralPath $writer)) {
            $writer = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'scripts\Write-BobTrayDeployedIdentity.ps1'
        }
        if (Test-Path -LiteralPath $writer) {
            & $writer -InstallRoot $identityRoot -Commit $sha -Builder 'Build-BobDialogs.ps1' | Out-Null
        }
    }
} catch {
    Write-Host ("WARN tray deployed identity not written: {0}" -f $_.Exception.Message)
}

$built
