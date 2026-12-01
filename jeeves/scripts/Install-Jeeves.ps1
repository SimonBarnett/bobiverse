#Requires -Version 5.1
<#
.SYNOPSIS
  Clean-install ircJeeves (+ optional BobIrcd if Ergo present). Nick Jeeves.
#>
[CmdletBinding()]
param(
    [string]$Nssm = '',
    [string]$InstallRoot = '',   # '' = <discovered ai root>\jeeves (t780u)
    [string]$ServiceName = 'ircJeeves',
    [string]$Python = '',
    [string]$ChairHome = '',
    [string]$ErgoRoot = '',   # '' = <discovered ai root>\ergo (t780u)
    [switch]$SkipErgo,
    # v0.1.17: an existing Ergo (ergo.exe + ircd.yaml + BobIrcd service) is left completely alone
    # (an update must never restart or reconfigure the IRC server). -ForceErgo re-runs Install-BobIrcd.
    [switch]$ForceErgo,
    [switch]$NoStart,
    [switch]$ForceTools,
    [switch]$PromptServicePassword,
    [switch]$SkipCopy,
    # IRC operator credentials for the chair (DPAPI file <InstallRoot>\config\oper.cred).
    # Prompt-less: -OperFile <existing ergo-oper file>  OR  -OperName + env BOB_OPER_PASSWORD.
    # Without either, an existing config\oper.cred is kept, else Desktop\ergo-oper*.txt is used.
    [string]$OperFile = '',
    [string]$OperName = '',
    # NickServ account(s) Simon is verified under (comma list). Jeeves gives +o ONLY to a logged-in
    # nick whose services account matches (never on nick alone). Stored in <InstallRoot>\config\op-accounts.txt.
    [string]$OpAccounts = '',
    # #70: MSI public properties (msiexec ... SKIPERGO=1 SKIPCOPY=1) arrive as strings via RunInstall.
    [string]$MsiSkipErgo = '',
    [string]$MsiSkipCopy = '',
    # FR #2564: MSI ProductVersion forwarded by RunInstall for VERSION assert.
    [string]$MsiProductVersion = '',
    # FR #3290: MSI BOBIVERSE_SKIP_TOOLS=1 skips Install-BootstrapTools.
    [string]$MsiSkipTools = '',
    # FR #3291: MSI BOBIVERSE_CRASH_REPORT (0|off|local-only|1|full|no-log-tail; empty = preserve prior).
    [string]$CrashReport = ''
)

# #70: map MSI property strings onto the real switches (empty / unset = no-op).
if ($MsiSkipErgo -eq '1') { $SkipErgo = $true }
if ($MsiSkipCopy -eq '1') { $SkipCopy = $true }
# FR #2982: MSI heat payload wins for scripts/skills when ProductVersion is forwarded.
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
# t780u: no hard-coded C:\ai - the <drive>:\ai root is discovered on the fixed disks (BOB_AI_ROOT overrides).
if (-not $InstallRoot) { $InstallRoot = Join-Path (Get-BobiverseAiRoot -Create) 'jeeves' }
if (-not $ErgoRoot) { $ErgoRoot = Join-Path (Get-BobiverseAiRoot -Create) 'ergo' }


if (-not (Test-BobiverseIsAdmin)) {
    Request-BobiverseUacRelaunch -Bound $PSBoundParameters
}

$repoRoot = if ($splitRepo) { $splitRepo } else { Split-Path -Parent $here }
$bootstrap = Join-Path $here 'Install-BootstrapTools.ps1'
if (Test-Path -LiteralPath $bootstrap) {
    # FR #3290: BOBIVERSE_SKIP_TOOLS=1 / -MsiSkipTools 1 skips agent toolchain install.
    $skipTools = ($MsiSkipTools -eq '1') -or ($env:BOBIVERSE_SKIP_TOOLS -eq '1')
    if ($skipTools -and -not $ForceTools) {
        Write-Host 'INFO bootstrap-tools skipped (BOBIVERSE_SKIP_TOOLS) FR #3290'
        & $bootstrap -SkipTools
    } elseif ($ForceTools) {
        & $bootstrap -ForceTools
    } else {
        & $bootstrap
    }
}

$Nssm = Resolve-BobiverseNssm -Preferred $Nssm -ScriptDir $here
if (-not $Nssm) { throw 'nssm missing - pack third_party\nssm\win64\nssm.exe or pass -Nssm' }
# FR #5150: MSI upgrade ships jeeves.exe; missing python must not 1603 RunInstall.
if (-not $Python) { $Python = Resolve-BobiversePython -AllowMissing }
# Chair home: under MSI LocalSystem, $env:USERPROFILE is often C:\Users\Default - that
# breaks DPAPI identity and loses the real Administrator chair. Prefer an existing
# Admin chair, else InstallRoot\home-jeeves (issue: win-mpre cutover 2026-09-29).
if (-not $ChairHome) {
    $adminChair = Join-Path $env:SystemDrive 'Users\Administrator\.jeeves'
    if (Test-BobiverseIsLocalSystem) {
        if (Test-Path -LiteralPath $adminChair) {
            $ChairHome = $adminChair
            Write-Host "INFO LocalSystem using existing Admin ChairHome=$ChairHome"
        } else {
            $ChairHome = Join-Path $InstallRoot 'home-jeeves'
            Write-Host "INFO LocalSystem ChairHome=$ChairHome (avoid Default profile)"
        }
    } else {
        $ChairHome = Join-Path $env:USERPROFILE '.jeeves'
    }
}
New-Item -ItemType Directory -Force -Path $ChairHome | Out-Null
if (Test-BobiverseIsLocalSystem) {
    $adminDigest = Join-Path $env:SystemDrive 'Users\Administrator\.bobiverse'
    if (Test-Path -LiteralPath $adminDigest) {
        $digestHome = $adminDigest
    } else {
        $digestHome = Join-Path $InstallRoot 'home'
    }
} else {
    $digestHome = Join-Path $env:USERPROFILE '.bobiverse'
}
New-Item -ItemType Directory -Force -Path $digestHome | Out-Null

# #53: first-run migration of the pre-0.1.15 ~\.agentic-irc-* homes into the jeeves/bobiverse homes
# (copy only; the old homes stay as backup). The chair also repeats this on first start.
$cfgDir = Join-Path $InstallRoot 'config'
New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null
$homeMigrate = Join-Path $here 'bob_home.py'
if ((Test-Path -LiteralPath $homeMigrate) -and $Python) {
    try {
        & $Python $homeMigrate migrate --chair-home $ChairHome --digest-home $digestHome --config-dir $cfgDir
    } catch {
        Write-Host "WARN home migration: $($_.Exception.Message)"
    }
}

# FR #2564: CA log under ProgramData\Bobiverse\logs even when UI msiexec omitted /l*v.
Write-BobiverseMsiInstallLog -Product jeeves -Message ("install-begin service=$ServiceName installRoot=$InstallRoot msiVer=$MsiProductVersion")
$script:JeevesInstallOk = $false
# FR #9945: chair-host probe must not throw into Disable. On probe failure leave ircJeeves untouched.
$script:InstallChairService = $null
try {
    $script:InstallChairService = [bool](Test-BobiverseIsChairHost)
} catch {
    Write-Host ("WARN FR #9945 Test-BobiverseIsChairHost failed: {0} - leaving ircJeeves untouched" -f $_.Exception.Message)
}
if ($script:InstallChairService -eq $false) {
    Write-Host ("INFO FR #6947 chair host is {0}; this host is {1} - will not create or enable ircJeeves" -f (Get-BobiverseChairHost), (Get-BobiverseThisMachineId))
}
try {

# FR #6947: only the chair host creates/enables ircJeeves. Seats disable a leftover, never delete.
# FR #9945: $null probe (throw) skips both create and Disable.
if ($script:InstallChairService -eq $true) {
    # Clean prior ircJeeves + remove legacy gh-Jeeves chair (both fight for nick Jeeves)
    Remove-BobiverseService -Nssm $Nssm -Name $ServiceName
    Remove-BobiverseLegacyService -Name 'BobJeeves' -Nssm $Nssm
    Get-ScheduledTask -TaskName 'BobJeeves-chair' -ErrorAction SilentlyContinue | Unregister-ScheduledTask -Confirm:$false
} elseif ($script:InstallChairService -eq $false) {
    Disable-BobiverseStrayChairService -Name $ServiceName
} else {
    Write-Host "WARN FR #9945 chair-host probe inconclusive; not calling Disable-BobiverseStrayChairService"
}
# Lay tree: copy scripts + skills into InstallRoot (skip when MSI already staged - issue #2)
New-Item -ItemType Directory -Force -Path (Join-Path $InstallRoot 'scripts'), (Join-Path $InstallRoot 'config') | Out-Null
if (-not $SkipCopy) {
    Copy-BobiverseTree -Source $here -Destination (Join-Path $InstallRoot 'scripts') -ContentsOnly
}
Copy-BobiverseVersion -InstallRoot $InstallRoot -RepoRoot $repoRoot -MsiProductVersion $MsiProductVersion
# FR #2564: fail closed when MSI ProductVersion disagrees with the laid VERSION file.
Assert-BobiverseInstallVersion -InstallRoot $InstallRoot -ExpectedVersion $MsiProductVersion -Product jeeves

# FR #3291: optional crash-report.json from MSI BOBIVERSE_CRASH_REPORT (preserve prior when empty).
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
    } elseif ($null -ne $priorCr) {
        Write-Host ("INFO FR #3291 keep prior {0}" -f $crPath)
    }
    if ($null -ne $crObj) {
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $crPath) | Out-Null
        ($crObj | ConvertTo-Json) | Set-Content -LiteralPath $crPath -Encoding utf8
        Write-Host ("INFO FR #3291 wrote {0} enabled={1} mode={2}" -f $crPath, $crObj.enabled, $crObj.mode)
    }
} catch {
    Write-Host ("WARN crash-report.json: {0}" -f $_.Exception.Message)
}

Install-BobiverseAgentLayer -RepoRoot $repoRoot -InstallRoot $InstallRoot -Product 'jeeves'
$skillsSrc = Get-BobiverseRepoMergedDir -Root $repoRoot -Sub '.grok\skills'
if (Test-Path $skillsSrc) {
    $skillsDest = Join-Path $InstallRoot '.grok\skills'
    New-Item -ItemType Directory -Force -Path $skillsDest | Out-Null
    if (-not $SkipCopy) {
        Copy-BobiverseTree -Source $skillsSrc -Destination $skillsDest -ContentsOnly
    }
    Install-BobiverseSkills -RepoSkillsRoot $skillsDest -SkillNames (Get-BobiverseSkillNames -SkillsRoot $skillsDest -Product 'jeeves')
}
$jeevesExeEarly = Join-Path $InstallRoot 'jeeves\jeeves.exe'
if ($Python) {
    Install-BobiversePythonDeps -Python $Python
} elseif (Test-Path -LiteralPath $jeevesExeEarly -PathType Leaf) {
    Write-Host 'WARN FR #5150 python missing; jeeves.exe present - skip python deps'
} else {
    throw 'python.exe not found (run Install-BootstrapTools.ps1)'
}

# Seed operators for !register
$ops = Join-Path $ChairHome 'operators.txt'
if (-not (Test-Path -LiteralPath $ops)) {
    [IO.File]::WriteAllText($ops, "Simon`n", [Text.UTF8Encoding]::new($false))
}

# FR #4725 / FR #11302: seed resync-repos.txt + default medium focus on chair + digest.
$chPy = Join-Path $here 'chair_health.py'
if (-not (Test-Path -LiteralPath $chPy)) {
    $chPy = Join-Path $InstallRoot 'scripts\chair_health.py'
}
if ((Test-Path -LiteralPath $chPy) -and $Python) {
    try {
        $scriptsDir = Split-Path -Parent $chPy
        $seedPy = @"
from pathlib import Path
import sys
sys.path.insert(0, r'$scriptsDir')
import chair_health as c
c.ensure_resync_repos_file(Path(r'$ChairHome'))
c.ensure_resync_repos_file(Path(r'$digestHome'))
c.ensure_default_medium_focus(Path(r'$ChairHome'))
c.ensure_default_medium_focus(Path(r'$digestHome'))
print('ok')
"@
        $seedOut = & $Python -c $seedPy 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Host "INFO FR #4725 / #11302 seeded resync-repos.txt + default medium focus (chair + digest)"
        } else {
            Write-Host "WARN ensure resync-repos: $seedOut"
        }
    } catch {
        Write-Host "WARN ensure resync-repos: $($_.Exception.Message)"
    }
} else {
    $packList = Join-Path $repoRoot 'jeeves\defaults\resync-repos.txt'
    if (-not (Test-Path -LiteralPath $packList)) {
        $packList = Join-Path $InstallRoot 'defaults\resync-repos.txt'
    }
    if (Test-Path -LiteralPath $packList) {
        foreach ($h in @($ChairHome, $digestHome)) {
            $dest = Join-Path $h 'resync-repos.txt'
            if (-not (Test-Path -LiteralPath $dest)) {
                Copy-Item -LiteralPath $packList -Destination $dest -Force
            }
        }
        Write-Host "INFO FR #4725 copied pack resync-repos.txt (chair + digest when missing)"
    }
}

# Ergo payload: pack lays ergo\ under InstallRoot; BobIrcd AppDirectory is ErgoRoot (<ai root>\ergo)
if (-not $SkipErgo -and -not $ForceErgo -and
    (Test-Path -LiteralPath (Join-Path $ErgoRoot 'ergo.exe')) -and
    (Test-Path -LiteralPath (Join-Path $ErgoRoot 'ircd.yaml')) -and
    (Get-Service -Name 'BobIrcd' -ErrorAction SilentlyContinue)) {
    Write-Host 'INFO existing Ergo found - leaving ergo.exe, ircd.yaml and the BobIrcd service untouched (-ForceErgo to re-run Install-BobIrcd)'
    # #70: an ergo.exe hard-linked to the MSI payload bounces Ergo whenever the MSI rewrites its copy: unlink it (no restart).
    try { [void](Repair-BobiverseErgoHardlink -ErgoExe (Join-Path $ErgoRoot 'ergo.exe')) }
    catch { Write-Host "WARN ergo.exe hard-link repair skipped: $($_.Exception.Message)" }
    try {
        $ircdImg = [string](Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Services\BobIrcd' -Name ImagePath -ErrorAction Stop).ImagePath
        if ($ircdImg -and $ircdImg.ToLowerInvariant().Contains($InstallRoot.TrimEnd('\').ToLowerInvariant() + '\')) {
            Write-Host "WARN BobIrcd runs from the MSI-owned $ircdImg - upgrading FROM a pre-0.1.19 jeeves MSI replaces that file and bounces Ergo (0.1.19+ packs keep nssm.exe in place). Before that one upgrade, in a maintenance window: copy it to $ErgoRoot\nssm.exe, sc config BobIrcd binPath= `"$ErgoRoot\nssm.exe`", restart BobIrcd once (#70)."
        }
    } catch { }
    $SkipErgo = $true
}
if (-not $SkipErgo) {
    $packErgo = Join-Path $InstallRoot 'ergo'
    if (-not (Test-Path -LiteralPath (Join-Path $packErgo 'ergo.exe'))) {
        $packErgo = Join-Path $repoRoot 'ergo'
    }
    $installBobIrcd = Join-Path $here 'Install-BobIrcd.ps1'
    if (Test-Path -LiteralPath $installBobIrcd) {
        $ircdArgs = @{
            ErgoRoot    = $ErgoRoot
            NssmSource  = $Nssm
            NoStart     = $NoStart
        }
        if (Test-Path -LiteralPath (Join-Path $packErgo 'ergo.exe')) {
            $ircdArgs['PackErgoDir'] = $packErgo
        }
        & $installBobIrcd @ircdArgs
    } else {
        Write-Host 'WARN Install-BobIrcd.ps1 missing'
    }
}

$user = Resolve-BobiverseServiceUser
# FR #2301 / WP3: prefer one-file jeeves.exe (chair + in-proc HTTP). Legacy: powershell Start-Jeeves.ps1.
$jeevesExe = Join-Path $InstallRoot 'jeeves\jeeves.exe'
$useJeevesExe = Test-Path -LiteralPath $jeevesExe
$objectOk = $true
if (-not $script:InstallChairService) {
    Write-Host 'INFO FR #6947 skip nssm install/enable of ircJeeves on non-chair host'
    $useJeevesExe = $false
} else {
if ($useJeevesExe) {
    # FR #10096: chair does not bind :7700. Service BobWebhooks owns the listener.
    $appParams = "--chair-only --home `"$ChairHome`" --digest-home `"$digestHome`""
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('install', $ServiceName, $jeevesExe))
    # FR #2475: refuse missing exe; keep previous Application on failure
    $setApp = Set-BobiverseNssmApplicationSafe -Nssm $Nssm -ServiceName $ServiceName -NewApplication $jeevesExe -AppDirectory $InstallRoot
    if (-not $setApp.Ok) {
        Write-Host "WARN FR#2475 keeping previous Application=$($setApp.Application); falling back to Start-Jeeves.ps1 launcher"
        $useJeevesExe = $false
    } else {
        [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppParameters', $appParams))
        Write-Host "INFO ircJeeves Application=jeeves.exe (FR #2301 WP3 cutover; FR #2475 safe set)"
        # FR #2524: refuse empty mode params (NSSM Restart would bare-loop jeeves.exe).
        if (-not $appParams -or $appParams -notmatch '(?i)--chair-only') {
            throw "Install-Jeeves: AppParameters must include --chair-only (FR #10096); got '$appParams'"
        }
    }
}
if (-not $useJeevesExe) {
    $launcher = Join-Path $InstallRoot 'scripts\Start-Jeeves.ps1'
    # No -Python in AppParameters (spaces break NSSM quoting - issue #3)
    $appParams = "-NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -ChairHome `"$ChairHome`" -RepoRoot `"$InstallRoot`""
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('install', $ServiceName, 'powershell.exe'))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'Application', 'powershell.exe'))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppDirectory', (Join-Path $InstallRoot 'scripts')))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppParameters', $appParams))
    Write-Host 'INFO ircJeeves Application=powershell Start-Jeeves.ps1 (legacy; no jeeves\jeeves.exe)'
}
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'DisplayName', 'bobiverse Jeeves chair'))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'Start', 'SERVICE_AUTO_START'))
# FR #1055: Restart on Default and on exit 0 (graceful quit).
Set-BobiverseNssmAppExitRestart -Nssm $Nssm -ServiceName $ServiceName -RestartDelayMs 2000
# Keep crash loops out of the airc console pipe - always log to files.
$logsDir = Join-Path $InstallRoot 'logs'
New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppStdout', (Join-Path $logsDir 'stdout.log')))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppStderr', (Join-Path $logsDir 'stderr.log')))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppStdoutCreationDisposition', '4'))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppStderrCreationDisposition', '4'))
# FR #9896: rotate NSSM stdout/stderr (walrus stdout.log grew ~64MB with AppRotate* unset).
Set-BobiverseNssmAppRotate -Nssm $Nssm -ServiceName $ServiceName
# Issue #6: never Get-Credential under msiexec /qn (UserInteractive can still be $true).
$doPrompt = $PromptServicePassword -or (
    -not (Test-BobiverseMsiOrQuiet) -and [Environment]::UserInteractive -and -not (Test-BobiverseIsLocalSystem)
)
[void](Import-BobiverseErgoPassword -InstallRoot $InstallRoot -HomeDir $ChairHome)
$objectOk = Set-BobiverseServiceObjectName -Nssm $Nssm -ServiceName $ServiceName -User $user `
    -InstallRoot $InstallRoot -PromptIfMissing:$doPrompt -AllowLocalSystem

$envLines = @("BOB_DIGEST_HOME=$digestHome", "BOB_HOME=$ChairHome", "BOB_CONFIG_DIR=$cfgDir")
if ($env:BOB_IRC_PASSWORD) { $envLines += "BOB_IRC_PASSWORD=$($env:BOB_IRC_PASSWORD)" }
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppEnvironmentExtra', ($envLines -join "`n")))
}

if ($OpAccounts.Trim()) {
    $opFile = Join-Path $cfgDir 'op-accounts.txt'
    Set-Content -LiteralPath $opFile -Value (($OpAccounts -split '[,;\s]+' | Where-Object { $_ }) -join "`r`n") -Encoding ASCII
    Write-Host "INFO op accounts written to $opFile"
}

if (-not $objectOk) {
    $logonPs1 = Join-Path $InstallRoot 'scripts\Complete-BobiverseServiceLogon.ps1'
    $desk = [Environment]::GetFolderPath('Desktop')
    if (Test-Path -LiteralPath $logonPs1) {
        New-BobiverseShortcut -LinkPath (Join-Path $desk 'Complete bobiverse service logon.lnk') `
            -TargetPath 'powershell.exe' `
            -Arguments "-NoProfile -ExecutionPolicy Bypass -File `"$logonPs1`" -Product jeeves -InstallRoot `"$InstallRoot`"" `
            -WorkingDirectory (Join-Path $InstallRoot 'scripts') `
            -Description 'Set ircJeeves ObjectName password'
    }
}
# ONE all-users Start Menu folder "Bobiverse" (shared with bob/airc); dedupes older scattered entries.
try {
    [void](Install-BobiverseStartMenu -Product jeeves -InstallRoot $InstallRoot `
            -NeedLogon:((-not $objectOk) -and (Test-Path -LiteralPath (Join-Path $InstallRoot 'scripts\Complete-BobiverseServiceLogon.ps1'))))
} catch {
    Write-Host ("WARN Start Menu folder: {0}" -f $_.Exception.Message)
}
# Prefer Ergo up before chair when both are installed
# IIS rewrite -> bobcallback :7700 (report/git/intake/jira)
$installWh = Join-Path $here 'Install-BobWebhooks.ps1'
if (Test-Path -LiteralPath $installWh) {
    # FR #8887: keep publish backups under the install root, never inside IIS www.
    try { & $installWh -BackupRoot $InstallRoot } catch {
        Write-Host "WARN Install-BobWebhooks: $($_.Exception.Message)"
    }
}

# Chair IRC-operator credentials (DPAPI machine scope). Status only; the value is never printed.
$operPy = Join-Path $here 'chair_oper.py'
if (Test-Path -LiteralPath $operPy) {
    if (-not $Python) {
        Write-Host 'WARN FR #5150 skip oper provisioning (python missing)'
    } else {
    try {
        $opArgs = @($operPy, 'provision', '--config-dir', $cfgDir)
        if ($OperFile) { $opArgs += @('--oper-file', $OperFile) }
        if ($OperName) { $opArgs += @('--name', $OperName) }
        & $Python @opArgs
    } catch {
        Write-Host "WARN oper provisioning: $($_.Exception.Message)"
    }
    }
}
# Supervised BobCallback (ONSTART) - FR #1316: same account as digest home owner (not SYSTEM).
# FR #2301 / WP3: when ircJeeves runs jeeves.exe (in-proc HTTP), do not register a second Python BobCallback owner.
if (-not $script:InstallChairService) {
    Write-Host 'INFO FR #6947 skip BobCallback task on non-chair host'
} elseif ($useJeevesExe) {
    # FR #10096: IIS proxies /bob/v1/* to 127.0.0.1:7700. That listener is BobWebhooks, not ircJeeves.
    $whName = 'BobWebhooks'
    $sup = Join-Path $InstallRoot 'scripts\Start-BobCallbackSupervised.ps1'
    if (-not (Test-Path -LiteralPath $sup)) { $sup = Join-Path $PSScriptRoot 'Start-BobCallbackSupervised.ps1' }
    $whParams = "-NoProfile -ExecutionPolicy Bypass -File `"$sup`" -DigestHome `"$digestHome`" -Port 7700"
    # Re-running Install-Jeeves must set the existing service. nssm install throws when it exists.
    $whSvc = Get-Service -Name $whName -ErrorAction SilentlyContinue
    if (-not $whSvc) {
        [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('install', $whName, 'powershell.exe'))
    }
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $whName, 'Application', 'powershell.exe'))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $whName, 'AppDirectory', (Split-Path -Parent $sup)))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $whName, 'AppParameters', $whParams))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $whName, 'DisplayName', 'bobiverse webhooks'))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $whName, 'Start', 'SERVICE_AUTO_START'))
    Set-BobiverseNssmAppExitRestart -Nssm $Nssm -ServiceName $whName -RestartDelayMs 2000
    # Chair still holds :7700 until it is stopped. Release the port, then start BobWebhooks
    # before the later Start-Service ircJeeves (--chair-only) so intake does not go 502.
    if (-not $NoStart) {
        $chairNow = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
        if ($chairNow -and $chairNow.Status -eq 'Running') {
            Stop-Service -Name $ServiceName -Force -ErrorAction SilentlyContinue
        }
        Start-Service -Name $whName -ErrorAction Stop
    }
    Write-Host 'INFO FR #10096 service BobWebhooks owns 127.0.0.1:7700; ircJeeves is --chair-only'
    Write-Host 'INFO skipping Python BobCallback scheduled task (BobWebhooks owns :7700; FR #10096)'
    try {
        $existingCb = Get-ScheduledTask -TaskName 'BobCallback' -ErrorAction SilentlyContinue
        if ($existingCb) {
            Unregister-ScheduledTask -TaskName 'BobCallback' -Confirm:$false -ErrorAction SilentlyContinue
            Write-Host 'INFO removed legacy BobCallback scheduled task (WP3 cutover)'
        }
    } catch {
        Write-Host "WARN BobCallback unregister: $($_.Exception.Message)"
    }
} else {
# Supervised BobCallback (ONSTART) - FR #1316: same account as digest home owner (not SYSTEM).
# SYSTEM + --home C:\Users\Administrator\.bobiverse wedges :7700 via cross-principal digest.lock/ACL.
try {
    $pyCb = if ($Python) { $Python } else { Resolve-BobiversePython }
    $cbScript = Join-Path $InstallRoot 'scripts\bobcallback.py'
    $regCb = Join-Path $InstallRoot 'scripts\Register-BobCallbackTask.ps1'
    if (-not (Test-Path -LiteralPath $regCb)) {
        $regCb = Join-Path $PSScriptRoot 'Register-BobCallbackTask.ps1'
    }
    # MRB #1353: when digest home is Admin .bobiverse (or install is LocalSystem), force RunAsUser=Administrator
    # - never pass $env:USERNAME blindly (MSI/LocalSystem can yield SYSTEM / machine$ and recreate the wedge).
    $cbRunAs = if ($env:USERNAME) { $env:USERNAME } else { 'Administrator' }
    $adminDigestNorm = (Join-Path $env:SystemDrive 'Users\Administrator\.bobiverse')
    if (
        (Test-BobiverseIsLocalSystem) -or
        ($digestHome -and ([string]$digestHome).Equals($adminDigestNorm, [System.StringComparison]::OrdinalIgnoreCase))
    ) {
        $cbRunAs = 'Administrator'
    }
    if (Test-Path -LiteralPath $regCb) {
        $regArgs = @{
            DigestHome = $digestHome
            Python     = $pyCb
            ScriptPath = $cbScript
            RunAsUser  = $cbRunAs
            Port       = 7700
        }
        if (-not $NoStart) { $regArgs['Start'] = $true }
        & $regCb @regArgs
    } else {
        # Fallback: Interactive current user (never SYSTEM against Admin home).
        $tr = "`"$pyCb`" -u `"$cbScript`" --home `"$digestHome`" --bind 127.0.0.1 --port 7700"
        $ru = $cbRunAs
        schtasks /Create /TN BobCallback /SC ONSTART /RU $ru /IT /RL HIGHEST /F /TR $tr | Out-Null
        Write-Host ("INFO registered scheduled task BobCallback runAs={0} (FR #1316 fallback)" -f $ru)
        if (-not $NoStart) {
            schtasks /Run /TN BobCallback 2>&1 | Out-Null
        }
    }
    # v0.1.16 / FR #7467: report/intake/jira need no password. Optional Git HMAC file
    # (<BOB_CONFIG_DIR>\github-webhook.secret) is preserved across upgrades  -  never generated here.
    $gitWhSec = Join-Path $cfgDir 'github-webhook.secret'
    if (Test-Path -LiteralPath $gitWhSec) {
        Write-Host "INFO git webhook secret present (preserved): $gitWhSec"
    } else {
        Write-Host 'INFO webhooks: no password/secret required (roster-gated by the machine list Jeeves publishes); optional github-webhook.secret not set'
    }
    $ghTok = Join-Path $cfgDir 'github.token'
    if (-not (Test-Path -LiteralPath $ghTok)) {
        # OPTIONAL. Receiving GitHub/Jira/bob webhooks needs no token; it is only used to FILE issues from
        # intake/jira. Without it filings wait in the durable intake outbox (or use an existing `gh auth login`).
        Write-Host "INFO github token not set ($ghTok) - optional; webhooks work without it, issue filing queues in the intake outbox"
    } else {
        & icacls $ghTok /inheritance:r /grant:r 'NT AUTHORITY\SYSTEM:(F)' 'BUILTIN\Administrators:(F)' 2>&1 | Out-Null
        Write-Host "INFO github token present: $ghTok"
    }
    # Chair background jobs run INSIDE ircJeeves (no extra task/service): webhook health probe every 30 min
    # (webhook-health.json, announces #bobiverse only on up<->down) and authenticated FR/MRB resync every 15 min
    # using the token above (source logged once to <chair home>\resync-token-source.log; value never logged).
    Write-Host 'INFO chair jobs: webhook-health probe 30 min + GitHub resync 15 min (inside ircJeeves; token source logged once)'
} catch {
    Write-Host "WARN BobCallback task: $($_.Exception.Message)"
}
}

if (-not $SkipErgo -and -not $NoStart) {
    $ircd = Get-Service -Name 'BobIrcd' -ErrorAction SilentlyContinue
    if ($ircd -and $ircd.Status -ne 'Running') {
        Start-Service -Name 'BobIrcd' -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    }
}

if ((-not $NoStart) -and $script:InstallChairService) {
    try {
        Start-Service $ServiceName -ErrorAction Stop
        Start-Sleep -Seconds 2
    } catch {
        Write-Host "WARN Start-Service $ServiceName failed: $($_.Exception.Message) - complete service logon then start"
        $report = Join-Path $here 'Report-BobiverseIntakeIssue.ps1'
        if (Test-Path -LiteralPath $report) {
            try {
                & $report -Title "jeeves install: Start-Service $ServiceName failed" -Body $_.Exception.Message -InstallRoot $InstallRoot
            } catch {}
        }
    }
}
# FR #9136: skill-dag MCP must live under InstallRoot\scripts (not borrow C:\ai\bob).
# Ensure from the flat UNION $here / split repo even when SkipCopy kept an older MSI payload.
try {
    $dagSrcRoot = if ($splitRepo) { $splitRepo } else { $repoRoot }
    $dag = Ensure-BobiverseSkillDagScripts -InstallRoot $InstallRoot -SourceRoot $dagSrcRoot -SourceScripts $here
    if ($dag.Ok) {
        Write-Host ("INFO FR #9136 skill-dag scripts: {0}" -f $dag.Reason)
    } else {
        Write-Host ("WARN FR #9136 skill-dag scripts: {0}" -f $dag.Reason)
    }
    $mcp = Write-BobiverseInstallSkillDagMcp -InstallRoot $InstallRoot -Python $Python
    if ($mcp.Ok) {
        Write-Host ("INFO FR #9136 skill-dag mcp.json: {0}" -f $mcp.Path)
    } else {
        Write-Host ("WARN FR #9136 skill-dag mcp.json: {0}" -f $mcp.Reason)
    }
} catch {
    Write-Host ("WARN FR #9136 skill-dag install: {0}" -f $_.Exception.Message)
}

Get-Service $ServiceName, BobIrcd -ErrorAction SilentlyContinue | Format-Table Name, Status, StartType -AutoSize
Write-Host 'INFO Install-Jeeves done'
Write-BobiverseMsiInstallLog -Product jeeves -Message 'install-ok'
$script:JeevesInstallOk = $true
} catch {
    Write-BobiverseMsiInstallLog -Product jeeves -Message ("install-fail $($_.Exception.Message)")
    throw
} finally {
    # FR #2564: if RunInstall blew up after Remove-BobiverseService, try Start-Service when SCM entry exists.
    if (-not $script:JeevesInstallOk) {
        [void](Restore-BobiverseServiceAfterFailedInstall -ServiceName $ServiceName -Product jeeves -Why 'Install-Jeeves-catch')
    }
}
