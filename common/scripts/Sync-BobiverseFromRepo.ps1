#Requires -Version 5.1
<#
.SYNOPSIS
  Fast-forward the install dir (a sparse git work tree of the bobiverse repo), then compose its flat runtime files.
.DESCRIPTION
  Used by Start-Jeeves / Start-Bob / Start-AircConsole before launch (t781u/t782u).
  1) Source: BOBIVERSE_REPO (explicit external clone), else the INSTALL DIR itself as a sparse work tree holding only
     <product>/ + common/ (bootstrapped on first run from BOBIVERSE_REMOTE, default the GitHub repo), else a shared clone
     <ai root>\bobiverse (ai root found on the fixed disks; BOB_AI_ROOT overrides)
  2) git fetch + merge --ff-only origin/main, only while on main (best-effort: never destroys local edits/commits/branches,
     never blocks service start, falls back to the installed files). FR #1157: if HEAD is on another branch but the tree is
     clean and either HEAD is already an ancestor of origin/main or that branch's upstream was deleted (gone), auto
     ``git switch main`` then ff - so a leftover fix/* after hotpatch cannot strand robocopy on a stale tip. FR #4895:
     if dirty vs HEAD but every dirty tracked path already equals ``origin/main`` (hotpatch onto a stale fr tip while
     other files lag), ``git switch -f main`` then ff - never force over unique dirty or untracked agent work. Active
     agent work (unique dirty tree, never-pushed branch, or unique commits with a live upstream) is left alone. Seats
     must not leave the install root on a feature branch; FR/MRB work uses linked job worktrees. Opt out:
     BOBIVERSE_KEEP_BRANCH=1 (or BOBIVERSE_NO_UPDATE=1).
  3) Robocopy scripts + third_party + skills + docs into InstallRoot (never deleting); copy VERSION
  Skips when BOBIVERSE_NO_UPDATE=1. For -Product airc, also skips when config\airc.json
  sync_from_repo is false/absent (FR #3289; override BOBIVERSE_SYNC_FROM_REPO=1). Does not overwrite config\, home\, or secrets.
  FR #269: flat scripts/ is always refreshed from the split-repo script dirs (no robocopy /XO on scripts).
  FR #6154 / #6159: bob tray tools\ is also forced (no /XO) so Get-BobAgentFuel/Get-BobOpencodeFuel refresh; bob-setup-opencode skill syncs for Product=bob (install root + worker Shared).
  Git checkout mtimes are often older than a previous flat compose, so /XO left scripts/gitclaim.py stale after ff.
  Use -ComposeOnly after a manual git pull --ff-only to recompose without restarting the service.
  FR #7161: park dirty paths that already equal origin tip (Clear-BobiverseMainEqualDirtyForSync) so tip-overlay of Common/Sync cannot block ff; tip-heal recycleseat.py when compose is skipped.
  FR #7167: when InstallRoot VERSION (MSI/ARP) is newer than clone common\VERSION but the sparse
  worktree tip is OK (or -ComposeOnly), still compose flat scripts and keep MSI VERSION; only
  full-skip robocopy when the tip is stale (FR #1018 older-clone rollback guard).
  FR #10553: when MSI/ARP matches InstallRoot VERSION and exceeds common\VERSION on the install
  work tree (Get-BobiverseRepoPath src\VERSION alias), treat the clone as MSI-aligned for the
  FR #1018 compare so tip compose is not blocked (flamingo 2.0.0 vs common 1.0.8).
  FR #8863: sync-skip-diverged (FR #7301) still overlays allowlisted runtime scripts
  (bob/scripts/bob_worker.py, bob/scripts/skill_dag_{mcp,index,bound}.py) plus flat scripts\ copies.
  That does not replace a frozen bob-worker.exe; the onefile still needs an MSI rebuild.
  FR #9136: Ensure-BobiverseSkillDagScripts + Write-BobiverseInstallSkillDagMcp so jeeves
  InstallRoot\scripts and .cursor\mcp.json do not borrow C:\ai\bob.
.PARAMETER ComposeOnly
  Skip fetch/ff; only recompose flat runtime files from the current work tree / clone (FR #269 operator hook).
.PARAMETER Product
  jeeves | bob | airc - selects default InstallRoot <ai root>\<product>.
.PARAMETER InstallRoot
  Product install tree to refresh (MSI layout without its own .git).
.PARAMETER Branch
  Remote branch to fast-forward (default main).
.OUTPUTS
  Exit 0 on success or soft-skip; exit 1 only when InstallRoot is missing/unusable.
#>
[CmdletBinding()]
param(
    [ValidateSet('jeeves', 'bob', 'airc')]
    [string]$Product = '',
    [string]$InstallRoot = '',
    [string]$Branch = 'main',
    [switch]$DryRun,
    [switch]$ComposeOnly,
    # FR #10023: allow flat scripts\ robocopy when frozen bob-ear.exe source_commit lags tip.
    [switch]$AllowFrozenEarScriptsCompose,
    # Test hook (FR #1565): pretend ARP DisplayVersion is this value (skip registry).
    [string]$ArpVersionOverride = ''
)

$ErrorActionPreference = 'Stop'

. (Join-Path $PSScriptRoot 'Bobiverse-Common.ps1')   # t780u: needed up front for the <drive>:\ai discovery; FR #6259 guard helper
$noUpdateReason = Get-BobiverseNoUpdateReason -InstallRoot $InstallRoot
if ($noUpdateReason) {
    Write-Host ("INFO sync-skip {0}" -f $noUpdateReason)
    exit 0
}
if (-not $InstallRoot) {
    if (-not $Product) { throw 'Sync-BobiverseFromRepo: pass -InstallRoot or -Product' }
    $InstallRoot = Get-BobiverseProductRoot -Product $Product   # t780u: discovered <drive>:\ai
}
$InstallRoot = [IO.Path]::GetFullPath($InstallRoot)
if (-not (Test-Path -LiteralPath $InstallRoot)) {
    Write-Host "WARN sync-skip missing install root $InstallRoot"
    exit 1
}

# FR #3289 defense-in-depth (airc only): default sync_from_repo=off via config\airc.json.
# BOBIVERSE_SYNC_FROM_REPO=0|1 overrides. Missing key / missing file -> off when -Product airc.
if ($Product -eq 'airc') {
    $syncOn = $false
    $capPath = Join-Path $InstallRoot 'config\airc.json'
    if (Test-Path -LiteralPath $capPath) {
        try {
            $cap = Get-Content -LiteralPath $capPath -Raw -Encoding utf8 | ConvertFrom-Json
            if ($null -ne $cap.PSObject.Properties['sync_from_repo']) {
                $syncOn = [bool]$cap.sync_from_repo
            }
        } catch { }
    }
    if ($env:BOBIVERSE_SYNC_FROM_REPO -eq '1') { $syncOn = $true }
    elseif ($env:BOBIVERSE_SYNC_FROM_REPO -eq '0') { $syncOn = $false }
    if (-not $syncOn) {
        Write-Host 'INFO sync-skip sync_from_repo=off (config) FR #3289'
        exit 0
    }
}

function Resolve-BobiverseClone {
    $clone = $env:BOBIVERSE_REPO
    if ($clone -and (Test-Path -LiteralPath (Join-Path $clone '.git'))) { return [IO.Path]::GetFullPath($clone) }
    # t780u: the clone lives under the discovered ai root; other fixed disks' \ai\bobiverse are tried after it.
    $cands = @((Join-Path (Get-BobiverseAiRoot) 'bobiverse'))
    if (-not $env:BOB_AI_ROOT) {   # an explicit BOB_AI_ROOT means THAT root only
        foreach ($d in @(Get-BobiverseFixedDisks)) { $cands += (Join-Path ($d.Root + 'ai') 'bobiverse') }
    }
    foreach ($c in @($cands | Select-Object -Unique)) {
        # #70: a box without a D: drive threw "Cannot find drive 'D'" on every start
        $drive = $c.Substring(0, 2)
        if (-not (Test-Path -LiteralPath ($drive + '\') -ErrorAction SilentlyContinue)) { continue }
        if (Test-Path -LiteralPath (Join-Path $c '.git') -ErrorAction SilentlyContinue) { return $c }
    }
    return $null
}

$git = Resolve-BobiverseGitExe
$pulled = $false
$clone = $null
$viaWorkTree = $false
$wtReason = ''

# FR #269: operator/UAT hook - recompose flat scripts from the current tree without service restart or fetch.
if ($ComposeOnly) {
    if (-not $Product) {
        $leaf = (Split-Path -Leaf $InstallRoot).ToLowerInvariant()
        if (@('bob', 'jeeves', 'airc') -contains $leaf) { $Product = $leaf }
    }
    $clone = $InstallRoot
    if (-not (Test-Path -LiteralPath (Join-Path $InstallRoot 'common\scripts')) -and
        -not (Test-Path -LiteralPath (Join-Path $InstallRoot 'scripts'))) {
        Write-Host "WARN compose-only missing scripts under $InstallRoot"
        exit 1
    }
    $viaWorkTree = Test-Path -LiteralPath (Join-Path $InstallRoot '.git')
    Write-Host "INFO compose-only install=$InstallRoot product=$Product"
}

if (-not $ComposeOnly) {
# t781u/t782u source precedence:
#   1. BOBIVERSE_REPO (explicit dev override): that clone is ff'd and copied into the install tree (legacy behaviour).
#   2. the INSTALL DIR ITSELF as a sparse git work tree (<product>\ + common\ only): bootstrapped on first run, ff-only after.
#   3. a shared clone <ai root>obiverse - only when the work tree cannot be used (git missing / offline on first start).
$explicitRepo = ($env:BOBIVERSE_REPO -and (Test-Path -LiteralPath (Join-Path $env:BOBIVERSE_REPO '.git')))
if (-not $Product) {
    $leaf = (Split-Path -Leaf $InstallRoot).ToLowerInvariant()
    if (@('bob', 'jeeves', 'airc') -contains $leaf) { $Product = $leaf }
}
if (-not $explicitRepo -and $Product) {
    $wt = Sync-BobiverseWorkTree -InstallRoot $InstallRoot -Product $Product -Branch $Branch -GitExe $git -DryRun:$DryRun
    foreach ($l in @($wt.Log)) { Write-Host $l }
    $wtReason = [string]$wt.Reason
    Write-Host ("INFO sync-worktree ok={0} pulled={1} branch={2}: {3}" -f $wt.Ok, $wt.Pulled, $wt.Branch, $wtReason)
    # FR #1074 / #2470: surface stale fetch/ff/behind so operators notice offer gates may lag main.
    if ($wtReason -match 'timed out|ff-only not possible|fetch failed|not main|detached HEAD|still behind|behind origin|dirty') {
        Write-Host ("ALERT sync-worktree-stale: {0}" -f $wtReason)
    }
    # FR #7117: refuse to hide dirty recycle scripts on the live worktree.
    if ($git -and (Test-Path -LiteralPath (Join-Path $InstallRoot '.git'))) {
        $recycleDirty = @()
        # FR #7745 / #7746: a missing sparse directory makes git warn on stderr.
        # Under Stop that warning aborts the sync. Skip an absent parent, and
        # keep only string porcelain from a zero exit.
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            foreach ($rel in @(
                    'bob/tray/tools/BobTrayRecycleSeat.ps1',
                    'common/scripts/recycleseat.py',
                    'common/scripts/gitclaim.py'
                )) {
                $relWin = $rel -replace '/', '\'
                $parent = Split-Path -Parent (Join-Path $InstallRoot $relWin)
                if (-not (Test-Path -LiteralPath $parent)) { continue }
                $st = & $git -C $InstallRoot status --porcelain -- $rel 2>&1
                $stText = (@($st) | Where-Object { $_ -is [string] }) -join "`n"
                if ($LASTEXITCODE -eq 0 -and "$stText".Trim()) { $recycleDirty += $rel }
            }
        } finally {
            $ErrorActionPreference = $prevEap
        }
        if ($recycleDirty.Count -gt 0) {
            $joined = ($recycleDirty -join ',')
            $wtReason = if ($wtReason) { "$wtReason recycle-scripts-dirty:$joined" } else { "recycle-scripts-dirty:$joined" }
            $env:BOB_SYNC_DIRTY_PATHS = $joined
            Write-Host ("ALERT sync-worktree-stale: recycle-scripts-dirty {0}" -f $joined)
        }
    }
    if ($wt.Ok -and (Test-Path -LiteralPath (Join-Path $InstallRoot "$Product\scripts"))) {
        $clone = $InstallRoot
        $pulled = [bool]$wt.Pulled
        $viaWorkTree = $true
    }
}
if (-not $clone -and $DryRun -and -not $explicitRepo) { Write-Host 'INFO sync-dry-run done'; exit 0 }
if (-not $clone) { $clone = Resolve-BobiverseClone }
if (-not $clone) {
    Write-Host 'INFO sync-skip no usable work tree and no bobiverse clone (set BOBIVERSE_REPO or clone to <ai root>\bobiverse); keeping the installed files'
    exit 2
}
if (-not $git -and -not $viaWorkTree) {
    Write-Host "INFO sync-skip git.exe missing; will still copy from clone=$clone"
}

if ($git -and -not $viaWorkTree) {
    Write-Host "INFO sync-fetch clone=$clone branch=$Branch"
    if (-not $DryRun) {
        # git writes progress to stderr; do not let native stderr abort under Stop.
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $fetchOut = & $git -C $clone fetch --prune origin 2>&1
            $fetchCode = $LASTEXITCODE
            foreach ($line in @($fetchOut)) { if ("$line".Trim()) { Write-Host "  $line" } }
            if ($fetchCode -ne 0) {
                Write-Host "WARN sync-fetch exit=$fetchCode (continuing with local clone tree)"
            } else {
                $head = (& $git -C $clone rev-parse --abbrev-ref HEAD 2>$null)
                if ($head -eq $Branch) {
                    $mergeOut = & $git -C $clone merge --ff-only "origin/$Branch" 2>&1
                    $mergeCode = $LASTEXITCODE
                    foreach ($line in @($mergeOut)) { if ("$line".Trim()) { Write-Host "  $line" } }
                    if ($mergeCode -eq 0) {
                        $pulled = $true
                        Write-Host "INFO sync-ff-only ok origin/$Branch"
                    } else {
                        Write-Host "WARN sync-ff-only failed (dirty or diverged); syncing current clone tree"
                    }
                } else {
                    Write-Host "WARN sync-skip-ff HEAD=$head (want $Branch); syncing current clone tree without checkout"
                }
            }
        } finally {
            $ErrorActionPreference = $prevEap
        }
    } else {
        Write-Host 'INFO sync-dry-run skip fetch/merge'
    }
}

}

# t773u: the clone may be a split repo (common\ jeeves\ bob\ airc\) or an older flat one; the INSTALL tree is always flat.
$verSrc = Get-BobiverseRepoPath -Root $clone -Rel 'src\VERSION'
if (-not (Test-Path -LiteralPath $verSrc)) { $verSrc = Join-Path $clone 'VERSION' }
$cloneVer = if (Test-Path -LiteralPath $verSrc) { (Get-Content -LiteralPath $verSrc -Raw).Trim() } else { '?' }
Write-Host "INFO sync-copy clone=$clone ver=$cloneVer -> $InstallRoot pulled=$pulled"

# FR #1018: do not robocopy an older clone over a newer MSI-installed VERSION (caused 0.1.21 -> 0.1.20 rollback).
# FR #1565: when ARP DisplayVersion is present, heal InstallRoot\VERSION to ARP and never let a newer
# clone VERSION (e.g. git 0.1.22) clobber the MSI-stamped file (ARP 0.1.21).
$installVerFile = Join-Path $InstallRoot 'VERSION'
$installVerText = if (Test-Path -LiteralPath $installVerFile) { (Get-Content -LiteralPath $installVerFile -Raw).Trim() } else { '' }
function ConvertTo-BobiverseVersion([string]$Text) {
    if ($Text -match '(\d+)\.(\d+)\.(\d+)') { return [version]"$($Matches[1]).$($Matches[2]).$($Matches[3])" }
    return $null
}
function Get-BobiverseArpDisplayVersion([string]$ProductName) {
    # Match Update-BobiverseService Get-BobiverseArpProduct spelling; compare case-insensitive
    # so "Bobiverse airc" / "bobiverse airc" both hit (MRB #1577).
    $want = "bobiverse $($ProductName.Trim().ToLowerInvariant())"
    foreach ($root in @(
            'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
            'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
        )) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        foreach ($k in @(Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue)) {
            try {
                $p = Get-ItemProperty -LiteralPath $k.PSPath -ErrorAction Stop
                $dn = [string]$p.DisplayName
                if (-not $dn) { continue }
                if ($dn.Trim().ToLowerInvariant() -ne $want) { continue }
                $dv = [string]$p.DisplayVersion
                if ($dv) { return $dv.Trim() }
            } catch { }
        }
    }
    return ''
}
# Test hook: -ArpVersionOverride none|- means "no ARP row" (skip live registry).
# FR #5479: unit fixtures that assert InstallRoot\VERSION must pass this hook, else a
# machine-global Bobiverse ARP DisplayVersion heals the tmp tree before the FR #1018 skip.
$arpOverride = if ($ArpVersionOverride) { $ArpVersionOverride.Trim() } else { '' }
$arpVerText = if ($arpOverride -in @('none', '-', 'null')) {
    ''
} elseif ($arpOverride) {
    $arpOverride
} else {
    Get-BobiverseArpDisplayVersion -ProductName $Product
}
$arpVer = ConvertTo-BobiverseVersion $arpVerText
if ($arpVer) {
    $curFile = ConvertTo-BobiverseVersion $installVerText
    if (-not $curFile -or $curFile -ne $arpVer) {
        Set-Content -LiteralPath $installVerFile -Value ($arpVer.ToString() + [Environment]::NewLine) -Encoding ascii
        Write-Host ("INFO sync-heal-version-from-arp was={0} arp={1} (FR #1565)" -f $(if ($installVerText) { $installVerText } else { 'missing' }), $arpVer.ToString())
        $installVerText = $arpVer.ToString()
    }
}
$installVer = ConvertTo-BobiverseVersion $installVerText
$cloneVerObj = ConvertTo-BobiverseVersion $cloneVer
$msiAlignedSkipVersionCopy = $false
# FR #10553: common\VERSION is the pack stamp; MSI ProductVersion on the install work tree can
# legitimately exceed it while git tip scripts are current (no stale clone rollback).
if ($installVer -and $cloneVerObj -and $installVer -gt $cloneVerObj -and $arpVer -and $installVer -eq $arpVer) {
    if (Test-BobiverseSamePath $InstallRoot $clone) {
        Write-Host ("INFO sync-clone-version-msi-aligned common={0} effective={1} (FR #10553)" -f $cloneVer, $installVer.ToString())
        $cloneVer = $installVer.ToString()
        $cloneVerObj = $installVer
        $msiAlignedSkipVersionCopy = $true
    }
}
# Remember ARP so the final VERSION copy can refuse a newer clone stamp.
$script:BobiverseArpVersion = $arpVer
$script:BobiverseSkipVersionCopyFromClone = [bool]$msiAlignedSkipVersionCopy
# FR #1018: do not robocopy an older/stale clone over a newer MSI tree.
# FR #7167: MSI DisplayVersion can legitimately exceed common\VERSION (redqueen 2.0.0 vs 1.0.8)
# while the sparse worktree is already on origin tip --- full-skip then starves flat scripts\.
# Keep MSI VERSION as truth; compose only when tip is OK (or ComposeOnly operator hook).
if ($installVer -and $cloneVerObj -and $installVer -gt $cloneVerObj) {
    $script:BobiverseSkipVersionCopyFromClone = $true
    $tipOkForNewerInstallCompose = $false
    if ($ComposeOnly) {
        $tipOkForNewerInstallCompose = $true
    } elseif ($viaWorkTree) {
        $cleanAgentFetchedOnly = (
            $wtReason -match 'fetched only, work tree untouched' -and
            $wtReason -notmatch '\bdirty\b'
        )
        $staleTip = (
            $wtReason -match '\bdirty\b|recycle-scripts-dirty|ff-only not possible|still behind|behind origin|fetch failed|timed out|not main|detached HEAD'
        )
        if (-not $staleTip) {
            $tipOkForNewerInstallCompose = (
                $wtReason -eq 'already up to date' -or
                $wtReason -match '^fast-forwarded' -or
                $wtReason -match '^bootstrapped' -or
                $wtReason -match '^healed unborn' -or
                $cleanAgentFetchedOnly -or
                [bool]$pulled
            )
        }
    }
    if (-not $tipOkForNewerInstallCompose) {
        Write-Host "WARN sync-skip-newer-install install=$($installVer.ToString()) clone=$($cloneVerObj.ToString()) - refusing to overwrite MSI tree with older clone"
        exit 0
    }
    Write-Host ("WARN sync-newer-install-compose-tip-ok install={0} clone={1} - composing tip; keeping MSI VERSION (FR #7167)" -f $installVer.ToString(), $cloneVerObj.ToString())
}
if ($arpVer -and $cloneVerObj -and $arpVer -ne $cloneVerObj) {
    $script:BobiverseSkipVersionCopyFromClone = $true
    Write-Host ("WARN sync-skip-arp-version ARP={0} clone={1} - MSI VERSION is source of truth (FR #1565)" -f $arpVer.ToString(), $cloneVerObj.ToString())
}

if ($DryRun) {
    Write-Host 'INFO sync-dry-run done'
    exit 0
}

# FR #2982: when the install dir is its own sparse work tree and ff/fetch left it
# dirty or blocked, robocopy would re-lay that stale checkout over the MSI
# heat payload (scripts/tools/skills/worker). VERSION equality alone does not
# protect this (common\VERSION may be stamped to the MSI version - FR #2948 class).
# FR #3622: a *clean* off-main agent branch ("fetched only, work tree untouched"
# without "; dirty") is tip-ok - compose that branch into flat scripts (FR 020).
# Only skip when dirty, ff-only not possible, fetch failed / timed out, or still behind.
# ComposeOnly is an operator hook after a manual ff - still compose.
# Tip updater overlay (FR #2581) still runs so Update-BobiverseService soft-fail lands.
$skipStaleCompose = $false
if ($viaWorkTree -and -not $ComposeOnly) {
    $cleanAgentFetchedOnly = (
        $wtReason -match 'fetched only, work tree untouched' -and
        $wtReason -notmatch '\bdirty\b'
    )
    $tipOk = (
        $wtReason -eq 'already up to date' -or
        $wtReason -match '^fast-forwarded' -or
        $wtReason -match '^bootstrapped' -or
        $wtReason -match '^healed unborn' -or
        $cleanAgentFetchedOnly
    )
    if (-not $tipOk -and -not $pulled) {
        $skipStaleCompose = $true
        Write-Host ("ALERT sync-skip-stale-worktree: {0} - keeping installed (MSI) flat files; tip updater overlay still runs (FR #2982)" -f $wtReason)
    }
}

# FR #10023 / #10591: tip flat scripts\ beside a stale frozen bob-ear.exe can exit-2 loop.
$skipFrozenEarScripts = $false
if ($Product -eq 'bob' -and -not $AllowFrozenEarScriptsCompose -and -not $skipStaleCompose) {
    $gatePy = Join-Path $PSScriptRoot 'sync_frozen_ear_compose_gate.py'
    if (Test-Path -LiteralPath $gatePy) {
        try {
            $gatePyExe = $null
            try { $gatePyExe = Resolve-BobiversePython -InstallRoot $InstallRoot -AllowMissing } catch { }
            $frozenEar = Join-Path $InstallRoot 'scripts\bob-ear.exe'
            if (-not $gatePyExe) {
                if (Test-Path -LiteralPath $frozenEar) {
                    $skipFrozenEarScripts = $true
                    Write-Host 'WARN sync-skip-frozen-ear-scripts gate python missing (Resolve-BobiversePython) - keeping installed scripts\ (FR #10591)'
                } else {
                    Write-Host 'WARN sync-frozen-ear-gate skipped: python missing (FR #10591)'
                }
            } else {
                $gateJson = & $gatePyExe $gatePy --install $InstallRoot --clone $clone 2>&1 | Out-String
                $gateJson = $gateJson.Trim()
                if ($gateJson.StartsWith('{')) {
                    $gate = $gateJson | ConvertFrom-Json
                    if ($gate.blocked) {
                        $skipFrozenEarScripts = $true
                        $line = [string]$gate.line
                        if ($line) { Write-Host ("WARN {0}" -f $line) }
                        else { Write-Host 'WARN sync-skip-frozen-ear-scripts ear lags tip - rebuild bob-ear.exe first (FR #10023)' }
                    }
                } elseif (Test-Path -LiteralPath $frozenEar) {
                    $skipFrozenEarScripts = $true
                    Write-Host 'WARN sync-skip-frozen-ear-scripts gate invalid output - keeping installed scripts\ (FR #10591)'
                }
            }
        } catch {
            Write-Host ("WARN sync-frozen-ear-gate failed: {0}" -f $_.Exception.Message)
            if (Test-Path -LiteralPath (Join-Path $InstallRoot 'scripts\bob-ear.exe')) {
                $skipFrozenEarScripts = $true
                Write-Host 'WARN sync-skip-frozen-ear-scripts gate error - keeping installed scripts\ (FR #10591)'
            }
        }
    }
}

$bobEarComposeRefused = $null
if ($Product -eq 'bob') {
    $bobEarComposeRefused = Get-BobiverseBobEarInstallRefused -InstallRoot $InstallRoot
}

if (-not $skipStaleCompose) {
foreach ($d in @('scripts', 'third_party')) {
    if ($d -eq 'scripts' -and $skipFrozenEarScripts) {
        Write-Host 'INFO sync-skip-frozen-ear-scripts keeping installed scripts\ (skills/common/docs overlays may still run)'
        continue
    }
    $t = Join-Path $InstallRoot $d
    foreach ($s in @(Get-BobiverseRepoDirs -Root $clone -Sub $d)) {
        # FR #269: never /XO on scripts - git checkout mtimes are often older than the flat copy from a
        # previous compose, so /XO left scripts\gitclaim.py stale after ff-only.
        if ($d -eq 'scripts') {
            $roboArgs = @($s, $t, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/nc', '/ns', '/np')
            # FR #10671: seats-off / pin markers must not lose operator bob-ear.exe on compose (class of flamingo 65AEF).
            if ($bobEarComposeRefused) {
                $roboArgs += '/XF', 'bob-ear.exe', 'provenance.txt'
                Write-Host ("INFO sync-skip-bob-ear-compose reason={0} (FR #10671)" -f $bobEarComposeRefused)
            }
        } else {
            $roboArgs = @($s, $t, '/E', '/XO', '/NFL', '/NDL', '/NJH', '/NJS', '/nc', '/ns', '/np')
        }
        & robocopy.exe @roboArgs | Out-Null
        $rc = $LASTEXITCODE
        # robocopy 0-7 = success family
        if ($rc -ge 8) {
            Write-Host "WARN sync-robocopy $d exit=$rc"
        } else {
            Write-Host ("INFO sync-robocopy {0} ok{1}" -f $d, $(if ($d -eq 'scripts') { ' (forced, no /XO)' } else { '' }))
        }
    }
}
} # end -not $skipStaleCompose (scripts/third_party)

# FR #11099: compose can refresh bobreport.py without provenance.txt (robocopy /XF); align runtime keys.
if (
    $Product -eq 'bob' -and
    -not $DryRun -and
    -not $skipStaleCompose -and
    -not $skipFrozenEarScripts
) {
    try {
        $py = $env:BOBIVERSE_PYTHON
        if (-not $py) {
            $cmd = Get-Command python.exe -ErrorAction SilentlyContinue
            if ($cmd) { $py = $cmd.Source }
        }
        $provPy = Join-Path $clone 'common\scripts\ear_runtime_provenance.py'
        if (-not (Test-Path -LiteralPath $provPy -PathType Leaf)) {
            $provPy = Join-Path $InstallRoot 'common\scripts\ear_runtime_provenance.py'
        }
        $scriptsFlat = Join-Path $InstallRoot 'scripts'
        if ($py -and (Test-Path -LiteralPath $provPy -PathType Leaf) -and (Test-Path -LiteralPath $scriptsFlat)) {
            $out = & $py $provPy --scripts $scriptsFlat 2>&1 | Out-String
            $line = ($out -split "`n" | Where-Object { $_ -match 'ear_runtime_provenance:' } | Select-Object -First 1)
            if ($line) { Write-Host ("INFO {0}" -f $line.Trim()) }
        }
    } catch {
        Write-Host ("WARN ear-runtime-provenance-sync: {0}" -f $_.Exception.Message)
    }
}

# FR #7455: compose jeeves/www -> InstallRoot\www so Install-BobWebhooks.ps1 finds ..\www\irc-ntsa from scripts\.
if (-not $skipStaleCompose) {
    $wwwTracked = Join-Path $clone 'jeeves\www'
    if (Test-Path -LiteralPath $wwwTracked) {
        $wwwDest = Join-Path $InstallRoot 'www'
        $null = New-Item -ItemType Directory -Force -Path $wwwDest
        $roboWww = @($wwwTracked, $wwwDest, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/nc', '/ns', '/np')
        & robocopy.exe @roboWww | Out-Null
        $rcWww = $LASTEXITCODE
        if ($rcWww -ge 8) {
            Write-Host "WARN sync-robocopy www exit=$rcWww"
        } else {
            Write-Host 'INFO sync-robocopy www ok (jeeves\www -> www; FR #7455)'
        }
    }
}

# FR #2581: when ff is blocked by dirty hotpatches, the robocopy above still
# copies a stale Update-BobiverseService.ps1. Overlay origin/<Branch> tip so
# #2563 soft-fail / ForceCheck escape reaches flat scripts\ without a clean ff.
# FR #2982: still run this overlay when skipStaleCompose (MSI flat files kept).
# FR #4297: same tip overlay for Invoke-BobiverseHarvest.ps1 + Report-BobiverseIntakeIssue.ps1
# (ExistingPrUrl / intake fixes must reach flat scripts\ without a clean ff).
# FR #4606: also tip-heal gitclaim.py (MRB exact-seat / no dead-author inherit).
if (-not $DryRun -and $git -and (Test-Path -LiteralPath (Join-Path $InstallRoot '.git'))) {
    try {
        $upd = Sync-BobiverseUpdaterFromOrigin -InstallRoot $InstallRoot -Branch $Branch -GitExe $git
        if ($upd.Ok) {
            Write-Host ("INFO sync-updater-from-tip ok bytes={0}: {1}" -f $upd.Bytes, $upd.Reason)
        } else {
            Write-Host ("WARN sync-updater-from-tip skipped: {0}" -f $upd.Reason)
        }
    } catch {
        Write-Host ("WARN sync-updater-from-tip error: {0}" -f $_.Exception.Message)
    }
    try {
        $hv = Sync-BobiverseHarvestScriptsFromOrigin -InstallRoot $InstallRoot -Branch $Branch -GitExe $git
        if ($hv.Ok) {
            Write-Host ("INFO sync-harvest-from-tip ok bytes={0}: {1}" -f $hv.Bytes, $hv.Reason)
        } else {
            Write-Host ("WARN sync-harvest-from-tip skipped: {0}" -f $hv.Reason)
        }
    } catch {
        Write-Host ("WARN sync-harvest-from-tip error: {0}" -f $_.Exception.Message)
    }
    # FR #7238: overlay origin .grok/skills even when ff is blocked / compose skipped.
    try {
        $py = $env:BOBIVERSE_PYTHON
        if (-not $py) { $cmd = Get-Command python -ErrorAction SilentlyContinue; if ($cmd) { $py = $cmd.Source } }
        $scriptsDir = Join-Path $InstallRoot 'common\scripts'
        if (-not (Test-Path -LiteralPath (Join-Path $scriptsDir 'sync_install_skills.py'))) {
            $scriptsDir = Join-Path $clone 'common\scripts'
        }
        if ($py -and (Test-Path -LiteralPath (Join-Path $scriptsDir 'sync_install_skills.py'))) {
            $env:BOB_INSTALL_ROOT = $InstallRoot
            $env:PYTHONPATH = $scriptsDir
            $out = & $py -c "import os,json,sync_install_skills as s; print(json.dumps(s.sync_install_skills_from_origin(os.environ['BOB_INSTALL_ROOT'], job_busy=False)))" 2>&1 | Out-String
            Write-Host ("INFO sync-skills-from-tip {0}" -f $out.Trim())
        }
    } catch {
        Write-Host ("WARN sync-skills-from-tip error: {0}" -f $_.Exception.Message)
    }
    # FR #4606: tip-heal gitclaim.py (MRB exact-seat; no dead-author inherit) for compose path.
    try {
        $gc = Sync-BobiverseGitclaimFromOrigin -InstallRoot $InstallRoot -Branch $Branch -GitExe $git
        if ($gc.Ok) {
            Write-Host ("INFO sync-gitclaim-from-tip ok bytes={0}: {1}" -f $gc.Bytes, $gc.Reason)
        } else {
            Write-Host ("WARN sync-gitclaim-from-tip skipped: {0}" -f $gc.Reason)
        }
    } catch {
        Write-Host ("WARN sync-gitclaim-from-tip error: {0}" -f $_.Exception.Message)
    }
    # FR #8863: allowlisted runtime scripts (bob_worker.py, skill_dag_mcp.py) even when
    # ff is blocked or MSI VERSION is newer than the clone. Does not replace bob-worker.exe.
    try {
        $tf = Sync-BobiverseAllowlistedTipFiles -InstallRoot $InstallRoot -Branch $Branch -GitExe $git
        if ($tf.Ok) {
            Write-Host ("INFO sync-tip-file ok bytes={0}: {1}" -f $tf.Bytes, $tf.Reason)
        } else {
            Write-Host ("WARN sync-tip-file skipped: {0}" -f $tf.Reason)
        }
    } catch {
        Write-Host ("WARN sync-tip-file error: {0}" -f $_.Exception.Message)
    }
    # FR #7161: tip-heal recycleseat.py when compose is skipped (e.g. MSI VERSION newer than
    # clone stamp) so live flat scripts\ still get SYSTEM/dirty-recycle gates without a full ff compose.
    try {
        $rs = Sync-BobiverseScriptTipFromOrigin -InstallRoot $InstallRoot -Branch $Branch -GitExe $git `
            -RelPath 'common/scripts/recycleseat.py' `
            -ContentMustMatch 'dirty_recycle_script|FR #7117'
        if ($rs.Ok) {
            Write-Host ("INFO sync-recycleseat-from-tip ok bytes={0}: {1}" -f $rs.Bytes, $rs.Reason)
        } else {
            Write-Host ("WARN sync-recycleseat-from-tip skipped: {0}" -f $rs.Reason)
        }
    } catch {
        Write-Host ("WARN sync-recycleseat-from-tip error: {0}" -f $_.Exception.Message)
    }
    # FR #4783: refuse to leave composed scripts\ with lf=0 .ps1 (collapsed hotpatch).
    try {
        $nl = Assert-BobiverseScriptsHaveNewlines -InstallRoot $InstallRoot
        if (-not $nl.Ok) {
            Write-Host ("ALERT sync-newline-gate FAIL: {0}" -f $nl.Reason)
            throw ("FR #4783 newline gate: " + $nl.Reason)
        } else {
            Write-Host ("INFO sync-newline-gate ok: {0}" -f $nl.Reason)
        }
    } catch {
        if ("$($_.Exception.Message)" -match 'FR #4783 newline gate') { throw }
        Write-Host ("WARN sync-newline-gate error: {0}" -f $_.Exception.Message)
        throw
    }
}

if (-not $skipStaleCompose) {
# t784u: runtime dirs the stage/MSI lays out under another name than the repo uses (the tray runs from tools\ src\ assets\, not
# from third_party\bob-tray; jeeves tools\). Without this a work-tree ff would update third_party\ but not what actually runs.
$mirror = @()
if ($Product -eq 'bob') {
    $mirror += @(
        @{ Rel = 'third_party\bob-tray\tools'; Dst = 'tools'; Xf = @() },
        @{ Rel = 'third_party\bob-tray\assets'; Dst = 'assets'; Xf = @() },
        @{ Rel = 'third_party\bob-tray\dialogs'; Dst = 'dialogs'; Xf = @() },
        @{ Rel = 'third_party\bob-tray\src'; Dst = 'src'; Xf = @('VERSION') },
        @{ Rel = 'third_party\Watch-AgentHealth'; Dst = 'Watch-AgentHealth'; Xf = @() })
}
if ($Product -eq 'jeeves') { $mirror += @{ Rel = 'tools'; Dst = 'tools'; Xf = @() } }
foreach ($m in $mirror) {
    $from = Get-BobiverseRepoPath -Root $clone -Rel $m.Rel
    # FR #9035: copy bob\tray\src over a drifted third_party\bob-tray\src before the install mirror.
    if ($Product -eq 'bob' -and $m.Rel -eq 'third_party\bob-tray\src') {
        $traySync = Sync-BobiverseTraySrcFromCanonical -CloneRoot $clone
        if ($traySync.Source -and (Test-Path -LiteralPath $traySync.Source -PathType Container)) {
            $from = $traySync.Source
        }
    }
    if (-not (Test-Path -LiteralPath $from -PathType Container)) { continue }
    # FR #6154 / FR #269: never /XO on *bob* tray tools\ only - git mtimes are often older than a
    # pre-#6120 flat Get-BobAgentFuel.ps1, so /XO left OpenCode fuel helpers stale after ff.
    # Jeeves tools\ keep /XO (CodeRabbit / MRB #6162): do not force-overwrite newer install tools
    # from an older external clone.
    # FR #9035: src also skips /XO so a newer stripped install Invoke-BobFleet.ps1 cannot win.
    $dst = Join-Path $InstallRoot $m.Dst
    if ($Product -eq 'bob' -and $m.Dst -eq 'tools') {
        $roboArgs = @($from, $dst, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/nc', '/ns', '/np')
        $xoNote = ' (tools-no-xo FR #6154)'
    } elseif ($Product -eq 'bob' -and $m.Dst -eq 'src') {
        $roboArgs = @($from, $dst, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/nc', '/ns', '/np')
        $xoNote = ' (src-no-xo FR #9035)'
    } else {
        $roboArgs = @($from, $dst, '/E', '/XO', '/NFL', '/NDL', '/NJH', '/NJS', '/nc', '/ns', '/np')
        $xoNote = ''
    }
    if ($m.Xf.Count) { $roboArgs += @('/XF') + $m.Xf }
    & robocopy.exe @roboArgs | Out-Null
    if ($LASTEXITCODE -ge 8) { Write-Host ("WARN sync-robocopy {0} exit={1}" -f $m.Dst, $LASTEXITCODE) } else { Write-Host ("INFO sync-robocopy {0} ok{1}" -f $m.Dst, $xoNote) }
    # FR #9035: Parser::ParseFile plus nameless param([string]) refuses the src promote.
    if ($Product -eq 'bob' -and $m.Dst -eq 'src') {
        $fleetGate = Assert-BobiverseInvokeBobFleetParses -InstallRoot $InstallRoot
        if (-not $fleetGate.Ok) {
            Write-Host ("ALERT sync-fleet-parse-gate FAIL: {0}" -f $fleetGate.Reason)
            throw ("FR #9035 fleet parse gate: " + $fleetGate.Reason)
        }
        Write-Host ("INFO sync-fleet-parse-gate ok: {0}" -f $fleetGate.Reason)
    }
}
# FR #8860: tools\monitor on a composed install (including drive-root J:\) stayed
# stale after #8585 because jeeves tools\ robocopy keeps /XO (MRB #6162) and git
# mtimes are older than the flat copy. Force-copy monitor scripts from tip.
# The rest of tools\ stays /XO.
# FR #9100: skip when source == destination (repo-tree install / flat compose).
if ($Product -eq 'jeeves') {
    $monFrom = Get-BobiverseRepoPath -Root $clone -Rel 'tools\monitor'
    $monDst = Join-Path $InstallRoot 'tools\monitor'
    if (Test-Path -LiteralPath $monFrom -PathType Container) {
        $monFromFull = [string](Resolve-Path -LiteralPath $monFrom).Path
        $monDstFull = $monDst
        if (Test-Path -LiteralPath $monDst -PathType Container) {
            $monDstFull = [string](Resolve-Path -LiteralPath $monDst).Path
        }
        if ([string]::Equals($monFromFull, $monDstFull, [System.StringComparison]::OrdinalIgnoreCase)) {
            Write-Host 'INFO sync-monitor-force: skipped (source == destination)'
        } else {
            New-Item -ItemType Directory -Force -Path $monDst | Out-Null
            $nMon = 0
            foreach ($mf in @(Get-ChildItem -LiteralPath $monFrom -File)) {
                Copy-Item -LiteralPath $mf.FullName -Destination (Join-Path $monDst $mf.Name) -Force
                $nMon++
            }
            Write-Host ("INFO sync-monitor-force FR #8860 files={0}" -f $nMon)
        }
    }
    # FR #9435: force-copy Invoke-JeevesMonitorCheck.ps1 so Sync timeout/skip lands on
    # drive-root J:\scripts (class of #9350 reopen: monitor force ran, wrapper stayed in-process).
    $invFrom = Get-BobiverseRepoPath -Root $clone -Rel 'scripts\Invoke-JeevesMonitorCheck.ps1'
    if (-not (Test-Path -LiteralPath $invFrom)) {
        $invFrom = Get-BobiverseRepoPath -Root $clone -Rel 'jeeves\scripts\Invoke-JeevesMonitorCheck.ps1'
    }
    $invDst = Join-Path $InstallRoot 'scripts\Invoke-JeevesMonitorCheck.ps1'
    if (Test-Path -LiteralPath $invFrom) {
        $invFromFull = [string](Resolve-Path -LiteralPath $invFrom).Path
        $invDstFull = $invDst
        if (Test-Path -LiteralPath $invDst) {
            $invDstFull = [string](Resolve-Path -LiteralPath $invDst).Path
        }
        if (-not [string]::Equals($invFromFull, $invDstFull, [System.StringComparison]::OrdinalIgnoreCase)) {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $invDst) | Out-Null
            Copy-Item -LiteralPath $invFrom -Destination $invDst -Force
            Write-Host 'INFO sync-invoke-monitor-check-force FR #9435'
        }
    }
}

# t828u: compile the Acknowledge/Status dialog exes into <install>\tools when missing or older than their sources (csc.exe is in-box on Windows;
# a running dialog is replaced by rename). Failure only warns: the tray then uses its PowerShell dialogs.
if ($Product -eq 'bob') {
    try {
        $dlgDir = Join-Path $InstallRoot 'dialogs'
        $dlgNewest = $null
        if (Test-Path -LiteralPath $dlgDir) { $dlgNewest = (Get-ChildItem -LiteralPath $dlgDir -File | Measure-Object LastWriteTimeUtc -Maximum).Maximum }
        $needBuild = $false
        foreach ($x in 'bob-about.exe', 'bob-status.exe', 'bob-tray.exe') {
            $xp = Join-Path $InstallRoot ('tools\' + $x)
            if (-not (Test-Path -LiteralPath $xp)) { $needBuild = $true }
            elseif ($dlgNewest -and (Get-Item -LiteralPath $xp).LastWriteTimeUtc -lt $dlgNewest) { $needBuild = $true }
        }
        $bd = Join-Path $InstallRoot 'scripts\Build-BobDialogs.ps1'
        if ($needBuild -and $dlgNewest -and (Test-Path -LiteralPath $bd)) {
            $syncSha = ''
            try { $syncSha = [string](& git -C $clone rev-parse HEAD 2>$null | Select-Object -First 1) } catch { }
            if (-not $syncSha) { try { $syncSha = [string](& git -C $InstallRoot rev-parse HEAD 2>$null | Select-Object -First 1) } catch { } }
            if ($syncSha) {
                [void](& $bd -RepoRoot $InstallRoot -OutDir (Join-Path $InstallRoot 'tools') -SourceDir $dlgDir -SourceCommit $syncSha.Trim())
            } else {
                [void](& $bd -RepoRoot $InstallRoot -OutDir (Join-Path $InstallRoot 'tools') -SourceDir $dlgDir)
            }
            Write-Host 'INFO sync compiled bob-about.exe + bob-status.exe + bob-tray.exe'
            # FR #9199: intentional clickfalse/clicktrue park => remove live bob-tray.exe (Watch-only).
            $trayExeRemovedForPark = $false
            try {
                $lifeSync = Join-Path $InstallRoot 'tools\BobTrayLifecycle.ps1'
                if (Test-Path -LiteralPath $lifeSync) {
                    . $lifeSync
                    if (Get-Command Remove-BobTrayLiveExeWhileParked -ErrorAction SilentlyContinue) {
                        $parked = Remove-BobTrayLiveExeWhileParked -Root $InstallRoot
                        if ($parked.Parked -and $parked.Removed) {
                            $trayExeRemovedForPark = $true
                            Write-Host 'INFO sync FR #9199 removed live bob-tray.exe (intentional park present; Watch-only)'
                        }
                    }
                }
            } catch { Write-Host ("WARN sync FR #9199 park re-check: {0}" -f $_.Exception.Message) }
            # FR #12017: a long-lived bob-tray.exe keeps the in-process SilentProcessReaper from before
            # recompile; ForceNew loads bob-tray.exe with Start-Bob exempt (#11987) without recycling seats.
            if (-not $trayExeRemovedForPark) {
                try {
                    $trayBin = Join-Path $InstallRoot 'tools\bob-tray.exe'
                    $fleetStart = Join-Path $InstallRoot 'tools\Start-BobFleetTray.ps1'
                    if ((Test-Path -LiteralPath $trayBin) -and (Test-Path -LiteralPath $fleetStart)) {
                        & $fleetStart -RepoRoot $InstallRoot -ForceNew -SkipTidy -SkipServiceRestart
                        Write-Host 'INFO sync FR #12017 tray ForceNew after dialog recompile (silent-process-watchdog)'
                    }
                } catch { Write-Host ("WARN sync FR #12017 tray restart: {0}" -f $_.Exception.Message) }
            }
        }
    } catch { Write-Host ("WARN sync dialogs not compiled: {0}" -f $_.Exception.Message) }
    # FR #9199: robocopy/stage may drop bob-tray.exe beside clickfalse-park even when compile skipped.
    try {
        $lifeSync2 = Join-Path $InstallRoot 'tools\BobTrayLifecycle.ps1'
        if (($Product -eq 'bob') -and (Test-Path -LiteralPath $lifeSync2)) {
            . $lifeSync2
            if (Get-Command Remove-BobTrayLiveExeWhileParked -ErrorAction SilentlyContinue) {
                $parked2 = Remove-BobTrayLiveExeWhileParked -Root $InstallRoot
                if ($parked2.Parked -and $parked2.Removed) {
                    Write-Host 'INFO sync FR #9199 removed live bob-tray.exe after tools refresh (intentional park)'
                }
            }
        }
    } catch { }
    # FR #12057: live tray can keep a pre-exempt SilentProcessReaper while tools\bob-tray.exe on disk
    # already has Start-Bob exempt (#11987). FR #12017 ForceNew only follows a compile in this sync.
    try {
        $trayBin57 = Join-Path $InstallRoot 'tools\bob-tray.exe'
        $fleetStart57 = Join-Path $InstallRoot 'tools\Start-BobFleetTray.ps1'
        $life57 = Join-Path $InstallRoot 'tools\BobTrayLifecycle.ps1'
        if ((Test-Path -LiteralPath $trayBin57) -and (Test-Path -LiteralPath $fleetStart57) -and (Test-Path -LiteralPath $life57)) {
            . $life57
            $skipReload57 = $false
            if (Get-Command Test-BobTrayIntentionalExeParkPresent -ErrorAction SilentlyContinue) {
                if (Test-BobTrayIntentionalExeParkPresent -Root $InstallRoot) { $skipReload57 = $true }
            }
            if (-not $skipReload57 -and (Get-Command Get-BobTrayPriorProcessHits -ErrorAction SilentlyContinue)) {
                $watchdogStampUtc57 = (Get-Item -LiteralPath $trayBin57).LastWriteTimeUtc
                # FR #12062: Start-Bob heartbeat/exempt landed via script hotpatch while bob-tray.exe
                # mtime was unchanged; a pre-reload tray can still reap the NSSM wrapper (pid class #12057).
                $startBob57 = Join-Path $InstallRoot 'scripts\Start-Bob.ps1'
                if (Test-Path -LiteralPath $startBob57) {
                    $sbUtc57 = (Get-Item -LiteralPath $startBob57).LastWriteTimeUtc
                    if ($sbUtc57 -gt $watchdogStampUtc57) { $watchdogStampUtc57 = $sbUtc57 }
                }
                $hits57 = @(Get-BobTrayPriorProcessHits -InstallRoot $InstallRoot)
                $staleTray57 = $false
                foreach ($hit57 in $hits57) {
                    $tpid57 = 0
                    try { $tpid57 = [int]$hit57.ProcessId } catch { continue }
                    if ($tpid57 -le 4) { continue }
                    try {
                        $born57 = (Get-Process -Id $tpid57 -ErrorAction Stop).StartTime.ToUniversalTime()
                        if ($born57 -lt $watchdogStampUtc57) {
                            $staleTray57 = $true
                            break
                        }
                    } catch { }
                }
                if ($staleTray57) {
                    & $fleetStart57 -RepoRoot $InstallRoot -ForceNew -SkipTidy -SkipServiceRestart
                    Write-Host 'INFO sync FR #12057 / #12062 tray ForceNew (on-disk watchdog stamp newer than live tray)'
                }
            }
        }
    } catch { Write-Host ("WARN sync FR #12057 tray reload: {0}" -f $_.Exception.Message) }
    # FR #12061: Start-Bob heartbeat / python watchdog pins can land without bob-tray.exe recompile.
    # A long-lived tray then keeps a pre-exempt SilentProcessReaper and still reaps NSSM Start-Bob (#12057 class).
    try {
        if ($Product -eq 'bob' -and $pulled -and $git -and $clone) {
            $trayBin61 = Join-Path $InstallRoot 'tools\bob-tray.exe'
            $fleetStart61 = Join-Path $InstallRoot 'tools\Start-BobFleetTray.ps1'
            $life61 = Join-Path $InstallRoot 'tools\BobTrayLifecycle.ps1'
            if ((Test-Path -LiteralPath $trayBin61) -and (Test-Path -LiteralPath $fleetStart61) -and (Test-Path -LiteralPath $life61)) {
                . $life61
                $skipReload61 = $false
                if (Get-Command Test-BobTrayIntentionalExeParkPresent -ErrorAction SilentlyContinue) {
                    if (Test-BobTrayIntentionalExeParkPresent -Root $InstallRoot) { $skipReload61 = $true }
                }
                if (-not $skipReload61) {
                    $prevHead61 = ''
                    $head61 = ''
                    try { $prevHead61 = [string](& $git -C $clone rev-parse ORIG_HEAD 2>$null | Select-Object -First 1).Trim() } catch { }
                    try { $head61 = [string](& $git -C $clone rev-parse HEAD 2>$null | Select-Object -First 1).Trim() } catch { }
                    if ($prevHead61 -match '^[0-9a-fA-F]{7,40}$' -and $head61 -match '^[0-9a-fA-F]{7,40}$' -and $prevHead61 -ne $head61) {
                        $prevEap61 = $ErrorActionPreference
                        $ErrorActionPreference = 'Continue'
                        try {
                            $diffOut61 = & $git -C $clone diff --name-only "$prevHead61" "$head61" 2>&1
                            $names61 = @($diffOut61 | Where-Object { $_ -is [string] -and "$_".Trim() })
                            $rx61 = '(?i)(^bob[\\/]scripts[\\/]start-bob\.ps1$|^common[\\/]scripts[\\/]silent_process_watchdog\.py$|^bob[\\/]tray[\\/]dialogs[\\/]silentprocessreaper\.cs$)'
                            $touched61 = @($names61 | Where-Object { "$_" -match $rx61 })
                            if ($touched61.Count -gt 0) {
                                & $fleetStart61 -RepoRoot $InstallRoot -ForceNew -SkipTidy -SkipServiceRestart
                                Write-Host ("INFO sync FR #12061 tray ForceNew (silent-watchdog paths in pull: {0})" -f (($touched61 | Select-Object -First 3) -join ','))
                            }
                        } finally {
                            $ErrorActionPreference = $prevEap61
                        }
                    }
                }
            }
        }
    } catch { Write-Host ("WARN sync FR #12061 tray reload: {0}" -f $_.Exception.Message) }
    # FR #12069: live tray can predate on-disk silent-watchdog pins when bob-tray.exe did not change
    # and ORIG_HEAD diff did not fire (receipt #12069 pid 36496 flamingo; class of #12057 / #12061).
    try {
        $trayBin69 = Join-Path $InstallRoot 'tools\bob-tray.exe'
        $fleetStart69 = Join-Path $InstallRoot 'tools\Start-BobFleetTray.ps1'
        $life69 = Join-Path $InstallRoot 'tools\BobTrayLifecycle.ps1'
        if ((Test-Path -LiteralPath $trayBin69) -and (Test-Path -LiteralPath $fleetStart69) -and (Test-Path -LiteralPath $life69)) {
            . $life69
            $skipReload69 = $false
            if (Get-Command Test-BobTrayIntentionalExeParkPresent -ErrorAction SilentlyContinue) {
                if (Test-BobTrayIntentionalExeParkPresent -Root $InstallRoot) { $skipReload69 = $true }
            }
            if (-not $skipReload69 -and (Get-Command Get-BobTrayPriorProcessHits -ErrorAction SilentlyContinue)) {
                $pinNewest69 = $null
                $seenPin69 = @{}
                foreach ($rel69 in @(
                        'bob/scripts/Start-Bob.ps1',
                        'common/scripts/silent_process_watchdog.py',
                        'bob/tray/dialogs/SilentProcessReaper.cs',
                        'scripts/Start-Bob.ps1',
                        'scripts/silent_process_watchdog.py',
                        'dialogs/SilentProcessReaper.cs')) {
                    $pp69 = Get-BobiverseRepoPath -Root $InstallRoot -Rel $rel69
                    if (-not (Test-Path -LiteralPath $pp69)) { continue }
                    $ppKey69 = [string](Resolve-Path -LiteralPath $pp69).Path
                    if ($seenPin69.ContainsKey($ppKey69)) { continue }
                    $seenPin69[$ppKey69] = $true
                    $m69 = (Get-Item -LiteralPath $pp69).LastWriteTimeUtc
                    if (-not $pinNewest69 -or $m69 -gt $pinNewest69) { $pinNewest69 = $m69 }
                }
                if ($pinNewest69) {
                    $hits69 = @(Get-BobTrayPriorProcessHits -InstallRoot $InstallRoot)
                    $staleTray69 = $false
                    foreach ($hit69 in $hits69) {
                        $tpid69 = 0
                        try { $tpid69 = [int]$hit69.ProcessId } catch { continue }
                        if ($tpid69 -le 4) { continue }
                        try {
                            $born69 = (Get-Process -Id $tpid69 -ErrorAction Stop).StartTime.ToUniversalTime()
                            if ($born69 -lt $pinNewest69) {
                                $staleTray69 = $true
                                break
                            }
                        } catch { }
                    }
                    if ($staleTray69) {
                        & $fleetStart69 -RepoRoot $InstallRoot -ForceNew -SkipTidy -SkipServiceRestart
                        Write-Host 'INFO sync FR #12069 tray ForceNew (live tray older than silent-watchdog pins on disk)'
                    }
                }
            }
        }
    } catch { Write-Host ("WARN sync FR #12069 tray reload: {0}" -f $_.Exception.Message) }
}

# FR #6924: always refresh deployed identity on bob Sync (script hotpatch without tray rebuild).
if ($Product -eq 'bob') {
    try {
        $idSha = ''
        try { $idSha = [string](& git -C $clone rev-parse HEAD 2>$null | Select-Object -First 1) } catch { }
        if (-not $idSha) { try { $idSha = [string](& git -C $InstallRoot rev-parse HEAD 2>$null | Select-Object -First 1) } catch { } }
        $idSha = $idSha.Trim()
        if ($idSha -match '^[0-9a-fA-F]{7,40}$') {
            $writer = Join-Path $InstallRoot 'scripts\Write-BobTrayDeployedIdentity.ps1'
            if (-not (Test-Path -LiteralPath $writer)) { $writer = Join-Path $PSScriptRoot 'Write-BobTrayDeployedIdentity.ps1' }
            if (-not (Test-Path -LiteralPath $writer)) {
                $writer = Get-BobiverseRepoPath -Root $clone -Rel 'scripts\Write-BobTrayDeployedIdentity.ps1'
            }
            if (Test-Path -LiteralPath $writer) {
                & $writer -InstallRoot $InstallRoot -Commit $idSha -Builder 'Sync-BobiverseFromRepo.ps1' | Out-Null
            }
        }
    } catch { Write-Host ("WARN sync tray identity: {0}" -f $_.Exception.Message) }
}

# t794u: the tray no longer updates itself; drop the update scripts older installs still carry in tools\ (the sync never deletes).
if ($Product -eq 'bob') {
    foreach ($obsolete in 'Update-BobSystrayFromGit.ps1', 'Show-BobSystrayUpdatingDialog.ps1', 'Bootstrap-BobSystray.ps1') {
        $op = Join-Path $InstallRoot ('tools\' + $obsolete)
        if (Test-Path -LiteralPath $op) { Remove-Item -LiteralPath $op -Force -ErrorAction SilentlyContinue; Write-Host "INFO sync removed obsolete tray script $obsolete" }
    }
}

# Product skills book (shared harvest + product skill) when present in clone.
$skillsDirs = @(Get-BobiverseRepoDirs -Root $clone -Sub '.grok\skills')
$skillsDst = Join-Path $InstallRoot '.grok\skills'
if ($skillsDirs.Count -gt 0) {
    New-Item -ItemType Directory -Force -Path $skillsDst | Out-Null
    $bookNames = @($skillsDirs | ForEach-Object { Get-ChildItem -LiteralPath $_ -Directory -ErrorAction SilentlyContinue } |
            Where-Object { $_.Name -in @('harvest', 'harvest-agent-skills', 'bobiverse-fleet-ops') -or
                ($Product -eq 'bob' -and $_.Name -eq 'bob-setup-opencode') -or  # FR #6154 OpenCode setup skill
                ($Product -and ($_.Name -eq "bobiverse-$Product" -or $_.Name -like "bobiverse-$Product-*")) } |
            ForEach-Object { $_.Name })
    foreach ($name in $bookNames) {
        $s = @($skillsDirs | ForEach-Object { Join-Path $_ $name } | Where-Object { Test-Path -LiteralPath $_ })[0]
        if ($s) {
            $t = Join-Path $skillsDst $name
            & robocopy.exe $s $t /E /XO /NFL /NDL /NJH /NJS /nc /ns /np | Out-Null
        }
    }
}

# t762u: bob worker\ + plan\ agent folders (skills + AGENTS; the exe only ever comes via the MSI; plan\work is never touched).
if ($Product -eq 'bob') {
    try {
        [void](Sync-BobiverseAgentFolders -RepoRoot $clone -Destination $InstallRoot)
        # FR #8675 / BOB-10: stamp plan identity (warn-on-failure; do not stop sync).
        $planVer = ''
        try {
            $vf = Join-Path $InstallRoot 'VERSION'
            if (Test-Path -LiteralPath $vf) { $planVer = ([string](Get-Content -LiteralPath $vf -TotalCount 1 -ErrorAction Stop)).Trim() }
        } catch { }
        $planCommit = ''
        try { $planCommit = [string](& git -C $clone rev-parse --short HEAD 2>$null | Select-Object -First 1) } catch { }
        try { Write-BobiversePlanIdentity -Destination $InstallRoot -Version $planVer -Commit $planCommit.Trim() } catch {
            Write-Host ("WARN FR #8675 plan identity: {0}" -f $_.Exception.Message)
        }
    } catch { Write-Host ("WARN sync worker/plan folders: {0}" -f $_.Exception.Message) }
    # FR #9468: mirror plan\/priority\ MSI payloads into vendor\ for TipForm Plan/Priority clicks.
    try {
        $null = Copy-BobTrayVendorExes -Root $InstallRoot
    } catch {
        Write-Host ("WARN FR #9468 vendor tray exes: {0}" -f $_.Exception.Message)
    }
}

# Agent-start layer for this product (AGENTS.md / CLAUDE.md / GROK.md / .cursor rule) from AGENTS.<product>.md.
if ($Product) {
    $agentsSrc = Get-BobiverseRepoPath -Root $clone -Rel "AGENTS.$Product.md"
    if (Test-Path -LiteralPath $agentsSrc) {
        foreach ($d in @('AGENTS.md', 'CLAUDE.md', 'GROK.md')) { Copy-Item -Force -LiteralPath $agentsSrc -Destination (Join-Path $InstallRoot $d) }
        $ruleDir = Join-Path $InstallRoot '.cursor\rules'
        New-Item -ItemType Directory -Force -Path $ruleDir | Out-Null
        $mdc = "---`ndescription: Bobiverse $Product service briefing`nalwaysApply: true`n---`n`n" + [IO.File]::ReadAllText($agentsSrc)
        [IO.File]::WriteAllText((Join-Path $ruleDir "bobiverse-$Product.mdc"), $mdc, [Text.UTF8Encoding]::new($false))
        Write-Host "INFO sync-agent-layer AGENTS.md CLAUDE.md GROK.md .cursor/rules/bobiverse-$Product.mdc"
    }
    foreach ($docsSrc in @(Get-BobiverseRepoDirs -Root $clone -Sub 'docs')) {
        & robocopy.exe $docsSrc (Join-Path $InstallRoot 'docs') '*.md' /XO /NFL /NDL /NJH /NJS /nc /ns /np | Out-Null
    }
}
} # end -not $skipStaleCompose (mirror/skills/agent)

# FR #9136: force skill-dag MCP trio onto flat scripts\ even when skipStaleCompose
# (old MSI / no-.git drive-root J: cannot tip-heal; tip allowlist needs InstallRoot .git).
if (-not $DryRun -and $clone -and ($Product -eq 'jeeves' -or $Product -eq 'bob')) {
    try {
        $dag = Ensure-BobiverseSkillDagScripts -InstallRoot $InstallRoot -SourceRoot $clone
        if ($dag.Ok) {
            Write-Host ("INFO sync-skill-dag FR #9136: {0}" -f $dag.Reason)
        } else {
            Write-Host ("WARN sync-skill-dag FR #9136: {0}" -f $dag.Reason)
        }
        $mcp = Write-BobiverseInstallSkillDagMcp -InstallRoot $InstallRoot
        if ($mcp.Ok) {
            Write-Host ("INFO sync-skill-dag-mcp FR #9136: {0}" -f $mcp.Path)
        } else {
            Write-Host ("WARN sync-skill-dag-mcp FR #9136: {0}" -f $mcp.Reason)
        }
    } catch {
        Write-Host ("WARN sync-skill-dag FR #9136 error: {0}" -f $_.Exception.Message)
    }
}

if (Test-Path -LiteralPath $verSrc) {
    if ($script:BobiverseSkipVersionCopyFromClone) {
        Write-Host 'INFO sync-keep-arp-version (skipped clone VERSION copy; FR #1565)'
    } else {
        Copy-Item -Force -LiteralPath $verSrc -Destination (Join-Path $InstallRoot 'VERSION')
    }
}

$localVer = '?'
$verFile = Join-Path $InstallRoot 'VERSION'
if (Test-Path -LiteralPath $verFile) { $localVer = (Get-Content -LiteralPath $verFile -Raw).Trim() }
Write-Host "INFO sync-done install=$InstallRoot version=$localVer"
exit 0
