<#
.SYNOPSIS
  Report / reclaim non-worktree seat disk headroom when C: is low (FR #890).

.DESCRIPTION
  After job-worktree prune (FR #877), boxes can still sit near 0 free GB because
  ~/.grok/sessions, ~/.grok/downloads, pip/npm caches, and old C:\ai\backup-*
  trees dominate. This helper:

  - Always prints FreeGB and a short size report for known consumers.
  - With -Reclaim (and FreeGB < MinFreeGB, or -Force): removes safe caches:
    grok downloads, pr-merge-clones, aged grok sessions (keeps -KeepSessionId
    and sessions newer than -KeepSessionHours), pip/npm caches, aged files in
    Windows\Temp, optional aged C:\ai\backup-* (-IncludeAiBackups).
  - FR #4192: also reclaims aged user-%TEMP% dirs matching bobiverse-*/fr-*/mrb-*/
    pytest-of-*/gh-pr* older than -KeepTempHours (default 24). Never deletes
    arbitrary C:\ai\* worktrees (FR #2727).
  - FR #4212: also reclaims aged ~/.cursor/chats children older than
    -KeepCursorHours (default 24). When FreeGB stays below MinFreeGB after
    reclaim, print a CRITICAL ranked size report of known consumers.
  - FR #4226: reclaim aged session UUID dirs nested under cwd-encoded buckets
    (sessions/<cwd-encoded>/<guid>/). Top-level-only reclaim skipped those
    UUIDs when the cwd bucket stayed fresh from the live seat.
  - FR #4864: same nested walk for ~/.cursor/chats/<project>/<guid>/ --- a live
    seat keeps the project bucket fresh and used to shield aged UUID chats
    (hundreds of MB). Also removes ~/.grok/bin/*.old backup binaries on reclaim.
  - FR #4883: when FreeGB is still under MinFreeGB after that, second pass:
    hardlink-dedupe identical agent.exe/grok.exe twins (keep both names, one
    extent), then reclaim nested .cursor/chats with KeepCursorHoursLow (default 6).
  - FR #5154: when FreeGB is still under MinFreeGB after that, third pass:
    reclaim known user-%TEMP% leftovers with KeepTempHoursLow (default 6) plus
    extra pip/pytest dir names. Never wipe vscode/Outlook/NVIDIA TEMP trees.
  - FR #14843: pytest basetemp on some fleet boxes uses C:\pt\p<pid> on C: while
    user TEMP is on another drive (e.g. D:\Temp). Reclaim aged C:\pt\p* dirs
    whose pid is not live. C:\pt is not an install root; never delete AiRoot.
  - FR #14861: reclaim aged C:\Windows\Temp\_MEI* PyInstaller extracts when no
    live process cites the path via CommandLine or a loaded module FileName
    prefix (KeepTempHours / third-pass low cut; FR #14872).
  - FR #14846: -LocalAppData and -WindowsTempRoot override pip/npm and
    Windows\Temp reclaim targets (pytest harnesses must pass disposable roots).
  - FR #14889: when FreeGB is still under MinFreeGB after that, truncate
    LocalAppData\NVIDIA\NvBackend\backend.log in place (SetLength 0) when the
    file exceeds NvidiaBackendLogMinMB (default 256). Does not remove NVIDIA
    trees or TEMP dirs.

  Never touches Ergo, ircd.yaml, secrets, the current seat session id, or
  running services. Pair with Clear-BobiverseJobWorktrees.ps1 for linked trees.
  When JobWorktrees prints FreeGB still low / removed=0, run this with -Reclaim
  before filing a disk-capacity intake (FR #4192 / FR #4212 / FR #4864 / FR #4883 / FR #5154 / FR #14889).

.EXAMPLE
  .\common\scripts\Clear-BobiverseSeatDisk.ps1 -Reclaim -KeepSessionId 0ee19a2a-...
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [double]$MinFreeGB = 2,
    [string]$KeepSessionId = '',
    [int]$KeepSessionHours = 6,
    [int]$KeepTempHours = 24,
    [int]$KeepTempHoursLow = 6,
    [int]$KeepCursorHours = 24,
    [int]$KeepCursorHoursLow = 6,
    [string]$GrokHome = '',
    [string]$AiRoot = 'C:\ai',
    [string]$TempRoot = '',
    [string]$PtRoot = 'C:\pt',
    [string]$LocalAppData = '',
    [string]$WindowsTempRoot = '',
    [string]$CursorChatsRoot = '',
    [switch]$IncludeAiBackups,
    [int]$NvidiaBackendLogMinMB = 256,
    [string]$NvidiaNvBackendLog = '',
    [switch]$Reclaim,
    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-FreeGB {
    $d = Get-PSDrive -Name C -ErrorAction Stop
    return [math]::Round(([double]$d.Free) / 1GB, 2)
}

function Get-FolderGB([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    try {
        $fso = New-Object -ComObject Scripting.FileSystemObject
        $sz = [int64]$fso.GetFolder($Path).Size
        return [math]::Round($sz / 1GB, 2)
    } catch {
        return $null
    }
}

function Get-Win32ProcessCommandLines {
    $lines = New-Object System.Collections.Generic.List[string]
    foreach ($proc in @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)) {
        $cl = [string]$proc.CommandLine
        if ($cl) { [void]$lines.Add($cl) }
    }
    return ,$lines.ToArray()
}

function Get-Win32ProcessModuleFileNames {
    $paths = New-Object System.Collections.Generic.HashSet[string]
    foreach ($mod in @(Get-CimInstance Win32_ProcessModule -ErrorAction SilentlyContinue)) {
        $fn = [string]$mod.ExecutablePath
        if (-not $fn) { $fn = [string]$mod.Name }
        if ($fn) { [void]$paths.Add($fn) }
    }
    return ,@($paths)
}

function Test-LiveModuleUnderMeiExtract {
    param(
        [Parameter(Mandatory)][string]$MeiFullPath,
        [Parameter(Mandatory)][string]$ModulePath
    )
    if (-not $MeiFullPath -or -not $ModulePath) { return $false }
    $root = $MeiFullPath.TrimEnd('\', '/')
    if (-not $root) { return $false }
    if ($ModulePath.Length -lt $root.Length) { return $false }
    if (-not $ModulePath.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) { return $false }
    if ($ModulePath.Length -eq $root.Length) { return $true }
    $sep = $ModulePath[$root.Length]
    return ($sep -eq '\' -or $sep -eq '/')
}

function Test-MeiPathCitedByLiveProcess {
    param(
        [Parameter(Mandatory)][string]$FullPath,
        [string[]]$CommandLines,
        [string[]]$ModuleFileNames
    )
    if (-not $FullPath) { return $false }
    foreach ($cl in $CommandLines) {
        if ($cl.IndexOf($FullPath, [StringComparison]::OrdinalIgnoreCase) -ge 0) { return $true }
    }
    foreach ($fn in $ModuleFileNames) {
        if (Test-LiveModuleUnderMeiExtract -MeiFullPath $FullPath -ModulePath $fn) { return $true }
    }
    return $false
}

function Remove-AgedMeiExtractDirs {
    param(
        [string]$TempDir,
        [datetime]$Cut,
        [string]$PassLabel
    )
    if (-not $TempDir -or -not (Test-Path -LiteralPath $TempDir)) { return 0 }
    $n = 0
    $commandLines = Get-Win32ProcessCommandLines
    $moduleFileNames = Get-Win32ProcessModuleFileNames
    Get-ChildItem -LiteralPath $TempDir -Directory -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like '_MEI*' -and $_.LastWriteTime -lt $Cut } |
        ForEach-Object {
            $full = $_.FullName
            if (Test-MeiPathCitedByLiveProcess -FullPath $full -CommandLines $commandLines -ModuleFileNames $moduleFileNames) {
                Write-Host ("FR #14861 skip live _MEI {0}" -f $full)
                return
            }
            $n += Remove-TreeSafe $full ("aged Windows Temp _MEI extract ($PassLabel)")
        }
    return $n
}

function Remove-AgedPtPytestLeftovers {
    param(
        [string]$Root,
        [datetime]$Cut,
        [string]$PassLabel
    )
    if (-not $Root -or -not (Test-Path -LiteralPath $Root)) { return 0 }
    $n = 0
    Get-ChildItem -LiteralPath $Root -Directory -Force -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.Name -notmatch '^p(\d+)$') { return }
        $pidVal = [int]$Matches[1]
        if (Get-Process -Id $pidVal -ErrorAction SilentlyContinue) {
            Write-Host ("FR #14843 skip live pytest pid {0} at {1}" -f $pidVal, $_.FullName)
            return
        }
        if ($_.LastWriteTime -gt $Cut) { return }
        $n += Remove-TreeSafe $_.FullName ("aged C:\pt\p dead pytest pid ($PassLabel)")
    }
    return $n
}

function Truncate-FileSafe([string]$Path, [string]$Why) {
    if (-not (Test-Path -LiteralPath $Path)) { return 0 }
    $item = Get-Item -LiteralPath $Path -ErrorAction SilentlyContinue
    if (-not $item) { return 0 }
    if ($item.PSIsContainer) { return 0 }
    if ($item.Length -lt 1) { return 0 }
    if ($WhatIfPreference) {
        Write-Host "WhatIf: truncate $Path ($Why)"
        return 1
    }
    if ($PSCmdlet.ShouldProcess($Path, "truncate ($Why)")) {
        Write-Host "Truncating $Path ($Why)"
        $fs = $null
        try {
            $fs = [System.IO.File]::Open(
                ([System.IO.Path]::GetFullPath($Path)),
                [System.IO.FileMode]::Open,
                [System.IO.FileAccess]::Write,
                [System.IO.FileShare]::ReadWrite)
            $fs.SetLength(0)
            $fs.Flush()
            return 1
        } catch {
            Write-Warning ("truncate failed {0}: {1}" -f $Path, $_.Exception.Message)
            return 0
        } finally {
            if ($fs) { $fs.Dispose() }
        }
    }
    return 0
}

function Remove-TreeSafe([string]$Path, [string]$Why) {
    if (-not (Test-Path -LiteralPath $Path)) { return 0 }
    if ($WhatIfPreference) {
        Write-Host "WhatIf: remove $Path ($Why)"
        return 1
    }
    if ($PSCmdlet.ShouldProcess($Path, "remove ($Why)")) {
        Write-Host "Removing $Path ($Why)"
        Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction SilentlyContinue
        return 1
    }
    return 0
}

if (-not $GrokHome) {
    $GrokHome = Join-Path $env:USERPROFILE '.grok'
}
if (-not $TempRoot) {
    if ($env:TEMP) { $TempRoot = $env:TEMP }
    elseif ($env:TMP) { $TempRoot = $env:TMP }
    else { $TempRoot = Join-Path $env:LOCALAPPDATA 'Temp' }
}
if (-not $CursorChatsRoot) {
    $CursorChatsRoot = Join-Path $env:USERPROFILE '.cursor\chats'
}
if (-not $LocalAppData) {
    if ($env:LOCALAPPDATA) { $LocalAppData = $env:LOCALAPPDATA }
    else { $LocalAppData = Join-Path $env:USERPROFILE 'AppData\Local' }
}
if (-not $WindowsTempRoot) {
    $WindowsTempRoot = 'C:\Windows\Temp'
}
$nvidiaBackendLog = $NvidiaNvBackendLog
if (-not $nvidiaBackendLog) {
    $nvidiaBackendLog = Join-Path $LocalAppData 'NVIDIA\NvBackend\backend.log'
}

$free = Get-FreeGB
Write-Host ("FreeGB={0} MinFreeGB={1} Reclaim={2} Force={3}" -f $free, $MinFreeGB, [bool]$Reclaim, [bool]$Force)

$report = @(
    (Join-Path $GrokHome 'sessions'),
    (Join-Path $GrokHome 'downloads'),
    (Join-Path $GrokHome 'pr-merge-clones'),
    (Join-Path $GrokHome 'bin'),
    (Join-Path $LocalAppData 'pip\Cache'),
    (Join-Path $LocalAppData 'npm-cache'),
    $CursorChatsRoot,
    $WindowsTempRoot,
    $TempRoot
)
if ($nvidiaBackendLog) {
    $report += (Split-Path -Parent $nvidiaBackendLog)
}
if ($AiRoot) {
    $report += $AiRoot
}
if ($PtRoot -and (Test-Path -LiteralPath $PtRoot)) {
    $report += $PtRoot
}

Write-Host '--- size report (GB) ---'
foreach ($p in $report) {
    $gb = Get-FolderGB $p
    if ($null -eq $gb) {
        Write-Host ("  (missing) {0}" -f $p)
    } else {
        Write-Host ("  {0,7:N2}  {1}" -f $gb, $p)
    }
}

$need = $Force -or ($free -lt $MinFreeGB)
if (-not $Reclaim) {
    Write-Host 'Report only (pass -Reclaim to delete safe caches when FreeGB < MinFreeGB, or -Force).'
    return
}
if (-not $need) {
    Write-Host 'OK: free space above MinFreeGB; pass -Force to reclaim anyway.'
    return
}

$removed = 0
$downloads = Join-Path $GrokHome 'downloads'
if (Test-Path -LiteralPath $downloads) {
    Get-ChildItem -LiteralPath $downloads -Force -ErrorAction SilentlyContinue | ForEach-Object {
        $removed += Remove-TreeSafe $_.FullName 'grok downloads'
    }
}

$clones = Join-Path $GrokHome 'pr-merge-clones'
if (Test-Path -LiteralPath $clones) {
    Get-ChildItem -LiteralPath $clones -Force -ErrorAction SilentlyContinue | ForEach-Object {
        $removed += Remove-TreeSafe $_.FullName 'grok pr-merge-clones'
    }
}

$pip = Join-Path $LocalAppData 'pip\Cache'
if (Test-Path -LiteralPath $pip) {
    Get-ChildItem -LiteralPath $pip -Force -ErrorAction SilentlyContinue | ForEach-Object {
        $removed += Remove-TreeSafe $_.FullName 'pip cache'
    }
}
$npm = Join-Path $LocalAppData 'npm-cache'
if (Test-Path -LiteralPath $npm) {
    Get-ChildItem -LiteralPath $npm -Force -ErrorAction SilentlyContinue | ForEach-Object {
        $removed += Remove-TreeSafe $_.FullName 'npm-cache'
    }
}

$cut = (Get-Date).AddHours(-1 * [Math]::Abs($KeepSessionHours))
$sessRoot = Join-Path $GrokHome 'sessions'
if (Test-Path -LiteralPath $sessRoot) {
    # FR #4226: Grok nests UUID sessions under cwd-encoded buckets
    # (sessions/<cwd-encoded>/<guid>/). Walk one nested level so a fresh
    # cwd bucket does not shield aged UUID children. Legacy flat
    # sessions/<guid> layout still reclaims at the top level.
    Get-ChildItem -LiteralPath $sessRoot -Directory -Force -ErrorAction SilentlyContinue | ForEach-Object {
        $top = $_
        if ($KeepSessionId -and ($top.Name -like ("*{0}*" -f $KeepSessionId))) { return }
        $nested = @(Get-ChildItem -LiteralPath $top.FullName -Directory -Force -ErrorAction SilentlyContinue)
        if ($nested.Count -gt 0) {
            foreach ($ch in $nested) {
                if ($KeepSessionId -and ($ch.Name -like ("*{0}*" -f $KeepSessionId))) { continue }
                if ($ch.LastWriteTime -gt $cut) { continue }
                $removed += Remove-TreeSafe $ch.FullName 'aged nested grok session'
            }
            $left = @(Get-ChildItem -LiteralPath $top.FullName -Force -ErrorAction SilentlyContinue)
            if ($left.Count -eq 0) {
                $removed += Remove-TreeSafe $top.FullName 'empty grok session cwd bucket'
            }
        } else {
            if ($top.LastWriteTime -gt $cut) { return }
            $removed += Remove-TreeSafe $top.FullName 'aged grok session'
        }
    }
}

if ($WindowsTempRoot -and (Test-Path -LiteralPath $WindowsTempRoot)) {
    Get-ChildItem -LiteralPath $WindowsTempRoot -File -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-3) } |
        ForEach-Object {
            $removed += Remove-TreeSafe $_.FullName 'aged Windows\\Temp file'
        }
}

$tempCut = (Get-Date).AddHours(-1 * [Math]::Abs($KeepTempHours))
$removed += Remove-AgedMeiExtractDirs -TempDir $WindowsTempRoot -Cut $tempCut -PassLabel 'KeepTempHours'

# FR #4192: aged user-%TEMP% seat leftovers (pytest / bobiverse / fr / mrb / gh-pr).
# Never wipe arbitrary TEMP trees (vscode, Diagnostics, Outlook, NVIDIA, ...).
# FR #8023: never delete an aged TEMP dir that contains .git (may be a worktree).
$tempPatterns = @('bobiverse-*', 'fr-*', 'mrb-*', 'pytest-of-*', 'gh-pr*', 'pr-*')
if ($TempRoot -and (Test-Path -LiteralPath $TempRoot)) {
    foreach ($pat in $tempPatterns) {
        Get-ChildItem -LiteralPath $TempRoot -Directory -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like $pat -and $_.LastWriteTime -lt $tempCut } |
            ForEach-Object {
                $gitMarker = Join-Path $_.FullName '.git'
                if (Test-Path -LiteralPath $gitMarker) {
                    $sz = 0
                    try { $sz = [math]::Round((Get-ChildItem -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum / 1MB, 1) } catch { }
                    Write-Host ("FR #8023 skip aged TEMP with .git {0} (~{1} MB)" -f $_.FullName, $sz)
                    return
                }
                $removed += Remove-TreeSafe $_.FullName ('aged user-TEMP ' + $pat)
            }
    }
}

$removed += Remove-AgedPtPytestLeftovers -Root $PtRoot -Cut $tempCut -PassLabel 'KeepTempHours'

if ($IncludeAiBackups -and $AiRoot -and (Test-Path -LiteralPath $AiRoot)) {
    Get-ChildItem -LiteralPath $AiRoot -Directory -Filter 'backup-*' -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-2) } |
        ForEach-Object {
            $removed += Remove-TreeSafe $_.FullName 'aged C:\\ai\\backup-*'
        }
}

# FR #4212 / FR #4864: Cursor chat trees. Walk nested UUID dirs under each
# project bucket (chats/<project>/<guid>/) so a fresh project LastWriteTime
# cannot shield aged UUID children. Legacy flat chats/<project> (no nested
# dirs) still reclaims the whole tree when aged. Keep -KeepSessionId matches.
$cursorCut = (Get-Date).AddHours(-1 * [Math]::Abs($KeepCursorHours))
if ($CursorChatsRoot -and (Test-Path -LiteralPath $CursorChatsRoot)) {
    Get-ChildItem -LiteralPath $CursorChatsRoot -Directory -Force -ErrorAction SilentlyContinue | ForEach-Object {
        $top = $_
        if ($KeepSessionId -and ($top.Name -like ("*{0}*" -f $KeepSessionId))) { return }
        $nested = @(Get-ChildItem -LiteralPath $top.FullName -Directory -Force -ErrorAction SilentlyContinue)
        if ($nested.Count -gt 0) {
            foreach ($ch in $nested) {
                if ($KeepSessionId -and ($ch.Name -like ("*{0}*" -f $KeepSessionId))) { continue }
                if ($ch.LastWriteTime -gt $cursorCut) { continue }
                $removed += Remove-TreeSafe $ch.FullName 'aged nested .cursor/chats'
            }
            $left = @(Get-ChildItem -LiteralPath $top.FullName -Force -ErrorAction SilentlyContinue)
            if ($left.Count -eq 0) {
                $removed += Remove-TreeSafe $top.FullName 'empty .cursor/chats project bucket'
            }
        } else {
            if ($top.LastWriteTime -gt $cursorCut) { return }
            $removed += Remove-TreeSafe $top.FullName 'aged .cursor/chats'
        }
    }
}

# FR #4864: ~/.grok/bin/*.old backup binaries (agent.exe.old etc.) --- safe once
# a newer agent.exe is present; often ~150MB left after other reclaim.
$binRoot = Join-Path $GrokHome 'bin'
if (Test-Path -LiteralPath $binRoot) {
    Get-ChildItem -LiteralPath $binRoot -File -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like '*.old' -or $_.Name -like '*.bak' } |
        ForEach-Object {
            $removed += Remove-TreeSafe $_.FullName 'grok bin *.old'
        }
}

# FR #4883: second pass when FreeGB still under MinFreeGB --- identical
# agent.exe/grok.exe twins waste ~160MB; nested chats under KeepCursorHours but
# older than KeepCursorHoursLow are safe to drop while the live project stays.
$freeNow = Get-FreeGB
if ($freeNow -lt $MinFreeGB -and (Test-Path -LiteralPath $binRoot)) {
    $agentPath = Join-Path $binRoot 'agent.exe'
    $grokPath = Join-Path $binRoot 'grok.exe'
    if ((Test-Path -LiteralPath $agentPath) -and (Test-Path -LiteralPath $grokPath)) {
        $agentItem = Get-Item -LiteralPath $agentPath
        $grokItem = Get-Item -LiteralPath $grokPath
        if ($agentItem.Length -gt 0 -and $agentItem.Length -eq $grokItem.Length) {
            # FR #7355 / FIX #7550: Autoload=None seats may lack Get-FileHash even after
            # Import-Module Utility; hash via .NET so hardlink-dedupe still works in GHA.
            $hashOne = {
                param([string]$p)
                if (Get-Command Get-FileHash -ErrorAction SilentlyContinue) {
                    return (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLowerInvariant()
                }
                $sha = [System.Security.Cryptography.SHA256]::Create()
                try {
                    $fs = [System.IO.File]::OpenRead(([System.IO.Path]::GetFullPath($p)))
                    try {
                        return ([BitConverter]::ToString($sha.ComputeHash($fs)) -replace '-', '').ToLowerInvariant()
                    } finally { $fs.Dispose() }
                } finally { $sha.Dispose() }
            }
            $ha = & $hashOne $agentPath
            $hg = & $hashOne $grokPath
            if ($ha -eq $hg) {
                $alreadyLinked = $false
                try {
                    if ($agentItem.LinkType -eq 'HardLink' -or $grokItem.LinkType -eq 'HardLink') {
                        $alreadyLinked = $true
                    }
                } catch { }
                if (-not $alreadyLinked) {
                    if ($WhatIfPreference) {
                        Write-Host "WhatIf: hardlink-dedupe grok.exe -> agent.exe (FR #4883 twin)"
                        $removed += 1
                    } elseif ($PSCmdlet.ShouldProcess($grokPath, 'hardlink-dedupe identical grok.exe to agent.exe')) {
                        Write-Host "Hardlink-dedupe grok.exe -> agent.exe (identical twin; FR #4883)"
                        Remove-Item -LiteralPath $grokPath -Force -ErrorAction SilentlyContinue
                        New-Item -ItemType HardLink -Path $grokPath -Target $agentPath -ErrorAction SilentlyContinue | Out-Null
                        if (Test-Path -LiteralPath $grokPath) { $removed += 1 }
                    }
                }
            }
        }
    }
}

$freeNow = Get-FreeGB
if ($freeNow -lt $MinFreeGB -and $CursorChatsRoot -and (Test-Path -LiteralPath $CursorChatsRoot)) {
    $lowHours = [Math]::Abs([int]$KeepCursorHoursLow)
    if ($lowHours -lt 1) { $lowHours = 1 }
    $keepHi = [Math]::Abs([int]$KeepCursorHours)
    if ($lowHours -ge $keepHi) {
        $lowHours = [Math]::Max(1, $keepHi - 1)
    }
    $cursorCutLow = (Get-Date).AddHours(-1 * $lowHours)
    Write-Host ("FR #4883 second-pass nested .cursor/chats KeepCursorHoursLow={0}" -f $lowHours)
    Get-ChildItem -LiteralPath $CursorChatsRoot -Directory -Force -ErrorAction SilentlyContinue | ForEach-Object {
        $top = $_
        if ($KeepSessionId -and ($top.Name -like ("*{0}*" -f $KeepSessionId))) { return }
        $nested = @(Get-ChildItem -LiteralPath $top.FullName -Directory -Force -ErrorAction SilentlyContinue)
        if ($nested.Count -gt 0) {
            foreach ($ch in $nested) {
                if ($KeepSessionId -and ($ch.Name -like ("*{0}*" -f $KeepSessionId))) { continue }
                if ($ch.LastWriteTime -gt $cursorCutLow) { continue }
                $removed += Remove-TreeSafe $ch.FullName 'aged nested .cursor/chats (low)'
            }
            $left = @(Get-ChildItem -LiteralPath $top.FullName -Force -ErrorAction SilentlyContinue)
            if ($left.Count -eq 0) {
                $removed += Remove-TreeSafe $top.FullName 'empty .cursor/chats project bucket'
            }
        }
    }
}

# FR #5154: third pass when user TEMP still dominates after 24h pattern cut.
# Apply KeepTempHoursLow to known seat leftovers plus pip/pytest names.
# Never wipe vscode / Outlook / NVIDIA / Diagnostics trees.
$freeNow = Get-FreeGB
if ($freeNow -lt $MinFreeGB -and $TempRoot -and (Test-Path -LiteralPath $TempRoot)) {
    $lowTemp = [Math]::Abs([int]$KeepTempHoursLow)
    if ($lowTemp -lt 1) { $lowTemp = 1 }
    $keepTempHi = [Math]::Abs([int]$KeepTempHours)
    if ($lowTemp -ge $keepTempHi) {
        $lowTemp = [Math]::Max(1, $keepTempHi - 1)
    }
    $tempCutLow = (Get-Date).AddHours(-1 * $lowTemp)
    Write-Host ("FR #5154 third-pass user-TEMP KeepTempHoursLow={0}" -f $lowTemp)
    $lowPats = @(
        'bobiverse-*', 'fr-*', 'mrb-*', 'pytest-of-*', 'gh-pr*', 'pr-*',
        'pytest-*', 'pip-build-*', 'pip-install-*', 'pip-unpack*',
        'pip-ephem-wheel-cache-*', 'a-search-*', 'priority-branding-*'
    )
    foreach ($pat in $lowPats) {
        Get-ChildItem -LiteralPath $TempRoot -Directory -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like $pat -and $_.LastWriteTime -lt $tempCutLow } |
            ForEach-Object {
                $gitMarker = Join-Path $_.FullName '.git'
                if (Test-Path -LiteralPath $gitMarker) {
                    $sz = 0
                    try { $sz = [math]::Round((Get-ChildItem -LiteralPath $_.FullName -Recurse -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum / 1MB, 1) } catch { }
                    Write-Host ("FR #8023 skip aged TEMP (low) with .git {0} (~{1} MB)" -f $_.FullName, $sz)
                    return
                }
                $removed += Remove-TreeSafe $_.FullName ('aged user-TEMP (low) ' + $pat)
            }
    }
    if ($WindowsTempRoot -and (Test-Path -LiteralPath $WindowsTempRoot)) {
        Get-ChildItem -LiteralPath $WindowsTempRoot -File -Force -ErrorAction SilentlyContinue |
            Where-Object { $_.LastWriteTime -lt (Get-Date).AddHours(-24) } |
            ForEach-Object {
                $removed += Remove-TreeSafe $_.FullName 'aged Windows\\Temp file (low 24h)'
            }
        foreach ($pat in $lowPats) {
            Get-ChildItem -LiteralPath $WindowsTempRoot -Directory -Force -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -like $pat -and $_.LastWriteTime -lt $tempCutLow } |
                ForEach-Object {
                    $removed += Remove-TreeSafe $_.FullName ('aged Windows\\Temp dir (low) ' + $pat)
                }
        }
    }
    $removed += Remove-AgedMeiExtractDirs -TempDir $WindowsTempRoot -Cut $tempCutLow -PassLabel 'KeepTempHoursLow'
    $removed += Remove-AgedPtPytestLeftovers -Root $PtRoot -Cut $tempCutLow -PassLabel 'KeepTempHoursLow'
}

# FR #14889: truncate unbounded NVIDIA NvBackend backend.log (keep file, drop bytes).
$freeNow = Get-FreeGB
$nvMinBytes = [Math]::Max(1, [int]$NvidiaBackendLogMinMB) * 1MB
if ($freeNow -lt $MinFreeGB -and $nvidiaBackendLog -and (Test-Path -LiteralPath $nvidiaBackendLog)) {
    $nvItem = Get-Item -LiteralPath $nvidiaBackendLog -ErrorAction SilentlyContinue
    if ($nvItem -and -not $nvItem.PSIsContainer -and $nvItem.Length -ge $nvMinBytes) {
        Write-Host ("FR #14889 truncate NVIDIA backend.log bytes={0} minMB={1}" -f $nvItem.Length, $NvidiaBackendLogMinMB)
        $removed += Truncate-FileSafe $nvidiaBackendLog 'NVIDIA NvBackend backend.log (FR #14889)'
    }
}

$freeNow = Get-FreeGB
Write-Host ("Done removed_ops={0} FreeGB_now={1}" -f $removed, $freeNow)
if ($freeNow -lt $MinFreeGB) {
    Write-Warning ("FR #4192 / FR #4212 / FR #4226 / FR #4864 / FR #4883 / FR #5154 / FR #14843 / FR #14889: FreeGB={0} still below MinFreeGB={1} after SeatDisk reclaim (removed_ops={2}). Prefer a roomy drive for the job tree (e.g. D:\\...\\job-fr-N) or expand C: capacity; do not hand-delete C:\\ai\\* wt trees (FR #2727)." -f $freeNow, $MinFreeGB, $removed)

    # Ranked consumers so the next seat knows what still fills C: (live session / bin may remain).
    Write-Host '--- CRITICAL remaining consumers (GB) ---'
    $ranked = @()
    foreach ($p in $report) {
        $gb = Get-FolderGB $p
        if ($null -ne $gb -and $gb -gt 0) {
            $ranked += [pscustomobject]@{ GB = $gb; Path = $p }
        }
    }
    $ranked | Sort-Object GB -Descending | Select-Object -First 8 | ForEach-Object {
        Write-Host ("  {0,7:N2}  {1}" -f $_.GB, $_.Path)
    }
}
