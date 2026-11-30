#Requires -Version 5.1
<#
.SYNOPSIS
  FR #10775: refuse hotpatch scripts that delete cloud-seats.disabled or pin seat_target=2.
#>
[CmdletBinding()]
param(
    [string]$InstallRoot = '',
    [string]$HotpatchDir = ''
)

$ErrorActionPreference = 'Stop'

function Test-FlamingoSeatsOffScriptText {
    param([string]$Text, [string]$Label)
    $errors = New-Object System.Collections.Generic.List[string]
    if ($Text -match '(?is)Remove-Item\b[^\n\r]*cloud-seats\.disabled') {
        $errors.Add("$Label must not Remove-Item cloud-seats.disabled")
    }
    if ($Text -match '(?is)seat_target\s*=\s*2') {
        $errors.Add("$Label must not set seat_target=2 (seats-off policy)")
    }
    if ($Text -match '(?is)cloud-only pin beats kill-switch') {
        $errors.Add("$Label must not ship inverted kill-switch precedence")
    }
    return @($errors)
}

$errors = New-Object System.Collections.Generic.List[string]
$dirs = New-Object System.Collections.Generic.List[string]

if ($HotpatchDir -and (Test-Path -LiteralPath $HotpatchDir -PathType Container)) {
    [void]$dirs.Add($HotpatchDir)
}
if ($InstallRoot) {
    foreach ($leaf in @('flamingo-seats-off', 'flamingo-cloud-only-pin')) {
        $p = Join-Path $InstallRoot "home\hotpatch\$leaf"
        if (Test-Path -LiteralPath $p -PathType Container) { [void]$dirs.Add($p) }
    }
}

$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
[void]$dirs.Add($scriptDir)

$seen = @{}
foreach ($dir in $dirs) {
    try { $dir = [IO.Path]::GetFullPath($dir) } catch { continue }
    if ($seen[$dir]) { continue }
    $seen[$dir] = $true
    Get-ChildItem -LiteralPath $dir -Filter '*.ps1' -File -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.Name -eq 'Assert-FlamingoSeatsOffHotpatch.ps1') { return }
        $text = [IO.File]::ReadAllText($_.FullName)
        foreach ($e in (Test-FlamingoSeatsOffScriptText -Text $text -Label $_.Name)) { [void]$errors.Add("${dir}: $e") }
    }
}

$result = [pscustomobject]@{
    Ok     = ($errors.Count -eq 0)
    Errors = @($errors)
}
$result
if (-not $result.Ok) { exit 1 }
exit 0