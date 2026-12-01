#Requires -Version 5.1
<#
.SYNOPSIS
  FR #11240: isolated discovery tests with fake dotnet.exe hosts (PowerShell 5.1).
#>
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $here 'Resolve-BuildAircDotnetHost.ps1')

$failures = New-Object System.Collections.Generic.List[string]

function Assert-True([bool]$cond, [string]$name) {
    if (-not $cond) { [void]$failures.Add($name) }
}

function New-FakeDotnetExe {
    param(
        [Parameter(Mandatory)][string]$Path,
        [string[]]$SdkLines = @(),
        [int]$ListSdksExit = 0,
        [int]$DefaultExit = 1
    )
    $dir = Split-Path -Parent $Path
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $src = Join-Path $dir ('fake_{0}.cs' -f ([Guid]::NewGuid().ToString('N')))
    $body = New-Object System.Collections.Generic.List[string]
    [void]$body.Add('using System;')
    [void]$body.Add('class P {')
    [void]$body.Add('  static int Main(string[] a) {')
    [void]$body.Add('    if (a.Length > 0 && a[0] == "--list-sdks") {')
    foreach ($line in @($SdkLines)) {
        $escaped = $line -replace '\\', '\\\\' -replace '"', '\"'
        [void]$body.Add(('      Console.WriteLine("{0}");' -f $escaped))
    }
    [void]$body.Add(("      return {0};" -f $ListSdksExit))
    [void]$body.Add('    }')
    [void]$body.Add(("    return {0};" -f $DefaultExit))
    [void]$body.Add('  }')
    [void]$body.Add('}')
    $body | Set-Content -Encoding ascii -LiteralPath $src
    $csc = Join-Path ${env:WINDIR} 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    if (-not (Test-Path -LiteralPath $csc)) { throw "missing $csc (required for FR #11240 discovery tests)" }
    & $csc /nologo /out:$Path $src | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "csc failed for fake dotnet at $Path" }
}

$root = Join-Path $env:TEMP ('bobiverse-fr11240-{0}' -f ([Guid]::NewGuid().ToString('N')))
New-Item -ItemType Directory -Force -Path $root | Out-Null

try {
    $runtimeOnly = Join-Path $root 'hosts\runtime\dotnet.exe'
    New-FakeDotnetExe -Path $runtimeOnly -SdkLines @() -ListSdksExit 0

    $net8 = Join-Path $root 'hosts\net8\dotnet.exe'
    New-FakeDotnetExe -Path $net8 -SdkLines @('8.0.425 [C:\sdk]')

    $net6 = Join-Path $root 'hosts\net6\dotnet.exe'
    New-FakeDotnetExe -Path $net6 -SdkLines @('6.0.428 [C:\sdk]')

    $broken = Join-Path $root 'hosts\broken\dotnet.exe'
    New-FakeDotnetExe -Path $broken -SdkLines @() -ListSdksExit 1

    $dup = Join-Path $root 'hosts\net8b\dotnet.exe'
    New-FakeDotnetExe -Path $dup -SdkLines @('8.0.100 [C:\sdk2]')

    $picked = Resolve-BuildAircDotnetHost -CandidatePaths @($runtimeOnly, $net8, $net6)
    Assert-True ($picked -eq $net8) 'prefer 8.x over runtime-only earlier on list'

    $picked2 = Resolve-BuildAircDotnetHost -CandidatePaths @($runtimeOnly, $net6, $net8)
    Assert-True ($picked2 -eq $net8) 'prefer 8.x over other SDK when 8.x is later'

    $picked3 = Resolve-BuildAircDotnetHost -CandidatePaths @($runtimeOnly, $broken, $net6)
    Assert-True ($picked3 -eq $net6) 'fallback to first host with any SDK'

    $picked4 = Resolve-BuildAircDotnetHost -CandidatePaths @($net8, $dup)
    Assert-True ($picked4 -eq $net8) 'first 8.x wins among duplicates'

    $threw = $false
  try {
        Resolve-BuildAircDotnetHost -CandidatePaths @($runtimeOnly, $broken) | Out-Null
    } catch {
        $threw = $true
    }
    Assert-True $threw 'throws when no host has SDK'

    $majors = Get-DotnetHostSdkMajors -DotnetExe $net8
    Assert-True (($majors -contains 8)) 'parses 8.x from --list-sdks'
}
finally {
    if (Test-Path -LiteralPath $root) {
        Remove-Item -LiteralPath $root -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if ($failures.Count -gt 0) {
    foreach ($f in $failures) { Write-Host "FAIL $f" }
    exit 1
}
Write-Host 'OK Test-BuildAircDotnetHostDiscovery'
exit 0