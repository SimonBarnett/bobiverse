#Requires -Version 5.1
<#
.SYNOPSIS
  Clean-install ircBob + desktop/Start Menu icons. Nick Bob-{MachineId}.
#>
[CmdletBinding()]
param(
    [string]$Nssm = '',
    [string]$InstallRoot = '',   # '' = <discovered ai root>\bob (t780u)
    [string]$ServiceName = 'ircBob',
    [string]$Python = '',
    [string]$MachineId = '',
    [string]$BobHome = '',
    # Ergo host baked into the service command line (Start-Bob.ps1 -IrcHost -> irc_agent --host). Default irc.ntsa.uk.
    [string]$IrcHost = '',
    [switch]$NoStart,
    [switch]$ForceTools,
    [switch]$SkipIcons,
    [switch]$SkipWatchAgentHealth,
    [switch]$SkipTray,
# #32: start the tray WITHOUT Stop-BobSystrayPriorAgents (which kills grok.exe seats, Grok Bot,
# Watch-AgentHealth). Implied under msiexec/quiet installs; or set env BOBIVERSE_NO_TIDY=1.
[switch]$SkipTidy,
    [switch]$PromptServicePassword,
    [switch]$SkipCopy,
    # #70: MSI public property SKIPCOPY=1 arrives via RunInstall as a string.
    [string]$MsiSkipCopy = '',
    # FR #2564: MSI ProductVersion forwarded by RunInstall for VERSION assert.
    [string]$MsiProductVersion = '',
    # FR #3290: MSI BOBIVERSE_SKIP_TOOLS=1 skips Install-BootstrapTools.
    [string]$MsiSkipTools = '',
    # FR #3291: MSI BOBIVERSE_CRASH_REPORT (0|off|local-only|1|full|no-log-tail; empty = preserve prior).
    [string]$CrashReport = ''
)

# #70: map MSI property strings onto the real switches (empty / unset = no-op).
if ($MsiSkipCopy -eq '1') { $SkipCopy = $true }
# FR #2982: MSI RunInstall already heat-laid scripts/tools/skills/worker. When
# InstallRoot is also a sparse git work tree (dirty/behind), repo-layout copies
# would overwrite the payload with stale checkout bytes. ProductVersion set => SkipCopy.
if (([string]$MsiProductVersion).Trim() -match '^\d+\.\d+\.\d+') {
    if (-not $SkipCopy) {
        Write-Host ("INFO FR #2982 MSI ProductVersion={0} -> SkipCopy (keep MSI-laid scripts/tools/skills)" -f $MsiProductVersion.Trim())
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
if (-not $InstallRoot) { $InstallRoot = Join-Path (Get-BobiverseAiRoot -Create) 'bob' }
else { $InstallRoot = $InstallRoot.Trim().TrimEnd('.', '\', '/') }
try { $InstallRoot = [IO.Path]::GetFullPath($InstallRoot) } catch { }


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

if (-not $MachineId) {
    $MachineId = ($env:BOB_MACHINE_ID | Where-Object { $_ -and $_.Trim() } | Select-Object -First 1)
}
if (-not $MachineId) {
    $MachineId = ($env:COMPUTERNAME -replace '[^A-Za-z0-9_-]+', '-').Trim('-_').ToLowerInvariant()
} else {
    $MachineId = ($MachineId -replace '[^A-Za-z0-9_-]+', '-').Trim('-_').ToLowerInvariant()
}
if (-not $MachineId) { throw 'MachineId required' }
$nick = "Bob-$MachineId"
Write-Host "INFO MachineId=$MachineId nick=$nick"

$Nssm = Resolve-BobiverseNssm -Preferred $Nssm -ScriptDir $here
if (-not $Nssm) { throw 'nssm missing' }
# FR #5150: MSI upgrade ships scripts\bob-ear.exe. Missing python (SYSTEM PATH
# after soft-fail bootstrap) must not 1603 the CA when the frozen ear is present.
# FR #7020: resolve with registry/py/PATH/stamp; warn clearly when missing under MSI.
if (-not $Python) { $Python = Resolve-BobiversePython -AllowMissing -InstallRoot $InstallRoot }
if ($Python) {
    try { [void](Write-BobiversePythonStamp -InstallRoot $InstallRoot -PythonExe $Python) } catch { }
    Write-Host ("INFO FR #7020 python=$Python")
} else {
    Write-Host 'WARN FR #7020 python.exe not resolvable as this principal - set BOBIVERSE_PYTHON after install or Install-BootstrapTools.ps1'
}
$user = Resolve-BobiverseServiceUser

# FR #3904: read prior identity BEFORE Remove-BobiverseService (airc FR #1552 pattern).
# 0.1.22 may have baked -BobHome to %USERPROFILE%\.bobiverse; MSI LocalSystem defaults
# to InstallRoot\home and must migrate nickserv.password into that home.
$priorAppParams = Get-BobiverseServiceAppParameters -ServiceName $ServiceName
$priorBobHome = Get-BobiverseAppParam -AppParameters $priorAppParams -Name 'BobHome'
$hadPriorService = [bool](Get-Service -Name $ServiceName -ErrorAction SilentlyContinue) -or [bool]$priorAppParams
$hadPriorInstall = $hadPriorService -or (Test-Path -LiteralPath (Join-Path $InstallRoot 'VERSION'))
if (-not $BobHome) {
    if (-not $user -or (Test-BobiverseIsLocalSystem)) {
        # Canonical service home under LocalSystem / MSI (issue #7 / FR #3904).
        # Prior -BobHome (often %USERPROFILE%\.bobiverse) is a migrate source only.
        $BobHome = Join-Path $InstallRoot 'home'
        if ($priorBobHome) {
            Write-Host "INFO FR #3904 LocalSystem BobHome=$BobHome (prior AppParameters BobHome kept as migrate source)"
        }
    } elseif ($priorBobHome -and (Test-Path -LiteralPath $priorBobHome)) {
        $BobHome = $priorBobHome
        Write-Host "INFO FR #3904 preserving prior BobHome from AppParameters"
    } else {
        # Profile of service user when known; else current profile
        $BobHome = Join-Path $env:USERPROFILE '.bobiverse'
    }
}
New-Item -ItemType Directory -Force -Path $BobHome | Out-Null

# FR #2564: CA log under ProgramData\Bobiverse\logs even when UI msiexec omitted /l*v.
Write-BobiverseMsiInstallLog -Product bob -Message ("install-begin service=$ServiceName installRoot=$InstallRoot msiVer=$MsiProductVersion")
$script:BobInstallOk = $false
try {

# FR #7177: preserve SYSTEM-readable OpenCode Go key from prior NSSM env before remove.
# Never echo or transcript the value - capture the line only.
$priorOpencodeGoApiKeyLine = $null
try {
    $priorEnvRaw = & $Nssm get $ServiceName AppEnvironmentExtra 2>$null
    if ($priorEnvRaw) {
        foreach ($line in @($priorEnvRaw)) {
            $t = [string]$line
            if ($t.StartsWith('BOB_OPENCODE_GO_API_KEY=')) {
                $priorOpencodeGoApiKeyLine = $t.TrimEnd()
                break
            }
        }
    }
} catch {
    $priorOpencodeGoApiKeyLine = $null
}

# Stop ear service; TipForm tray is restarted after icons (companion, not BobFleet task)
Remove-BobiverseService -Nssm $Nssm -Name $ServiceName

New-Item -ItemType Directory -Force -Path (Join-Path $InstallRoot 'scripts'), (Join-Path $InstallRoot 'config') | Out-Null
if (-not $SkipCopy) {
    Copy-BobiverseTree -Source $here -Destination (Join-Path $InstallRoot 'scripts') -ContentsOnly
}
Copy-BobiverseVersion -InstallRoot $InstallRoot -RepoRoot $repoRoot -MsiProductVersion $MsiProductVersion
# FR #2564: fail closed when MSI ProductVersion disagrees with the laid VERSION file.
Assert-BobiverseInstallVersion -InstallRoot $InstallRoot -ExpectedVersion $MsiProductVersion -Product bob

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

Install-BobiverseAgentLayer -RepoRoot $repoRoot -InstallRoot $InstallRoot -Product 'bob'
# t762u: worker\ + plan\ agent folders (skills/AGENTS). The MSI lays them (plus worker\bob-worker.exe); repo installs build them here. Never deletes plan\work.
if ((Test-Path -LiteralPath (Get-BobiverseRepoPath -Root $repoRoot -Rel 'bob-agents\worker\AGENTS.md')) -and ([IO.Path]::GetFullPath($repoRoot).TrimEnd('\') -ine [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\'))) {
    [void](Sync-BobiverseAgentFolders -RepoRoot $repoRoot -Destination $InstallRoot)
    if (-not (Test-Path -LiteralPath (Join-Path $InstallRoot 'worker\bob-worker.exe'))) {
        Write-Host 'INFO worker\bob-worker.exe not present (repo install): the tray Agent/Plan items need the MSI build (scripts\Build-BobWorker.ps1 builds it)'
    }
    # FR #1481: MSI ships scripts\bob-ear.exe; repo/dev trees fall back to python irc_agent.py until built.
    if (-not (Test-Path -LiteralPath (Join-Path $InstallRoot 'scripts\bob-ear.exe'))) {
        Write-Host 'INFO scripts\bob-ear.exe not present (repo install): ircBob uses python irc_agent.py until MSI or Build-BobEar.ps1 + Install-BobEarExe.ps1 (FR #1481)'
    }
}
# FR #8675 / BOB-10: stamp plan identity from installed VERSION + short HEAD (after sync; skip-safe when plan\ missing).
$planVer = ''
try {
    $vf = Join-Path $InstallRoot 'VERSION'
    if (Test-Path -LiteralPath $vf) { $planVer = ([string](Get-Content -LiteralPath $vf -TotalCount 1 -ErrorAction Stop)).Trim() }
} catch { }
$planCommit = ''
try { $planCommit = [string](& git -C $repoRoot rev-parse --short HEAD 2>$null | Select-Object -First 1) } catch { }
try { Write-BobiversePlanIdentity -Destination $InstallRoot -Version $planVer -Commit $planCommit.Trim() } catch {
    Write-Host ("WARN FR #8675 plan identity: {0}" -f $_.Exception.Message)
}

# TipForm tray payload (tools/src/assets/PIN) when installing from repo (MSI heat already staged)
$trayVendor = Get-BobiverseRepoPath -Root $repoRoot -Rel 'third_party\bob-tray'
if (-not (Test-Path -LiteralPath (Join-Path $trayVendor 'tools\Watch-BobTray.ps1'))) {
    $trayVendor = $null
}
if ($trayVendor) {
    # FR #2982: bob\tray under InstallRoot is the sparse checkout, not a separate vendor
    # tree - Test-BobiverseSamePath(trayVendor, InstallRoot) is false for that subdir and
    # previously re-laid stale tray tools over MSI-laid tools\.
    $trayUnderInstall = $false
    try {
        $tvFull = [IO.Path]::GetFullPath($trayVendor).TrimEnd('\')
        $irFull = [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\')
        $trayUnderInstall = (Test-BobiverseSamePath $trayVendor $InstallRoot) -or
            $tvFull.StartsWith($irFull + '\', [StringComparison]::OrdinalIgnoreCase)
    } catch { }
    if (-not $SkipCopy -and -not $trayUnderInstall) {
        foreach ($sub in @('tools', 'assets')) {
            $from = Join-Path $trayVendor $sub
            if (Test-Path -LiteralPath $from) {
                $to = Join-Path $InstallRoot $sub
                New-Item -ItemType Directory -Force -Path $to | Out-Null
                Copy-BobiverseTree -Source $from -Destination $to -ContentsOnly
            }
        }
        $traySrcMod = Join-Path $trayVendor 'src'
        if (Test-Path -LiteralPath (Join-Path $traySrcMod 'BobBridge.psd1')) {
            $srcDest = Join-Path $InstallRoot 'src'
            New-Item -ItemType Directory -Force -Path $srcDest | Out-Null
            Copy-Item -LiteralPath (Join-Path $traySrcMod 'BobBridge.psd1') -Destination (Join-Path $srcDest 'BobBridge.psd1') -Force
            Copy-Item -LiteralPath (Join-Path $traySrcMod 'BobBridge.psm1') -Destination (Join-Path $srcDest 'BobBridge.psm1') -Force
            foreach ($sub in @('Public', 'Private')) {
                $from = Join-Path $traySrcMod $sub
                if (Test-Path -LiteralPath $from) {
                    $to = Join-Path $srcDest $sub
                    New-Item -ItemType Directory -Force -Path $to | Out-Null
                    Copy-BobiverseTree -Source $from -Destination $to -ContentsOnly
                }
            }
        }
        foreach ($leaf in @('PIN.txt')) {
            $from = Join-Path $trayVendor $leaf
            if (Test-Path -LiteralPath $from) {
                Copy-Item -LiteralPath $from -Destination (Join-Path $InstallRoot $leaf) -Force
            }
        }
        foreach ($cfg in @('bobiverse.json', 'bob-seats.json', 'default.json', 'fleet-registry.json')) {
            $from = Join-Path $trayVendor "config\$cfg"
            if (Test-Path -LiteralPath $from) {
                Copy-Item -LiteralPath $from -Destination (Join-Path $InstallRoot "config\$cfg") -Force
            }
        }
        Write-Host "INFO TipForm tray -> $InstallRoot (tools/src/assets)"
        # t828u: the Acknowledge / Status dialogs are compiled exes (tools\bob-about.exe, tools\bob-status.exe); sources stay in <root>\dialogs.
        $dlgSrc = Join-Path $trayVendor 'dialogs'
        if (Test-Path -LiteralPath $dlgSrc) {
            Copy-BobiverseTree -Source $dlgSrc -Destination (Join-Path $InstallRoot 'dialogs') -ContentsOnly
            try {
                $bd = Join-Path $PSScriptRoot 'Build-BobDialogs.ps1'
                if (-not (Test-Path -LiteralPath $bd)) { $bd = Get-BobiverseRepoPath -Root $repoRoot -Rel 'scripts\Build-BobDialogs.ps1' }
                [void](& $bd -RepoRoot $repoRoot -OutDir (Join-Path $InstallRoot 'tools'))
            } catch { Write-Host ("WARN bob dialogs not compiled (the tray falls back to its PowerShell dialogs): {0}" -f $_.Exception.Message) }
        }
    }
} elseif (-not (Test-Path -LiteralPath (Join-Path $InstallRoot 'tools\Watch-BobTray.ps1'))) {
    Write-Host 'WARN TipForm Watch-BobTray missing under InstallRoot (pack/sync bob-tray)'
}
$skillsSrc = Get-BobiverseRepoMergedDir -Root $repoRoot -Sub '.grok\skills'
if (Test-Path $skillsSrc) {
    $skillsDest = Join-Path $InstallRoot '.grok\skills'
    New-Item -ItemType Directory -Force -Path $skillsDest | Out-Null
    if (-not $SkipCopy) {
        Copy-BobiverseTree -Source $skillsSrc -Destination $skillsDest -ContentsOnly
    }
    Install-BobiverseSkills -RepoSkillsRoot $skillsDest -SkillNames (Get-BobiverseSkillNames -SkillsRoot $skillsDest -Product 'bob')
}

$earExe = Join-Path $InstallRoot 'scripts\bob-ear.exe'
if ($Python) {
    Install-BobiversePythonDeps -Python $Python
} elseif (Test-Path -LiteralPath $earExe -PathType Leaf) {
    Write-Host 'WARN FR #5150 python missing; bob-ear.exe present - skip python deps'
} else {
    throw 'python.exe not found (run Install-BootstrapTools.ps1)'
}
# FR #3904: resolve Ergo PASS from sibling airc/jeeves when bob config is empty; seed local copy.
[void](Import-BobiverseErgoPassword -InstallRoot $InstallRoot -HomeDir $BobHome)
if (-not $env:BOB_IRC_PASSWORD) {
    Write-Host 'WARN BOB_IRC_PASSWORD unset - place config\ergo.password (or sibling airc/jeeves) before start (FR #3904 / issue #4)'
}

# FR #3904: migrate nickserv.password from prior/legacy homes into BobHome; fail closed on upgrade.
$legacyNs = @()
if ($priorBobHome) { $legacyNs += $priorBobHome }
$adminBob = Join-Path $env:SystemDrive 'Users\Administrator\.bobiverse'
if ($adminBob -notin $legacyNs) { $legacyNs += $adminBob }
$profileBob = if ($env:USERPROFILE) { Join-Path $env:USERPROFILE '.bobiverse' } else { '' }
if ($profileBob -and $profileBob -notin $legacyNs) { $legacyNs += $profileBob }
$nsResult = Ensure-BobiverseBobNickServPassword -BobHome $BobHome -InstallRoot $InstallRoot `
    -LegacyHomes $legacyNs -FailIfMissing:$hadPriorInstall
Write-Host ("INFO FR #3904 nickserv ok={0} migrated={1} reason={2}" -f $nsResult.Ok, $nsResult.Migrated, $nsResult.Reason)

# Quote-safe NSSM: no -Python path in AppParameters (issue #3); Start-Bob resolves python.
$launcher = Join-Path $InstallRoot 'scripts\Start-Bob.ps1'

[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('install', $ServiceName, 'powershell.exe'))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'Application', 'powershell.exe'))
# FR #5196: nssm install/re-register can leave AppDirectory unset (event 1030
# "Assuming startup directory C:\WINDOWS"). Always set it on install and upgrade.
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppDirectory', (Join-Path $InstallRoot 'scripts')))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'DisplayName', "bobiverse Bob ear ($MachineId)"))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'Start', 'SERVICE_AUTO_START'))
# FR #1055: Restart on Default and on exit 0 (graceful quit) - same pin as ircJeeves.
Set-BobiverseNssmAppExitRestart -Nssm $Nssm -ServiceName $ServiceName -RestartDelayMs 2000
# FR #3904: default stdout/stderr under install logs (flamingo NICKNAME_RESERVED was invisible).
$logsDir = Join-Path $InstallRoot 'logs'
New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppStdout', (Join-Path $logsDir 'stdout.log')))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppStderr', (Join-Path $logsDir 'stderr.log')))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppStdoutCreationDisposition', '4'))
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppStderrCreationDisposition', '4'))

# Issue #6: msiexec /qn is UserInteractive=$true but has no console - never Get-Credential unless -PromptServicePassword
# and not under MSI/quiet.
$doPrompt = $PromptServicePassword -or (
    -not (Test-BobiverseMsiOrQuiet) -and [Environment]::UserInteractive -and -not (Test-BobiverseIsLocalSystem)
)
$objectOk = Set-BobiverseServiceObjectName -Nssm $Nssm -ServiceName $ServiceName -User $user `
    -InstallRoot $InstallRoot -PromptIfMissing:$doPrompt -AllowLocalSystem

# Issue #7: LocalSystem must not bake the installing user's -BobHome; Start-Bob then picks InstallRoot\home.
if (-not $IrcHost) { $IrcHost = [string]$env:BOB_IRC_HOST }
if (-not $IrcHost) { $IrcHost = 'irc.ntsa.uk' }
$IrcHost = $IrcHost.Trim()
if ($IrcHost -notmatch '^[A-Za-z0-9][A-Za-z0-9.-]*$') { throw "invalid -IrcHost '$IrcHost'" }
$appParams = "-NoProfile -ExecutionPolicy Bypass -File `"$launcher`" -MachineId $MachineId -InstallRoot `"$InstallRoot`" -IrcHost $IrcHost"
if ($objectOk) {
    $appParams += " -BobHome `"$BobHome`""
} else {
    Write-Host "INFO LocalSystem ObjectName: omit -BobHome (issue #7; Start-Bob uses $InstallRoot\home)"
}
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppParameters', $appParams))

$envExtra = @(
    "BOB_MACHINE_ID=$MachineId"
)
if ($Python) {
    # FR #7020: pin resolved interpreter for LocalSystem child spawns (!build runner).
    $envExtra += "BOBIVERSE_PYTHON=$Python"
}
if ($env:BOB_IRC_PASSWORD) {
    # NSSM AppEnvironmentExtra multi-line: KEY=VAL each line
    $envExtra += "BOB_IRC_PASSWORD=$($env:BOB_IRC_PASSWORD)"
}
# FR #7177: re-apply prior BOB_OPENCODE_GO_API_KEY when present (never print value).
if ($priorOpencodeGoApiKeyLine -and $priorOpencodeGoApiKeyLine.StartsWith('BOB_OPENCODE_GO_API_KEY=')) {
    $envExtra += $priorOpencodeGoApiKeyLine
}
[void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppEnvironmentExtra', ($envExtra -join "`n")))
# t794u: the systray (interactive user) stops ircBob on Exit and restarts it on Start Systray.
[void](Grant-BobiverseServiceUserControl -Name $ServiceName)
# Watch-AgentHealth bundle -> Desktop (IF MISSING folder, or refresh scripts when pack present)
# FR #2523: when bob-worker.exe is present, do not (re)install Desktop Watch-AgentHealth - shop seats are bob-worker only.
if (-not $SkipWatchAgentHealth) {
    $bobWorkerExe = Join-Path $InstallRoot 'worker\bob-worker.exe'
    if (Test-Path -LiteralPath $bobWorkerExe) {
        Write-Host 'INFO FR #2523 skip Desktop Watch-AgentHealth install (bob-worker.exe present; use tray Agent)'
    } else {
        $wahSrc = Join-Path $InstallRoot 'Watch-AgentHealth'
        if (-not (Test-Path -LiteralPath (Join-Path $wahSrc 'Watch-AgentHealth.ps1'))) {
            $wahSrc = Join-Path $repoRoot 'Watch-AgentHealth'
        }
        if (-not (Test-Path -LiteralPath (Join-Path $wahSrc 'Watch-AgentHealth.ps1'))) {
            $wahSrc = Get-BobiverseRepoPath -Root $repoRoot -Rel 'third_party\Watch-AgentHealth'
        }
        $wahDesk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Watch-AgentHealth'
        if (Test-Path -LiteralPath (Join-Path $wahSrc 'Watch-AgentHealth.ps1')) {
            if (-not (Test-Path -LiteralPath $wahDesk) -or $ForceTools) {
                New-Item -ItemType Directory -Force -Path $wahDesk | Out-Null
                Copy-Item -Path (Join-Path $wahSrc '*') -Destination $wahDesk -Recurse -Force
                Write-Host "INFO Watch-AgentHealth -> $wahDesk"
            } else {
                Write-Host "INFO Watch-AgentHealth already on Desktop (pass -ForceTools to refresh)"
            }
        } else {
            Write-Host 'WARN Watch-AgentHealth not in pack; skip Desktop install'
        }
    }
}

if (-not $SkipIcons) {
    $desk = [Environment]::GetFolderPath('Desktop')
    $restartPs1 = Join-Path $InstallRoot 'scripts\Restart-BobEar.ps1'
    $trayPs1 = Join-Path $InstallRoot 'scripts\Start-BobTray.ps1'
    $trayIco = Join-Path $InstallRoot 'assets\bob-systray.ico'
    if (-not (Test-Path -LiteralPath $trayIco)) { $trayIco = '' }
    New-BobiverseShortcut -LinkPath (Join-Path $desk 'Bob Fleet Restart.lnk') `
        -TargetPath 'powershell.exe' `
        -Arguments "-NoProfile -ExecutionPolicy Bypass -File `"$restartPs1`"" `
        -WorkingDirectory (Join-Path $InstallRoot 'scripts') `
        -Description 'Restart ircBob (announces departure)'
    if ((-not $SkipTray) -and (Test-Path -LiteralPath $trayPs1)) {
        # FR #1636: desktop/Startup/HKCU autostart use -SkipTidy (ForceNew replaces tray only).
        $trayArgs = "-NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$trayPs1`" -InstallRoot `"$InstallRoot`" -MachineId $MachineId -ForceNew -SkipTidy"
        $trayDesc = 'bob TipForm systray (ForceNew+SkipTidy; TipForm Restart tidies seats)'
        New-BobiverseShortcut -LinkPath (Join-Path $desk 'Bobiverse Tray.lnk') `
            -TargetPath 'powershell.exe' `
            -Arguments $trayArgs `
            -WorkingDirectory $InstallRoot `
            -Description $trayDesc `
            -IconLocation $(if ($trayIco) { "$trayIco,0" } else { '' })
        # Per-user Startup (interactive logon companion) - never BobFleet-* scheduled tasks
        $startup = [Environment]::GetFolderPath('Startup')
        if ($startup) {
            New-BobiverseShortcut -LinkPath (Join-Path $startup 'Bobiverse Tray.lnk') `
                -TargetPath 'powershell.exe' `
                -Arguments $trayArgs `
                -WorkingDirectory $InstallRoot `
                -Description $trayDesc `
                -IconLocation $(if ($trayIco) { "$trayIco,0" } else { '' })
        }
        try {
            $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
            if (-not (Test-Path -LiteralPath $runKey)) {
                New-Item -Path $runKey -Force | Out-Null
            }
            $runVal = "powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$trayPs1`" -InstallRoot `"$InstallRoot`" -MachineId $MachineId -ForceNew -SkipTidy"
            Set-ItemProperty -LiteralPath $runKey -Name 'BobiverseTray' -Value $runVal -Type String -Force
            Write-Host 'INFO HKCU Run BobiverseTray registered (SkipTidy FR #1636)'
        } catch {
            Write-Host ("WARN HKCU Run BobiverseTray failed: {0}" -f $_.Exception.Message)
        }
    }
    $logonPs1 = Join-Path $InstallRoot 'scripts\Complete-BobiverseServiceLogon.ps1'
    if ((-not $objectOk) -and (Test-Path -LiteralPath $logonPs1)) {
        New-BobiverseShortcut -LinkPath (Join-Path $desk 'Complete bobiverse service logon.lnk') `
            -TargetPath 'powershell.exe' `
            -Arguments "-NoProfile -ExecutionPolicy Bypass -File `"$logonPs1`" -Product bob -InstallRoot `"$InstallRoot`"" `
            -WorkingDirectory (Join-Path $InstallRoot 'scripts') `
            -Description 'Set ircBob ObjectName password (required once after MSI)'
    }
    # ONE all-users Start Menu folder "Bobiverse" with every shortcut (t761u); removes the old scattered
    # "Bob Systray" / "Bobiverse Tray" / per-user "Bobiverse" entries. All carry the systray icon.
    try {
        [void](Install-BobiverseStartMenu -Product bob -InstallRoot $InstallRoot -MachineId $MachineId `
                -NeedLogon:((-not $objectOk) -and (Test-Path -LiteralPath $logonPs1)) `
                -IncludeTray:((-not $SkipTray) -and (Test-Path -LiteralPath $trayPs1)))
    } catch {
        Write-Host ("WARN Start Menu folder: {0}" -f $_.Exception.Message)
    }
}

# Never register BobFleet-* scheduled tasks from bob MSI install (companion uses Startup/HKCU only)
try {
    Get-ScheduledTask -ErrorAction SilentlyContinue |
        Where-Object { $_.TaskName -like 'BobFleet-*' } |
        ForEach-Object {
            Write-Host ("INFO leaving existing scheduled task {0} untouched (MSI tray is Startup/HKCU companion, not BobFleet)" -f $_.TaskName)
        }
} catch { }

# FR #3987: Start ircBob BEFORE live tray launch, and never let the tray Restart-BobTrayService
# during install (Start-BobFleetTray default restart races Start-Service and hangs msiexec CA).
if (-not $NoStart) {
    # Soft-fail start so missing ObjectName password does not 1603 the MSI (issue #6).
    # Bounded wait: never block the CA indefinitely (FR #3987).
    try {
        $svc = Get-Service -Name $ServiceName -ErrorAction Stop
        if ($svc.Status -ne 'Running') {
            Start-Service $ServiceName -ErrorAction Stop
            $svc.WaitForStatus([System.ServiceProcess.ServiceControllerStatus]::Running, [TimeSpan]::FromSeconds(60))
        }
        Start-Sleep -Seconds 1
    } catch {
        Write-Host "WARN Start-Service $ServiceName failed: $($_.Exception.Message) - complete service logon then start"
        $report = Join-Path $here 'Report-BobiverseIntakeIssue.ps1'
        if (Test-Path -LiteralPath $report) {
            try {
                & $report -Title "bob install: Start-Service $ServiceName failed" -Body $_.Exception.Message -InstallRoot $InstallRoot
            } catch {}
        }
    }
}

if ((-not $SkipTray) -and (-not $NoStart)) {
    $noTidy = $SkipTidy.IsPresent -or ([string]$env:BOBIVERSE_NO_TIDY).Trim() -eq '1' -or (Test-BobiverseMsiOrQuiet)
    if ($noTidy) { Write-Host 'INFO tray start with SkipTidy: running seats and Grok Bot are not killed (#32)' }
    # FR #3987: CA already started ircBob; suppress tray Restart-BobTrayService for this live launch only.
    $prevNoSvcRestart = $env:BOBIVERSE_NO_SERVICE_RESTART
    $env:BOBIVERSE_NO_SERVICE_RESTART = '1'
    try {
    $trayPs1 = Join-Path $InstallRoot 'scripts\Start-BobTray.ps1'
    $watchPs1 = Join-Path $InstallRoot 'tools\Watch-BobTray.ps1'
    $trayInteractive = Join-Path $InstallRoot 'scripts\Start-BobTrayInteractive.ps1'
    if (-not (Test-Path -LiteralPath $watchPs1)) {
        Write-Host 'WARN TipForm Watch-BobTray.ps1 missing - skip tray start'
    } elseif (-not [Environment]::UserInteractive -or ([Security.Principal.WindowsIdentity]::GetCurrent().Name -match 'SYSTEM')) {
        # Session 0 / quiet MSI: never Start-Process TipForm here (invisible ghosts).
        # Register ONLOGON /IT task + try RunNow into active RDP/console session.
        Write-Host 'INFO non-interactive/session0 - register interactive TipForm logon task (no session-0 Start-Process)'
        if (Test-Path -LiteralPath $trayInteractive) {
            try {
                & $trayInteractive -InstallRoot $InstallRoot -MachineId $MachineId -RunNow -SkipTidy:$noTidy
            } catch {
                Write-Host ("WARN Start-BobTrayInteractive: {0}" -f $_.Exception.Message)
            }
        }
        # Also seed Administrator Startup/HKCU when installing as SYSTEM
        $adminStartup = 'C:\Users\Administrator\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup'
        $adminDesk = 'C:\Users\Administrator\Desktop'
        if ((Test-Path 'C:\Users\Administrator') -and (Test-Path -LiteralPath $trayPs1)) {
            $trayArgs = "-NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$trayPs1`" -InstallRoot `"$InstallRoot`" -MachineId $MachineId -ForceNew -SkipTidy"
            $trayDesc = 'bob TipForm systray (ForceNew+SkipTidy FR #1636; TipForm Restart tidies)'
            $trayIco = Join-Path $InstallRoot 'assets\bob-systray.ico'
            if (-not (Test-Path -LiteralPath $trayIco)) { $trayIco = '' }
            if (Test-Path -LiteralPath $adminStartup) {
                New-BobiverseShortcut -LinkPath (Join-Path $adminStartup 'Bobiverse Tray.lnk') `
                    -TargetPath 'powershell.exe' -Arguments $trayArgs -WorkingDirectory $InstallRoot `
                    -Description $trayDesc -IconLocation $(if ($trayIco) { "$trayIco,0" } else { '' })
            }
            if (Test-Path -LiteralPath $adminDesk) {
                New-BobiverseShortcut -LinkPath (Join-Path $adminDesk 'Bobiverse Tray.lnk') `
                    -TargetPath 'powershell.exe' -Arguments $trayArgs -WorkingDirectory $InstallRoot `
                    -Description $trayDesc -IconLocation $(if ($trayIco) { "$trayIco,0" } else { '' })
            }
            try {
                $adminHive = 'Registry::HKEY_USERS'
                # Best-effort: load Admin NTUSER if we can resolve SID; else skip
                $adminSid = (New-Object System.Security.Principal.NTAccount('Administrator')).Translate([System.Security.Principal.SecurityIdentifier]).Value
                $runPath = "Registry::HKEY_USERS\$adminSid\Software\Microsoft\Windows\CurrentVersion\Run"
                if (-not (Test-Path -LiteralPath $runPath)) {
                    $ntuser = 'C:\Users\Administrator\NTUSER.DAT'
                    if (Test-Path -LiteralPath $ntuser) {
                        reg load "HKU\$adminSid" $ntuser | Out-Null
                    }
                }
                if (Test-Path -LiteralPath $runPath) {
                    $runVal = "powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$trayPs1`" -InstallRoot `"$InstallRoot`" -MachineId $MachineId -ForceNew -SkipTidy"
                    New-Item -Path $runPath -Force -ErrorAction SilentlyContinue | Out-Null
                    Set-ItemProperty -LiteralPath $runPath -Name 'BobiverseTray' -Value $runVal -Type String -Force
                    Write-Host 'INFO Administrator HKU Run BobiverseTray registered (SkipTidy FR #1636)'
                }
            } catch {
                Write-Host ("WARN Admin HKU Run BobiverseTray: {0}" -f $_.Exception.Message)
            }
        }
    } elseif (Test-Path -LiteralPath $trayPs1) {
        # Interactive install: kill prior tray then start TipForm in this session (SkipTidy keeps seats).
        # FR #3987: pass -SkipServiceRestart so TipForm does not sc stop ircBob while CA owns start.
        Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
            $_.CommandLine -and (
                $_.CommandLine -match 'Start-BobTray\.ps1' -or
                $_.CommandLine -match 'Watch-BobTray\.ps1' -or
                $_.CommandLine -match '_Watch-BobTray-'
            )
        } | ForEach-Object {
            try {
                Stop-Process -Id ([int]$_.ProcessId) -Force -ErrorAction SilentlyContinue
                Write-Host ("INFO stopped prior tray pid={0}" -f $_.ProcessId)
            } catch { }
        }
        Start-Sleep -Milliseconds 500
        $trayLaunch = @(
            '-NoProfile', '-STA', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden',
            '-File', $trayPs1, '-InstallRoot', $InstallRoot, '-MachineId', $MachineId, '-ForceNew', '-SkipTidy', '-SkipServiceRestart'
        )
        Start-Process -FilePath 'powershell.exe' -ArgumentList $trayLaunch | Out-Null
        Write-Host 'INFO started TipForm Start-BobTray (ircBob companion; SkipTidy FR #1636; SkipServiceRestart FR #3987)'
        if (Test-Path -LiteralPath $trayInteractive) {
            try { & $trayInteractive -InstallRoot $InstallRoot -MachineId $MachineId -RegisterOnly } catch { }
        }
    }
    } finally {
        if ($null -eq $prevNoSvcRestart -or $prevNoSvcRestart -eq '') {
            Remove-Item Env:\BOBIVERSE_NO_SERVICE_RESTART -ErrorAction SilentlyContinue
        } else {
            $env:BOBIVERSE_NO_SERVICE_RESTART = $prevNoSvcRestart
        }
    }
}

# FR #8023 / FR #8156: user-context periodic prune of closed/merged safe job worktrees.
# Prefer common\scripts (tracked) over flat scripts\ (compose often lags hotpatches).
# Sync flat Clear from common when hashes differ so exe + scheduled task share one interface.
$clearCommon = Join-Path $InstallRoot 'common\scripts\Clear-BobiverseJobWorktrees.ps1'
$clearFlat = Join-Path $InstallRoot 'scripts\Clear-BobiverseJobWorktrees.ps1'
$clearPs1 = $null
if (Test-Path -LiteralPath $clearCommon) {
    $clearPs1 = $clearCommon
    if (Test-Path -LiteralPath $clearFlat) {
        try {
            $hCommon = (Get-FileHash -LiteralPath $clearCommon -Algorithm SHA256).Hash
            $hFlat = (Get-FileHash -LiteralPath $clearFlat -Algorithm SHA256).Hash
            if ($hCommon -ne $hFlat) {
                Copy-Item -LiteralPath $clearCommon -Destination $clearFlat -Force
                Write-Host ("INFO FR #8156 synced scripts\Clear-BobiverseJobWorktrees.ps1 from common (sha={0})" -f $hCommon.Substring(0, 12))
            }
        } catch {
            Write-Host ("WARN FR #8156 Clear hash sync: {0}" -f $_.Exception.Message)
        }
    } elseif (Test-Path -LiteralPath (Split-Path -Parent $clearFlat)) {
        try {
            Copy-Item -LiteralPath $clearCommon -Destination $clearFlat -Force
            Write-Host 'INFO FR #8156 installed scripts\Clear-BobiverseJobWorktrees.ps1 from common'
        } catch { }
    }
} elseif (Test-Path -LiteralPath $clearFlat) {
    $clearPs1 = $clearFlat
}
$pruneTaskName = 'BobiversePruneClosedJobWorktrees'
if ($clearPs1 -and (Test-Path -LiteralPath $clearPs1)) {
    $pruneMinutes = 60
    if ($env:BOB_PRUNE_CLOSED_JOB_MINUTES -match '^\d+$') {
        $pruneMinutes = [Math]::Max(15, [int]$env:BOB_PRUNE_CLOSED_JOB_MINUTES)
    }
    # FR #8156: only pass -SkipSeatDisk when the script declares it.
    $clearText = Get-Content -LiteralPath $clearPs1 -Raw -ErrorAction SilentlyContinue
    $skipSeat = ''
    if ($clearText -match '(?im)\$SkipSeatDisk\b') { $skipSeat = ' -SkipSeatDisk' }
    $pruneArgs = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$clearPs1`" -RepoRoot `"$InstallRoot`" -PruneClosedJobs -DiscoverRepoRoots -MaxExtraJobTrees -1$skipSeat"
    try {
        cmd /c "schtasks /Delete /TN `"$pruneTaskName`" /F >nul 2>&1" | Out-Null
        $pruneAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $pruneArgs
        $pruneLogon = New-ScheduledTaskTrigger -AtLogOn
        $pruneWatch = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) `
            -RepetitionInterval (New-TimeSpan -Minutes $pruneMinutes) `
            -RepetitionDuration (New-TimeSpan -Days 9999)
        $pruneSettings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
            -ExecutionTimeLimit (New-TimeSpan -Hours 2) -StartWhenAvailable `
            -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        $prunePrincipal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName $pruneTaskName -Action $pruneAction -Trigger @($pruneLogon, $pruneWatch) `
            -Settings $pruneSettings -Principal $prunePrincipal -Force -ErrorAction Stop | Out-Null
        Write-Host ("INFO Register-ScheduledTask {0} every {1}m IgnoreNew (FR #8023)" -f $pruneTaskName, $pruneMinutes)
    } catch {
        Write-Host ("WARN Register-ScheduledTask {0}: {1}" -f $pruneTaskName, $_.Exception.Message)
        $tr = ('"powershell.exe" {0}' -f $pruneArgs)
        $createPrune = cmd /c "schtasks /Create /TN `"$pruneTaskName`" /SC MINUTE /MO $pruneMinutes /RU `"$env:USERNAME`" /RL LIMITED /IT /F /TR $tr"
        Write-Host ("INFO schtasks create {0}: {1}" -f $pruneTaskName, (($createPrune | Out-String).Trim()))
    }
} else {
    Write-Host ("WARN FR #8023 Clear script missing; skip {0}" -f $pruneTaskName)
}

Get-Service $ServiceName | Format-Table Name, Status, StartType -AutoSize
Write-Host "INFO Install-Bob done nick=$nick"
Write-BobiverseMsiInstallLog -Product bob -Message ("install-ok nick=$nick")
$script:BobInstallOk = $true
} catch {
    Write-BobiverseMsiInstallLog -Product bob -Message ("install-fail $($_.Exception.Message)")
    throw
} finally {
    # FR #2564: if RunInstall blew up after Remove-BobiverseService, try Start-Service when SCM entry exists.
    if (-not $script:BobInstallOk) {
        [void](Restore-BobiverseServiceAfterFailedInstall -ServiceName $ServiceName -Product bob -Why 'Install-Bob-catch')
    }
}
