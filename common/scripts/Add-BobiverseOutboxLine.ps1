# FR #4363: share-safe append to seat/ear outbox.txt under concurrent drain.
# FR #13759: leading newline when the file tail has no LF/CR (no glued PRIVMSG lines).
# FR #14578 / #14677: refuse multiline and non-wire appends (agent thinking must not land in outbox.txt).
# bob-worker drain_outbox does os.replace while agents often Add-Content; WinPS
# then throws "Stream was not readable" / GetContentWriterArgumentError.
# Prefer this helper (FileShare.ReadWrite + retry) over bare Add-Content.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string] $Path,

    [Parameter(Mandatory = $true)]
    [string] $Line,

    [int] $Retries = 8,

    [int] $DelayMs = 50
)

$ErrorActionPreference = 'Stop'
if ([string]$Line -match '[\r\n]') {
    throw 'outbox append refused: multiline (FR #14578)'
}
$py = $env:BOBIVERSE_PYTHON
if (-not $py) { $py = 'python' }
$ioDir = $PSScriptRoot
& $py -c "import sys; sys.path.insert(0, sys.argv[1]); from outbox_io import outbox_append_refuse_reason as r; refuse=r(sys.argv[2]); sys.exit(1 if refuse else 0)" $ioDir $Line
if ($LASTEXITCODE -ne 0) {
    $refuse = & $py -c "import sys; sys.path.insert(0, sys.argv[1]); from outbox_io import outbox_append_refuse_reason as r; print(r(sys.argv[2]) or '')" $ioDir $Line
    throw "outbox append refused: $refuse (FR #14677)"
}
$utf8 = New-Object System.Text.UTF8Encoding $false
$prefix = ''
if (Test-Path -LiteralPath $Path) {
    $tail = [System.IO.File]::ReadAllBytes($Path)
    if ($tail.Length -gt 0) {
        $last = [int]$tail[$tail.Length - 1]
        if ($last -ne 10 -and $last -ne 13) {
            $prefix = "`n"
        }
    }
}
$payload = $prefix + ([string]$Line).TrimEnd("`r", "`n") + "`n"
$bytes = $utf8.GetBytes($payload)
$parent = Split-Path -Parent $Path

for ($i = 0; $i -lt $Retries; $i++) {
    try {
        if ($parent -and -not (Test-Path -LiteralPath $parent)) {
            New-Item -ItemType Directory -Path $parent -Force | Out-Null
        }
        if (-not (Test-Path -LiteralPath $Path)) {
            [System.IO.File]::WriteAllText($Path, '', $utf8)
        }
        $fs = [System.IO.File]::Open(
            $Path,
            [System.IO.FileMode]::Append,
            [System.IO.FileAccess]::Write,
            [System.IO.FileShare]::ReadWrite
        )
        try {
            $fs.Write($bytes, 0, $bytes.Length)
            $fs.Flush()
        }
        finally {
            $fs.Dispose()
        }
        return
    }
    catch {
        if ($i -ge ($Retries - 1)) {
            throw
        }
        Start-Sleep -Milliseconds ($DelayMs * ($i + 1))
    }
}
