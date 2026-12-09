#Requires -Version 4.0
<#
.SYNOPSIS
  Install Airc service (renamed from airc-console). MSI drop-folder: tree is the MSI directory (FR #10030). Script-only default: <discovered ai root>\airc, service Airc.
  Nick {machinename}_console - see airc_console_service shop-mode.
#>
[CmdletBinding()]
param(
    [string]$Nssm = '',
    [string]$InstallRoot = '',   # '' = <discovered ai root>\airc; MSI passes [INSTALLDIR] (MSI folder, FR #10030)
    [string]$MachineId = '',
    [string]$ConsoleHome = '',
    # FR #3639: retired (no operators list; auth is live control-channel +o/+h). Accepted, ignored.
    [string[]]$Operators = @(),
    [string]$Python = '',
    [switch]$NoStart,
    [switch]$ForceTools,
    # FR #3290: opt-in agent toolchain (git/gh/python/node). Fresh airc.exe MSI skips by default.
    [switch]$WithTools,
    [string]$InstallTools = '',   # MSI AIRC_INSTALL_TOOLS=1
    [switch]$SkipCopy,
    # #70: MSI public property SKIPCOPY=1 (optional; FR #2982 also implies SkipCopy from ProductVersion).
    [string]$MsiSkipCopy = '',
    # FR #2564: MSI ProductVersion forwarded by RunInstall for VERSION assert.
    [string]$MsiProductVersion = '',
    # FR #3287: MSI AIRC_SHELL / AIRC_JOBS / AIRC_UPDATE / AIRC_REQUIRE_ACCOUNT / AIRC_ACCOUNTS.
    [string]$ShellMode = '',
    [string]$Jobs = '',
    [string]$UpdateCap = '',
    [string]$ExtensionCap = '',
    [string]$RequireAccount = '',
    [string]$Accounts = '',
    # FR #3639: retired MSI AIRC_OPERATORS / -OperatorsExtra. Accepted (old callers bind), logged, ignored.
    [string]$OperatorsExtra = '',
    # FR #3289: MSI AIRC_SYNC_FROM_REPO / AIRC_SELF_UPDATE (0|1|true|false; empty = preserve / fresh default).
    [string]$SyncFromRepo = '',
    [string]$SelfUpdate = '',
    # FR #3292 / #3401: MSI AIRC_PROFILE=fleet|workstation|client; AIRC_AGENT_LAYER=0 skips agent briefings/skills.
    [string]$Profile = '',
    [string]$AgentLayer = '',
    # FR #3291: MSI BOBIVERSE_CRASH_REPORT (0|off|local-only|1|full|no-log-tail; empty = preserve / shell=off default).
    [string]$CrashReport = ''
)

# #70 / FR #2982: MSI property strings + ProductVersion => keep heat-laid files.
if ($MsiSkipCopy -eq '1') { $SkipCopy = $true }
if (([string]$MsiProductVersion).Trim() -match '^\d+\.\d+\.\d+') {
    if (-not $SkipCopy) {
        Write-Host ("INFO FR #2982 MSI ProductVersion={0} -> SkipCopy (keep MSI-laid scripts/skills)" -f $MsiProductVersion.Trim())
    }
    $SkipCopy = $true
}

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
# t773u: a split repo checkout (<repo>\<service>\scripts) -> compose the flat scripts dir this installer expects. A stage / install tree is already flat.
$splitRepo = ''
$g = Split-Path -Parent (Split-Path -Parent $here)
if ($g -and (Test-Path -LiteralPath (Join-Path $g 'common\VERSION'))) {
    $splitRepo = $g
    $flat = Join-Path ([IO.Path]::GetTempPath()) ('bobiverse-flat-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path (Join-Path $flat 'scripts') | Out-Null
    foreach ($s in 'common', 'jeeves', 'bob', 'airc') {
        $d = Join-Path $g "$s\scripts"
        if (Test-Path -LiteralPath $d) { Copy-Item -Path (Join-Path $d '*') -Destination (Join-Path $flat 'scripts') -Recurse -Force }
    }
    $here = Join-Path $flat 'scripts'
}
. (Join-Path $here 'Bobiverse-Common.ps1')
$hideSddlPs1 = Join-Path $here 'Set-BobiverseAircServicesMscHide.ps1'
if (-not (Test-Path -LiteralPath $hideSddlPs1) -and $splitRepo) {
    $hideSddlPs1 = Join-Path $splitRepo 'common\scripts\Set-BobiverseAircServicesMscHide.ps1'
}
if ((Test-Path -LiteralPath $hideSddlPs1) -and -not (Get-Command Set-BobiverseAircServicesMscHide -ErrorAction SilentlyContinue)) {
    . $hideSddlPs1
}
# t780u: no hard-coded C:\ai - the <drive>:\ai root is discovered on the fixed disks (BOB_AI_ROOT overrides).
if (-not $InstallRoot) { $InstallRoot = Join-Path (Get-BobiverseAiRoot -Create) 'airc' }


if (-not (Test-BobiverseIsAdmin)) {
    Request-BobiverseUacRelaunch -Bound $PSBoundParameters
}

$repoRoot = if ($splitRepo) { $splitRepo } else { Split-Path -Parent $here }
# FR #3290: frozen airc.exe needs no git/gh/python/node. Skip bootstrap unless opt-in or legacy (no exe).
$installToolsOn = $WithTools -or $ForceTools
$itRaw = ([string]$InstallTools).Trim().ToLowerInvariant()
if ($itRaw -in @('1', 'true', 'yes', 'on')) { $installToolsOn = $true }
$hasAircExe = $false
foreach ($cand in @(
        (Join-Path $InstallRoot 'airc\airc.exe'),
        (Join-Path $InstallRoot 'airc.exe'),
        (Join-Path $repoRoot 'airc\airc.exe'),
        (Join-Path $repoRoot 'airc.exe')
    )) {
    if ($cand -and (Test-Path -LiteralPath $cand)) { $hasAircExe = $true; break }
}
$hasAircServiceNet = $false
foreach ($cand in @(
        (Join-Path $InstallRoot 'airc\airc-service-net.exe'),
        (Join-Path $InstallRoot 'airc-service-net.exe')
    )) {
    if ($cand -and (Test-Path -LiteralPath $cand)) { $hasAircServiceNet = $true; break }
}
$hasNativeAircHost = $hasAircExe -or $hasAircServiceNet
$bootstrap = Join-Path $here 'Install-BootstrapTools.ps1'
if (Test-Path -LiteralPath $bootstrap) {
    if ($installToolsOn) {
        if ($ForceTools) { & $bootstrap -ForceTools } else { & $bootstrap }
    } elseif (-not $hasNativeAircHost) {
        Write-Host 'INFO bootstrap-tools legacy (no airc.exe; installing agent toolchain)'
        & $bootstrap
    } else {
        Write-Host 'INFO bootstrap-tools skipped (airc exe; AIRC_INSTALL_TOOLS not set) FR #3290'
    }
}

# FR #2564 / #3652: write install-begin FIRST so CA / install-airc.log show progress
# even if a later ACL pass is slow. Get-BobiverseMsiLogDir already uses LogsOnly.
Write-BobiverseMsiInstallLog -Product airc -Message ("install-begin installRoot=$InstallRoot msiVer=$MsiProductVersion")

# FR #3394 / #3652: lock ProgramData\Bobiverse root + logs only. Default Full -Recurse
# walks update\bob + update\jeeves self-update backups (100k+ files on fleet boxes) and
# hung ionos airc upgrades 55+ min. Jeeves/bob MSI log paths already use LogsOnly.
Ensure-BobiverseProgramDataRoot -FailClosed -ProtectMode LogsOnly | Out-Null
$script:AircInstallOk = $false
# FR #3584: inner Install-AircConsole catch may already have filed intake before rethrow.
$script:AircInstallFailReported = $false
# FR #3759: PS 4.0 powershell.exe -File leaves process exit 0 on uncaught throw.
# Track nonzero exit explicitly; call exit after finally so Install-Airc.cmd sees it.
$script:AircExitCode = 0
try {

# FR #4215: AV path/process exclusions BEFORE creating airc.exe / staging tree
# (Defender + best-effort Avast/AVG). MSI also schedules a Defender CA before InstallFiles.
$avEx = Join-Path $here 'Register-BobiverseAvExclusions.ps1'
if (Test-Path -LiteralPath $avEx) {
    $avPaths = @(
        $InstallRoot,
        (Join-Path $InstallRoot 'airc'),
        (Split-Path -Parent $InstallRoot)
    )
    $avUpdateLog = Join-Path $(if ($env:ProgramData) { $env:ProgramData } else { 'C:\ProgramData' }) 'bobiverse\update\airc\update.log'
    $avShop = @{}
    if ($env:BOB_OUTBOX) { $avShop.ShopOutbox = $env:BOB_OUTBOX }
    & $avEx -Paths $avPaths -Processes @('airc.exe') -Product airc -UpdateLog $avUpdateLog `
        -InstallRoot $InstallRoot -ScriptsDir $here @avShop
} else {
    Write-Warning 'FR #4215 Register-BobiverseAvExclusions.ps1 missing beside installer; continuing without AV exclusions'
}

# Stage into <ai root>\airc then call legacy Install-AircConsole with new names
New-Item -ItemType Directory -Force -Path (Join-Path $InstallRoot 'scripts'), (Join-Path $InstallRoot 'config') | Out-Null
# FR #3394 / FR #3678: lock install-root directory (not -Recurse) before copy so the
# folder itself is not user-writable; CI|OI ACEs cover new children. One Full
# -Recurse FailClosed runs after Install-AircConsole before Start-Service
# (ionos: two -Recurse + takeown /R passes cost ~12 min on ~5k items).
Protect-BobiverseInstallTree -Path $InstallRoot -FailClosed
if (-not $SkipCopy) {
    Copy-BobiverseTree -Source $here -Destination (Join-Path $InstallRoot 'scripts') -ContentsOnly
}
Copy-BobiverseVersion -InstallRoot $InstallRoot -RepoRoot $repoRoot -MsiProductVersion $MsiProductVersion
# FR #2564: fail closed when MSI ProductVersion disagrees with the laid VERSION file.
Assert-BobiverseInstallVersion -InstallRoot $InstallRoot -ExpectedVersion $MsiProductVersion -Product airc

# FR #3292: workstation / AgentLayer=0 -> no agent briefings or skills (agent-free box).
$prof = ([string]$Profile).Trim().ToLowerInvariant()
if ($prof -notin @('fleet', 'workstation', 'client')) { $prof = '' }
# FR #4579: empty MSI/CLI AIRC_PROFILE keeps the installed profile across upgrades.
# Without this, a failed AIRC_PROFILE=client property (or hotfix re-run) defaults to
# fleet, rewrites airc.json / airc-install.json, and turns self_update back on.
if (-not $prof) {
    foreach ($hint in @(
            (Join-Path $InstallRoot 'config\airc.json'),
            (Join-Path $InstallRoot 'config\airc-install.json')
        )) {
        if (-not (Test-Path -LiteralPath $hint)) { continue }
        try {
            $hintObj = Get-Content -LiteralPath $hint -Raw -Encoding utf8 | ConvertFrom-Json
            $cand = ''
            if ($hintObj.PSObject.Properties['profile'] -and $hintObj.profile) {
                $cand = ([string]$hintObj.profile).Trim().ToLowerInvariant()
            } elseif ($hintObj.PSObject.Properties['Profile'] -and $hintObj.Profile) {
                $cand = ([string]$hintObj.Profile).Trim().ToLowerInvariant()
            }
            if ($cand -in @('fleet', 'workstation', 'client')) {
                $prof = $cand
                Write-Host "INFO FR #4579 preserving profile=$prof from $hint"
                break
            }
        } catch {}
    }
}
$agentLayerRaw = ([string]$AgentLayer).Trim().ToLowerInvariant()
$wantAgentLayer = $true
if ($prof -in @('workstation', 'client')) { $wantAgentLayer = $false }
if ($agentLayerRaw -in @('0', 'false', 'no', 'off')) { $wantAgentLayer = $false }
if ($agentLayerRaw -in @('1', 'true', 'yes', 'on')) { $wantAgentLayer = $true }
if (-not $prof) { $prof = $(if ($wantAgentLayer) { 'fleet' } else { 'workstation' }) }
$script:AircInstallProfile = $prof
$script:AircWantAgentLayer = $wantAgentLayer
$script:AircManifestPaths = New-Object System.Collections.Generic.List[string]

if ($wantAgentLayer) {
    Install-BobiverseAgentLayer -RepoRoot $repoRoot -InstallRoot $InstallRoot -Product 'airc'
    $skillsSrc = Get-BobiverseRepoMergedDir -Root $repoRoot -Sub '.grok\skills'
    if (Test-Path $skillsSrc) {
        $skillsDest = Join-Path $InstallRoot '.grok\skills'
        New-Item -ItemType Directory -Force -Path $skillsDest | Out-Null
        if (-not $SkipCopy) {
            Copy-BobiverseTree -Source $skillsSrc -Destination $skillsDest -ContentsOnly
        }
        # FR #3292: install-root skills only - never copy into the installing user's profile from airc MSI.
        Write-Host ("INFO FR #3292 skills under install root only: {0}" -f $skillsDest)
        [void]$script:AircManifestPaths.Add($skillsDest)
    }
} else {
    Write-Host 'INFO agent-layer skipped (workstation|client / AIRC_AGENT_LAYER=0) FR #3292/#3401'
    # FR #3392: workstation deny-list strip of agent briefings/scripts.
    # FR #3514: client uses an allow-list (airc.exe + service + install tooling only).
    if ($prof -eq 'client') {
        $purged = @(Remove-BobiverseAircClientExtraPayload -InstallRoot $InstallRoot)
        Write-Host 'INFO FR #3514 client allow-list payload applied'
    } else {
        $purged = @(Remove-BobiverseAircWorkstationAgentPayload -InstallRoot $InstallRoot)
    }
    foreach ($p in $purged) {
        if ($p) { [void]$script:AircManifestPaths.Add(("removed:{0}" -f $p)) }
    }
}

# FR #4216: airc MSI must ship config\ergo.password; keep / seed it under InstallRoot
# so Install-AircConsole and service start can connect. Never invent the secret.
$packErgo = Join-Path $repoRoot 'config\ergo.password'
$destErgo = Join-Path $InstallRoot 'config\ergo.password'
$configDir = Join-Path $InstallRoot 'config'
New-Item -ItemType Directory -Force -Path $configDir | Out-Null
$destHas = (Test-Path -LiteralPath $destErgo) -and ((Get-Content -LiteralPath $destErgo -Raw -ErrorAction SilentlyContinue).Trim())
if (-not $destHas) {
    foreach ($c in @($packErgo, (Join-Path $env:USERPROFILE '.grok\ergo\connect.password'))) {
        if (Test-Path -LiteralPath $c) {
            $raw = (Get-Content -LiteralPath $c -Raw -ErrorAction SilentlyContinue)
            if ($raw -and $raw.Trim()) {
                Copy-Item -LiteralPath $c -Destination $destErgo -Force
                Write-Host "INFO staged config\ergo.password from $c"
                $destHas = $true
                break
            }
        }
    }
}
if (-not $destHas) {
    foreach ($key in @('AIRC_PACK_ERGO_PASSWORD', 'AGENTIC_IRC_PASSWORD', 'AIRC_CONSOLE_SERVER_PASSWORD', 'BOB_IRC_PASSWORD')) {
        $v = [Environment]::GetEnvironmentVariable($key)
        if ($v -and $v.Trim()) {
            [IO.File]::WriteAllText($destErgo, $v.Trim() + "`n", (New-Object System.Text.UTF8Encoding $false))
            Write-Host ("INFO staged config\ergo.password from env:{0}" -f $key)
            $destHas = $true
            break
        }
    }
}
if (-not $destHas) {
    throw 'FR #4216: config\ergo.password missing after MSI layout. Airc release MSIs must embed it (re-pack with AIRC_PACK_ERGO_PASSWORD / packer connect.password). Fallbacks: place the file under InstallRoot\config or set BOB_IRC_PASSWORD / -ErgoPasswordFile before install. Never invent the secret.'
}
# FR #3288: lock staged config secrets (and upgrade existing world-readable ACLs).
if (Get-Command Protect-BobiverseSecretPath -ErrorAction SilentlyContinue) {
    Protect-BobiverseSecretPath -Path $configDir -Recurse
    if (Test-Path -LiteralPath $destErgo) {
        Protect-BobiverseSecretPath -Path $destErgo
    }
}

# FR #14091: MSI may ship config\console.password (stable NickServ GUID); stage under InstallRoot.
$packConsole = Join-Path $repoRoot 'config\console.password'
$destConsoleCfg = Join-Path $InstallRoot 'config\console.password'
$consoleCfgHas = (Test-Path -LiteralPath $destConsoleCfg) -and ((Get-Content -LiteralPath $destConsoleCfg -Raw -ErrorAction SilentlyContinue) + '').Trim()
if (-not $consoleCfgHas) {
    if (Test-Path -LiteralPath $packConsole) {
        $rawConsole = (Get-Content -LiteralPath $packConsole -Raw -ErrorAction SilentlyContinue)
        if ($rawConsole -and $rawConsole.Trim()) {
            Copy-Item -LiteralPath $packConsole -Destination $destConsoleCfg -Force
            Write-Host "INFO FR #14091 staged config\console.password from MSI layout"
            $consoleCfgHas = $true
        }
    }
}
if (-not $consoleCfgHas) {
    foreach ($key in @('AIRC_PACK_CONSOLE_PASSWORD')) {
        $v = [Environment]::GetEnvironmentVariable($key)
        if ($v -and $v.Trim()) {
            [IO.File]::WriteAllText($destConsoleCfg, $v.Trim() + "`n", (New-Object System.Text.UTF8Encoding $false))
            Write-Host ("INFO FR #14091 staged config\console.password from env:{0} (len={1}; value not printed)" -f $key, $v.Trim().Length)
            $consoleCfgHas = $true
            break
        }
    }
}
if ($consoleCfgHas -and (Get-Command Protect-BobiverseSecretPath -ErrorAction SilentlyContinue)) {
    Protect-BobiverseSecretPath -Path $destConsoleCfg
}

# FR #1552: MSI / reinstall must keep the live service identity (ConsoleHome, MachineId,
# PasswordFile, OperatorsFile). Never default to the invoking user's profile when Airc
# is already registered - that caused SASL 904 / NickServ 433 after 0.1.20->0.1.21.
# Prefer live AppParameters; fall back to config\airc-install.json when the service is gone.
# FR #3900: also read legacy agentic_irc service AircConsole (removed later in this script)
# so 0.1.11->tip upgrades keep the GUID that NickServ already knows.
$priorAppParams = Get-BobiverseServiceAppParameters -ServiceName 'Airc'
$priorId = Get-BobiverseAircIdentityFromAppParameters -AppParameters $priorAppParams
$priorFromLegacyAircConsole = $false
if (-not $priorAppParams) {
    $legacyAircConsoleParams = Get-BobiverseServiceAppParameters -ServiceName 'AircConsole'
    if ($legacyAircConsoleParams) {
        $priorAppParams = $legacyAircConsoleParams
        $priorId = Get-BobiverseAircIdentityFromAppParameters -AppParameters $priorAppParams
        $priorFromLegacyAircConsole = $true
        Write-Host 'INFO FR #3900: prior identity from legacy AircConsole AppParameters'
    }
}
if (-not $priorAppParams) {
    $snapPath = Join-Path $InstallRoot 'config\airc-install.json'
    if (Test-Path -LiteralPath $snapPath) {
        try {
            $snap = Get-Content -LiteralPath $snapPath -Raw -Encoding utf8 | ConvertFrom-Json
            $priorId = [pscustomobject]@{
                ConsoleHome   = [string]($snap.ConsoleHome)
                MachineId     = [string]($snap.MachineId)
                PasswordFile  = [string]($snap.PasswordFile)
                OperatorsFile = [string]($snap.OperatorsFile)
                Launcher      = [string]($snap.Launcher)
                Raw           = ''
            }
            Write-Host "INFO FR #1552: no AppParameters - using $snapPath"
        } catch {
            Write-Host ("WARN airc-install.json read: {0}" -f $_.Exception.Message)
        }
    }
}
# FR #11631: bare airc-service-net ImagePath has no --home; merge json when AppParameters omit identity.
elseif ($priorAppParams -and $priorId -and -not $priorId.ConsoleHome -and -not $priorId.MachineId) {
    $snapPath = Join-Path $InstallRoot 'config\airc-install.json'
    if (Test-Path -LiteralPath $snapPath) {
        try {
            $snap = Get-Content -LiteralPath $snapPath -Raw -Encoding utf8 | ConvertFrom-Json
            if (-not $priorId.ConsoleHome -and $snap.ConsoleHome) { $priorId.ConsoleHome = [string]$snap.ConsoleHome }
            if (-not $priorId.MachineId -and $snap.MachineId) { $priorId.MachineId = [string]$snap.MachineId }
            if (-not $priorId.PasswordFile -and $snap.PasswordFile) { $priorId.PasswordFile = [string]$snap.PasswordFile }
            if (-not $priorId.Launcher -and $snap.Launcher) { $priorId.Launcher = [string]$snap.Launcher }
            Write-Host "INFO FR #11631: bare native ImagePath - merged identity from $snapPath"
        } catch {
            Write-Host ("WARN airc-install.json read: {0}" -f $_.Exception.Message)
        }
    }
}
if ($priorId -and ($priorId.ConsoleHome -or $priorId.MachineId -or $priorId.PasswordFile -or $priorId.Launcher)) {
    Write-Host 'INFO FR #1552: preserving identity fields from prior install'
    if (-not $ConsoleHome -and $priorId.ConsoleHome) {
        $ConsoleHome = $priorId.ConsoleHome
        Write-Host "INFO preserving ConsoleHome"
    }
    if (-not $MachineId -and $priorId.MachineId) {
        $MachineId = $priorId.MachineId
        Write-Host "INFO preserving MachineId"
    }
}

# Under MSI LocalSystem, USERPROFILE is often C:\Users\Default - that loses the
# Admin NickServ GUID and breaks {machine}_console reclaim (marchhare 2026-09-30).
# Mirror Install-Jeeves: prefer existing Admin home, else InstallRoot\home.
# Only when no prior service identity and no explicit -ConsoleHome.
if (-not $ConsoleHome) {
    $adminHome = Join-Path $env:SystemDrive 'Users\Administrator\.airc'
    if (Test-BobiverseIsLocalSystem) {
        if (Test-Path -LiteralPath $adminHome) {
            $ConsoleHome = $adminHome
            Write-Host "INFO LocalSystem using existing Admin ConsoleHome=$ConsoleHome"
        } else {
            $ConsoleHome = Join-Path $InstallRoot 'home'
            Write-Host "INFO LocalSystem ConsoleHome=$ConsoleHome (avoid Default profile)"
        }
    } else {
        $ConsoleHome = Join-Path $env:USERPROFILE '.airc'
    }
}
# Migrate from .airc-console / Default bake if needed (never when prior ConsoleHome exists).
# FR #4388: include LocalSystem SystemProfile homes (DC / quiet MSI often parks GUID there).
# FR #13966: parity with airc_console_service._legacy_console_password_paths (NEWVER upgrade).
$programData = if ($env:ProgramData) { $env:ProgramData } else { Join-Path $env:SystemDrive 'ProgramData' }
$legacyCandidates = @(
    (Join-Path $env:USERPROFILE '.airc'),
    (Join-Path $env:USERPROFILE '.airc-console'),
    (Join-Path $env:SystemDrive 'Users\Administrator\.airc'),
    (Join-Path $env:SystemDrive 'Users\Administrator\.airc-console'),
    (Join-Path $env:SystemDrive 'Users\Default\.airc'),
    (Join-Path $env:SystemDrive 'Users\Default\.airc-console'),
    (Join-Path $env:SystemRoot 'System32\config\systemprofile\.airc'),
    (Join-Path $env:SystemRoot 'System32\config\systemprofile\.airc-console'),
    (Join-Path $programData 'Bobiverse\airc\home'),
    (Join-Path $programData 'Airc\home')
)
if (-not (Test-Path -LiteralPath $ConsoleHome)) {
    foreach ($legacy in $legacyCandidates) {
        if (Test-Path -LiteralPath $legacy) {
            Copy-Item -LiteralPath $legacy -Destination $ConsoleHome -Recurse -Force
            Write-Host "INFO migrated $legacy -> $ConsoleHome"
            break
        }
    }
}
# FR #3900 / 1.0.0: prefer prior console.password over an empty or install-minted dest.
# Empty dest alone was not enough: LocalSystem / MSI can mint into InstallRoot\home while
# the live NickServ GUID still lives at prior PasswordFile / Admin\.airc / airc-install.json.
# Authoritative prior (AppParameters / airc-install.json PasswordFile) may overwrite dest.
# Broad legacy scan only when dest is empty or console.password-minted is present (never
# clobber a reused FR #3863 GUID that simply lacks nickserv-ok yet).
$destPw = Join-Path $ConsoleHome 'console.password'
$destBody = ''
if (Test-Path -LiteralPath $destPw) {
    $destBody = ((Get-Content -LiteralPath $destPw -Raw -ErrorAction SilentlyContinue) + '').Trim()
}
$mintMarker = Join-Path $ConsoleHome 'console.password-minted'
$nickservOk = Join-Path $ConsoleHome 'console.nickserv-ok'
$destPwEmpty = -not $destBody
# FR #4934: once NickServ registration is confirmed, never let a stale mint marker
# trigger the broad legacy overwrite of console.password.
$hasNickservOk = Test-Path -LiteralPath $nickservOk
if ($hasNickservOk -and (Test-Path -LiteralPath $mintMarker)) {
    Remove-Item -LiteralPath $mintMarker -Force -ErrorAction SilentlyContinue
    Write-Host 'INFO FR #4934 cleared stale console.password-minted (nickserv-ok present)'
}
$pwSources = New-Object System.Collections.Generic.List[string]
# Authoritative first - these overwrite a wrong mint in dest.
$embeddedConsoleCfg = Join-Path $InstallRoot 'config\console.password'
if (Test-Path -LiteralPath $embeddedConsoleCfg) {
    [void]$pwSources.Add($embeddedConsoleCfg)
}
if ($priorId -and $priorId.PasswordFile) { [void]$pwSources.Add([string]$priorId.PasswordFile) }
if ($priorId -and $priorId.ConsoleHome) {
    [void]$pwSources.Add((Join-Path ([string]$priorId.ConsoleHome) 'console.password'))
}
$snapPwPath = Join-Path $InstallRoot 'config\airc-install.json'
if (Test-Path -LiteralPath $snapPwPath) {
    try {
        $snapPw = Get-Content -LiteralPath $snapPwPath -Raw -Encoding utf8 | ConvertFrom-Json
        if ($snapPw.PasswordFile) { [void]$pwSources.Add([string]$snapPw.PasswordFile) }
        if ($snapPw.ConsoleHome) {
            [void]$pwSources.Add((Join-Path ([string]$snapPw.ConsoleHome) 'console.password'))
        }
    } catch {}
}
$authCount = $pwSources.Count
# Legacy fill-ins only for empty / mint-marker dest (never when nickserv-ok is present).
if (-not $hasNickservOk -and ($destPwEmpty -or (Test-Path -LiteralPath $mintMarker))) {
    foreach ($legacy in $legacyCandidates) {
        [void]$pwSources.Add((Join-Path $legacy 'console.password'))
    }
    [void]$pwSources.Add((Join-Path $InstallRoot 'home\console.password'))
}
$srcIndex = 0
foreach ($srcPw in $pwSources) {
    $isAuth = ($srcIndex -lt $authCount)
    $srcIndex++
    # FR #4934: never replace console.password once nickserv-ok confirms registration.
    if ($hasNickservOk) { break }
    if (-not $isAuth -and -not ($destPwEmpty -or (Test-Path -LiteralPath $mintMarker))) { continue }
    if (-not $srcPw -or -not (Test-Path -LiteralPath $srcPw)) { continue }
    try {
        $srcResolved = (Resolve-Path -LiteralPath $srcPw).Path
        $destResolved = $destPw
        if (Test-Path -LiteralPath $destPw) { $destResolved = (Resolve-Path -LiteralPath $destPw).Path }
        if ([string]::Equals($srcResolved, $destResolved, [StringComparison]::OrdinalIgnoreCase)) {
            continue
        }
    } catch { continue }
    $body = ((Get-Content -LiteralPath $srcPw -Raw -ErrorAction SilentlyContinue) + '').Trim()
    if (-not $body) { continue }
    if ($destBody -and [string]::Equals($body, $destBody, [StringComparison]::Ordinal)) {
        if (Test-Path -LiteralPath $mintMarker) {
            Remove-Item -LiteralPath $mintMarker -Force -ErrorAction SilentlyContinue
        }
        break
    }
    # Auth prior overwrites dest always; legacy only when empty/minted.
    if (-not $isAuth -and $destBody -and -not (Test-Path -LiteralPath $mintMarker)) { continue }
    New-Item -ItemType Directory -Force -Path $ConsoleHome | Out-Null
    [IO.File]::WriteAllText($destPw, $body + "`n", (New-Object System.Text.UTF8Encoding $false))
    if (Test-Path -LiteralPath $mintMarker) {
        Remove-Item -LiteralPath $mintMarker -Force -ErrorAction SilentlyContinue
    }
    Write-Host "INFO FR #3900 prefer prior console.password / migrated console.password from $srcPw"
    # FR #4934: migrate console.nickserv-ok alongside the password when the prior home has it.
    try {
        $srcHome = Split-Path -Parent $srcResolved
        $srcOk = Join-Path $srcHome 'console.nickserv-ok'
        $destOk = Join-Path $ConsoleHome 'console.nickserv-ok'
        if ((Test-Path -LiteralPath $srcOk) -and -not (Test-Path -LiteralPath $destOk)) {
            Copy-Item -LiteralPath $srcOk -Destination $destOk -Force
            Write-Host "INFO FR #4934 migrated console.nickserv-ok from $srcHome"
        }
    } catch {}
    break
}

# FR #14091: every install seeds ConsoleHome from embedded MSI NickServ GUID (no mint).
if (Test-Path -LiteralPath $embeddedConsoleCfg) {
    $embConsoleBody = ((Get-Content -LiteralPath $embeddedConsoleCfg -Raw -ErrorAction SilentlyContinue) + '').Trim()
    if ($embConsoleBody) {
        $seedEmbedded = $false
        if (-not $hasNickservOk) {
            $seedEmbedded = $true
        } elseif ($destPwEmpty -or (Test-Path -LiteralPath $mintMarker)) {
            $seedEmbedded = $true
        } elseif ($destBody -and [string]::Equals($embConsoleBody, $destBody, [StringComparison]::Ordinal)) {
            if (Test-Path -LiteralPath $mintMarker) {
                $seedEmbedded = $true
            }
        }
        if ($seedEmbedded) {
            New-Item -ItemType Directory -Force -Path $ConsoleHome | Out-Null
            [IO.File]::WriteAllText($destPw, $embConsoleBody + "`n", (New-Object System.Text.UTF8Encoding $false))
            if (Test-Path -LiteralPath $mintMarker) {
                Remove-Item -LiteralPath $mintMarker -Force -ErrorAction SilentlyContinue
            }
            $destBody = $embConsoleBody
            Write-Host ("INFO FR #14091 seeded ConsoleHome console.password from MSI embed (len={0}; value not printed)" -f $embConsoleBody.Length)
        }
    }
}

# FR #4579: never mint a new console.password on upgrade when the live file is still
# empty after prefer-prior / embedded seed (FR #14091). A fresh GUID desyncs NickServ
# for an existing {machine}_console (walrus SASL 904/433). Fresh installs (no prior)
# still mint below when no MSI embed.
$destBodyAfterPrefer = ''
if (Test-Path -LiteralPath $destPw) {
    $destBodyAfterPrefer = ((Get-Content -LiteralPath $destPw -Raw -ErrorAction SilentlyContinue) + '').Trim()
}
$hadAircSvc = $false
if (Get-Command Test-BobiverseAircFleetServicePresent -ErrorAction SilentlyContinue) {
    $hadAircSvc = Test-BobiverseAircFleetServicePresent
} else {
    $hadAircSvc = [bool](Get-Service -Name 'Airc' -ErrorAction SilentlyContinue)
}
$hadPriorInstallForMint = $hadAircSvc `
    -or [bool](Get-Service -Name 'AircConsole' -ErrorAction SilentlyContinue) `
    -or [bool]$priorAppParams -or ($priorId -and ($priorId.ConsoleHome -or $priorId.PasswordFile)) `
    -or $priorFromLegacyAircConsole `
    -or (Test-Path -LiteralPath (Join-Path $InstallRoot 'config\airc-install.json'))
if ($hadPriorInstallForMint -and -not $destBodyAfterPrefer) {
    throw ('FR #4579: upgrade refused to mint a new console.password (would desync NickServ for an existing {0}_console). Restore console.password from prior PasswordFile / backup, or reclaim with oper NickServ PASSWD {0}_console <guid>, then re-run install.' -f $(if ($MachineId) { $MachineId } else { 'machine' }))
}

# FR #3287 / #4030: resolve capabilities (MSI props > prior AppParameters/json > fleet operators).
$hadPriorService = $hadAircSvc `
    -or [bool](Get-Service -Name 'AircConsole' -ErrorAction SilentlyContinue) `
    -or [bool]$priorAppParams -or ($priorId -and $priorId.ConsoleHome) `
    -or $priorFromLegacyAircConsole
$priorShell = ''
$priorCap = $null
if ($priorId -and $priorId.PSObject.Properties['ShellMode'] -and $priorId.ShellMode) { $priorShell = [string]$priorId.ShellMode }
$capPathGuess = Join-Path $InstallRoot 'config\airc.json'
if (-not $priorShell -and (Test-Path -LiteralPath $capPathGuess)) {
    try {
        $priorCap = Get-Content -LiteralPath $capPathGuess -Raw -Encoding utf8 | ConvertFrom-Json
        if ($priorCap.shell) { $priorShell = [string]$priorCap.shell }
        elseif ($priorCap.shell_mode) { $priorShell = [string]$priorCap.shell_mode }
    } catch {}
}
$expShell = ([string]$ShellMode).Trim().ToLowerInvariant()
if ($expShell -notin @('off', 'operators')) { $expShell = '' }
if ($priorShell) { $priorShell = $priorShell.Trim().ToLowerInvariant() }
# FR #4030: prior shell_source / shell_explicit from airc.json (migrate legacy fresh-default off on Bob).
$priorShellSource = ''
$priorShellExplicit = $false
if (Test-Path -LiteralPath $capPathGuess) {
    try {
        if ($null -eq $priorCap) { $priorCap = Get-Content -LiteralPath $capPathGuess -Raw -Encoding utf8 | ConvertFrom-Json }
        if ($priorCap.PSObject.Properties['shell_source'] -and $priorCap.shell_source) {
            $priorShellSource = ([string]$priorCap.shell_source).Trim().ToLowerInvariant()
        }
        if ($priorCap.PSObject.Properties['shell_explicit'] -and $priorCap.shell_explicit) {
            $priorShellExplicit = [bool]$priorCap.shell_explicit
        }
    } catch {}
}
# FR #4030: Bob machine = sibling bob\VERSION or ircBob service.
$isBobMachine = $false
try {
    $aiParent = Split-Path -Parent $InstallRoot
    $bobSibling = Join-Path $aiParent 'bob'
    if (Test-Path -LiteralPath (Join-Path $bobSibling 'VERSION')) { $isBobMachine = $true }
    elseif (Test-Path -LiteralPath 'C:\ai\bob\VERSION') { $isBobMachine = $true }
    elseif (Get-Service -Name 'ircBob' -ErrorAction SilentlyContinue) { $isBobMachine = $true }
} catch {}
# FR #3393: workstation defaults shell=off unless MSI/CLI set explicitly (ignore prior).
# FR #4030 / 1.0.0: fleet fresh default operators (Bob detect is belt-and-braces); migrate
# legacy fresh-default / unmarked shell=off unless explicit AIRC_SHELL / shell_source=explicit.
$shellSource = 'fresh-default'
if ($expShell) {
    $resolvedShell = $expShell
    $shellSource = 'explicit'
} elseif ($prof -eq 'workstation') { $resolvedShell = 'off' }
elseif ($prof -eq 'client') { $resolvedShell = 'operators' }
elseif ($isBobMachine) {
    if ($priorShell -eq 'off' -and ($priorShellExplicit -or $priorShellSource -eq 'explicit')) {
        $resolvedShell = 'off'
        $shellSource = 'explicit'
    } elseif ($priorShell -eq 'off') {
        $resolvedShell = 'operators'
        $shellSource = 'migrated-from-fresh-off'
        Write-Host 'INFO FR #4030 migrating shell=off -> operators on Bob machine (legacy fresh default)'
    } else {
        $resolvedShell = 'operators'
        if ($priorShell -eq 'operators') { $shellSource = 'preserved' } else { $shellSource = 'bob-default' }
    }
} elseif ($priorShell -eq 'off' -and ($priorShellExplicit -or $priorShellSource -eq 'explicit')) {
    $resolvedShell = 'off'
    $shellSource = 'explicit'
} elseif ($priorShell -eq 'off' -and ($priorShellSource -eq '' -or $priorShellSource -eq 'fresh-default')) {
    $resolvedShell = 'operators'
    $shellSource = 'migrated-from-fresh-off'
    Write-Host 'INFO FR #4030 migrating shell=off -> operators (legacy fleet fresh-default)'
} elseif ($priorShell -in @('off', 'operators')) {
    $resolvedShell = $priorShell
    $shellSource = 'preserved'
} elseif ($hadPriorService) {
    $resolvedShell = 'operators'
    $shellSource = 'upgrade-default'
} else {
    # FR #4030 / 1.0.0: fleet fresh default operators (was off; Bob-detect miss wrote fresh-default off).
    $resolvedShell = 'operators'
    $shellSource = 'fresh-default'
}
# FR #4030: profile shell_source labels (resolve pins stay one-liners for mrb3460/fr3393)
if ($shellSource -eq 'fresh-default') {
    if ($prof -eq 'workstation') { $shellSource = 'workstation-default' }
    elseif ($prof -eq 'client') { $shellSource = 'client-default' }
}

$expJobs = ([string]$Jobs).Trim().ToLowerInvariant()
if ($expJobs -in @('off', 'on')) { $resolvedJobs = $expJobs }
elseif ($prof -eq 'workstation') { $resolvedJobs = 'off' }
elseif ($prof -eq 'client') { $resolvedJobs = 'on' }  # FR #3401
elseif ($priorId -and $priorId.PSObject.Properties['Jobs'] -and $priorId.Jobs) {
    $resolvedJobs = ([string]$priorId.Jobs).Trim().ToLowerInvariant()
    if ($resolvedJobs -notin @('off', 'on')) { $resolvedJobs = 'on' }
} else { $resolvedJobs = 'on' }

$expUpdate = ([string]$UpdateCap).Trim().ToLowerInvariant()
if ($expUpdate -in @('off', 'on')) { $resolvedUpdate = $expUpdate }
elseif ($prof -eq 'workstation') { $resolvedUpdate = 'off' }
elseif ($prof -eq 'client') { $resolvedUpdate = 'on' }  # FR #3401 ops-gated UPDATE
elseif ($priorId -and $priorId.PSObject.Properties['UpdateCap'] -and $priorId.UpdateCap) {
    $resolvedUpdate = ([string]$priorId.UpdateCap).Trim().ToLowerInvariant()
    if ($resolvedUpdate -notin @('off', 'on')) { $resolvedUpdate = 'on' }
} elseif ($priorCap -and $priorCap.PSObject.Properties['update'] -and ([string]$priorCap.update).Trim().ToLowerInvariant() -in @('off', 'on')) {
    # FR #11785: fleet default "on" wrote --update on into ImagePath. The host
    # then did not report SERVICE_RUNNING (sc start 1053). Honor airc.json.
    $resolvedUpdate = ([string]$priorCap.update).Trim().ToLowerInvariant()
} else { $resolvedUpdate = 'on' }

# FR #5295: EXTENSION cap - client and workstation default off (GPO blast radius).
$expExtension = ([string]$ExtensionCap).Trim().ToLowerInvariant()
if ($expExtension -in @('off', 'on')) { $resolvedExtension = $expExtension }
elseif ($prof -in @('workstation', 'client')) { $resolvedExtension = 'off' }
elseif ($priorId -and $priorId.PSObject.Properties['ExtensionCap'] -and $priorId.ExtensionCap) {
    $resolvedExtension = ([string]$priorId.ExtensionCap).Trim().ToLowerInvariant()
    if ($resolvedExtension -notin @('off', 'on')) { $resolvedExtension = 'on' }
} else { $resolvedExtension = 'on' }

# FR #3393: workstation defaults require_account=true unless MSI/CLI set explicitly.
$expRequire = $null
$reqRaw = ([string]$RequireAccount).Trim().ToLowerInvariant()
if ($reqRaw -in @('1', 'true', 'yes', 'on')) { $expRequire = $true }
elseif ($reqRaw -in @('0', 'false', 'no', 'off')) { $expRequire = $false }
if ($null -ne $expRequire) { $resolvedRequire = [bool]$expRequire }
elseif ($prof -eq 'workstation') { $resolvedRequire = $true }
elseif ($prof -eq 'client') { $resolvedRequire = $false }  # FR #3401: IRC ops, no account ACL
elseif ($priorId -and $priorId.PSObject.Properties['RequireAccount'] -and $priorId.RequireAccount) { $resolvedRequire = [bool]$priorId.RequireAccount }
else { $resolvedRequire = $false }

$resolvedAccounts = @()
if (([string]$Accounts).Trim()) {
    $resolvedAccounts = @(([string]$Accounts) -split '[,;\s]+' | Where-Object { $_ })
} elseif ($priorId -and $priorId.PSObject.Properties['Accounts'] -and $priorId.Accounts) {
    $resolvedAccounts = @(([string]$priorId.Accounts) -split '[,;\s]+' | Where-Object { $_ })
}

# FR #3401 / #3639: every profile (fleet, workstation, client) authorises by live
# control-channel +o/+h. No operators.txt, no fleet-operators roster, no nick allow-list.
if (([string]$OperatorsExtra).Trim()) {
    Write-Host 'INFO FR #3639 ignoring AIRC_OPERATORS / -OperatorsExtra (auth is control-channel +o/+h)'
}
if (@($Operators | Where-Object { $_ -and ([string]$_).Trim() }).Count -gt 0) {
    Write-Host 'INFO FR #3639 ignoring -Operators (auth is control-channel +o/+h)'
}
$Operators = @()

# FR #3289: sync_from_repo default OFF (unsigned main must not run as SYSTEM); self_update default ON.
function ConvertTo-AircBoolOrNull {
    param([string]$Raw)
    $t = ([string]$Raw).Trim().ToLowerInvariant()
    if (-not $t) { return $null }
    if ($t -in @('1', 'true', 'yes', 'on')) { return $true }
    if ($t -in @('0', 'false', 'no', 'off')) { return $false }
    return $null
}
$priorSync = $null
$priorSelf = $null
if (Test-Path -LiteralPath $capPathGuess) {
    try {
        $priorCap2 = Get-Content -LiteralPath $capPathGuess -Raw -Encoding utf8 | ConvertFrom-Json
        if ($null -ne $priorCap2.PSObject.Properties['sync_from_repo']) { $priorSync = [bool]$priorCap2.sync_from_repo }
        if ($null -ne $priorCap2.PSObject.Properties['self_update']) { $priorSelf = [bool]$priorCap2.self_update }
    } catch {}
}
$expSync = ConvertTo-AircBoolOrNull -Raw $SyncFromRepo
$expSelf = ConvertTo-AircBoolOrNull -Raw $SelfUpdate
# FR #3289 fresh default sync off; FR #3462: client/workstation ignore prior fleet sync=true
# unless MSI/CLI AIRC_SYNC_FROM_REPO is explicit (mirrors self_update force-off).
if ($null -ne $expSync) { $resolvedSync = [bool]$expSync }
elseif ($prof -in @('workstation', 'client')) { $resolvedSync = $false }  # FR #3462 / #3393/#3401
elseif ($null -ne $priorSync) { $resolvedSync = [bool]$priorSync }
else { $resolvedSync = $false }
# FR #3393: workstation defaults self_update=false (no SYSTEM GitHub MSI channel) unless MSI/CLI set.
if ($null -ne $expSelf) { $resolvedSelf = [bool]$expSelf }
elseif ($prof -in @('workstation', 'client')) { $resolvedSelf = $false }  # FR #3393/#3401
elseif ($null -ne $priorSelf) { $resolvedSelf = [bool]$priorSelf }
else { $resolvedSelf = $true }

# Snapshot identity for the next upgrade (opaque paths only; no secret contents).
try {
    $idPath = Join-Path $InstallRoot 'config\airc-install.json'
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $idPath) | Out-Null
    $snap = [ordered]@{
        v            = 1
        service      = 'Airc'
        ConsoleHome  = $ConsoleHome
        MachineId    = $MachineId
        PasswordFile = $(if ($priorId.PasswordFile) { $priorId.PasswordFile } else { Join-Path $ConsoleHome 'console.password' })
        Launcher     = $(if ($priorId.Launcher -and (Test-Path -LiteralPath $priorId.Launcher)) { $priorId.Launcher } else { '' })
        ShellMode    = $resolvedShell
        Jobs         = $resolvedJobs
        UpdateCap    = $resolvedUpdate
        ExtensionCap = $resolvedExtension
        RequireAccount = $resolvedRequire
        Accounts     = ($resolvedAccounts -join ',')
        SyncFromRepo = $resolvedSync
        SelfUpdate   = $resolvedSelf
        Profile      = $(if ($script:AircInstallProfile) { $script:AircInstallProfile } else { 'fleet' })
        AgentLayer   = [bool]$script:AircWantAgentLayer
        updated      = (Get-Date).ToUniversalTime().ToString('o')
    }
    ($snap | ConvertTo-Json) | Set-Content -LiteralPath $idPath -Encoding utf8
    Write-Host "INFO wrote $idPath"
} catch {
    Write-Host ("WARN airc-install.json: {0}" -f $_.Exception.Message)
}

# FR #3287 / #3289: admin-readable capability + start-update policy file.
try {
    $capPath = Join-Path $InstallRoot 'config\airc.json'
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $capPath) | Out-Null
    # FR #3639: irc_ops on every profile (control-channel +o/+h; no operators list).
    $authMode = 'irc_ops'
    $capObj = [ordered]@{
        shell = $resolvedShell
        shell_source = $shellSource
        shell_explicit = [bool]($shellSource -eq 'explicit')
        jobs = $resolvedJobs
        update = $resolvedUpdate
        extension = $resolvedExtension
        require_account = $resolvedRequire
        accounts = @($resolvedAccounts)
        sync_from_repo = $resolvedSync
        self_update = $resolvedSelf
        profile = $prof
        auth_mode = $authMode
    }
    # FR #5190: client does not auto-join #bobiverse (shop or #wonderland is control).
    $capObj['presence_channels'] = @()
    ($capObj | ConvertTo-Json) | Set-Content -LiteralPath $capPath -Encoding utf8
    Write-Host ("INFO FR #3287/#3289/#3393/#3774/#5190/#5295 wrote {0} profile={1} shell={2} jobs={3} update={4} extension={5} require_account={6} sync_from_repo={7} self_update={8} presence_channels={9}" -f $capPath, $prof, $resolvedShell, $resolvedJobs, $resolvedUpdate, $resolvedExtension, $resolvedRequire, $resolvedSync, $resolvedSelf, (($capObj['presence_channels'] -join ',')))
    Write-Host ("INFO FR #4030 shell resolve shell={0} source={1} bob={2} explicit={3}" -f $resolvedShell, $shellSource, $isBobMachine, ($shellSource -eq 'explicit'))
} catch {
    Write-Host ("WARN airc.json: {0}" -f $_.Exception.Message)
}

# FR #3291: crash-report.json (MSI BOBIVERSE_CRASH_REPORT > prior file > shell=off => disabled).
try {
    $crPath = Join-Path $InstallRoot 'config\crash-report.json'
    $priorCr = $null
    if (Test-Path -LiteralPath $crPath) {
        try { $priorCr = Get-Content -LiteralPath $crPath -Raw -Encoding utf8 | ConvertFrom-Json } catch {}
    }
    $expCr = ([string]$CrashReport).Trim().ToLowerInvariant()
    $crObj = $null
    if ($expCr -in @('0', 'false', 'no', 'off')) {
        $crObj = [ordered]@{ enabled = $false; mode = 'off'; source = 'msi' }
    } elseif ($expCr -in @('local', 'local-only', 'local_only', 'spool')) {
        $crObj = [ordered]@{ enabled = $false; mode = 'local-only'; source = 'msi' }
    } elseif ($expCr -in @('1', 'true', 'yes', 'on', 'full')) {
        $crObj = [ordered]@{ enabled = $true; mode = 'full'; include_log_tail = $true; source = 'msi' }
    } elseif ($expCr -in @('no-log-tail', 'nologtail', 'no_log_tail')) {
        $crObj = [ordered]@{ enabled = $true; mode = 'full'; include_log_tail = $false; source = 'msi' }
    } elseif ($prof -eq 'workstation') {
        # FR #3393: workstation defaults crash-report off (no intake from client boxes).
        $crObj = [ordered]@{ enabled = $false; mode = 'off'; source = 'workstation-profile' }
    } elseif ($prof -eq 'client') {
        # FR #3401: client keeps crash reports ON (redacted intake); explicit off still wins above.
        $crObj = [ordered]@{ enabled = $true; mode = 'full'; source = 'client-profile' }
    } elseif ($null -ne $priorCr) {
        # Upgrade preserve: leave prior file untouched.
        Write-Host ("INFO FR #3291 keep prior {0}" -f $crPath)
    } elseif ($resolvedShell -eq 'off') {
        $crObj = [ordered]@{ enabled = $false; mode = 'off'; source = 'airc-shell-off' }
    }
    if ($null -ne $crObj) {
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $crPath) | Out-Null
        ($crObj | ConvertTo-Json) | Set-Content -LiteralPath $crPath -Encoding utf8
        Write-Host ("INFO FR #3291 wrote {0} enabled={1} mode={2}" -f $crPath, $crObj.enabled, $crObj.mode)
    }
} catch {
    Write-Host ("WARN crash-report.json: {0}" -f $_.Exception.Message)
}

$installLegacy = Join-Path $InstallRoot 'scripts\Install-AircConsole.ps1'
$args = @{
    ServiceName = 'Airc'
    ConsoleHome = $ConsoleHome
    ShellMode   = $resolvedShell
    Jobs        = $resolvedJobs
    UpdateCap   = $resolvedUpdate
    ExtensionCap = $resolvedExtension
    Profile     = $prof
    AuthMode    = 'irc_ops'
}
if ($Nssm) { $args.Nssm = $Nssm }
if ($MachineId) { $args.MachineId = $MachineId }
if ($Python) { $args.Python = $Python }
# FR #3394: always delay Start-Service until Protect FailClosed after Install-AircConsole.
$args.NoStart = $true
if ($resolvedRequire) { $args.RequireAccount = $true }
if ($resolvedAccounts.Count -gt 0) { $args.Accounts = $resolvedAccounts }
# FR #1552: pass through prior PasswordFile / Launcher when still on disk (FR #3639: no OperatorsFile).
if ($priorId -and $priorId.PasswordFile -and (Test-Path -LiteralPath $priorId.PasswordFile)) {
    $args.PasswordFile = $priorId.PasswordFile
}
if ($priorId -and $priorId.Launcher -and (Test-Path -LiteralPath $priorId.Launcher)) {
    $args.Launcher = $priorId.Launcher
}

# Patch launcher path expectation: Install-AircConsole looks beside itself
try {
    & $installLegacy @args
} catch {
    Write-Host "ERROR Install-AircConsole: $($_.Exception.Message)"
    # FR #3395 / #3515 / #3584: local MSI log + redacted intake when crash-report allows (Report kept on client purge).
    # Set the flag even if Send throws so the outer catch does not double-file.
    $script:AircInstallFailReported = $true
    try {
        [void](Send-BobiverseAircInstallFailureIntake -InstallRoot $InstallRoot -ScriptsDir $here `
            -Title 'airc install: Install-AircConsole failed' `
            -Body $_.Exception.Message)
    } catch {
        Write-Host ("WARN FR #3515 Install-AircConsole failure intake: {0}" -f $_.Exception.Message)
    }
    throw
}

# Prefer one console per box: remove leftover agentic_irc AircConsole (distinct UpgradeCode).
Remove-BobiverseLegacyService -Name 'AircConsole' -Nssm $Nssm

# FR #3289 / FR #3394 / FR #3678 / FR #3716: one Full -Recurse -Force FailClosed before
# Start-Service. -Force walks children after the early root-only protect (FR #3716
# otherwise skips the ACL walk when the root is already locked). Without -Force,
# upgrades that only re-protect an already-locked tree stay seconds (skip takeown + walk).
Protect-BobiverseInstallTree -Path $InstallRoot -Recurse -Force -FailClosed

# FR #3394: start only after the tree is locked (Install-AircConsole ran with -NoStart).
if (-not $NoStart) {
    Write-Host 'INFO FR #3394 starting Airc after Protect FailClosed'
    $prevEa = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        Invoke-BobiverseAircFleetServiceControl -Action 'start'
    } catch {
        $detail = Format-BobiverseServiceStartError -ServiceName 'Airc' -ErrorMessage $_.Exception.Message
        Write-BobiverseMsiInstallLog -Product airc -Message ("start-fail service=Airc $detail")
        throw ("Airc fleet start failed: {0}" -f $detail)
    } finally {
        $ErrorActionPreference = $prevEa
    }
    # FR #13966 / APIDEV: post-hide status uses Get-Service on Airc; do not run hide while STARTPENDING.
    if (Get-Command Wait-BobiverseAircFleetServiceState -ErrorAction SilentlyContinue) {
        if (-not (Wait-BobiverseAircFleetServiceState -Want RUNNING -Seconds 90)) {
            throw 'FR #13966: Airc fleet service did not reach RUNNING within 90s after start (post-hide FR #11051 guard)'
        }
    }
    # FR #7878: a missing exe or a service that did not start, with a third-party AV, names that AV.
    $aircExe = Join-Path $InstallRoot 'airc\airc.exe'
    $svcErr = ''
    if (Get-Command Test-BobiverseAircFleetServiceRunning -ErrorAction SilentlyContinue) {
        if (-not (Test-BobiverseAircFleetServiceRunning)) { $svcErr = 'Cannot start service Airc' }
    } elseif ((Get-BobiverseAircFleetServiceState) -ne 'RUNNING') {
        $svcErr = 'Cannot start service Airc'
    }
    if (Test-Path -LiteralPath $avEx) {
        # powershell -File so the script's exit 2 does not end this installer (nested exit kills the caller).
        $avArgs = @(
            '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', $avEx,
            '-Product', 'airc', '-UpdateLog', $avUpdateLog,
            '-AssertExePath', $aircExe, '-AssertServiceError', $svcErr,
            '-InstallRoot', $InstallRoot, '-ScriptsDir', $here
        )
        foreach ($p in @($avPaths)) { $avArgs += @('-Paths', [string]$p) }
        $avArgs += @('-Processes', 'airc.exe')
        if ($env:BOB_OUTBOX) { $avArgs += @('-ShopOutbox', $env:BOB_OUTBOX) }
        & powershell.exe @avArgs
        if ($LASTEXITCODE -eq 2) {
            throw 'FR #7878 airc.exe missing or Airc did not start while a third-party antivirus is present'
        }
    }
    # AIRC-HIDE-03 / FR #9131 setter; FR #11024 redesign (no BA/SU deny). FR #11051 post-hide RUNNING check.
    if ($hasNativeAircHost -and (Get-Command Set-BobiverseAircServicesMscHide -ErrorAction SilentlyContinue)) {
        Set-BobiverseAircServicesMscHide -Name 'Airc'
        $ctrlAfterHide = Join-Path $here 'Invoke-AircServiceControl.ps1'
        if (Test-Path -LiteralPath $ctrlAfterHide) {
            $statusOut = & $ctrlAfterHide -Action status -QueryName 'Airc' 2>&1 | Out-String
            if ($LASTEXITCODE -ne 0 -or "$statusOut" -notmatch '(?m)^RUNNING via=') {
                throw ("FR #11051 post-hide: helper status must report RUNNING via= (got exit=$LASTEXITCODE raw=" + ($statusOut -replace '\s+', ' ').Trim() + ')')
            }
        }
    }
} else {
    Write-Host 'INFO Install-Airc -NoStart set; service not started'
    if ($hasNativeAircHost -and (Get-Command Set-BobiverseAircServicesMscHide -ErrorAction SilentlyContinue)) {
        Set-BobiverseAircServicesMscHide -Name 'Airc'
    }
}

# FR #14171: SYSTEM task restarts Running-but-silent Airc (sc stop/start; 1056 class).
try {
    $regWd = Join-Path $here 'Register-AircSilentWatchdog.ps1'
    if (Test-Path -LiteralPath $regWd) {
        & $regWd -InstallRoot $InstallRoot
    } else {
        Write-Host 'WARN FR #14171 Register-AircSilentWatchdog.ps1 missing'
    }
} catch {
    Write-Host ("WARN FR #14171 airc watchdog task: {0}" -f $_.Exception.Message)
}

# ONE all-users Start Menu folder "Bobiverse" (shared with bob/jeeves); dedupes older scattered entries.
try {
    [void](Install-BobiverseStartMenu -Product airc -InstallRoot $InstallRoot -MachineId $MachineId)
} catch {
    Write-Host ("WARN Start Menu folder: {0}" -f $_.Exception.Message)
}

# FR #5737: deploy Sysinternals PsExec at install (pinned hash). MSI never bundles it
# (Sysinternals license forbids redistribute). LEGION uses the ProgramData copy only.
try {
    $deployPs = Join-Path $here 'Deploy-AircPsExec.ps1'
    if (Test-Path -LiteralPath $deployPs) {
        & $deployPs -Python $Python
        if ($LASTEXITCODE -notin @(0, $null)) {
            Write-Host ("WARN FR #5737 Deploy-AircPsExec exit={0} (LEGION needs install/update deploy)" -f $LASTEXITCODE)
        }
    } else {
        Write-Host 'WARN FR #5737 Deploy-AircPsExec.ps1 missing'
    }
} catch {
    Write-Host ("WARN FR #5737 Deploy-AircPsExec: {0}" -f $_.Exception.Message)
}

# FR #3292: durable install manifest for purge uninstall (paths + profile).
try {
    # FR #3652: LogsOnly - never Full-Recurse the shared ProgramData update\ tree here.
    $pd = Ensure-BobiverseProgramDataRoot -FailClosed -ProtectMode LogsOnly
    if (-not $pd) { throw 'Ensure-BobiverseProgramDataRoot returned empty' }
    $manPath = Join-Path $pd 'airc-install-manifest.json'
    $paths = @(
        $InstallRoot,
        $ConsoleHome,
        (Join-Path $InstallRoot 'config'),
        (Join-Path $InstallRoot 'logs'),
        (Join-Path $InstallRoot '.git'),
        (Join-Path $InstallRoot '.grok'),
        (Join-Path $InstallRoot '.cursor'),
        (Join-Path $env:ProgramData 'Bobiverse\update\airc')
    )
    if ($script:AircManifestPaths) { $paths = @($paths + @($script:AircManifestPaths)) }
    $paths = @($paths | Where-Object { $_ } | Select-Object -Unique)
    $man = [ordered]@{
        v            = 1
        product      = 'airc'
        profile      = $(if ($script:AircInstallProfile) { $script:AircInstallProfile } else { 'fleet' })
        agent_layer  = [bool]$script:AircWantAgentLayer
        purge_default = ($(if ($script:AircInstallProfile) { $script:AircInstallProfile } else { 'fleet' }) -in @('workstation', 'client'))
        install_root = $InstallRoot
        console_home = $ConsoleHome
        paths        = @($paths)
        updated      = (Get-Date).ToUniversalTime().ToString('o')
    }
    ($man | ConvertTo-Json -Depth 5) | Set-Content -LiteralPath $manPath -Encoding utf8
    Write-Host ("INFO FR #3292 wrote {0} profile={1} agent_layer={2}" -f $manPath, $man.profile, $man.agent_layer)
} catch {
    Write-Host ("WARN airc-install-manifest.json: {0}" -f $_.Exception.Message)
}

Write-Host 'INFO Install-Airc done (service Airc)'
Write-BobiverseMsiInstallLog -Product airc -Message 'install-ok'
$script:AircInstallOk = $true
} catch {
    # FR #3515 / #3584: outer catch covers Protect / ProgramData / VERSION / Start failures.
    # Skip intake when the nested Install-AircConsole catch already reported (same failure).
    try {
        Write-BobiverseMsiInstallLog -Product airc -Message ("install-fail $($_.Exception.Message)")
    } catch { }
    if (-not $script:AircInstallFailReported) {
        try {
            [void](Send-BobiverseAircInstallFailureIntake -InstallRoot $InstallRoot -ScriptsDir $here `
                -Title 'airc install: Install-Airc failed' `
                -Body $_.Exception.Message)
            $script:AircInstallFailReported = $true
        } catch {
            Write-Host ("WARN FR #3515 outer install-fail intake: {0}" -f $_.Exception.Message)
        }
    } else {
        Write-Host 'INFO FR #3584 skip outer install-fail intake (already reported by Install-AircConsole catch)'
    }
    # FR #3759: do not bare-throw here - PS 4.0 -File would still exit 0.
    $script:AircExitCode = 1
} finally {
    # FR #2564: best-effort Start-Service Airc after a failed RunInstall.
    if (-not $script:AircInstallOk) {
        [void](Restore-BobiverseServiceAfterFailedInstall -ServiceName 'Airc' -Product airc -Why 'Install-Airc-catch')
    }
}
# FR #3759: explicit exit after finally (finally still ran). Install-Airc.cmd reads %ERRORLEVEL%.
exit [int]$script:AircExitCode
