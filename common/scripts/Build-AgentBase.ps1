#Requires -Version 5.1
<#
.SYNOPSIS
  Publish agentBase.dll and agentBase-cli for fleet install/pack (FR #14278).
.OUTPUTS
  Directory containing agentBase.dll, agentBase-cli.exe, and framework-dependent runtime files.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [Parameter(Mandatory = $true)][string]$OutDir,
    [switch]$Stub
)
$ErrorActionPreference = 'Stop'
$cm = Join-Path $PSScriptRoot 'Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $cm)) { throw "missing $cm" }
. $cm
if (-not $RepoRoot) { $RepoRoot = Get-BobiverseRepoRoot -ScriptDir $PSScriptRoot }
if (Test-Path -LiteralPath $OutDir) { Remove-Item -LiteralPath $OutDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
if ($Stub) {
    foreach ($name in @(Get-BobiverseAgentBaseRuntimeFileNames)) {
        $p = Join-Path $OutDir $name
        if ($name -like '*.exe' -or $name -like '*.dll') {
            [IO.File]::WriteAllBytes($p, [byte[]](0x4D, 0x5A))
        } else {
            [IO.File]::WriteAllText($p, "{`"stub`":true}`n", (New-Object Text.UTF8Encoding $false))
        }
    }
    Write-Host 'WARN Build-AgentBase: stub runtime (FR #14278 test stage)'
    return $OutDir
}
$consoleProj = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'agentBase\AgentBase.Console\AgentBase.Console.csproj'
if (-not (Test-Path -LiteralPath $consoleProj)) {
    throw "FR #14278: missing AgentBase.Console project at $consoleProj"
}
$prevEap = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
& dotnet publish $consoleProj -c Release -o $OutDir --verbosity minimal 2>&1 | ForEach-Object { Write-Host $_ }
$code = $LASTEXITCODE
$ErrorActionPreference = $prevEap
if ($code -ne 0) { throw "dotnet publish AgentBase.Console exit $code" }
foreach ($name in @(Get-BobiverseAgentBaseRuntimeFileNames)) {
    if (-not (Test-Path -LiteralPath (Join-Path $OutDir $name) -PathType Leaf)) {
        throw "FR #14278: publish missing $name under $OutDir"
    }
}
Write-Host ("INFO Build-AgentBase published to {0}" -f $OutDir)