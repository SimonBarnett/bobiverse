#Requires -Version 4.0
<#
.SYNOPSIS
  Register NSSM service AircConsole (Automatic). FR #253 / #256 / #305.
.NOTES
  Downloaded packages are unsigned. Prefer Install-AircConsole.cmd (Unblock-File +
  -ExecutionPolicy Bypass). Direct .ps1 invoke fails under AllSigned/Restricted.

  Issue #305: do NOT use a RunAsAdministrator requires-directive (that aborts without UAC).
  Self-elevate via Start-Process -Verb RunAs when the caller is not already admin.
  The MSI release is already elevated (per-machine); this path covers .cmd/.ps1.
#>
[CmdletBinding()]
param(
    # Empty = auto: release third_party\nssm\win64\nssm.exe, then legacy <ai root>\ergo, then PATH (#266).
    [string]$Nssm = '',
    [string]$Launcher = '',
    [Alias('Home')]
    [string]$ConsoleHome = '',
    [string]$PasswordFile = '',
    # Optional explicit Ergo server PASS source file (copied into ConsoleHome\ergo.password).
    [string]$ErgoPasswordFile = '',
    # FR #3639: retired - airc authorises by live control-channel +o/+h only (no operators list).
    # Accepted so older callers still bind; never written to disk.
    [string[]]$Operators = @(),
    [string]$ServiceName = 'AircConsole',
    # Absolute python.exe for LocalSystem (#282). Empty = auto-resolve at install.
    [string]$Python = '',
    # Fleet shop id (ionos/flamingo/...). Empty = BOB_MACHINE_ID / AIRC_CONSOLE_MACHINE.
    # Required on boxes where COMPUTERNAME is not the fleet id (e.g. WIN-...).
    [string]$MachineId = '',
    # #277: default starts the service so Running is the unattended end state.
    [switch]$NoStart,
    # FR #3287: remote capability gates (Install-Airc also writes config\airc.json).
    [ValidateSet('', 'off', 'operators')]
    [string]$ShellMode = '',
    [ValidateSet('', 'off', 'on')]
    [string]$Jobs = '',
    [ValidateSet('', 'off', 'on')]
    [string]$UpdateCap = '',
    [ValidateSet('', 'off', 'on')]
    [string]$ExtensionCap = '',
    [switch]$RequireAccount,
    [string[]]$Accounts = @(),
    # FR #3401 / #3639: every profile authorises by live control-channel +o/+h (irc_ops).
    [ValidateSet('', 'fleet', 'workstation', 'client')]
    [string]$Profile = '',
    # FR #3639: 'operators' is retired and mapped to irc_ops (kept so old callers bind).
    [ValidateSet('', 'operators', 'irc_ops')]
    [string]$AuthMode = ''
)

$ErrorActionPreference = 'Stop'

function Test-AircConsoleIsAdmin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($id)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-AircConsoleBoundArgumentList {
    <#
      Rebuild -File argv for a UAC re-launch from $PSBoundParameters.
    #>
    $list = New-Object System.Collections.Generic.List[string]
    foreach ($key in $PSBoundParameters.Keys) {
        $val = $PSBoundParameters[$key]
        if ($val -is [System.Management.Automation.SwitchParameter]) {
            if ($val.IsPresent) { [void]$list.Add("-$key") }
            continue
        }
        [void]$list.Add("-$key")
        if ($val -is [System.Array]) {
            foreach ($item in $val) { [void]$list.Add([string]$item) }
        } else {
            [void]$list.Add([string]$val)
        }
    }
    return , $list.ToArray()
}

if (-not (Test-AircConsoleIsAdmin)) {
    $self = $PSCommandPath
    if (-not $self) { $self = $MyInvocation.MyCommand.Path }
    if (-not $self) { throw 'Install-AircConsole: cannot resolve script path for UAC elevation (issue #305)' }
    Write-Host 'INFO not elevated; requesting UAC for Install-AircConsole (issue #305)'
    $relaunch = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $self) + @(Get-AircConsoleBoundArgumentList)
    try {
        $p = Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $relaunch -Wait -PassThru
    } catch {
        throw ("UAC elevation failed or was cancelled: {0}" -f $_.Exception.Message)
    }
    if ($null -eq $p) { throw 'UAC elevation produced no process (cancelled?)' }
    exit [int]$p.ExitCode
}

# FR #1552: load shared helpers when present (Install-Airc always has them; direct invoke may not).
$scriptDirEarly = $PSScriptRoot
if (-not $scriptDirEarly) {
    if ($PSCommandPath) { $scriptDirEarly = Split-Path -Parent $PSCommandPath }
    elseif ($MyInvocation.MyCommand.Path) { $scriptDirEarly = Split-Path -Parent $MyInvocation.MyCommand.Path }
}
# FR #4215: when invoked standalone (not via Install-Airc), still register AV exclusions
# before NSSM points at airc.exe.
if ($scriptDirEarly) {
    $avExEarly = Join-Path $scriptDirEarly 'Register-BobiverseAvExclusions.ps1'
    if (-not (Test-Path -LiteralPath $avExEarly)) {
        $avExEarly = Join-Path $scriptDirEarly '..\..\common\scripts\Register-BobiverseAvExclusions.ps1'
    }
    if (Test-Path -LiteralPath $avExEarly) {
        $packGuess = Split-Path -Parent $scriptDirEarly
        & $avExEarly -Paths @($packGuess, (Join-Path $packGuess 'airc')) -Processes @('airc.exe') -Product airc
    }
}
$commonPs1 = if ($scriptDirEarly) { Join-Path $scriptDirEarly 'Bobiverse-Common.ps1' } else { '' }
if ($commonPs1 -and (Test-Path -LiteralPath $commonPs1) -and -not (Get-Command Get-BobiverseServiceAppParameters -ErrorAction SilentlyContinue)) {
    . $commonPs1
}
$nativeRegPs1 = if ($scriptDirEarly) { Join-Path $scriptDirEarly 'Register-BobiverseNativeOwnProcessService.ps1' } else { '' }
if (-not ($nativeRegPs1 -and (Test-Path -LiteralPath $nativeRegPs1)) -and $scriptDirEarly) {
    $repoRootGuess = Split-Path -Parent (Split-Path -Parent $scriptDirEarly)
    $nativeRegPs1 = Join-Path $repoRootGuess 'common\scripts\Register-BobiverseNativeOwnProcessService.ps1'
}
if ($nativeRegPs1 -and (Test-Path -LiteralPath $nativeRegPs1) -and -not (Get-Command Register-BobiverseNativeOwnProcessService -ErrorAction SilentlyContinue)) {
    . $nativeRegPs1
}

# FR #1552: capture existing service AppParameters BEFORE tear-down so upgrade/reinstall
# keeps ConsoleHome / MachineId / PasswordFile (never default to the invoking profile).
# Fall back to InstallRoot\config\airc-install.json when the service registry is empty.
$priorAppParams = ''
$priorId = $null
if (Get-Command Get-BobiverseServiceAppParameters -ErrorAction SilentlyContinue) {
    $priorAppParams = Get-BobiverseServiceAppParameters -ServiceName $ServiceName
    $priorId = Get-BobiverseAircIdentityFromAppParameters -AppParameters $priorAppParams
    # FR #3900: Install-Airc passes ServiceName=Airc while legacy agentic_irc still
    # runs as AircConsole - read that registry before Remove-BobiverseLegacyService.
    if (-not $priorAppParams -and $ServiceName -ne 'AircConsole') {
        $legacyParams = Get-BobiverseServiceAppParameters -ServiceName 'AircConsole'
        if ($legacyParams) {
            $priorAppParams = $legacyParams
            $priorId = Get-BobiverseAircIdentityFromAppParameters -AppParameters $priorAppParams
            Write-Host 'INFO FR #3900: preserving identity from legacy AircConsole'
        }
    }
}
if ((-not $priorAppParams) -and $scriptDirEarly) {
    $installRootGuess = Split-Path -Parent $scriptDirEarly
    $snapPath = Join-Path $installRootGuess 'config\airc-install.json'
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
# FR #11631: airc-service-net ImagePath may be only --service --service-name; still use json identity.
elseif ($priorAppParams -and $priorId -and -not $priorId.ConsoleHome -and -not $priorId.MachineId -and $scriptDirEarly) {
    $installRootGuess = Split-Path -Parent $scriptDirEarly
    $snapPath = Join-Path $installRootGuess 'config\airc-install.json'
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
if ($priorId -and ($priorId.ConsoleHome -or $priorId.MachineId -or $priorId.PasswordFile -or $priorId.Launcher -or $priorId.OperatorsFile)) {
    Write-Host "INFO FR #1552: preserving identity from prior $ServiceName install"
    if (-not $ConsoleHome -and $priorId.ConsoleHome) { $ConsoleHome = $priorId.ConsoleHome }
    if (-not $MachineId -and $priorId.MachineId) { $MachineId = $priorId.MachineId }
    if (-not $PasswordFile -and $priorId.PasswordFile -and (Test-Path -LiteralPath $priorId.PasswordFile)) {
        $PasswordFile = $priorId.PasswordFile
    }
    if (-not $Launcher -and $priorId.Launcher -and (Test-Path -LiteralPath $priorId.Launcher)) {
        $Launcher = $priorId.Launcher
    }
}

# Resolve fleet machine id early (NSSM env + Start -MachineId).
if (-not $MachineId) {
    $MachineId = ($env:AIRC_CONSOLE_MACHINE, $env:BOB_MACHINE_ID | Where-Object { $_ -and $_.Trim() } | Select-Object -First 1)
}
if ($MachineId) {
    $MachineId = ($MachineId -replace '[^A-Za-z0-9_-]+', '-').Trim('-_').ToLowerInvariant()
}
$script:AircConsoleMachineId = $MachineId
if ($MachineId) {
    # FR #3834 / 1.0.0: never claim unconditional JOIN #<machine> (msi-install.log on walrus).
    Write-Host ("INFO MachineId={0} (console joins #{0} when ChanServ-registered, else #wonderland)" -f $MachineId)
} else {
    Write-Warning ("FR #4014: Install without -MachineId / BOB_MACHINE_ID uses COMPUTERNAME={0}; console will use #{0} when registered, else #wonderland." -f $env:COMPUTERNAME)
}

# FR #259: $PSScriptRoot can be empty in param() defaults under [CmdletBinding()];
# resolve launcher dir in the body (also prefer local disk over mapped P:).
$scriptDir = $PSScriptRoot
if (-not $scriptDir) {
    if ($PSCommandPath) { $scriptDir = Split-Path -Parent $PSCommandPath }
    elseif ($MyInvocation.MyCommand.Path) { $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path }
}
if (-not $Launcher) {
    if (-not $scriptDir) { throw 'cannot resolve Install-AircConsole.ps1 directory (FR #259)' }
    $Launcher = Join-Path $scriptDir 'Start-AircConsole.ps1'
}
$resolveHelper = Join-Path $scriptDir 'Resolve-AircConsoleNssm.ps1'
if (Test-Path -LiteralPath $resolveHelper) { . $resolveHelper }
elseif (Get-Command Resolve-AircConsoleNssmPath -ErrorAction SilentlyContinue) { }
else {
    function Resolve-AircConsoleNssmPath {
        param([string]$Preferred = '', [string]$ScriptDir = '')
        if ($Preferred -and (Test-Path -LiteralPath $Preferred)) { return (Resolve-Path -LiteralPath $Preferred).Path }
        return $null
    }
}
$resolvedNssm = Resolve-AircConsoleNssmPath -Preferred $Nssm -ScriptDir $scriptDir
if (-not $resolvedNssm) {
    # FR #3899: MajorUpgrade can leave third_party\nssm\win64\nssm.exe missing (NeverOverwrite
    # costing skip + old component FileRemove). Re-fetch into the install tree before failing.
    $fetchNssm = Join-Path $scriptDir 'Fetch-Nssm.ps1'
    if (-not (Test-Path -LiteralPath $fetchNssm)) {
        $commonFetch = Join-Path (Split-Path -Parent $scriptDir) 'common\scripts\Fetch-Nssm.ps1'
        if (Test-Path -LiteralPath $commonFetch) { $fetchNssm = $commonFetch }
    }
    if ($scriptDir -and (Test-Path -LiteralPath $fetchNssm)) {
        $installRoot = Split-Path -Parent $scriptDir
        $nssmOut = Join-Path $installRoot 'third_party\nssm\win64'
        $nssmCache = Join-Path $installRoot 'third_party\nssm'
        try {
            Write-Host "INFO FR #3899 nssm missing; Fetch-Nssm into $nssmOut"
            & $fetchNssm -OutDir $nssmOut -CacheDir $nssmCache
        } catch {
            Write-Host ("WARN FR #3899 Fetch-Nssm failed: {0}" -f $_.Exception.Message)
        }
        $resolvedNssm = Resolve-AircConsoleNssmPath -Preferred $Nssm -ScriptDir $scriptDir
    }
}
$packRootNssm = Split-Path -Parent $scriptDir
$aircExeForNative = Join-Path $packRootNssm 'airc\airc.exe'
$willUseNativeAircExe = Test-Path -LiteralPath $aircExeForNative
if (-not $resolvedNssm) {
    if ($willUseNativeAircExe) {
        Write-Host 'INFO FR #9130 native SCM install path; nssm not required at runtime'
        $Nssm = ''
    } else {
        throw 'nssm missing: unpack third_party\nssm\win64\nssm.exe from the release zip (issue #266), or pass -Nssm, or install to <ai root>\ergo\nssm.exe'
    }
} else {
    $Nssm = $resolvedNssm
    Write-Host "INFO using nssm: $Nssm"
}
if (-not (Test-Path -LiteralPath $Launcher)) { throw "launcher missing: $Launcher" }
$Launcher = (Resolve-Path -LiteralPath $Launcher).Path
if ($Launcher -match '^[A-Za-z]:\\' ) {
    # Warn when launcher is on a mapped network drive (issue #259 repro on P:).
    $root = ($Launcher.Substring(0, 2))
    $drive = Get-PSDrive -Name $root.TrimEnd(':') -ErrorAction SilentlyContinue
    if ($drive -and $drive.DisplayRoot) {
        Write-Host ("WARN launcher on mapped drive {0} -> {1}; prefer a local copy under C:\\ai\\airc-console (FR #259)" -f $root, $drive.DisplayRoot)
    }
}

function Test-AircDefaultProfileHome {
    param([string]$Path)
    return [bool](($Path) -and ($Path -match '(?i)(?:^|[\\/])Users[\\/]Default(?:[\\/]|$)'))
}

function Test-AircUserProfileHome {
    <# FR #3288: any Users\<profile>\... home is unsafe for a LocalSystem console service. #>
    param([string]$Path)
    return [bool](($Path) -and ($Path -match '(?i)(?:^|[\\/])Users[\\/][^\\/]+(?:[\\/]|$)'))
}

function Resolve-AircSafeConsoleHome {
    <#
      FR #2355: never keep ConsoleHome under Users\Default (prior-identity restore / FR #1552
      can re-bake the orphan NickServ home). Migrate files to <install>\home and rewrite paths.
      FR #3288: also migrate any Users\<profile> home to <install>\home for LocalSystem Airc.
    #>
    param(
        # FR #2499: never name this $Home - automatic $Home is read-only under bind.
        [Parameter(Mandatory)]
        [Alias('Home')]
        [string]$HomePath,
        [Parameter(Mandatory)][string]$SafeHome,
        [string]$PasswordFilePath = '',
        [switch]$MigrateAnyUserProfile
    )
    $mustMove = Test-AircDefaultProfileHome -Path $HomePath
    if (-not $mustMove -and $MigrateAnyUserProfile -and (Test-AircUserProfileHome -Path $HomePath)) {
        $mustMove = $true
    }
    if (-not $mustMove) {
        return [pscustomobject]@{ ConsoleHome = $HomePath; PasswordFile = $PasswordFilePath; Migrated = $false; SourceHome = $HomePath }
    }
    Write-Host "WARN FR #2355/#3288: ConsoleHome under user profile ($HomePath) - migrating to $SafeHome"
    New-Item -ItemType Directory -Force -Path $SafeHome | Out-Null
    if (Test-Path -LiteralPath $HomePath) {
        Copy-Item -LiteralPath (Join-Path $HomePath '*') -Destination $SafeHome -Recurse -Force -ErrorAction SilentlyContinue
    }
    $pf = $PasswordFilePath
    if ($pf -and (Test-AircUserProfileHome -Path $pf)) {
        $leaf = Split-Path -Leaf $pf
        if (-not $leaf) { $leaf = 'console.password' }
        $pf = Join-Path $SafeHome $leaf
    }
    return [pscustomobject]@{ ConsoleHome = $SafeHome; PasswordFile = $pf; Migrated = $true; SourceHome = $HomePath }
}

function Remove-AircDefaultProfileSecrets {
    <# FR #3288: delete Users\Default\.airc* so new local profiles do not inherit secrets. #>
    param([string]$SystemDrive = $env:SystemDrive)
    if (-not $SystemDrive) { $SystemDrive = 'C:' }
    $defaultRoot = Join-Path $SystemDrive 'Users\Default'
    foreach ($name in @('.airc', '.airc-console')) {
        $p = Join-Path $defaultRoot $name
        if (Test-Path -LiteralPath $p) {
            try {
                Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction Stop
                Write-Host "INFO FR #3288 removed $p"
            } catch {
                Write-Host ("WARN FR #3288 could not remove {0}: {1}" -f $p, $_.Exception.Message)
                if (Get-Command Protect-BobiverseSecretPath -ErrorAction SilentlyContinue) {
                    Protect-BobiverseSecretPath -Path $p -Recurse
                }
            }
        }
    }
}

# LocalSystem / quiet MSI: never bake C:\Users\Default\.airc* (NickServ GUID orphan).
# FR #3288: LocalSystem ConsoleHome defaults to <install>\home (never a user profile).
if (-not $ConsoleHome) {
    $isSystem = $false
    try {
        $id = [Security.Principal.WindowsIdentity]::GetCurrent()
        $isSystem = ($id.User.Value -eq 'S-1-5-18') -or ($id.Name -match 'SYSTEM$')
    } catch { }
    if ($isSystem) {
        $installGuess = Split-Path -Parent (Split-Path -Parent $Launcher)
        if (-not $installGuess) { $installGuess = if (Get-Command Get-BobiverseAiRoot -ErrorAction SilentlyContinue) { Join-Path (Get-BobiverseAiRoot) 'airc' } else { throw 'cannot derive the airc install dir (dot-source Bobiverse-Common.ps1 or pass -ConsoleHome)' } }
        $ConsoleHome = Join-Path $installGuess 'home'
        Write-Host "INFO LocalSystem ConsoleHome=$ConsoleHome (FR #3288 install\home)"
    } else {
        $ConsoleHome = Join-Path $env:USERPROFILE '.airc-console'
    }
}
New-Item -ItemType Directory -Force -Path $ConsoleHome | Out-Null

# FR #2355 / #3288: remap user-profile homes (Default or Admin) to <install>\home.
$installRootForHome = Split-Path -Parent (Split-Path -Parent $Launcher)
if (-not $installRootForHome) { $installRootForHome = Split-Path -Parent $scriptDir }
$safeConsoleHome = Join-Path $installRootForHome 'home'
$migrateProfiles = $true
$homeFix = Resolve-AircSafeConsoleHome -Home $ConsoleHome -SafeHome $safeConsoleHome -PasswordFilePath $PasswordFile -MigrateAnyUserProfile:$migrateProfiles
$ConsoleHome = $homeFix.ConsoleHome
if ($homeFix.PasswordFile) { $PasswordFile = $homeFix.PasswordFile }
Remove-AircDefaultProfileSecrets
New-Item -ItemType Directory -Force -Path $ConsoleHome | Out-Null

# FR #3900 / 1.0.0: prefer prior console.password before Initialize mints (parity with Install-Airc).
# Authoritative prior PasswordFile / airc-install.json overwrite a wrong mint; legacy fills empty/minted.
$destPw = if ($PasswordFile) { $PasswordFile } else { Join-Path $ConsoleHome 'console.password' }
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
if ($priorId -and $priorId.PasswordFile) { [void]$pwSources.Add([string]$priorId.PasswordFile) }
if ($priorId -and $priorId.ConsoleHome) {
    [void]$pwSources.Add((Join-Path ([string]$priorId.ConsoleHome) 'console.password'))
}
$snapPwPath = Join-Path $installRootForHome 'config\airc-install.json'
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
# FR #4388: include LocalSystem SystemProfile homes (DC / quiet MSI often parks GUID there).
$legacyCandidates = @(
    (Join-Path $env:USERPROFILE '.airc'),
    (Join-Path $env:USERPROFILE '.airc-console'),
    (Join-Path $env:SystemDrive 'Users\Administrator\.airc'),
    (Join-Path $env:SystemDrive 'Users\Administrator\.airc-console'),
    (Join-Path $env:SystemDrive 'Users\Default\.airc'),
    (Join-Path $env:SystemDrive 'Users\Default\.airc-console'),
    (Join-Path $env:SystemRoot 'System32\config\systemprofile\.airc'),
    (Join-Path $env:SystemRoot 'System32\config\systemprofile\.airc-console')
)
if (-not $hasNickservOk -and ($destPwEmpty -or (Test-Path -LiteralPath $mintMarker))) {
    foreach ($legacy in $legacyCandidates) {
        [void]$pwSources.Add((Join-Path $legacy 'console.password'))
    }
    [void]$pwSources.Add((Join-Path $installRootForHome 'home\console.password'))
}
$srcIndex = 0
foreach ($srcPw in $pwSources) {
    $isAuth = ($srcIndex -lt $authCount)
    $srcIndex++
    # FR #4934: never replace console.password once nickserv-ok confirms registration.
    if ($hasNickservOk) { break }
    if (-not $srcPw -or -not (Test-Path -LiteralPath $srcPw)) { continue }
    try {
        $srcResolved = (Resolve-Path -LiteralPath $srcPw).Path
        $destResolved = $destPw
        if (Test-Path -LiteralPath $destPw) { $destResolved = (Resolve-Path -LiteralPath $destPw).Path }
        if ([string]::Equals($srcResolved, $destResolved, [StringComparison]::OrdinalIgnoreCase)) { continue }
    } catch { continue }
    $body = ((Get-Content -LiteralPath $srcPw -Raw -ErrorAction SilentlyContinue) + '').Trim()
    if (-not $body) { continue }
    if ($destBody -and [string]::Equals($body, $destBody, [StringComparison]::Ordinal)) {
        if (Test-Path -LiteralPath $mintMarker) {
            Remove-Item -LiteralPath $mintMarker -Force -ErrorAction SilentlyContinue
        }
        break
    }
    if (-not $isAuth -and $destBody -and -not (Test-Path -LiteralPath $mintMarker)) { continue }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $destPw) | Out-Null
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

function Write-AircSecretFile {
    param(
        [Parameter(Mandatory)][string]$Path,
        [Parameter(Mandatory)][string]$Secret
    )
    $text = ($Secret -replace '[\r\n]+$', '').Trim()
    if (-not $text) { throw "refusing empty secret for $Path" }
    # ASCII one-line; no BOM - same shape as connect.password / NickServ GUID.
    [IO.File]::WriteAllText($Path, $text + "`n", (New-Object System.Text.UTF8Encoding $false))
    # FR #3288: SYSTEM + Administrators only - never grant the installing user.
    if (Get-Command Protect-BobiverseSecretPath -ErrorAction SilentlyContinue) {
        Protect-BobiverseSecretPath -Path $Path
    } else {
        icacls $Path /inheritance:r /grant:r '*S-1-5-18:(F)' '*S-1-5-32-544:(F)' 2>$null | Out-Null
    }
}

function Initialize-AircConsoleHomeSecrets {
    param(
        # Never name this $Home - PowerShell automatic $Home is read-only (FR #259).
        [Parameter(Mandatory)][string]$ConsoleHomeDir,
        [string[]]$OperatorNicks,
        [string]$NickServPasswordFile = '',
        [string]$ErgoSourceFile = '',
        # Issue #294: packaged release config\ergo.password (not target ~/.grok).
        [string]$PackagedErgoFile = ''
    )
    # FR #3401 / #3639: no profile creates, updates or reads operators.txt. Auth is live
    # control-channel +o/+h. A leftover file from an older install is left in place
    # (rollback to a pre-#3639 build still finds it) but nothing reads it.
    $legacyOps = Join-Path $ConsoleHomeDir 'operators.txt'
    if (Test-Path -LiteralPath $legacyOps) {
        Write-Host "INFO FR #3639 legacy $legacyOps left unused (auth is control-channel +o/+h)"
    } else {
        Write-Host 'INFO FR #3639 no operators.txt (auth is control-channel +o/+h)'
    }
    $opsFile = $null

    # #271 NickServ GUID - mint here so first service start is unattended.
    # FR #3900 / 1.0.0: write a mint-marker file so the service treats an
    # Install-minted GUID as fresh (FR #3763 skip SASL), not FR #3863 reuse.
    if (-not $NickServPasswordFile) {
        $NickServPasswordFile = Join-Path $ConsoleHomeDir 'console.password'
    }
    $mintMarkerPath = Join-Path $ConsoleHomeDir 'console.password-minted'
    $nickservOkPath = Join-Path $ConsoleHomeDir 'console.nickserv-ok'
    $pwBody = ''
    if (Test-Path -LiteralPath $NickServPasswordFile) {
        $pwBody = ((Get-Content -LiteralPath $NickServPasswordFile -Raw -ErrorAction SilentlyContinue) + '').Trim()
    }
    # FR #4934: never mint a new GUID once console.nickserv-ok says the account is registered.
    if (Test-Path -LiteralPath $nickservOkPath) {
        if (Test-Path -LiteralPath $mintMarkerPath) {
            Remove-Item -LiteralPath $mintMarkerPath -Force -ErrorAction SilentlyContinue
        }
        if ($pwBody) {
            Write-Host "INFO FR #4934 keep $NickServPasswordFile (nickserv-ok present; no mint)"
        } else {
            Write-Host "WARN FR #4934 nickserv-ok present but password file empty; not minting (restore GUID or reclaim)"
        }
    } elseif (-not $pwBody) {
        $guid = [guid]::NewGuid().ToString()
        Write-AircSecretFile -Path $NickServPasswordFile -Secret $guid
        [IO.File]::WriteAllText($mintMarkerPath, "install`n", (New-Object System.Text.UTF8Encoding $false))
        Write-Host "INFO minted NickServ GUID -> $NickServPasswordFile (password-minted marker)"
    } else {
        if (Test-Path -LiteralPath $mintMarkerPath) {
            # Kept an existing GUID - marker from a prior aborted mint must not linger.
            Remove-Item -LiteralPath $mintMarkerPath -Force -ErrorAction SilentlyContinue
        }
        Write-Host "INFO keep $NickServPasswordFile"
    }

    # #294 / FR #3756 / FR #4216: Ergo server PASS comes from the *release*
    # (config\ergo.password embedded in airc MSI / private zip), -ErgoPasswordFile,
    # env, or an existing home file - not from the target machine's ~/.grok
    # (most clients have none). FR #4216: airc MSIs MUST embed the PASS so first
    # start connects; bob/jeeves public MSIs still follow issue #4 (no embed).
    $ergoDest = Join-Path $ConsoleHomeDir 'ergo.password'
    $secret = $null
    $source = $null
    if ($ErgoSourceFile -and (Test-Path -LiteralPath $ErgoSourceFile)) {
        $secret = (Get-Content -LiteralPath $ErgoSourceFile -Raw).Trim()
        $source = $ErgoSourceFile
    }
    if (-not $secret -and $PackagedErgoFile -and (Test-Path -LiteralPath $PackagedErgoFile)) {
        $secret = (Get-Content -LiteralPath $PackagedErgoFile -Raw).Trim()
        $source = $PackagedErgoFile
    }
    if (-not $secret -and (Test-Path -LiteralPath $ergoDest)) {
        $secret = (Get-Content -LiteralPath $ergoDest -Raw).Trim()
        $source = $ergoDest
    }
    # FR #3756: same env keys as Pack-AircConsoleRelease / Start-AircConsole.
    if (-not $secret) {
        foreach ($key in @(
                'AIRC_PACK_ERGO_PASSWORD',
                'AGENTIC_IRC_PASSWORD',
                'AIRC_CONSOLE_SERVER_PASSWORD',
                'BOB_IRC_PASSWORD'
            )) {
            $v = [Environment]::GetEnvironmentVariable($key)
            if ($v -and $v.Trim()) {
                $secret = $v.Trim()
                $source = "env:$key"
                break
            }
        }
    }
    if (-not $secret) {
        throw @"
Ergo server PASS missing (FR #4216 / FR #3756 / issue #294). Provide one of:
  1) release config\ergo.password (airc MSI embeds it per FR #4216; re-pack if missing),
  2) -ErgoPasswordFile <path>,
  3) env AIRC_PACK_ERGO_PASSWORD / AGENTIC_IRC_PASSWORD / AIRC_CONSOLE_SERVER_PASSWORD / BOB_IRC_PASSWORD,
  4) pre-seed ConsoleHome\ergo.password.
Never invent the secret. bob/jeeves public MSIs still omit embed (issue #4).
"@
    }
    Write-AircSecretFile -Path $ergoDest -Secret $secret
    Write-Host "INFO seeded ergo.password from package ($source) -> $ergoDest"
    return [pscustomobject]@{
        OperatorsFile       = $(if ($opsFile) { $opsFile } else { '' })
        NickServPasswordFile = $NickServPasswordFile
        ErgoPasswordFile    = $ergoDest
    }
}

# Packaged secret lives at <unpack>\config\ergo.password (scripts\.. = unpack root).
$packRoot = Split-Path -Parent $scriptDir
$packagedErgo = Join-Path $packRoot 'config\ergo.password'
# FR #3401 / #3639: every profile is irc_ops (control-channel +o/+h); no operators list.
if (([string]$AuthMode).Trim().ToLowerInvariant() -eq 'operators') {
    Write-Host 'INFO FR #3639 AuthMode=operators is retired; using irc_ops'
}
$AuthMode = 'irc_ops'
$script:AircConsoleAuthMode = $AuthMode
if (@($Operators | Where-Object { $_ -and ([string]$_).Trim() }).Count -gt 0) {
    Write-Host 'INFO FR #3639 ignoring -Operators (no operators list; control-channel +o/+h auth)'
}
$Operators = @()

$secrets = Initialize-AircConsoleHomeSecrets -ConsoleHomeDir $ConsoleHome -OperatorNicks $Operators `
    -NickServPasswordFile $PasswordFile -ErgoSourceFile $ErgoPasswordFile -PackagedErgoFile $packagedErgo
$opsFile = $secrets.OperatorsFile
$PasswordFile = $secrets.NickServPasswordFile
$ergoFile = $secrets.ErgoPasswordFile

function Invoke-AircNssm {
    param(
        [Parameter(Mandatory)][string]$Exe,
        [Parameter(Mandatory)][string[]]$NssmArgs
    )
    # nssm writes status to stderr even on success ("STOP: The service has not been
    # started"). Under $ErrorActionPreference=Stop that becomes NativeCommandError (#273).
    $prevEa = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $Exe @NssmArgs 2>&1
        $code = [int]$LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevEa
    }
    return [pscustomobject]@{
        ExitCode = $code
        Output   = @($out | ForEach-Object { "$_" })
    }
}

function Remove-AircConsoleService {
    param(
        [string]$Exe,
        [Parameter(Mandatory)][string]$Name
    )
    $svc = Get-Service -Name $Name -ErrorAction SilentlyContinue
    # FR #11689: a hidden service has an SCM key when Get-Service returns nothing.
    $registered = [bool]$svc
    if (-not $registered -and $Name -match '^[A-Za-z0-9_.-]{1,64}$') {
        $registered = Test-Path -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\$Name"
    }
    if (-not $registered) {
        Write-Host "INFO no existing $Name service"
        return
    }
    $statusText = if ($svc) { [string]$svc.Status } else { 'hidden' }
    Write-Host "INFO removing existing $Name (status=$statusText)"
    $nssmHosted = $false
    if (Get-Command Test-BobiverseServiceHostedByNssm -ErrorAction SilentlyContinue) {
        $nssmHosted = Test-BobiverseServiceHostedByNssm -Name $Name
    }
    if ($nssmHosted -and $Exe -and (Test-Path -LiteralPath $Exe)) {
        $null = Invoke-AircNssm -Exe $Exe -NssmArgs @('stop', $Name)
        Start-Sleep -Seconds 2
        $rm = Invoke-AircNssm -Exe $Exe -NssmArgs @('remove', $Name, 'confirm')
        Start-Sleep -Seconds 1
        $left = Get-Service -Name $Name -ErrorAction SilentlyContinue
        if ($left) {
            sc.exe delete $Name 2>&1 | Out-Null
            Start-Sleep -Seconds 1
            $left = Get-Service -Name $Name -ErrorAction SilentlyContinue
        }
        if ($left) {
            throw ("failed to remove existing service {0}; nssm exit={1} out={2}" -f $Name, $rm.ExitCode, ($rm.Output -join ' '))
        }
    } elseif (Get-Command Remove-BobiverseServiceScOnly -ErrorAction SilentlyContinue) {
        # FR #11730: keep the SCM entry. sc delete left the key in place on 3.0.2477.
        Remove-BobiverseServiceScOnly -Name $Name -KeepService
    } else {
        $null = & sc.exe stop $Name 2>&1
        Start-Sleep -Seconds 2
        $null = & sc.exe delete $Name 2>&1
    }
    Write-Host "INFO removed $Name"
}

# Issue #273: always tear down any prior install, then register from this tree.
Remove-AircConsoleService -Exe $Nssm -Name $ServiceName
Write-Host "INFO Installing $ServiceName"

# FR #3639: no --operators-file / -OperatorsFile in AppParameters (prior OperatorsFile is not carried).

# FR #11052: prefer airc-service-net.exe for native SCM. FR #2397: else PyInstaller airc.exe. Legacy: powershell.
$aircServiceNetExe = Join-Path $packRoot 'airc\airc-service-net.exe'
$useAircServiceNet = Test-Path -LiteralPath $aircServiceNetExe
$aircExe = Join-Path $packRoot 'airc\airc.exe'
$useAircExe = (-not $useAircServiceNet) -and (Test-Path -LiteralPath $aircExe)
$useAircNativeScm = $useAircServiceNet -or $useAircExe
$scmNativeBinary = ''
$scmNativeArguments = ''
if ($useAircServiceNet) {
    $aircServiceNetExe = (Resolve-Path -LiteralPath $aircServiceNetExe).Path
    $scmNativeBinary = $aircServiceNetExe
    $scmNativeArguments = "--service --service-name `"$ServiceName`""
    $appTarget = $aircServiceNetExe
    $appDirectory = $packRoot
    Write-Host 'INFO Airc SCM host=airc-service-net.exe (FR #11052 / digest #11047 CS-07)'
} elseif ($useAircExe) {
    $aircExe = (Resolve-Path -LiteralPath $aircExe).Path
    $appTarget = $aircExe
    $appDirectory = $packRoot
    Write-Host "INFO Airc Application=airc.exe (FR #2397 / #9130 native SCM)"
} else {
    if (-not $Nssm) {
        throw 'nssm missing: legacy Start-AircConsole path requires nssm.exe (issue #266)'
    }
    $inst = Invoke-AircNssm -Exe $Nssm -NssmArgs @('install', $ServiceName, 'powershell.exe')
    if ($inst.ExitCode -ne 0) {
        throw ("nssm install failed: {0} ({1})" -f $inst.ExitCode, ($inst.Output -join ' '))
    }
    # Issue #282: bake absolute python.exe into AppParameters (LocalSystem has no PATH).
    $resolvePy = Join-Path $scriptDir 'Resolve-AircConsolePython.ps1'
    if (Test-Path -LiteralPath $resolvePy) { . $resolvePy }
    if (-not $Python -or -not (Test-Path -LiteralPath $Python)) {
        if (Get-Command Resolve-AircConsolePythonPath -ErrorAction SilentlyContinue) {
            $Python = Resolve-AircConsolePythonPath -Preferred $Python -HintUserProfile $env:USERPROFILE
        }
    }
    if (-not $Python -or -not (Test-Path -LiteralPath $Python)) {
        throw 'python.exe not found for service install. Install Python (all-users) or pass -Python. Issue #282.'
    }
    $Python = (Resolve-Path -LiteralPath $Python).Path
    Write-Host "INFO service python=$Python"
    # Application MUST be powershell.exe (never the .ps1 Path - see NSSM GUI / issue #259).
    $appParams = "-NoProfile -ExecutionPolicy Bypass -File `"$Launcher`" -ServiceMode -ConsoleHome `"$ConsoleHome`""
    $appParams += " -Python `"$Python`""
    $appParams += " -PasswordFile `"$PasswordFile`""
    $appParams += " -ShopMode auto"
    if ($MachineId) { $appParams += " -MachineId `"$MachineId`"" }
    # FR #3639: always irc_ops; never -OperatorsFile.
    $appParams += " -AuthMode $AuthMode"
    # FR #3287: legacy Start-AircConsole.ps1 capability params.
    if (-not $ShellMode -and $priorId -and $priorId.PSObject.Properties['ShellMode'] -and $priorId.ShellMode) {
        $ShellMode = [string]$priorId.ShellMode
    }
    if (-not $Jobs -and $priorId -and $priorId.PSObject.Properties['Jobs'] -and $priorId.Jobs) {
        $Jobs = [string]$priorId.Jobs
    }
    if (-not $UpdateCap -and $priorId -and $priorId.PSObject.Properties['UpdateCap'] -and $priorId.UpdateCap) {
        $UpdateCap = [string]$priorId.UpdateCap
    }
    if (-not $ExtensionCap -and $priorId -and $priorId.PSObject.Properties['ExtensionCap'] -and $priorId.ExtensionCap) {
        $ExtensionCap = [string]$priorId.ExtensionCap
    }
    if ($ShellMode -in @('off', 'operators')) { $appParams += " -ShellMode $ShellMode" }
    if ($Jobs -in @('off', 'on')) { $appParams += " -Jobs $Jobs" }
    if ($UpdateCap -in @('off', 'on')) { $appParams += " -UpdateCap $UpdateCap" }
    if ($ExtensionCap -in @('off', 'on')) { $appParams += " -ExtensionCap $ExtensionCap" }
    if ($RequireAccount -or ($priorId -and $priorId.PSObject.Properties['RequireAccount'] -and $priorId.RequireAccount)) {
        $appParams += ' -RequireAccount'
        $RequireAccount = $true
    }
    if ($Accounts.Count -eq 0 -and $priorId -and $priorId.PSObject.Properties['Accounts'] -and $priorId.Accounts) {
        $Accounts = @(([string]$priorId.Accounts) -split '[,;\s]+' | Where-Object { $_ })
    }
    if ($Accounts.Count -gt 0) {
        $appParams += ' -Accounts'
        foreach ($a in $Accounts) { $appParams += " $a" }
    }
    $appTarget = 'powershell.exe'
    $appDirectory = (Split-Path $Launcher -Parent)
    Write-Host 'INFO Airc Application=powershell Start-AircConsole.ps1 (legacy; no airc\airc.exe)'
}

# FR #11631 / #3834: bake IRC switches into native SCM ImagePath (airc-service-net + airc.exe).
$nativeIrcTail = ''
if ($useAircServiceNet -or $useAircExe) {
    if (-not $AuthMode) { $AuthMode = 'irc_ops' }
    # FR #11785: airc-service-net Main only accepts ServiceCli ImagePath whitelist switches.
    # Capability flags (auth-mode, shell-mode, jobs, update, extension) live in config\airc.json.
    if ($useAircServiceNet) {
        $nativeIrcTail = "--home `"$ConsoleHome`" --password-file `"$PasswordFile`" --sasl --shop-mode auto"
        if ($MachineId) { $nativeIrcTail += " --machine `"$MachineId`"" }
    } else {
        $nativeIrcTail = "--home `"$ConsoleHome`" --password-file `"$PasswordFile`" --sasl --shop-mode auto --auth-mode $AuthMode"
        if ($MachineId) { $nativeIrcTail += " --machine `"$MachineId`"" }
        if (-not $ShellMode -and $priorId -and $priorId.PSObject.Properties['ShellMode'] -and $priorId.ShellMode) {
            $ShellMode = [string]$priorId.ShellMode
        }
        if (-not $Jobs -and $priorId -and $priorId.PSObject.Properties['Jobs'] -and $priorId.Jobs) {
            $Jobs = [string]$priorId.Jobs
        }
        if (-not $UpdateCap -and $priorId -and $priorId.PSObject.Properties['UpdateCap'] -and $priorId.UpdateCap) {
            $UpdateCap = [string]$priorId.UpdateCap
        }
        if (-not $ExtensionCap -and $priorId -and $priorId.PSObject.Properties['ExtensionCap'] -and $priorId.ExtensionCap) {
            $ExtensionCap = [string]$priorId.ExtensionCap
        }
        if ($ShellMode -in @('off', 'operators')) { $nativeIrcTail += " --shell-mode $ShellMode" }
        if ($Jobs -in @('off', 'on')) { $nativeIrcTail += " --jobs $Jobs" }
        if ($UpdateCap -eq 'on') { $nativeIrcTail += " --update on" }
        elseif ($UpdateCap -eq 'off') { $nativeIrcTail += " --update off" }
        if ($ExtensionCap -in @('off', 'on')) { $nativeIrcTail += " --extension $ExtensionCap" }
        if ($RequireAccount -or ($priorId -and $priorId.PSObject.Properties['RequireAccount'] -and $priorId.RequireAccount)) {
            $nativeIrcTail += ' --require-account'
            $RequireAccount = $true
        }
        if ($Accounts.Count -eq 0 -and $priorId -and $priorId.PSObject.Properties['Accounts'] -and $priorId.Accounts) {
            $Accounts = @(([string]$priorId.Accounts) -split '[,;\s]+' | Where-Object { $_ })
        }
        if ($Accounts.Count -gt 0) {
            $nativeIrcTail += ' --accounts'
            foreach ($a in $Accounts) { $nativeIrcTail += " $a" }
        }
    }
    # FR #11771: sc config replaces the whole binPath. A shop that already joins on
    # WSS must keep --transport and --ws-url. Dropping them leaves raw TCP, which
    # times out on networks that only allow the WSS front door.
    if ($nativeIrcTail -notmatch '(?i)--transport\s') {
        $priorImg = ''
        $svcKey = "HKLM:\SYSTEM\CurrentControlSet\Services\$ServiceName"
        if (Test-Path -LiteralPath $svcKey) {
            $priorProp = Get-ItemProperty -LiteralPath $svcKey -Name ImagePath -ErrorAction SilentlyContinue
            if ($priorProp) { $priorImg = [string]$priorProp.ImagePath }
        }
        if ($priorImg -match '(?i)--transport\s+(\S+)') {
            $nativeIrcTail += ' --transport ' + $Matches[1].Trim('"')
        }
        $priorWs = ''
        if ($priorImg -match '(?i)--ws-url\s+"([^"]+)"') { $priorWs = $Matches[1] }
        elseif ($priorImg -match '(?i)--ws-url\s+(\S+)') { $priorWs = $Matches[1].Trim('"') }
        if ($priorWs) { $nativeIrcTail += " --ws-url `"$priorWs`"" }
    }
    Write-Host ("INFO FR #3287/#5295 native IRC tail shell={0} jobs={1} update={2} extension={3} require_account={4} accounts={5}" -f $(if ($ShellMode) { $ShellMode } else { '-' }), $(if ($Jobs) { $Jobs } else { '-' }), $(if ($UpdateCap) { $UpdateCap } else { '-' }), $(if ($ExtensionCap) { $ExtensionCap } else { '-' }), [int][bool]$RequireAccount, $Accounts.Count)
}

# FR #1546 / FR #4015: expand DisplayName/Description (never leave literal #machine / #{machine}).
# Prefer -MachineId / script id; else sanitize COMPUTERNAME. Never fall back to the word 'machine'.
$dnMachine = if ($MachineId) { $MachineId } elseif ($script:AircConsoleMachineId) { $script:AircConsoleMachineId } else { '' }
if (-not $dnMachine) {
    $dnMachine = ([string]$env:COMPUTERNAME -replace '[^A-Za-z0-9_-]+', '-').Trim('-_').ToLowerInvariant()
}
if (-not $dnMachine) { $dnMachine = 'local' }
$displayName = "airc console (#${dnMachine} IRC shell)"
$description = "FR #253: nick console on #${dnMachine}; auth PRIVMSG -> shell; silent in channel."
# Fleet id is passed via AppParameters -MachineId (LocalSystem has no user env).
$logDir = Join-Path $packRoot 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir 'airc-console.log'
Write-Host "INFO service DisplayName=$displayName"
Write-Host "INFO service log=$log"
if ($useAircNativeScm) {
    if (-not (Get-Command Register-BobiverseNativeOwnProcessService -ErrorAction SilentlyContinue)) {
        throw 'FR #9130 Register-BobiverseNativeOwnProcessService.ps1 missing beside installer'
    }
    if ($useAircServiceNet) {
        $nativeBin = $scmNativeBinary
        $nativeArgs = "$scmNativeArguments $nativeIrcTail --log-file `"$log`""
    } else {
        $nativeBin = $aircExe
        $nativeArgs = "$nativeIrcTail --log-file `"$log`""
    }
    Register-BobiverseNativeOwnProcessService -Name $ServiceName -BinaryPath $nativeBin -Arguments $nativeArgs `
        -DisplayName $displayName -Description $description -FailureRestartDelaysMs @(5000, 5000, 10000)
    Write-Host "INFO FR #9130 failure actions restart/5000/restart/5000/restart/10000 (NSSM AppRestartDelay parity)"
} else {
    $setPairs = @(
        @('Application', $appTarget),
        @('AppDirectory', $appDirectory),
        @('AppParameters', $appParams),
        @('DisplayName', $displayName),
        @('Description', $description),
        @('Start', 'SERVICE_AUTO_START'),
        @('AppExit', 'Default', 'Restart'),
        @('AppRestartDelay', '5000'),
        @('AppThrottle', '1500'),
        @('ObjectName', 'LocalSystem'),
        @('AppStdout', $log),
        @('AppStderr', $log),
        @('AppStdoutCreationDisposition', '4'),
        @('AppStderrCreationDisposition', '4'),
        @('AppRotateFiles', '1'),
        @('AppRotateBytes', '1048576')
    )
    foreach ($pair in $setPairs) {
        $argsN = @('set', $ServiceName) + $pair
        $r = Invoke-AircNssm -Exe $Nssm -NssmArgs $argsN
        if ($r.ExitCode -ne 0) {
            throw ("nssm set failed ({0}): {1}" -f ($pair -join ' '), ($r.Output -join ' '))
        }
    }
}

# FR #3288: lock ConsoleHome + secret files to SYSTEM + Administrators (no Users inheritance).
if (Get-Command Protect-BobiverseSecretPath -ErrorAction SilentlyContinue) {
    Protect-BobiverseSecretPath -Path $ConsoleHome -Recurse
    $acctJson = Join-Path $ConsoleHome 'accounts.json'
    foreach ($sec in @($PasswordFile, $ergoFile, $opsFile, $acctJson)) {
        if ($sec -and (Test-Path -LiteralPath $sec)) {
            Protect-BobiverseSecretPath -Path $sec
        }
    }
    $cfgDir = Join-Path $installRootForHome 'config'
    if (Test-Path -LiteralPath $cfgDir) {
        Protect-BobiverseSecretPath -Path $cfgDir -Recurse
    }
} else {
    icacls $ConsoleHome /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' /T 2>$null | Out-Null
    foreach ($sec in @($PasswordFile, $ergoFile, $opsFile)) {
        if ($sec -and (Test-Path -LiteralPath $sec)) {
            icacls $sec /inheritance:r /grant:r '*S-1-5-18:(F)' '*S-1-5-32-544:(F)' 2>$null | Out-Null
        }
    }
}
Remove-AircDefaultProfileSecrets

if ($useAircNativeScm) {
    $imgPath = Get-BobiverseNativeServiceImagePath -Name $ServiceName
    Write-Host ("ImagePath=" + $imgPath)
    if ($imgPath -match '(?i)nssm\.exe') { throw 'FR #9130 post-install verify: service still nssm-hosted' }
    if ($useAircServiceNet) {
        if ($imgPath -notmatch '(?i)airc-service-net\.exe') {
            throw 'FR #11052 post-install verify: ImagePath missing airc-service-net.exe'
        }
    } elseif ($imgPath -notmatch '(?i)airc\.exe') {
        throw 'FR #9130 post-install verify: ImagePath missing airc.exe'
    }
} else {
    $appGet = Invoke-AircNssm -Exe $Nssm -NssmArgs @('get', $ServiceName, 'Application')
    $parGet = Invoke-AircNssm -Exe $Nssm -NssmArgs @('get', $ServiceName, 'AppParameters')
    Write-Host ("Application=" + ($appGet.Output -join ' ').Trim())
    Write-Host ("AppParameters=" + ($parGet.Output -join ' ').Trim())
}

if ($NoStart) {
    Write-Host 'INFO Install done; -NoStart set - not starting service.'
} else {
    # #277 unattended end state: service Running.
    Write-Host "INFO starting $ServiceName"
    $ctrlPs1 = Join-Path $scriptDir 'Invoke-AircServiceControl.ps1'
    $started = $false
    if ($useAircNativeScm -and (Test-Path -LiteralPath $ctrlPs1)) {
        & $ctrlPs1 -Action start
        if ($LASTEXITCODE -eq 0) { $started = $true }
    }
    if (-not $started) {
        $prevEa = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            Start-Service -Name $ServiceName -ErrorAction Continue
        } finally {
            $ErrorActionPreference = $prevEa
        }
    }
    $deadline = (Get-Date).AddSeconds(45)
    $running = $false
    do {
        if ($useAircNativeScm -and (Test-Path -LiteralPath $ctrlPs1)) {
            $st = & $ctrlPs1 -Action status
            if ($LASTEXITCODE -eq 0 -and "$st" -match 'RUNNING') { $running = $true; break }
        } else {
            $svc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
            if ($svc -and $svc.Status -eq 'Running') { $running = $true; break }
        }
        Start-Sleep -Seconds 2
    } while ((Get-Date) -lt $deadline)
    if (-not $running) {
        $logHint = Join-Path $packRoot 'logs\airc-console.log'
        throw ("$ServiceName failed to reach Running. Check $logHint")
    }
    Write-Host "INFO $ServiceName Running"
    # FR #14643: RUNNING must leave the documented fleet console log for shell/auth diagnosis.
    $logDeadline = (Get-Date).AddSeconds(30)
    $logReady = Test-Path -LiteralPath $log -PathType Leaf
    while (-not $logReady -and (Get-Date) -lt $logDeadline) {
        Start-Sleep -Seconds 2
        $logReady = Test-Path -LiteralPath $log -PathType Leaf
    }
    if (-not $logReady) {
        throw ("FR #14643: $ServiceName is RUNNING but fleet console log missing or not a file: $log (re-run Install-Airc or check ImagePath --log-file)")
    }
    Write-Host "INFO FR #14643 fleet console log present $log"
}

# FR #8009: health step runs in airc.exe, not PowerShell. AIRC_SELFTEST=0 skips it.
if ($env:AIRC_SELFTEST -ne '0') {
    $probeExe = Join-Path $packRoot 'airc\airc.exe'
    if (-not (Test-Path -LiteralPath $probeExe)) { $probeExe = Join-Path $packRoot 'airc.exe' }
    if (-not (Test-Path -LiteralPath $probeExe)) {
        throw "airc connect self-test failed: airc.exe not found (looked under $packRoot). AIRC_SELFTEST=0 skips this step."
    }
    $probeLines = New-Object System.Collections.Generic.List[string]
    & $probeExe --connect-selftest 2>&1 | ForEach-Object { $probeLines.Add([string]$_) }
    $probeCode = $LASTEXITCODE
    $probeText = ($probeLines -join "`n")
    if ($probeCode -ne 0 -and $probeText -match '(?i)tcp connect timeout|network firewall') {
        # FR #11771: this network blocks raw TCP. The live client uses WSS.
        # A timeout here must not roll the MSI back.
        Write-Host ("WARN FR #11771 connect-selftest tcp timeout; install continues. " + $probeText.Trim())
    } elseif ($probeCode -ne 0) {
        throw "airc connect self-test failed (exit $probeCode). See the install log."
    } else {
        Write-Host 'INFO FR #8009 connect self-test ok'
    }
} else {
    Write-Host 'INFO FR #8009 connect self-test skipped AIRC_SELFTEST=0'
}

$done = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($done) {
    $done | Format-Table Name, Status, StartType -AutoSize
} else {
    Write-Host "INFO service $ServiceName registered (not visible to Get-Service on this token)"
}
Write-Host 'INFO Install complete (unattended #277).'
Write-Host "INFO home=$ConsoleHome auth=control-channel +o/+h (FR #3639) + console.password (NickServ GUID) + ergo.password (from release config\\ergo.password)"
