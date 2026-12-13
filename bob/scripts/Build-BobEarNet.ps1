#Requires -Version 5.1
<#
.SYNOPSIS
  Publish the net8 Bob ear (bob-ear.exe) and its MEF command and seat plugins.
.DESCRIPTION
  Product version is 4.0.0 unless -Version is passed. Uses dotnet publish, not csc.
  The host project is published on its own. Command and seat plugins are published
  into the same folder afterwards because the host must not ProjectReference them.

  FR #13626: -ExistingEarExe builds only bob-ear.dll for hotpatch. The MSBuild
  Version is taken from that exe's ProductVersion (+ metadata stripped). Output is
  <OutDir>\ear-net-hotpatch\ with bob-ear.dll, bob-ear.deps.json, and
  bob-ear.runtimeconfig.json (FR #14542) beside the same publish.
  Do not pass -Version with -ExistingEarExe.
.OUTPUTS
  Full path of the published bob-ear.exe, or bob-ear.dll in hotpatch mode.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = '',
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$Dotnet = '',
    [string]$Version = '4.0.0',
    [string]$ExistingEarExe = '',
    [string]$Configuration = 'Release',
    [string]$Runtime = 'win-x64',
    [string]$RuntimeFrameworkVersion = '8.0.31'
)
$ErrorActionPreference = 'Stop'
$cm = Join-Path $PSScriptRoot 'Bobiverse-Common.ps1'
if (-not (Test-Path -LiteralPath $cm)) {
    $cm = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'common\scripts\Bobiverse-Common.ps1'
}
. $cm
. (Join-Path $PSScriptRoot 'BobEarNet-PublishAssert.ps1')
if (-not $RepoRoot) { $RepoRoot = Get-BobiverseRepoRoot -ScriptDir $PSScriptRoot }

function Resolve-Proj([string]$Rel) {
    $proj = Get-BobiverseRepoPath -Root $RepoRoot -Rel $Rel
    if (-not $proj -or -not (Test-Path -LiteralPath $proj)) {
        $proj = Join-Path $RepoRoot ($Rel -replace '/', '\')
    }
    if (-not (Test-Path -LiteralPath $proj)) { throw "missing $Rel" }
    return $proj
}

function Get-BobEarHostMsbuildVersionFromExe {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { throw "ExistingEarExe missing: $Path" }
    $leaf = Split-Path -Leaf $Path
    if ($leaf -cne 'bob-ear.exe') { throw "ExistingEarExe must be named bob-ear.exe (got $leaf)" }
    $full = (Resolve-Path -LiteralPath $Path).Path
    $info = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($full)
    $product = ''
    if ($info.ProductVersion) { $product = $info.ProductVersion.Trim() }
    $plus = $product.IndexOf('+')
    if ($plus -ge 0) { $product = $product.Substring(0, $plus).Trim() }
    if (-not $product) { throw "bob-ear.exe has no ProductVersion resource: $full" }
    if ($product -notmatch '^\d+\.\d+\.\d+') {
        throw "invalid ProductVersion '$product' on $full"
    }
    return $product
}

function Get-BobEarHostFileVersionFromMsbuild {
    param([Parameter(Mandatory = $true)][string]$MsbuildVersion)
    if ($MsbuildVersion -notmatch '^(\d+)\.(\d+)\.(\d+)') {
        throw "cannot derive FileVersion from '$MsbuildVersion'"
    }
    return ('{0}.{1}.{2}.0' -f $Matches[1], $Matches[2], $Matches[3])
}

function Assert-BobEarHostDllVersion {
    param(
        [Parameter(Mandatory = $true)][string]$DllPath,
        [Parameter(Mandatory = $true)][string]$ProductVersion,
        [Parameter(Mandatory = $true)][string]$FileVersion
    )
    $info = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($DllPath)
    $product = ''
    if ($info.ProductVersion) { $product = $info.ProductVersion.Trim() }
    $plus = $product.IndexOf('+')
    if ($plus -ge 0) { $product = $product.Substring(0, $plus).Trim() }
    $file = ''
    if ($info.FileVersion) { $file = $info.FileVersion.Trim() }
    if ($product -ne $ProductVersion) {
        throw ("bob-ear.dll ProductVersion mismatch: got '{0}' want '{1}'" -f $product, $ProductVersion)
    }
    if ($file -ne $FileVersion) {
        throw ("bob-ear.dll FileVersion mismatch: got '{0}' want '{1}'" -f $file, $FileVersion)
    }
}

if (-not $Dotnet) {
    foreach ($c in @(
            (Get-Command dotnet.exe -ErrorAction SilentlyContinue).Source,
            'D:\dotnet\dotnet.exe',
            (Join-Path ${env:ProgramFiles} 'dotnet\dotnet.exe')
        )) {
        if ($c -and (Test-Path -LiteralPath $c)) { $Dotnet = $c; break }
    }
}
if (-not $Dotnet) { throw 'dotnet.exe not found (.NET 8 SDK required)' }

$hostProj = Resolve-Proj 'dotnet\BobEar.Host\BobEar.Host.csproj'

function Invoke-Dotnet([string[]]$argv) {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $Dotnet @argv
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($code -ne 0) { throw "dotnet failed exit $code" }
}

if ($ExistingEarExe) {
    if ($PSBoundParameters.ContainsKey('Version')) {
        throw '-ExistingEarExe cannot be combined with -Version'
    }
    $Version = Get-BobEarHostMsbuildVersionFromExe -Path $ExistingEarExe
    $fileVer = Get-BobEarHostFileVersionFromMsbuild -MsbuildVersion $Version
    $stageDir = Join-Path $OutDir 'ear-net-hotpatch'
    if (Test-Path -LiteralPath $stageDir) { throw "hotpatch stage already exists: $stageDir" }
    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
    $scratch = Join-Path ([System.IO.Path]::GetTempPath()) ('bob-ear-host-publish-' + [guid]::NewGuid().ToString('n'))
    try {
        Write-Host ("INFO Build-BobEarNet hotpatch Version={0} FileVersion={1} Runtime={2}" -f $Version, $fileVer, $Runtime)
        Invoke-Dotnet @(
            'publish', $hostProj,
            '-c', $Configuration,
            '-r', $Runtime,
            '--self-contained', 'true',
            '-o', $scratch,
            '-p:PublishSingleFile=false',
            "-p:Version=$Version",
            "-p:FileVersion=$fileVer",
            '-p:IncludeSourceRevisionInInformationalVersion=false',
            "-p:RuntimeFrameworkVersion=$RuntimeFrameworkVersion"
        )
        $builtDll = Join-Path $scratch 'bob-ear.dll'
        if (-not (Test-Path -LiteralPath $builtDll)) { throw "missing bob-ear.dll in scratch publish" }
        Assert-BobEarNetPublishFolder -PublishDir $scratch -RuntimeFrameworkVersion $RuntimeFrameworkVersion
        Assert-BobEarHostDllVersion -DllPath $builtDll -ProductVersion $Version -FileVersion $fileVer
        New-Item -ItemType Directory -Force -Path $stageDir | Out-Null
        $hotpatchHost = @(
            'bob-ear.dll',
            'bob-ear.deps.json',
            'bob-ear.runtimeconfig.json'
        )
        foreach ($leaf in $hotpatchHost) {
            $src = Join-Path $scratch $leaf
            if (-not (Test-Path -LiteralPath $src -PathType Leaf)) {
                throw "missing $leaf in scratch publish (FR #14542)"
            }
            $dest = Join-Path $stageDir $leaf
            Copy-Item -LiteralPath $src -Destination $dest -Force
            Write-Host ("OK {0} hotpatch -> {1}" -f $leaf, $dest)
        }
        $staged = Join-Path $stageDir 'bob-ear.dll'
        Write-Output $staged
    }
    finally {
        if (Test-Path -LiteralPath $scratch) {
            Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    return
}

if ($Version -ne '4.0.0' -and $Version -notmatch '^\d+\.\d+\.\d+$') {
    throw "Version must be x.y.z (got $Version)"
}

$publishDir = Join-Path $OutDir 'ear-net-publish'
if (Test-Path -LiteralPath $publishDir) { Remove-Item -LiteralPath $publishDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $publishDir | Out-Null

$plugins = @(
    'dotnet\commands\seats\BobEar.Command.Seats.csproj',
    'dotnet\commands\help\BobEar.Command.Help.csproj',
    'dotnet\seats\cursor\BobEar.Seat.Cursor.csproj',
    'dotnet\seats\copilot\BobEar.Seat.Copilot.csproj'
)

Write-Host ("INFO Build-BobEarNet Version={0} Runtime={1} RuntimeFramework={2}" -f $Version, $Runtime, $RuntimeFrameworkVersion)

Invoke-Dotnet @(
    'publish', $hostProj,
    '-c', $Configuration,
    '-r', $Runtime,
    '--self-contained', 'true',
    '-o', $publishDir,
    '-p:PublishSingleFile=false',
    "-p:Version=$Version",
    '-p:IncludeSourceRevisionInInformationalVersion=false',
    "-p:RuntimeFrameworkVersion=$RuntimeFrameworkVersion"
)

foreach ($rel in $plugins) {
    $proj = Resolve-Proj $rel
    Invoke-Dotnet @(
        'publish', $proj,
        '-c', $Configuration,
        '-o', $publishDir,
        '--no-self-contained',
        "-p:Version=$Version",
        '-p:IncludeSourceRevisionInInformationalVersion=false'
    )
}

$exe = Join-Path $publishDir 'bob-ear.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw "missing published exe: $exe" }
foreach ($dll in @(
        'BobEar.Command.Seats.dll',
        'BobEar.Command.Help.dll',
        'BobEar.Seat.Cursor.dll',
        'BobEar.Seat.Copilot.dll',
        'BobEar.Contracts.dll'
    )) {
    if (-not (Test-Path -LiteralPath (Join-Path $publishDir $dll))) { throw "missing $dll" }
}

Assert-BobEarNetPublishFolder -PublishDir $publishDir -RuntimeFrameworkVersion $RuntimeFrameworkVersion

Write-Host ("OK bob-ear.exe -> {0}" -f $exe)
Write-Output $exe