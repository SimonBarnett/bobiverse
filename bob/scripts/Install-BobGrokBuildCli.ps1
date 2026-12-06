#Requires -Version 5.1
<#
.SYNOPSIS
  Install the published Grok Build CLI under <InstallRoot>\tools\grok-build (FR #11395).

.DESCRIPTION
  Copies agent.exe + grok-build-cli.manifest.json from ArtifactDir, verifies
  exe_sha256 from the manifest, and writes ProgramData\Bobiverse\grok-build-cli.json.
  Never prints secrets. Does not restart seats.

.PARAMETER InstallRoot
  Bob install root (default: parent of this scripts folder).

.PARAMETER ArtifactDir
  Folder with agent.exe and grok-build-cli.manifest.json.

.PARAMETER DryRun
  Plan only; no filesystem writes.
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',
    [Parameter(Mandatory = $true)][string]$ArtifactDir,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $InstallRoot) {
    $InstallRoot = Split-Path -Parent $here
}
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot.Trim())
$ArtifactDir = [IO.Path]::GetFullPath($ArtifactDir.Trim())

$py = $env:BOBIVERSE_PYTHON
if (-not $py) {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pyCmd) { $py = $pyCmd.Source }
}
if (-not $py) { throw 'python required for Install-BobGrokBuildCli' }

$common = Join-Path (Split-Path -Parent $here) 'common\scripts'
if (-not (Test-Path -LiteralPath (Join-Path $common 'grok_build_cli.py'))) {
    $common = Join-Path (Split-Path -Parent (Split-Path -Parent $here)) 'common\scripts'
}
$mod = Join-Path $common 'grok_build_cli.py'
if (-not (Test-Path -LiteralPath $mod)) {
    throw "grok_build_cli.py not found under $common"
}

$argsList = @(
    $mod, 'install',
    '--install-root', $InstallRoot,
    '--artifact-dir', $ArtifactDir
)
if ($DryRun) { $argsList += '--dry-run' }

& $py @argsList | Tee-Object -Variable outLines
$lines = @($outLines | ForEach-Object { [string]$_ } | Where-Object { $_ -and $_.Trim() })
$jsonLine = $null
foreach ($ln in ($lines | Select-Object -Last 5)) {
    if ($ln.Trim().StartsWith('{') -and $ln.Trim().EndsWith('}')) {
        $jsonLine = $ln.Trim()
        break
    }
}
if (-not $jsonLine) { throw 'Install-BobGrokBuildCli: no JSON from grok_build_cli install' }
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output $jsonLine
exit 0