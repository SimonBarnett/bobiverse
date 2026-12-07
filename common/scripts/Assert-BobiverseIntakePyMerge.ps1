# FR #13946: refuse intake.py tips that drop merge-base imports (pre-push / seat).
[CmdletBinding()]
param(
    [string] $RepoRoot = '',
    [string] $BaseRef = 'origin/main'
)

$ErrorActionPreference = 'Stop'
if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
}
$py = Join-Path $PSScriptRoot 'intake_py_merge_guard.py'
if (-not (Test-Path -LiteralPath $py)) {
    throw "intake_py_merge_guard.py missing at $py"
}
$python = $null
foreach ($c in @('python', 'py')) {
    $cmd = Get-Command $c -ErrorAction SilentlyContinue
    if ($cmd) { $python = $cmd.Source; break }
}
if (-not $python) { throw 'python not found for Assert-BobiverseIntakePyMerge' }

& $python $py --root $RepoRoot --base $BaseRef
exit $LASTEXITCODE