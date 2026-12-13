#Requires -Version 5.1
<#
.SYNOPSIS
  FR #14482: refuse a framework-dependent bob-ear publish folder for ircBob hotpatch.
.DESCRIPTION
  Self-contained ear-net folders carry includedFrameworks plus bundled hostfxr/coreclr.
  Framework-dependent runtimeconfig (runtimeOptions.framework) in a self-contained install
  tree makes the host probe shared frameworks inside the app dir and SCM start times out.
#>
function Assert-BobEarNetPublishFolder {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$PublishDir,
        [string]$RuntimeFrameworkVersion = '8.0.31',
        [string]$RuntimeConfigName = 'bob-ear.runtimeconfig.json'
    )
    if (-not (Test-Path -LiteralPath $PublishDir)) {
        throw "PublishDir missing: $PublishDir"
    }
    $dir = (Resolve-Path -LiteralPath $PublishDir).Path
    $rcPath = Join-Path $dir $RuntimeConfigName
    if (-not (Test-Path -LiteralPath $rcPath)) {
        throw "missing runtimeconfig: $rcPath"
    }
    $raw = [System.IO.File]::ReadAllText($rcPath)
    try {
        $doc = $raw | ConvertFrom-Json
    }
    catch {
        throw "invalid runtimeconfig JSON: $rcPath"
    }
    $opts = $doc.runtimeOptions
    if (-not $opts) { throw "runtimeconfig missing runtimeOptions: $rcPath" }
    if ($opts.PSObject.Properties.Name -contains 'framework') {
        throw (
            'framework-dependent bob-ear runtimeconfig refused for hotpatch (FR #14482): ' +
            "use dotnet publish -r win-x64 --self-contained true -p:RuntimeFrameworkVersion=$RuntimeFrameworkVersion"
        )
    }
    $frames = @($opts.includedFrameworks)
    if ($frames.Count -lt 1) {
        throw "self-contained publish must list includedFrameworks (FR #14482): $rcPath"
    }
    $core = $frames | Where-Object { $_.name -eq 'Microsoft.NETCore.App' } | Select-Object -First 1
    if (-not $core) {
        throw "includedFrameworks missing Microsoft.NETCore.App (FR #14482)"
    }
    $ver = [string]$core.version
    if ($ver -ne $RuntimeFrameworkVersion) {
        throw (
            "includedFrameworks version mismatch: got '$ver' want '$RuntimeFrameworkVersion' (FR #14482)"
        )
    }
    foreach ($leaf in @('coreclr.dll', 'hostfxr.dll')) {
        $p = Join-Path $dir $leaf
        if (-not (Test-Path -LiteralPath $p)) {
            throw (
                "missing bundled runtime $leaf (FR #14482): publish with --self-contained true, not framework-dependent"
            )
        }
    }
}