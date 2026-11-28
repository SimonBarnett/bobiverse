# Next ungated queue rows in chair offer order.
# Held ancestors (any Depends-on depth, including a FIX/MRB covered issue) stay off the list.
[CmdletBinding()]
param(
    [string]$DigestHome = '',
    [int]$Limit = 12,
    [switch]$Json,
    [switch]$NoFetch
)
$ErrorActionPreference = 'Stop'
$py = Join-Path (Split-Path -Parent $PSScriptRoot) 'tools\monitor\next_offers.py'
if (-not (Test-Path -LiteralPath $py)) {
    $py = Join-Path $PSScriptRoot '..\tools\monitor\next_offers.py'
}
$args = @($py, '--limit', "$Limit")
if ($DigestHome) { $args += @('--digest-home', $DigestHome) }
if ($Json) { $args += '--json' }
if ($NoFetch) { $args += '--no-fetch' }
& python @args
exit $LASTEXITCODE
