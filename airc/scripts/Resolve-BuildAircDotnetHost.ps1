#Requires -Version 5.1
<#
.SYNOPSIS
  Dot-source only. Pick dotnet.exe with an SDK (prefer 8.x) for Build-AircServiceNet (FR #11240).
#>

function Get-BuildAircDotnetHostCandidates {
    $seen = @{}
    $ordered = New-Object System.Collections.Generic.List[string]

    function Add-Candidate([string]$path) {
        if (-not $path) { return }
        try { $full = [IO.Path]::GetFullPath($path) } catch { return }
        $key = $full.ToLowerInvariant()
        if ($seen.ContainsKey($key)) { return }
        if (-not (Test-Path -LiteralPath $full)) { return }
        $seen[$key] = $true
        [void]$ordered.Add($full)
    }

    $cmd = Get-Command dotnet.exe -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { Add-Candidate $cmd.Source }

    $pathEnv = [Environment]::GetEnvironmentVariable('PATH', 'Process')
    if ($pathEnv) {
        foreach ($dir in ($pathEnv -split ';')) {
            $d = $dir.Trim()
            if (-not $d) { continue }
            Add-Candidate (Join-Path $d 'dotnet.exe')
        }
    }

    Add-Candidate (Join-Path ${env:ProgramFiles} 'dotnet\dotnet.exe')
    Add-Candidate (Join-Path ${env:ProgramFiles(x86)} 'dotnet\dotnet.exe')

    return @($ordered)
}

function Get-DotnetHostSdkMajors {
    param([Parameter(Mandatory)][string]$DotnetExe)
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $DotnetExe --list-sdks 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevEap
    }
    if ($code -ne 0) { return $null }
    $majors = New-Object System.Collections.Generic.List[int]
    foreach ($line in @($out)) {
        $t = ([string]$line).Trim()
        if (-not $t) { continue }
        if ($t -match '^(\d+)\.') {
            [void]$majors.Add([int]$Matches[1])
        }
    }
    if ($majors.Count -eq 0) { return $null }
    return @($majors)
}

function Resolve-BuildAircDotnetHost {
    param([string[]]$CandidatePaths)

    if (-not $CandidatePaths -or $CandidatePaths.Count -eq 0) {
        $CandidatePaths = Get-BuildAircDotnetHostCandidates
    }

    $firstAny = $null
    foreach ($c in @($CandidatePaths)) {
        $majors = Get-DotnetHostSdkMajors -DotnetExe $c
        if (-not $majors) { continue }
        if (-not $firstAny) { $firstAny = $c }
        foreach ($m in $majors) {
            if ($m -eq 8) { return $c }
        }
    }
    if ($firstAny) { return $firstAny }
    throw 'dotnet.exe with SDK not found (.NET 8 SDK required for FR #11049 / FR #11240)'
}