#Requires -Version 4.0
<#
.SYNOPSIS
  Shared helpers for bobiverse Install-*.ps1 (clean reinstall, NSSM, skills, shortcuts).
#>

function Test-BobiverseIsAdmin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $p = New-Object Security.Principal.WindowsPrincipal($id)
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Get-BobiverseBridgeConfigCandidates {
    <# FR #10775: bridge config.json paths that may carry seat_target for tray/ear. #>
    param([string[]]$ExtraPaths = @())
    $paths = New-Object System.Collections.Generic.List[string]
    foreach ($p in $ExtraPaths) {
        if ($p -and (Test-Path -LiteralPath $p -PathType Leaf)) { [void]$paths.Add($p) }
    }
    $bridgeHome = [string]$env:BOB_BRIDGE_HOME
    if (-not $bridgeHome.Trim()) {
        $profile = [string]$env:USERPROFILE
        if ($profile.Trim()) { $bridgeHome = Join-Path $profile '.grok\bob-bridge' }
    }
    if ($bridgeHome.Trim()) {
        $cfg = Join-Path $bridgeHome 'config.json'
        if (Test-Path -LiteralPath $cfg -PathType Leaf) { [void]$paths.Add($cfg) }
    }
    return @($paths | Select-Object -Unique)
}

function Set-BobiverseJsonSeatTarget {
    <# FR #10775: set seat_target on a JSON config (UTF-8 no BOM); merge when the file exists. #>
    param(
        [Parameter(Mandatory)][string]$ConfigPath,
        [int]$SeatTarget = 0,
        [switch]$WhatIf
    )
    if (-not $ConfigPath.Trim()) { return $false }
    try { $ConfigPath = [IO.Path]::GetFullPath($ConfigPath) } catch { return $false }
    $data = @{ seat_target = $SeatTarget }
    if (Test-Path -LiteralPath $ConfigPath -PathType Leaf) {
        try {
            $existing = [IO.File]::ReadAllText($ConfigPath) | ConvertFrom-Json
            if ($existing) {
                $merged = @{}
                foreach ($p in @($existing.PSObject.Properties)) { $merged[$p.Name] = $p.Value }
                $merged['seat_target'] = $SeatTarget
                $data = $merged
            }
        } catch { }
    }
    $parent = Split-Path -Parent $ConfigPath
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        if ($WhatIf) { return $true }
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    $json = ($data | ConvertTo-Json -Depth 8 -Compress:$false)
    if ($WhatIf) { return $true }
    [IO.File]::WriteAllText($ConfigPath, $json + [Environment]::NewLine, (New-Object Text.UTF8Encoding $false))
    return $true
}

function Ensure-BobiverseSeatsOffInstall {
    <#
      FR #10775: durable seats-off - create install kill-switches, never delete run\cloud-seats.disabled.
      Does not copy hotpatch Start-Bob / ear scripts; sync from git for product bits.
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string[]]$ExtraConfigPaths = @(),
        [switch]$WhatIf
    )
    try { $InstallRoot = [IO.Path]::GetFullPath($InstallRoot) } catch { return @() }
    $stamp = "seats-off $(Get-Date -Format 'yyyy-MM-ddTHH:mm:ssZ')"
    $actions = New-Object System.Collections.Generic.List[string]
    $markers = @(
        @{ Rel = 'run\cloud-seats.disabled'; Text = "$stamp`n" },
        @{ Rel = 'run\startworker\empty-online.disabled'; Text = "operator fuel hold`n" }
    )
    foreach ($m in $markers) {
        $path = Join-Path $InstallRoot $m.Rel
        $parent = Split-Path -Parent $path
        if ($parent -and -not (Test-Path -LiteralPath $parent)) {
            if (-not $WhatIf) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
        }
        if (Test-Path -LiteralPath $path -PathType Leaf) {
            [void]$actions.Add("kept:$($m.Rel)")
        } elseif ($WhatIf) {
            [void]$actions.Add("would-create:$($m.Rel)")
        } else {
            [IO.File]::WriteAllText($path, $m.Text, (New-Object Text.UTF8Encoding $false))
            [void]$actions.Add("created:$($m.Rel)")
        }
    }
    $configDir = Join-Path $InstallRoot 'config'
    if (Test-Path -LiteralPath $configDir -PathType Container) {
        $stFile = Join-Path $configDir 'seat_target'
        if ($WhatIf) {
            if (-not (Test-Path -LiteralPath $stFile -PathType Leaf)) { [void]$actions.Add('would-create:config\seat_target') }
        } elseif (-not (Test-Path -LiteralPath $stFile -PathType Leaf) -or ((Get-Content -LiteralPath $stFile -Raw).Trim() -ne '0')) {
            [IO.File]::WriteAllText($stFile, '0', [Text.UTF8Encoding]::new($false))
            [void]$actions.Add('seat_target=0:config\seat_target')
        }
    }
    $runMarker = Join-Path $InstallRoot 'run\seat_target.0'
    $runParent = Split-Path -Parent $runMarker
    if ($runParent -and -not (Test-Path -LiteralPath $runParent)) {
        if (-not $WhatIf) { New-Item -ItemType Directory -Force -Path $runParent | Out-Null }
    }
    if ($WhatIf) {
        if (-not (Test-Path -LiteralPath $runMarker -PathType Leaf)) { [void]$actions.Add('would-create:run\seat_target.0') }
    } elseif (-not (Test-Path -LiteralPath $runMarker -PathType Leaf)) {
        [IO.File]::WriteAllText($runMarker, "seats-off`n", [Text.UTF8Encoding]::new($false))
        [void]$actions.Add('created:run\seat_target.0')
    }
    foreach ($cfg in (Get-BobiverseBridgeConfigCandidates -ExtraPaths $ExtraConfigPaths)) {
        $leaf = $cfg
        try { $leaf = $cfg.Replace($InstallRoot, '').TrimStart('\') } catch { $leaf = (Split-Path -Leaf $cfg) }
        if (Set-BobiverseJsonSeatTarget -ConfigPath $cfg -SeatTarget 0 -WhatIf:$WhatIf) {
            [void]$actions.Add("seat_target=0:$leaf")
        }
    }
    return @($actions)
}

function Get-BobiverseBridgeSeatTarget {
    <# FR #10581: bridge config.json seat_target (0 = seats off); read each call.
       FR #10732: [IO.File]::ReadAllText (BOM-aware); Get-Content -Encoding utf8 mis-parses BOM config.json. #>
    $bridgeHome = [string]$env:BOB_BRIDGE_HOME
    if (-not $bridgeHome.Trim()) {
        $profile = [string]$env:USERPROFILE
        if ($profile.Trim()) { $bridgeHome = Join-Path $profile '.grok\bob-bridge' }
    }
    if (-not $bridgeHome.Trim()) { return $null }
    $cfg = Join-Path $bridgeHome 'config.json'
    if (-not (Test-Path -LiteralPath $cfg -PathType Leaf)) { return $null }
    try {
        $j = [IO.File]::ReadAllText($cfg) | ConvertFrom-Json
        if ($j.PSObject.Properties.Name -notcontains 'seat_target') { return $null }
        return [int]$j.seat_target
    } catch { return $null }
}

function Get-BobiverseNoUpdateReason {
    <#
      FR #6259: documented no-update guard BOBIVERSE_NO_UPDATE=1 (skips Sync + Update on service start).
      Trim Process and Machine values: NSSM AppEnvironmentExtra / REG_MULTI_SZ often carry trailing CR/space,
      and Start-Bob previously compared $env: exactly to "1" so Sync still ran while Update (which Trimmed)
      skipped. Returns a non-secret reason string when the guard is effective; else $null.
      FR #10581 / #10599: honour install home\no-update.guard (ircBob SYSTEM home), install-root guard,
      profile .bobiverse\no-update.guard, bridge seat_target=0, and empty-online.disabled so tip sync does
      not replace a pinned bob-ear.exe on seats-off machines.
      FR #13196: config\autoupdate.disabled suppresses sync-from-repo on service start (same as release Update opt-out).
      Does not cover BOB_AUTOUPDATE=0 (release Update only when guard absent).
    #>
    param([string]$InstallRoot = '')
    foreach ($scope in @('Process', 'Machine')) {
        $n = [Environment]::GetEnvironmentVariable('BOBIVERSE_NO_UPDATE', $scope)
        if ($n -and ($n.Trim() -eq '1')) { return 'BOBIVERSE_NO_UPDATE=1' }
    }
    if ($InstallRoot) {
        try { $InstallRoot = [IO.Path]::GetFullPath($InstallRoot) } catch { }
    }
    if ($InstallRoot) {
        foreach ($rel in @('home\no-update.guard', 'no-update.guard')) {
            $guard = Join-Path $InstallRoot $rel
            if (Test-Path -LiteralPath $guard -PathType Leaf) { return "$rel present" }
        }
        $emptyOnline = Join-Path $InstallRoot 'run\startworker\empty-online.disabled'
        if (Test-Path -LiteralPath $emptyOnline -PathType Leaf) {
            return 'empty-online.disabled present'
        }
        $auto = Join-Path $InstallRoot 'config\autoupdate.disabled'
        if (Test-Path -LiteralPath $auto -PathType Leaf) {
            return 'config\autoupdate.disabled present'
        }
    }
    $profile = [string]$env:USERPROFILE
    if ($profile.Trim()) {
        $profileGuard = Join-Path $profile '.bobiverse\no-update.guard'
        if (Test-Path -LiteralPath $profileGuard -PathType Leaf) {
            return 'profile\no-update.guard present'
        }
    }
    $seatTarget = Get-BobiverseBridgeSeatTarget
    if ($null -ne $seatTarget -and [int]$seatTarget -eq 0) { return 'seat_target=0' }
    return $null
}

function Get-BobiverseBobEarInstallRefused {
    <#
      FR #10601 / FR #10671: refuse replacing scripts\bob-ear.exe (and provenance.txt beside it).
      Includes Get-BobiverseNoUpdateReason plus operator release/ear pin markers that must
      not be overridden by Sync compose robocopy or Install-BobEarExe.
    #>
    param([string]$InstallRoot = '')
    $r = Get-BobiverseNoUpdateReason -InstallRoot $InstallRoot
    if ($r) { return $r }
    if ($InstallRoot) {
        try { $InstallRoot = [IO.Path]::GetFullPath($InstallRoot) } catch { }
        $pin = Join-Path $InstallRoot 'config\ear-pin.marker'
        if (Test-Path -LiteralPath $pin -PathType Leaf) {
            return 'config\ear-pin.marker present'
        }
    }
    return $null
}

function Test-BobiverseBobEarHelpSmoke {
    <#
      FR #10556: frozen argparse exes may return native exit -1 or 2 under PowerShell even when --help printed.
      Pass when usage markers appear and the exit code is a known harmless quirk (0, -1, 2).
    #>
    param(
        [int]$ExitCode,
        [string]$Text
    )
    if ($Text -notmatch 'nick' -and $Text -notmatch '--host') { return $false }
    return ($ExitCode -in 0, -1, 2)
}

function Set-BobiverseSeatsOffEarLatch {
    <#
      FR #10679 / #10771: install kill-switch markers beat stale NSSM seat-target pin.
      Never delete run\cloud-seats.disabled. empty-online.disabled is desktop-only.
    #>
    param([string]$InstallRoot = '')
    if (-not $InstallRoot) { return $false }
    try { $InstallRoot = [IO.Path]::GetFullPath($InstallRoot) } catch { return $false }
    $reason = $null
    foreach ($marker in @(
            (Join-Path $InstallRoot 'run\startworker\fuel-hold.disabled'),
            (Join-Path $InstallRoot 'run\cloud-seats.disabled')
        )) {
        if (Test-Path -LiteralPath $marker -PathType Leaf) {
            $reason = (Split-Path $marker -Leaf)
            break
        }
    }
    if (-not $reason) {
        $stMarker = Join-Path $InstallRoot 'run\seat_target.0'
        $stFile = Join-Path $InstallRoot 'config\seat_target'
        if ((Test-Path -LiteralPath $stMarker -PathType Leaf) -or (
                (Test-Path -LiteralPath $stFile -PathType Leaf) -and ((Get-Content -LiteralPath $stFile -Raw).Trim() -eq '0')
            )) {
            $reason = 'seat_target=0'
        }
    }
    if (-not $reason) { return $false }
    $env:BOB_CLOUD_DISABLED = '1'
    $env:BOB_SEAT_TARGET = '0'
    $env:BOB_CLOUD_SEAT_TARGET = '0'
    Write-Host ("INFO seats-off-ear-latch reason={0} BOB_CLOUD_DISABLED=1 (kill-switch-first FR #10771)" -f $reason)
    return $true
}


function Protect-BobiverseSecretPath {
    <#
      FR #3288: lock a secret file or directory to SYSTEM + Administrators only.
      Removes inheritance and drops Users / Authenticated Users / Everyone / CREATOR OWNER /
      installing-user ACEs. Optional -ServiceAccount gets Read when it is not LocalSystem.
    #>
    param(
        [Parameter(Mandatory)][string]$Path,
        [string]$ServiceAccount = '',
        [switch]$Recurse
    )
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return }
    $item = Get-Item -LiteralPath $Path -Force
    # Snapshot paths first. Apply files before directories so a locked parent cannot
    # block Get-Item on children (and so Medium-IL tokens finish the walk).
    $entries = New-Object System.Collections.Generic.List[object]
    [void]$entries.Add([pscustomobject]@{ FullName = $item.FullName; IsDir = [bool]$item.PSIsContainer })
    if ($Recurse -and $item.PSIsContainer) {
        Get-ChildItem -LiteralPath $item.FullName -Recurse -Force -ErrorAction SilentlyContinue | ForEach-Object {
            [void]$entries.Add([pscustomobject]@{ FullName = $_.FullName; IsDir = [bool]$_.PSIsContainer })
        }
    }
    $ordered = @($entries | Sort-Object @{ Expression = { if ($_.IsDir) { 1 } else { 0 } } }, @{ Expression = { $_.FullName.Length }; Descending = $true })
    $sys = New-Object System.Security.Principal.SecurityIdentifier 'S-1-5-18'
    $adm = New-Object System.Security.Principal.SecurityIdentifier 'S-1-5-32-544'
    $full = [System.Security.AccessControl.FileSystemRights]::FullControl
    $read = [System.Security.AccessControl.FileSystemRights]::ReadAndExecute
    $allow = [System.Security.AccessControl.AccessControlType]::Allow
    $svcSid = $null
    if ($ServiceAccount -and ($ServiceAccount -notmatch '(?i)^(NT AUTHORITY\\)?SYSTEM$|^S-1-5-18$')) {
        try {
            $svcSid = (New-Object System.Security.Principal.NTAccount($ServiceAccount)).Translate(
                [type]'System.Security.Principal.SecurityIdentifier'
            )
        } catch {
            Write-Host ("WARN Protect-BobiverseSecretPath: cannot resolve ServiceAccount={0}: {1}" -f $ServiceAccount, $_.Exception.Message)
        }
    }
    foreach ($e in $ordered) {
        $t = [string]$e.FullName
        $isDir = [bool]$e.IsDir
        if ($isDir) {
            $acl = New-Object System.Security.AccessControl.DirectorySecurity
            $inherit = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor `
                [System.Security.AccessControl.InheritanceFlags]::ObjectInherit
        } else {
            $acl = New-Object System.Security.AccessControl.FileSecurity
            $inherit = [System.Security.AccessControl.InheritanceFlags]::None
        }
        $prop = [System.Security.AccessControl.PropagationFlags]::None
        $acl.SetAccessRuleProtection($true, $false)
        $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($sys, $full, $inherit, $prop, $allow)))
        $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($adm, $full, $inherit, $prop, $allow)))
        if ($svcSid) {
            $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($svcSid, $read, $inherit, $prop, $allow)))
        }
        Set-Acl -LiteralPath $t -AclObject $acl
    }
}

function Get-BobiverseScriptDir {
    if ($PSScriptRoot) { return $PSScriptRoot }
    if ($PSCommandPath) { return (Split-Path -Parent $PSCommandPath) }
    if ($MyInvocation.MyCommand.Path) { return (Split-Path -Parent $MyInvocation.MyCommand.Path) }
    throw 'cannot resolve bobiverse scripts directory'
}

function Invoke-BobiverseBypassFileScript {
    <#
      FR #12364: run a .ps1 in a child PowerShell with -ExecutionPolicy Bypass -File.
      Restricted/RemoteSigned fleet hosts (staged copy under %TEMP%, WinRM) must not
      depend on machine execution policy or Set-ExecutionPolicy from an install.
    #>
    param(
        [Parameter(Mandatory)][string]$FilePath,
        [object[]]$ArgumentList = @()
    )
    if (-not (Test-Path -LiteralPath $FilePath -PathType Leaf)) {
        throw "missing script: $FilePath"
    }
    $psExe = Join-Path $env:WINDIR 'System32\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $psExe)) {
        $psExe = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
    }
    if (-not $psExe) { throw 'powershell.exe not found' }
    $all = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $FilePath) + @($ArgumentList)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $psExe @all 2>&1 | ForEach-Object { $_ }
        return [int]$LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Invoke-BobiverseNssm {
    param([Parameter(Mandatory)][string]$Exe, [Parameter(Mandatory)][string[]]$NssmArgs)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $out = & $Exe @NssmArgs 2>&1
        $code = [int]$LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    return [pscustomobject]@{ ExitCode = $code; Output = @($out | ForEach-Object { "$_" }) }
}

function Invoke-BobiverseNssmChecked {
    <# nssm call that THROWS on a non-zero exit (installer bug: install/set results were ignored). #>
    param([Parameter(Mandatory)][string]$Exe, [Parameter(Mandatory)][string[]]$NssmArgs)
    $r = Invoke-BobiverseNssm -Exe $Exe -NssmArgs $NssmArgs
    if ($r.ExitCode -ne 0) {
        # Never echo parameter VALUES: ObjectName carries the service password and
        # AppEnvironmentExtra carries BOB_IRC_PASSWORD. Show verb/service/parameter only.
        $shown = ($NssmArgs | Select-Object -First 3) -join ' '
        throw "nssm $shown failed ($($r.ExitCode)): $($r.Output -join ' ')"
    }
    return $r
}

function Get-BobiverseNssmApplication {
    <# FR #2475: read NSSM Application from the service registry (path only; no secrets). #>
    param([Parameter(Mandatory)][string]$ServiceName)
    try {
        $k = "HKLM:\SYSTEM\CurrentControlSet\Services\$ServiceName\Parameters"
        if (Test-Path -LiteralPath $k) {
            return [string](Get-ItemProperty -LiteralPath $k -Name Application -ErrorAction Stop).Application
        }
    } catch { }
    return ''
}

function Get-BobiverseEarServiceHome {
    <#
      FR #2943 / VISION S3: home the live ircBob ear drains (LocalSystem Start-Bob -> InstallRoot\home).
      Interactive tray / Restart-BobEar must write depart-request + departure PRIVMSG here - not
      %USERPROFILE%\.bobiverse - or the announce never reaches IRC.
      Override: BOB_EAR_HOME. Else NSSM AppDirectory parent\home (FR #14189), else InstallRoot\home, else product root\home.
    #>
    param(
        [string]$ServiceName = 'ircBob',
        [string]$InstallRoot = ''
    )
    $ov = ([string]$env:BOB_EAR_HOME).Trim()
    if ($ov) {
        try { return [IO.Path]::GetFullPath($ov) } catch { return $ov }
    }
    # FR #14189: live NSSM AppDirectory beats script-derived InstallRoot\home (nested bob\bob\scripts layout).
    try {
        $k = "HKLM:\SYSTEM\CurrentControlSet\Services\$ServiceName\Parameters"
        if (Test-Path -LiteralPath $k) {
            $ad = [string](Get-ItemProperty -LiteralPath $k -Name AppDirectory -ErrorAction SilentlyContinue).AppDirectory
            if ($ad) {
                $svcRoot = $ad
                if ((Split-Path -Leaf $ad) -ieq 'scripts') { $svcRoot = Split-Path -Parent $ad }
                return [IO.Path]::GetFullPath((Join-Path $svcRoot 'home'))
            }
        }
    } catch { }
    $root = ([string]$InstallRoot).Trim()
    if ($root) {
        try { return [IO.Path]::GetFullPath((Join-Path $root 'home')) } catch { return (Join-Path $root 'home') }
    }
    try {
        if (Get-Command Get-BobiverseProductRoot -ErrorAction SilentlyContinue) {
            $pr = [string](Get-BobiverseProductRoot -Product bob)
            if ($pr) { return [IO.Path]::GetFullPath((Join-Path $pr 'home')) }
        }
    } catch { }
    return ''
}

function Set-BobiverseNssmApplicationSafe {
    <#
      FR #2475: never point NSSM Application at a missing exe.
      If NewApplication is a filesystem path that does not exist, keep the previous Application
      (or throw when -RequireExe and nothing valid remains). powershell.exe / cmd.exe are allowed.
    #>
    param(
        [Parameter(Mandatory)][string]$Nssm,
        [Parameter(Mandatory)][string]$ServiceName,
        [Parameter(Mandatory)][string]$NewApplication,
        [string]$AppDirectory = '',
        [switch]$RequireExe
    )
    $prev = Get-BobiverseNssmApplication -ServiceName $ServiceName
    $new = [string]$NewApplication
    $isShell = ($new -match '(?i)(^|[\\/])(powershell|pwsh|cmd)\.exe$') -or ($new -ieq 'powershell.exe') -or ($new -ieq 'pwsh.exe') -or ($new -ieq 'cmd.exe')
    if (-not $isShell) {
        if (-not (Test-Path -LiteralPath $new)) {
            Write-Host "WARN FR#2475 refuse NSSM Application=$new (missing); keeping previous=$prev"
            if ($RequireExe -and -not ($prev -and (Test-Path -LiteralPath $prev))) {
                throw "FR#2475: refused to set Application to missing path and no valid previous Application for $ServiceName"
            }
            return [pscustomobject]@{ Ok = $false; KeptPrevious = $true; Application = $prev; Refused = $new }
        }
    }
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'Application', $new))
    if ($AppDirectory) {
        [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppDirectory', $AppDirectory))
    }
    if (-not $isShell -and -not (Test-Path -LiteralPath $new)) {
        Write-Host "WARN FR#2475 Application vanished after set ($new); restoring previous=$prev"
        if ($prev) {
            [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'Application', $prev))
            return [pscustomobject]@{ Ok = $false; KeptPrevious = $true; Application = $prev; Refused = $new }
        }
        throw "FR#2475: Application missing after nssm set and no previous path to restore ($ServiceName)"
    }
    return [pscustomobject]@{ Ok = $true; KeptPrevious = $false; Application = $new; Refused = '' }
}


function Test-BobiverseMsiPendingTransaction {
    <#
      FR #4012: True when Windows Installer left an InProgress / Rollback stamp after a crash
      (class of Error 1705 on the next msiexec). Does not mean a live install is healthy.
    #>
    $inProg = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Installer\InProgress'
    if (Test-Path -LiteralPath $inProg) { return $true }
    $rb = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Installer\Rollback'
    if (Test-Path -LiteralPath $rb) {
        try {
            $kids = @(Get-ChildItem -LiteralPath $rb -ErrorAction SilentlyContinue)
            if ($kids.Count -gt 0) { return $true }
        } catch { }
    }
    return $false
}

function Clear-BobiverseMsiPendingTransaction {
    <#
      FR #4012: clear a stuck Windows Installer transaction so the next msiexec does not hit
      Error 1705 ("A previous installation for this product is in progress").

      Safe when no live msiexec /i|/x|/a is running: stop msiserver, remove InProgress,
      empty Rollback children, start msiserver. Logs a clear INFO line always when work is done.
    #>
    param(
        [string]$Why = 'pre-msiexec',
        [int]$WaitLiveSec = 20
    )
    $pending = Test-BobiverseMsiPendingTransaction
    $live = @()
    try {
        $live = @(Get-CimInstance Win32_Process -Filter "name = 'msiexec.exe'" -ErrorAction SilentlyContinue |
            Where-Object {
                $cl = [string]$_.CommandLine
                $cl -match '(?i)\s/(i|x|a|f)\b' -or $cl -match '(?i)\.msi\b'
            })
    } catch {
        $live = @(Get-Process -Name msiexec -ErrorAction SilentlyContinue)
    }
    if ($live.Count -gt 0) {
        Write-Host ("WARN FR#4012 live msiexec still running (count={0}); wait {1}s why={2}" -f $live.Count, $WaitLiveSec, $Why)
        Start-Sleep -Seconds ([Math]::Max(1, $WaitLiveSec))
        try {
            $live = @(Get-CimInstance Win32_Process -Filter "name = 'msiexec.exe'" -ErrorAction SilentlyContinue |
                Where-Object {
                    $cl = [string]$_.CommandLine
                    $cl -match '(?i)\s/(i|x|a|f)\b' -or $cl -match '(?i)\.msi\b'
                })
        } catch { $live = @() }
        if ($live.Count -gt 0) {
            Write-Host ("WARN FR#4012 still live msiexec after wait; not clearing InProgress why={0}" -f $Why)
            return [pscustomobject]@{ Cleared = $false; Pending = $pending; LiveMsiexec = $live.Count; Why = $Why }
        }
    }
    if (-not $pending) {
        # Still bounce msiserver when caller asks after 1705 --- service may be wedged with no key.
        if ($Why -match '(?i)1705') {
            try {
                $svc = Get-Service -Name msiserver -ErrorAction SilentlyContinue
                if ($svc -and $svc.Status -eq 'Running') {
                    Stop-Service -Name msiserver -Force -ErrorAction SilentlyContinue
                    Start-Sleep -Seconds 2
                }
                Start-Service -Name msiserver -ErrorAction SilentlyContinue
                Write-Host ("INFO FR#4012 restarted msiserver after 1705 (no InProgress key) why={0}" -f $Why)
                return [pscustomobject]@{ Cleared = $true; Pending = $false; LiveMsiexec = 0; Why = $Why }
            } catch {
                Write-Host ("WARN FR#4012 msiserver bounce failed: {0}" -f $_.Exception.Message)
            }
        }
        return [pscustomobject]@{ Cleared = $false; Pending = $false; LiveMsiexec = 0; Why = $Why }
    }
    $inProg = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Installer\InProgress'
    $rb = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Installer\Rollback'
    try {
        $svc = Get-Service -Name msiserver -ErrorAction SilentlyContinue
        if ($svc -and $svc.Status -eq 'Running') {
            Stop-Service -Name msiserver -Force -ErrorAction SilentlyContinue
            Start-Sleep -Seconds 2
        }
    } catch { }
    $removedInProgress = $false
    if (Test-Path -LiteralPath $inProg) {
        try {
            Remove-Item -LiteralPath $inProg -Recurse -Force -ErrorAction Stop
            $removedInProgress = $true
        } catch {
            Write-Host ("WARN FR#4012 remove InProgress failed: {0}" -f $_.Exception.Message)
        }
    }
    $rollbackCleared = 0
    if (Test-Path -LiteralPath $rb) {
        try {
            foreach ($k in @(Get-ChildItem -LiteralPath $rb -ErrorAction SilentlyContinue)) {
                try {
                    Remove-Item -LiteralPath $k.PSPath -Recurse -Force -ErrorAction Stop
                    $rollbackCleared++
                } catch { }
            }
        } catch { }
    }
    try { Start-Service -Name msiserver -ErrorAction SilentlyContinue } catch { }
    Write-Host ("INFO FR#4012 cleared pending MSI transaction InProgress={0} rollbackKids={1} why={2}" -f $removedInProgress, $rollbackCleared, $Why)
    return [pscustomobject]@{
        Cleared         = $true
        Pending         = $true
        RemovedInProgress = $removedInProgress
        RollbackCleared = $rollbackCleared
        LiveMsiexec     = 0
        Why             = $Why
    }
}

function Invoke-BobiverseMsiexecSerialized {
    <#
      FR #2475: serialise msiexec via Global\bobiverse-msiexec mutex; retry exit 1618
      (ERROR_INSTALL_ALREADY_RUNNING) a few times instead of leaving services half-upgraded.
      FR #4012: clear stuck InProgress / Rollback before run; retry exit 1705
      (previous installation in progress) after Clear-BobiverseMsiPendingTransaction.
      FR #5411: retry exit 1603 once the same way (file-in-use / pending after stop).
    #>
    param(
        [Parameter(Mandatory)][string[]]$ArgumentList,
        [string]$LogPath = '',
        [int]$TimeoutMs = 1200000,
        [int]$MaxAttempts = 6,
        [int]$RetryDelaySec = 15
    )
    $msiexec = Join-Path $env:SystemRoot 'System32\msiexec.exe'
    $mutex = New-Object System.Threading.Mutex($false, 'Global\bobiverse-msiexec')
    $held = $false
    try {
        try { $held = $mutex.WaitOne(1800000) } catch [System.Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw 'FR#2475: timed out waiting for Global\bobiverse-msiexec mutex' }
        [void](Clear-BobiverseMsiPendingTransaction -Why 'pre-msiexec')
        $code = -1
        for ($attempt = 1; $attempt -le $MaxAttempts; $attempt++) {
            $others = @(Get-Process -Name msiexec -ErrorAction SilentlyContinue)
            if ($others.Count -gt 0 -and $attempt -lt $MaxAttempts) {
                Write-Host "WARN FR#2475 msiexec busy (procs=$($others.Count)); wait $RetryDelaySec s attempt=$attempt"
                Start-Sleep -Seconds $RetryDelaySec
                continue
            }
            $p = Start-Process -FilePath $msiexec -ArgumentList $ArgumentList -PassThru -WindowStyle Hidden
            if (-not $p.WaitForExit([Math]::Max(1000, [int]$TimeoutMs))) {
                try { $p.Kill() } catch { }
                throw ("FR#2475: msiexec timed out after {0} ms (attempt {1})" -f $TimeoutMs, $attempt)
            }
            $code = [int]$p.ExitCode
            if ($code -eq 1618) {
                Write-Host "WARN FR#2475 msiexec exit 1618 (already running); retry in $RetryDelaySec s attempt=$attempt"
                Start-Sleep -Seconds $RetryDelaySec
                continue
            }
            if ($code -eq 1603) {
                Write-Host "WARN FR#5411 msiexec exit 1603 (fatal error); clear pending and retry attempt=$attempt"
                [void](Clear-BobiverseMsiPendingTransaction -Why 'after-1603')
                Start-Sleep -Seconds $RetryDelaySec
                continue
            }
            if ($code -eq 1705) {
                Write-Host "WARN FR#4012 msiexec exit 1705 (pending transaction); clear and retry attempt=$attempt"
                [void](Clear-BobiverseMsiPendingTransaction -Why 'after-1705')
                Start-Sleep -Seconds $RetryDelaySec
                continue
            }
            break
        }
        return [pscustomobject]@{ ExitCode = $code; LogPath = $LogPath }
    } finally {
        if ($held) { try { $mutex.ReleaseMutex() } catch { } }
        try { $mutex.Dispose() } catch { }
    }
}



function Get-BobiverseHeadlessPowerShellLaunch {
    <# FR #3909: scheduled-task / Startup launches that use powershell.exe -WindowStyle Hidden still
       create a visible console briefly (or for the whole run). On Win10 21H2+ / Server 2022, wrap with
       conhost.exe --headless so no window is ever shown. Older builds fall back to bare powershell. #>
    param(
        [Parameter(Mandatory)][string]$PowerShellArguments,
        [string]$PowerShellExe = ''
    )
    if (-not $PowerShellExe) {
        try { $PowerShellExe = (Get-Command powershell.exe -ErrorAction Stop).Source }
        catch { $PowerShellExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe' }
    }
    $args = ([string]$PowerShellArguments).Trim()
    $conhost = Join-Path $env:SystemRoot 'System32\conhost.exe'
    $build = 0
    try {
        $build = [int](Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -Name CurrentBuildNumber -ErrorAction Stop).CurrentBuildNumber
    } catch { $build = 0 }
    # --headless landed in Windows 10 21H2 (19044); Server 2022 is 20348.
    if ((Test-Path -LiteralPath $conhost) -and $build -ge 19044) {
        return [pscustomobject]@{
            Execute  = $conhost
            Argument = ('--headless "{0}" {1}' -f $PowerShellExe, $args)
            Mode     = 'conhost-headless'
        }
    }
    return [pscustomobject]@{
        Execute  = $PowerShellExe
        Argument = $args
        Mode     = 'powershell-windowstyle'
    }
}
function Get-BobiverseServiceAppParameters {
    <# FR #1552: read NSSM AppParameters from the service registry (no secret values logged).
       FR #9130: native own-process services store args on ImagePath (no Parameters\AppParameters). #>
    param([Parameter(Mandatory)][string]$ServiceName)
    try {
        $k = "HKLM:\SYSTEM\CurrentControlSet\Services\$ServiceName\Parameters"
        if (Test-Path -LiteralPath $k) {
            return [string](Get-ItemProperty -LiteralPath $k -Name AppParameters -ErrorAction Stop).AppParameters
        }
    } catch { }
    $nativeReg = Join-Path $PSScriptRoot 'Register-BobiverseNativeOwnProcessService.ps1'
    if (Test-Path -LiteralPath $nativeReg) {
        . $nativeReg
        $img = Get-BobiverseNativeServiceImagePath -Name $ServiceName
        if ($img -and $img -notmatch '(?i)nssm\.exe') {
            if ($img -match '^"([^"]+)"\s*(.*)$') {
                return [string]$Matches[2]
            }
            $parts = $img -split '\s+', 2
            if ($parts.Count -gt 1) { return [string]$parts[1] }
        }
    } else {
        try {
            $sk = "HKLM:\SYSTEM\CurrentControlSet\Services\$ServiceName"
            if (Test-Path -LiteralPath $sk) {
                $img = [string](Get-ItemProperty -LiteralPath $sk -Name ImagePath -ErrorAction Stop).ImagePath
                if ($img -and $img -notmatch '(?i)nssm\.exe') {
                    if ($img -match '^"([^"]+)"\s*(.*)$') { return [string]$Matches[2] }
                    $parts = $img -split '\s+', 2
                    if ($parts.Count -gt 1) { return [string]$parts[1] }
                }
            }
        } catch { }
    }
    return ''
}

function Get-BobiverseAppParam {
    <# Parse -Name "value" or -Name value from an NSSM AppParameters string. #>
    param([string]$AppParameters, [Parameter(Mandatory)][string]$Name)
    if (-not $AppParameters) { return '' }
    if ($AppParameters -match ("-{0}\s+`"([^`"]+)`"" -f [regex]::Escape($Name))) { return $Matches[1] }
    if ($AppParameters -match ("-{0}\s+([A-Za-z0-9_.:\\/-]+)" -f [regex]::Escape($Name))) { return $Matches[1] }
    return ''
}

function Get-BobiverseAircIdentityFromAppParameters {
    <# FR #1552: extract ConsoleHome / MachineId / PasswordFile / OperatorsFile / Launcher from AppParameters.
       FR #2397: also accept airc.exe argparse forms (--home / --machine / --password-file / --operators-file). #>
    param([string]$AppParameters)
    $launcher = ''
    if ($AppParameters -match '-File\s+"([^"]+\.ps1)"') { $launcher = $Matches[1] }
    elseif ($AppParameters -match '-File\s+([A-Za-z0-9_.:\\/-]+\.ps1)') { $launcher = $Matches[1] }
    $consoleHome = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'ConsoleHome'
    if (-not $consoleHome) { $consoleHome = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'home' }
    $machineId = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'MachineId'
    if (-not $machineId) { $machineId = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'machine' }
    $passwordFile = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'PasswordFile'
    if (-not $passwordFile) { $passwordFile = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'password-file' }
    $operatorsFile = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'OperatorsFile'
    if (-not $operatorsFile) { $operatorsFile = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'operators-file' }
    # FR #3287: capability / account flags (argparse --shell-mode / --jobs / --update / --require-account / --accounts).
    $shellMode = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'shell-mode'
    if (-not $shellMode) { $shellMode = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'ShellMode' }
    $jobs = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'jobs'
    $updateCap = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'update'
    $requireAccount = $false
    if ($AppParameters -match '(^|\s)--require-account(\s|$)') { $requireAccount = $true }
    elseif ((Get-BobiverseAppParam -AppParameters $AppParameters -Name 'RequireAccount') -eq '1') { $requireAccount = $true }
    $accounts = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'accounts'
    if (-not $accounts) { $accounts = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'Accounts' }
    return [pscustomobject]@{
        ConsoleHome     = $consoleHome
        MachineId       = $machineId
        PasswordFile    = $passwordFile
        OperatorsFile   = $operatorsFile
        Launcher        = $launcher
        ShellMode       = $shellMode
        Jobs            = $jobs
        UpdateCap       = $updateCap
        RequireAccount  = $requireAccount
        Accounts        = $accounts
        Raw             = [string]$AppParameters
    }
}

function Get-BobiverseAircServiceNetIrcArgsFromInterim {
    <# FR #11057 / #11256: map airc.exe / Start-AircConsole nssm AppParameters to airc-service-net IRC switches. #>
    param([string]$AppParameters)
    $id = Get-BobiverseAircIdentityFromAppParameters -AppParameters $AppParameters
    # FR #11256: never $home - automatic $HOME is read-only in Windows PowerShell 5.1.
    $consoleHome = [string]$id.ConsoleHome
    if (-not $consoleHome) { $consoleHome = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'home' }
    $machine = [string]$id.MachineId
    $pw = [string]$id.PasswordFile
    if (-not $pw) { $pw = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'password-file' }
    $shop = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'shop-mode'
    if (-not $shop) { $shop = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'ShopMode' }
    if (-not $shop) { $shop = 'auto' }
    $log = Get-BobiverseAppParam -AppParameters $AppParameters -Name 'log-file'
    $parts = [System.Collections.Generic.List[string]]::new()
    if ($consoleHome) { $parts.Add('--home "' + ($consoleHome -replace '"', '\"') + '"') }
    if ($pw) { $parts.Add('--password-file "' + ($pw -replace '"', '\"') + '"') }
    if ($machine) { $parts.Add('--machine "' + ($machine -replace '"', '\"') + '"') }
    $parts.Add('--shop-mode ' + $shop)
    if ($log) { $parts.Add('--log-file "' + ($log -replace '"', '\"') + '"') }
    if ($AppParameters -match '(?i)(^|\s)--no-sasl(\s|$)') {
        $parts.Add('--no-sasl')
    } else {
        $parts.Add('--sasl')
    }
    return ($parts -join ' ')
}

function Test-BobiverseInstallPathProtectedTarget {
    <#
      FR #3678: true when Path already has the Protect-BobiverseInstallTree target
      shape - inheritance disabled; SYSTEM + Administrators FullControl; Users RX;
      owner Administrators or SYSTEM. Used to skip takeown /R and redundant Set-Acl.
    #>
    param([Parameter(Mandatory)][string]$Path)
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return $false }
    try {
        $acl = Get-Acl -LiteralPath $Path
        if (-not $acl.AreAccessRulesProtected) { return $false }
        $sys = New-Object System.Security.Principal.SecurityIdentifier 'S-1-5-18'
        $adm = New-Object System.Security.Principal.SecurityIdentifier 'S-1-5-32-544'
        $usr = New-Object System.Security.Principal.SecurityIdentifier 'S-1-5-32-545'
        $ownerSid = $null
        try {
            $ownerSid = (New-Object System.Security.Principal.NTAccount($acl.Owner)).Translate(
                [System.Security.Principal.SecurityIdentifier]
            )
        } catch {
            return $false
        }
        if ($ownerSid.Value -ne $adm.Value -and $ownerSid.Value -ne $sys.Value) {
            return $false
        }
        $full = [int][System.Security.AccessControl.FileSystemRights]::FullControl
        $rx = [int][System.Security.AccessControl.FileSystemRights]::ReadAndExecute
        $allow = [System.Security.AccessControl.AccessControlType]::Allow
        $hasSys = $false
        $hasAdm = $false
        $hasUsr = $false
        foreach ($rule in @($acl.Access)) {
            if ($rule.AccessControlType -ne $allow) { continue }
            if ($rule.IsInherited) { continue }
            $sid = $null
            try {
                $sid = $rule.IdentityReference.Translate(
                    [System.Security.Principal.SecurityIdentifier]
                )
            } catch { continue }
            $rights = [int]$rule.FileSystemRights
            if ($sid.Value -eq $sys.Value -and ($rights -band $full) -eq $full) { $hasSys = $true }
            if ($sid.Value -eq $adm.Value -and ($rights -band $full) -eq $full) { $hasAdm = $true }
            if ($sid.Value -eq $usr.Value -and ($rights -band $rx) -eq $rx) { $hasUsr = $true }
        }
        return ($hasSys -and $hasAdm -and $hasUsr)
    } catch {
        return $false
    }
}

function Protect-BobiverseInstallTree {
    <#
      FR #3289: lock an airc (or other product) install tree so standard users cannot
      create/modify scripts that LocalSystem will run. Removes inheritance; grants
      SYSTEM + Administrators FullControl and BUILTIN\Users ReadAndExecute only.
      Does not grant Authenticated Users modify.
      FR #3394: -FailClosed rethrows so Install-Airc cannot leave a user-writable tree
      that LocalSystem is about to run. Default remains best-effort (WARN only).
      FR #3516: takeown /A (Administrators) so a pre-created user-owned
      ProgramData\Bobiverse (or install tree) cannot keep WRITE_DAC after re-ACL.
      FR #3581: SetOwner Administrators after DACL Set-Acl (never on the same ACL
      object - unelevated SetOwner breaks Set-Acl); takeown /R /D Y only when
      -Recurse (LogsOnly must not walk update\ via takeown /R). Directory ACEs keep
      ContainerInherit|ObjectInherit: inherit=None on a parent empties child DACLs.
      FR #3678: skip takeown when root already matches the protected target; skip
      Set-Acl on entries already locked; log protect begin/end elapsed_ms. Install-Airc
      does one Full -Recurse (before Start-Service); early pass is root-only.
      FR #3716: when -Recurse and root already protected, skip the per-item Get-Acl
      walk (and takeown) unless -Force. Install-Airc post-copy Full -Recurse passes
      -Force so newly copied children still get locked after the early root-only pass.
    #>
    param(
        [Parameter(Mandatory)][string]$Path,
        [switch]$Recurse,
        [switch]$FailClosed,
        [switch]$Force
    )
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) {
        if ($FailClosed -and $Path) {
            throw ("Protect-BobiverseInstallTree FailClosed: path missing '{0}'" -f $Path)
        }
        return
    }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    Write-Host ("INFO Protect-BobiverseInstallTree begin path={0} recurse={1} force={2}" -f $Path, [bool]$Recurse, [bool]$Force)
    try {
        $item = Get-Item -LiteralPath $Path -Force
        # FR #3716: already-locked -Recurse without -Force is a no-op (seconds, not
        # O(tree) Get-Acl). Install-Airc Full -Recurse uses -Force after copy.
        if ($Recurse -and -not $Force -and $item.PSIsContainer -and
            (Test-BobiverseInstallPathProtectedTarget -Path $item.FullName)) {
            Write-Host ("INFO FR #3716 skip ACL walk; root already protected path={0}" -f $item.FullName)
            Write-Host ("INFO FR #3678 skip takeown; root already protected path={0}" -f $item.FullName)
            $sw.Stop()
            Write-Host ("INFO Protect-BobiverseInstallTree locked {0} entries={1} skipped_acl={2} elapsed_ms={3}" -f `
                $Path, 0, 0, $sw.ElapsedMilliseconds)
            return
        }
        $entries = New-Object System.Collections.Generic.List[object]
        [void]$entries.Add([pscustomobject]@{ FullName = $item.FullName; IsDir = [bool]$item.PSIsContainer })
        if ($Recurse -and $item.PSIsContainer) {
            Get-ChildItem -LiteralPath $item.FullName -Recurse -Force -ErrorAction SilentlyContinue | ForEach-Object {
                [void]$entries.Add([pscustomobject]@{ FullName = $_.FullName; IsDir = [bool]$_.PSIsContainer })
            }
        }
        # Files before dirs so a locked parent cannot block children (same order as FR #3288).
        $ordered = @($entries | Sort-Object @{ Expression = { if ($_.IsDir) { 1 } else { 0 } } }, @{ Expression = { $_.FullName.Length }; Descending = $true })
        $sys = New-Object System.Security.Principal.SecurityIdentifier 'S-1-5-18'
        $adm = New-Object System.Security.Principal.SecurityIdentifier 'S-1-5-32-544'
        $usr = New-Object System.Security.Principal.SecurityIdentifier 'S-1-5-32-545'
        $full = [System.Security.AccessControl.FileSystemRights]::FullControl
        $rx = [System.Security.AccessControl.FileSystemRights]::ReadAndExecute
        $allow = [System.Security.AccessControl.AccessControlType]::Allow
        $skippedAcl = 0
        foreach ($e in $ordered) {
            $t = [string]$e.FullName
            $isDir = [bool]$e.IsDir
            # FR #3678: already-locked entry - skip Set-Acl + SetOwner (upgrade hot path).
            if (Test-BobiverseInstallPathProtectedTarget -Path $t) {
                $skippedAcl++
                continue
            }
            if ($isDir) {
                $acl = New-Object System.Security.AccessControl.DirectorySecurity
                # Always CI|OI on dirs. inherit=None + SetAccessRuleProtection empties
                # child DACLs (update\ becomes Access denied) - FR #3581.
                $inherit = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor `
                    [System.Security.AccessControl.InheritanceFlags]::ObjectInherit
            } else {
                $acl = New-Object System.Security.AccessControl.FileSecurity
                $inherit = [System.Security.AccessControl.InheritanceFlags]::None
            }
            $prop = [System.Security.AccessControl.PropagationFlags]::None
            $acl.SetAccessRuleProtection($true, $false)
            $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($sys, $full, $inherit, $prop, $allow)))
            $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($adm, $full, $inherit, $prop, $allow)))
            $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($usr, $rx, $inherit, $prop, $allow)))
            # DACL first - do not SetOwner on this object (unelevated Set-Acl fails).
            Set-Acl -LiteralPath $t -AclObject $acl
            # FR #3581: in-process owner reset after DACL (elevated MSI); best-effort.
            try {
                $aclOwner = Get-Acl -LiteralPath $t
                $aclOwner.SetOwner($adm)
                Set-Acl -LiteralPath $t -AclObject $aclOwner
            } catch { }
        }
        # FR #3516 / #3581: best-effort takeown /A fallback. /R /D Y only when -Recurse
        # (directory alone must not recurse - LogsOnly protects root+logs without
        # walking update\). Install/uninstall run elevated; unit tests may lack
        # elevation - owner reset never FailClosed-throws (DACL lock is the gate).
        # FR #3678: skip takeown when root already matches protected target (ionos
        # upgrade spent ~11 min in two takeown /R walks over ~5k items).
        try {
            $takeown = Join-Path $env:SystemRoot 'System32\takeown.exe'
            if (Test-Path -LiteralPath $takeown) {
                $rootAlready = Test-BobiverseInstallPathProtectedTarget -Path $item.FullName
                if ($rootAlready) {
                    Write-Host ("INFO FR #3678 skip takeown; root already protected path={0}" -f $item.FullName)
                } else {
                    # cmd swallows stderr so unelevated unit tests do not NativeCommandError.
                    if ($Recurse -and $item.PSIsContainer) {
                        $tc = 'takeown /F "' + $item.FullName + '" /A /R /D Y >nul 2>&1'
                    } else {
                        $tc = 'takeown /F "' + $item.FullName + '" /A >nul 2>&1'
                    }
                    cmd.exe /c $tc | Out-Null
                    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) {
                        Write-Host ("WARN FR #3516 takeown exit={0} path={1}" -f $LASTEXITCODE, $item.FullName)
                    }
                }
            }
        } catch {
            Write-Host ("WARN FR #3516 Protect owner reset: {0}" -f $_.Exception.Message)
        }
        $sw.Stop()
        Write-Host ("INFO Protect-BobiverseInstallTree locked {0} entries={1} skipped_acl={2} elapsed_ms={3}" -f `
            $Path, $ordered.Count, $skippedAcl, $sw.ElapsedMilliseconds)
    } catch {
        Write-Host ("WARN Protect-BobiverseInstallTree: {0}" -f $_.Exception.Message)
        if ($FailClosed) { throw }
    }
}

function Test-BobiverseAircPurgePrefixIsSafe {
    <#
      FR #3516: refuse drive roots and single-segment paths (C:\, C:\Windows) so a
      planted manifest install_root=C:\ cannot make every path "under" the allow-list.
      Require at least two path segments under the drive (e.g. C:\ai\airc).
    #>
    param([Parameter(Mandatory)][string]$Prefix)
    $raw = ([string]$Prefix).Trim()
    if (-not $raw) { return $false }
    try {
        $full = [IO.Path]::GetFullPath($raw).TrimEnd('\')
    } catch {
        return $false
    }
    if ($full -match '^[A-Za-z]:$') { return $false }
    $driveRoot = [IO.Path]::GetPathRoot($full)
    if (-not $driveRoot) { return $false }
    $driveTrim = $driveRoot.TrimEnd('\')
    if ($full.Equals($driveTrim, [StringComparison]::OrdinalIgnoreCase)) { return $false }
    $rel = $full.Substring([Math]::Min($full.Length, $driveRoot.Length)).TrimStart('\')
    $parts = @($rel -split '[\\/]' | Where-Object { $_ })
    if ($parts.Count -lt 2) { return $false }
    return $true
}

function Test-BobiverseAircPurgePathAllowed {
    <#
      FR #3394: uninstall purge may only delete paths under known prefixes so a
      user-owned airc-install-manifest.json cannot point SYSTEM at arbitrary deletes.
      FR #3516: InstallRoot / ConsoleHome / ProgramDataRoot must pass
      Test-BobiverseAircPurgePrefixIsSafe (no drive-root allow-list base).
    #>
    param(
        [Parameter(Mandatory)][string]$Path,
        [string]$InstallRoot = '',
        [string]$ConsoleHome = '',
        [string]$ProgramDataRoot = ''
    )
    $raw = ([string]$Path).Trim()
    if (-not $raw) { return $false }
    if ($raw -match '(?i)^removed:') { return $false }
    try {
        $full = [IO.Path]::GetFullPath($raw)
    } catch {
        return $false
    }
    if (-not $ProgramDataRoot) {
        $pd = if ($env:ProgramData) { $env:ProgramData } else { 'C:\ProgramData' }
        $ProgramDataRoot = Join-Path $pd 'Bobiverse'
    }
    $prefixes = New-Object System.Collections.Generic.List[string]
    foreach ($p in @($InstallRoot, $ConsoleHome, $ProgramDataRoot)) {
        if (-not $p) { continue }
        if (-not (Test-BobiverseAircPurgePrefixIsSafe -Prefix ([string]$p))) { continue }
        try {
            [void]$prefixes.Add(([IO.Path]::GetFullPath([string]$p)).TrimEnd('\') + '\')
            [void]$prefixes.Add(([IO.Path]::GetFullPath([string]$p)).TrimEnd('\'))
        } catch { }
    }
    $sysBob = Join-Path $env:SystemRoot 'System32\config\systemprofile\AppData\Local\Bobiverse'
    try {
        [void]$prefixes.Add(([IO.Path]::GetFullPath($sysBob)).TrimEnd('\') + '\')
        [void]$prefixes.Add(([IO.Path]::GetFullPath($sysBob)).TrimEnd('\'))
    } catch { }
    foreach ($leaf in @('.airc', '.airc-console')) {
        $def = Join-Path $env:SystemDrive ('Users\Default\' + $leaf)
        $defLocal = Join-Path $env:SystemDrive ('Users\Default\AppData\Local\' + $leaf)
        foreach ($d in @($def, $defLocal)) {
            try {
                [void]$prefixes.Add(([IO.Path]::GetFullPath($d)).TrimEnd('\') + '\')
                [void]$prefixes.Add(([IO.Path]::GetFullPath($d)).TrimEnd('\'))
            } catch { }
        }
    }
    foreach ($pre in $prefixes) {
        if (-not $pre) { continue }
        if ($full.Equals($pre.TrimEnd('\'), [StringComparison]::OrdinalIgnoreCase)) { return $true }
        if ($full.StartsWith($pre, [StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

# FR #3554: once-per-process Protect cache keyed by root|mode (avoid re-ACLing a huge
# ProgramData\Bobiverse tree on every MSI log line).
if (-not (Get-Variable -Name BobiverseProgramDataProtectCache -Scope Script -ErrorAction SilentlyContinue)) {
    $script:BobiverseProgramDataProtectCache = @{}
}

function Ensure-BobiverseProgramDataRoot {
    <#
      FR #3394: create/lock %ProgramData%\Bobiverse (+ logs) so Users cannot own the
      purge manifest or MSI install log. SYSTEM + Administrators Full; Users RX.
      Pre-existing user-owned trees are re-locked (WARN) when possible; -FailClosed throws.
      FR #3516: Protect takeown /A Administrators so CREATOR OWNER cannot keep WRITE_DAC.
      FR #3554: -ProtectMode Full|LogsOnly|None; process cache skips repeat Protect;
      env BOBIVERSE_PROGRAMDATA_ROOT (or -Root) redirects for tests so pytest never
      touches the live C:\ProgramData\Bobiverse tree.
    #>
    param(
        [string]$Root = '',
        [switch]$FailClosed,
        [ValidateSet('Full', 'LogsOnly', 'None')][string]$ProtectMode = 'Full'
    )
    try {
        if (-not $Root) {
            if ($env:BOBIVERSE_PROGRAMDATA_ROOT -and ([string]$env:BOBIVERSE_PROGRAMDATA_ROOT).Trim()) {
                $Root = ([string]$env:BOBIVERSE_PROGRAMDATA_ROOT).Trim()
            } else {
                $pd = if ($env:ProgramData) { $env:ProgramData } else { 'C:\ProgramData' }
                $Root = Join-Path $pd 'Bobiverse'
            }
        }
        $rootFull = [IO.Path]::GetFullPath($Root)
        $existed = Test-Path -LiteralPath $rootFull
        New-Item -ItemType Directory -Force -Path $rootFull | Out-Null
        $logs = Join-Path $rootFull 'logs'
        New-Item -ItemType Directory -Force -Path $logs | Out-Null

        if ($ProtectMode -eq 'None') {
            return $rootFull
        }

        $cacheKey = ($rootFull.ToLowerInvariant() + '|' + $ProtectMode)
        if ($script:BobiverseProgramDataProtectCache.ContainsKey($cacheKey)) {
            Write-Host ("INFO FR #3554 ProgramData protect skipped (cached) mode={0} root={1}" -f $ProtectMode, $rootFull)
            return $rootFull
        }

        if ($existed) {
            Write-Host ("WARN FR #3394 Ensure-BobiverseProgramDataRoot re-locking pre-existing {0}" -f $rootFull)
        }
        if ($ProtectMode -eq 'LogsOnly') {
            # FR #3554 / #3581: lock root + logs without -Recurse on root so takeown
            # does not /R the GB-scale update\ tree. Root Set-Acl keeps CI|OI (fast
            # inherited ACE refresh); takeown /A only on the path itself. Recurse
            # logs\ (small) so install-*.log files get Admin Full + Users RX.
            Protect-BobiverseInstallTree -Path $rootFull -FailClosed:$FailClosed
            Protect-BobiverseInstallTree -Path $logs -Recurse -FailClosed:$FailClosed
            Write-Host ("INFO FR #3554 ProgramData Bobiverse locked LogsOnly {0}" -f $rootFull)
        } else {
            # One -Recurse pass covers logs\; install-time FailClosed keeps Full.
            Protect-BobiverseInstallTree -Path $rootFull -Recurse -FailClosed:$FailClosed
            Write-Host ("INFO FR #3394 ProgramData Bobiverse locked {0}" -f $rootFull)
        }
        $script:BobiverseProgramDataProtectCache[$cacheKey] = $true
        return $rootFull
    } catch {
        Write-Host ("WARN Ensure-BobiverseProgramDataRoot: {0}" -f $_.Exception.Message)
        if ($FailClosed) { throw }
        return ''
    }
}

function Test-BobiverseCrashReportAllowsIntake {
    <#
      FR #3395: whether installer/crash paths may POST to public intake.
      Precedence (mirrors crash_report.load_crash_report_policy): BOB_CRASH_REPORT /
      BOBIVERSE_CRASH_REPORT env > InstallRoot\config\crash-report.json > allow (fleet default).
      enabled=false / mode off|local-only => $false.
    #>
    param(
        [string]$InstallRoot = ''
    )
    $envRaw = ''
    if ($env:BOB_CRASH_REPORT -and ([string]$env:BOB_CRASH_REPORT).Trim()) {
        $envRaw = ([string]$env:BOB_CRASH_REPORT).Trim().ToLowerInvariant()
    } elseif ($env:BOBIVERSE_CRASH_REPORT -and ([string]$env:BOBIVERSE_CRASH_REPORT).Trim()) {
        $envRaw = ([string]$env:BOBIVERSE_CRASH_REPORT).Trim().ToLowerInvariant()
    }
    if ($envRaw) {
        if ($envRaw -in @('0', 'false', 'no', 'off', 'local', 'local-only', 'local_only', 'spool')) {
            return $false
        }
        if ($envRaw -in @('1', 'true', 'yes', 'on', 'full', 'no-log-tail', 'nologtail', 'no_log_tail')) {
            return $true
        }
    }
    if ($InstallRoot) {
        $cfg = Join-Path $InstallRoot 'config\crash-report.json'
        if (-not (Test-Path -LiteralPath $cfg)) {
            $cfg = Join-Path $InstallRoot 'crash-report.json'
        }
        if (Test-Path -LiteralPath $cfg) {
            try {
                $obj = Get-Content -LiteralPath $cfg -Raw -Encoding utf8 | ConvertFrom-Json
                $mode = ''
                if ($null -ne $obj.mode) { $mode = ([string]$obj.mode).Trim().ToLowerInvariant() }
                if ($mode -in @('local', 'local-only', 'local_only', 'spool', 'off')) {
                    return $false
                }
                if ($null -ne $obj.enabled) {
                    return [bool]$obj.enabled
                }
            } catch {
                # MRB #3440: unreadable/corrupt crash-report.json => deny intake.
                return $false
            }
        }
    }
    return $true
}


function Redact-BobiverseCrashText {
    <#
      FR #3515: mirror crash_report.redact for PowerShell install-failure intake
      (Bearer/Basic, NickServ, PASS, URL userinfo, secret KV, token blobs).
    #>
    param(
        [AllowNull()][string]$Text = ''
    )
    $s = if ($null -eq $Text) { '' } else { [string]$Text }
    if (-not $s) { return '' }
    $s = [regex]::Replace($s, '(?i)\b(?:Authorization\s*[:=]\s*)?(Bearer|Basic)\s+\S+', '$1=<redacted>')
    $s = [regex]::Replace(
        $s,
        '(?i)(?:PRIVMSG\s+NickServ\s+:)?(?:NickServ\s+)?(IDENTIFY|REGISTER)\s+\S+(?:\s+\S+)?',
        { param($m) "NickServ $($m.Groups[1].Value) <redacted>" }
    )
    $s = [regex]::Replace($s, '(?i)\bPASS\s+\S+', 'PASS <redacted>')
    $s = [regex]::Replace($s, '(?i)(https?://)[^/\s:@]+:[^/\s@]+@', '$1<redacted>@')
    $s = [regex]::Replace(
        $s,
        '(?i)"?(?<key>password|passwd|\bpass\b|secret|token|api[_-]?key|xai_api_key|cursor_api_key|BOB_IRC_PASSWORD|GH_TOKEN|GITHUB_TOKEN|Authorization|NickServ|SASL)"?\s*[:=]\s*(?:"[^"]*"|[^\s",}]+)',
        { param($m) "$($m.Groups['key'].Value)=<redacted>" }
    )
    $s = [regex]::Replace(
        $s,
        '(?i)\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{10,}|xox[baprs]-[A-Za-z0-9-]+)\b',
        '<redacted-token>'
    )
    return $s
}


function Resolve-BobiverseAircIntakeReportScript {
    <#
      FR #3515: find Report-BobiverseIntakeIssue.ps1 after client allow-list purge.
      Prefer InstallRoot\scripts (kept by FR #3514), then ScriptsDir / beside Common.
    #>
    param(
        [string]$InstallRoot = '',
        [string]$ScriptsDir = ''
    )
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($InstallRoot) {
        [void]$candidates.Add((Join-Path $InstallRoot 'scripts\Report-BobiverseIntakeIssue.ps1'))
    }
    if ($ScriptsDir) {
        [void]$candidates.Add((Join-Path $ScriptsDir 'Report-BobiverseIntakeIssue.ps1'))
        [void]$candidates.Add((Join-Path (Split-Path -Parent $ScriptsDir) 'common\scripts\Report-BobiverseIntakeIssue.ps1'))
    }
    if ($PSScriptRoot) {
        [void]$candidates.Add((Join-Path $PSScriptRoot 'Report-BobiverseIntakeIssue.ps1'))
    }
    foreach ($p in @($candidates)) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    return $null
}


function Send-BobiverseAircInstallFailureIntake {
    <#
      FR #3515 / #3395: local MSI log always; redacted intake when crash-report allows.
      Returns a small object: skipped / dry_run / title / body / report (or $null on hard skip).
      MRB #7885: -SkipFailReportedFlag for non-failure reports (e.g. FR #7878 third-party AV
      warn) so install-airc-fail-reported.flag is not set and a later real install failure
      can still use the outer Report-AircInstallCmdFailure path (FR #3685).
    #>
    param(
        [string]$InstallRoot = '',
        [string]$ScriptsDir = '',
        [Parameter(Mandatory)][string]$Title,
        [Parameter(Mandatory)][string]$Body,
        [string]$Repo = 'SimonBarnett/bobiverse',
        [string]$IntakeUrl = '',
        [switch]$DryRun,
        [switch]$SkipFailReportedFlag
    )
    $safeTitle = Redact-BobiverseCrashText -Text $Title
    $safeBody = Redact-BobiverseCrashText -Text $Body
    try {
        $logPrefix = if ($SkipFailReportedFlag) { 'install-warn-intake' } else { 'install-fail-intake' }
        Write-BobiverseMsiInstallLog -Product airc -Message ("{0}: {1}" -f $logPrefix, $safeBody)
    } catch { }

    # FR #3685: tell Install-Airc.cmd the PS path already handled reporting (skip outer double-file).
    # Skip for warning-only reports (MRB #7885 / FR #7878) so a later real failure still files.
    if (-not $SkipFailReportedFlag) {
        try {
            $flagDir = Join-Path $env:ProgramData 'Bobiverse\logs'
            if (-not (Test-Path -LiteralPath $flagDir)) {
                New-Item -ItemType Directory -Force -Path $flagDir | Out-Null
            }
            Set-Content -LiteralPath (Join-Path $flagDir 'install-airc-fail-reported.flag') -Value '1' -Encoding ascii
        } catch { }
    }

    $allowIntake = $false
    try {
        $allowIntake = [bool](Test-BobiverseCrashReportAllowsIntake -InstallRoot $InstallRoot)
    } catch {
        $allowIntake = $false
        Write-Host ("WARN FR #3515 crash-report policy check failed; skip intake: {0}" -f $_.Exception.Message)
    }
    if (-not $allowIntake) {
        Write-Host 'INFO FR #3515 skip intake (crash-report opt-out / local-only); failure logged locally'
        return [pscustomobject]@{
            skipped = $true
            dry_run = [bool]$DryRun
            title   = $safeTitle
            body    = $safeBody
            report  = $null
        }
    }

    $report = Resolve-BobiverseAircIntakeReportScript -InstallRoot $InstallRoot -ScriptsDir $ScriptsDir
    if (-not $report) {
        Write-Host 'WARN FR #3515 Report-BobiverseIntakeIssue.ps1 missing after purge; intake skipped'
        return [pscustomobject]@{
            skipped = $true
            dry_run = [bool]$DryRun
            title   = $safeTitle
            body    = $safeBody
            report  = $null
            missing_report = $true
        }
    }

    try {
        $splat = @{
            Title       = $safeTitle
            Body        = $safeBody
            Repo        = $Repo
            InstallRoot = $InstallRoot
        }
        if ($DryRun) { $splat.DryRun = $true }
        if ($IntakeUrl) { $splat.IntakeUrl = $IntakeUrl }
        $r = & $report @splat
        if ($r -and ($r.PSObject.Properties.Name -contains 'dry_run' -or $r.PSObject.Properties.Name -contains 'title')) {
            # Prefer report payload fields when present; always expose redacted title/body.
            return [pscustomobject]@{
                skipped = [bool]($(if ($r.PSObject.Properties['skipped_crash_opt_out']) { $r.skipped_crash_opt_out } else { $false }))
                dry_run = [bool]($(if ($r.PSObject.Properties['dry_run']) { $r.dry_run } else { [bool]$DryRun }))
                title   = $safeTitle
                body    = $safeBody
                report  = $report
                raw     = $r
            }
        }
        return [pscustomobject]@{
            skipped = $false
            dry_run = [bool]$DryRun
            title   = $safeTitle
            body    = $safeBody
            report  = $report
            raw     = $r
        }
    } catch {
        Write-Host ("WARN FR #3515 intake report failed: {0}" -f $_.Exception.Message)
        return [pscustomobject]@{
            skipped = $true
            dry_run = [bool]$DryRun
            title   = $safeTitle
            body    = $safeBody
            report  = $report
            error   = $_.Exception.Message
        }
    }
}


function Get-BobiverseUpdateFailureIdempotencyKey {
    <#
      FR #5279 / #5766 / #5775: shared key with airc_fail_intake.py
      airc-update-fail|<machine>|update|<version>|<result>
      Version slot prefers Tag (target release), else '-'.
    #>
    param(
        [string]$Machine = '',
        [string]$Product = '',
        [string]$Tag = '',
        [string]$Result = ''
    )
    $mid = $Machine
    if (-not $mid) { $mid = [string]$env:BOB_MACHINE_ID }
    if (-not $mid) { $mid = [string]$env:COMPUTERNAME }
    $mid = ($mid.ToLowerInvariant() -replace '[^a-z0-9-]', '-')
    if (-not $mid) { $mid = 'unknown' }
    $ver = ($(if ($Tag) { $Tag } else { '-' })) -replace '[^A-Za-z0-9._-]', '-'
    if (-not $ver) { $ver = '-' }
    $res = ($(if ($Result) { $Result } else { 'unknown' })).ToLowerInvariant() -replace '[^a-z0-9-]', '-'
    if (-not $res) { $res = 'unknown' }
    return ('airc-update-fail|{0}|update|{1}|{2}' -f $mid, $ver, $res)

}


function Send-BobiverseUpdateFailureIntake {
    <#
      FR #5279: map UPDATE/Apply failure classes to intake kind=issue with
      idempotency_key = machine|product|tag|result. Classes include
      download-failed, msiexec-exit, msiexec-timeout, stop-failed,
      backup-failed, spawn-failed, updater-missing, asset-url-rejected
      (plus sha256-mismatch / stop-timeout / rolled-back when Set-Failure records them).
      Never throws. Redacts secrets. Same key on retry must not flood twins.
    #>
    param(
        [string]$Product = 'airc',
        [string]$Tag = '',
        [Parameter(Mandatory)][string]$Result,
        [string]$Detail = '',
        [string]$InstallRoot = '',
        [string]$Repo = 'SimonBarnett/bobiverse',
        [string]$IntakeUrl = '',
        [switch]$DryRun
    )
    $safeDetail = Redact-BobiverseCrashText -Text $Detail
    $key = Get-BobiverseUpdateFailureIdempotencyKey -Product $Product -Tag $Tag -Result $Result
    $safeTitle = Redact-BobiverseCrashText -Text ("{0} UPDATE fail {1}" -f $Product, $Result)
    $safeBody = Redact-BobiverseCrashText -Text @(
        'FR #5279 UPDATE / Apply failure (deterministic intake).',
        ('product={0}' -f $Product),
        ('tag={0}' -f $(if ($Tag) { $Tag } else { '-' })),
        ('result={0}' -f $Result),
        ('idempotency_key={0}' -f $key),
        ('detail={0}' -f $safeDetail)
    ) -join [Environment]::NewLine

    $out = [pscustomobject]@{
        skipped          = $false
        dry_run          = [bool]$DryRun
        kind             = 'issue'
        repo             = $Repo
        title            = $safeTitle
        body             = $safeBody
        idempotency_key  = $key
        report           = $null
    }

    $allow = $true
    try {
        if (Get-Command Test-BobiverseCrashReportAllowsIntake -ErrorAction SilentlyContinue) {
            $allow = [bool](Test-BobiverseCrashReportAllowsIntake -InstallRoot $InstallRoot)
        }
    } catch { $allow = $true }
    if (-not $allow) {
        $out.skipped = $true
        return $out
    }

    $report = $null
    try {
        $report = Resolve-BobiverseAircIntakeReportScript -InstallRoot $InstallRoot -ScriptsDir $PSScriptRoot
    } catch { $report = $null }
    if (-not $report) {
        $out.skipped = $true
        return $out
    }
    $out.report = $report
    try {
        $splat = @{
            Title          = $safeTitle
            Body           = $safeBody
            Repo           = $Repo
            Kind           = 'issue'
            IdempotencyKey = $key
        }
        if ($DryRun) { $splat.DryRun = $true }
        if ($IntakeUrl) { $splat.IntakeUrl = $IntakeUrl }
        if ($InstallRoot) { $splat.InstallRoot = $InstallRoot }
        $null = & $report @splat
    } catch {
        $out.skipped = $true
        $out | Add-Member -NotePropertyName error -NotePropertyValue $_.Exception.Message
    }
    return $out
}


# FR #3639: Get-BobiverseAircFleetOperatorRoster / Resolve-BobiverseAircOperatorNicks /
# Merge-BobiverseAircOperatorsFile were removed. airc authorises by live control-channel
# +o/+h on every profile; there is no operators.txt or fleet-operators roster to build.


function Set-BobiverseNssmAppExitRestart {
    <#
    FR #1055: pin NSSM to Restart on Default AND exit code 0.
    Graceful chair quit exits 0; without an explicit AppExit 0=Restart some installs
    leave ircJeeves Stopped after a clean exit even when Default=Restart.
    FR #9863: also pin AppThrottle (default 1500ms). Rapid unexpected bob-ear death
    inside the throttle window leaves Get-Service Status=Paused until Restart-Service;
    never Stop-Process the NSSM-managed ear - use Restart-Service / Restart-BobEar.ps1.
    #>
    param(
        [Parameter(Mandatory)][string]$Nssm,
        [Parameter(Mandatory)][string]$ServiceName,
        [int]$RestartDelayMs = 2000,
        [int]$AppThrottleMs = 1500
    )
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppExit', 'Default', 'Restart'))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppExit', '0', 'Restart'))
    if ($RestartDelayMs -gt 0) {
        [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppRestartDelay', ([string]$RestartDelayMs)))
    }
    # FR #9863: explicit throttle so Pause-after-crash is documented + re-pinned on Update.
    if ($AppThrottleMs -gt 0) {
        [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppThrottle', ([string]$AppThrottleMs)))
    }
}

function Set-BobiverseNssmAppRotate {
    <#
    FR #9896: pin NSSM AppRotate* so AppStdout/AppStderr cannot grow unbounded.
    Walrus ircJeeves stdout.log hit ~64MB with rotation unset. Defaults match
    airc Install-AircConsole (1 MiB) plus AppRotateOnline while Running.
    #>
    param(
        [Parameter(Mandatory)][string]$Nssm,
        [Parameter(Mandatory)][string]$ServiceName,
        [int]$RotateBytes = 1048576
    )
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppRotateFiles', '1'))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppRotateBytes', ([string]$RotateBytes)))
    [void](Invoke-BobiverseNssmChecked -Exe $Nssm -NssmArgs @('set', $ServiceName, 'AppRotateOnline', '1'))
}

function Test-BobiverseServiceDeletePending {
    param([Parameter(Mandatory)][string]$Name)
    $k = "HKLM:\SYSTEM\CurrentControlSet\Services\$Name"
    if (-not (Test-Path -LiteralPath $k)) { return $false }
    # FR #11684: missing DeleteFlag makes Get-ItemProperty return null. Strict mode throws on .DeleteFlag.
    $prop = Get-ItemProperty -LiteralPath $k -Name DeleteFlag -ErrorAction SilentlyContinue
    if ($null -eq $prop) { return $false }
    return ($prop.DeleteFlag -eq 1)
}

function Wait-BobiverseServiceGone {
    <# True once the SCM entry AND its registry key are gone (a DeleteFlag=1 key means delete is still pending).
       FR #11730 follow-up: native upgrade uses sc config so a stuck delete is not required. #>
    param([Parameter(Mandatory)][string]$Name, [int]$TimeoutSeconds = 30)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        $still = Get-Service -Name $Name -ErrorAction SilentlyContinue
        $key = Test-Path -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\$Name"
        $qx = & sc.exe queryex $Name 2>&1 | Out-String
        # FR #11730: failure recovery can restart the host while the SCM key is deleting; not gone.
        if ($qx -match 'STATE\s*:\s*4\s+RUNNING') { return $false }
        if (-not $still -and -not $key) { return $true }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    return $false
}

function Get-BobiverseThisMachineId {
    <#
      FR #6947: sanitized host id (BOB_MACHINE_ID, else COMPUTERNAME).
    #>
    $mid = [string]$env:BOB_MACHINE_ID
    if (-not $mid) { $mid = [string]$env:COMPUTERNAME }
    $mid = ($mid.ToLowerInvariant() -replace '[^a-z0-9_-]', '-').Trim('-_')
    if (-not $mid) { $mid = 'unknown' }
    return $mid
}

function Get-BobiverseChairHost {
    <#
      FR #6947: configured chair host. Default walrus. Env JEEVES_CHAIR_HOST only
      (no seat CLI --chair-host).
      FR #9945: never assign to $host/$Host (PS automatic read-only InternalHost);
      that throw made Install-Jeeves treat the chair as non-chair and Disable ircJeeves.
    #>
    $raw = [string]$env:JEEVES_CHAIR_HOST
    $chairHost = ($raw.ToLowerInvariant() -replace '[^a-z0-9_-]', '-').Trim('-_')
    if (-not $chairHost) { $chairHost = 'walrus' }
    return $chairHost
}

function Test-BobiverseIsChairHost {
    return ((Get-BobiverseThisMachineId) -eq (Get-BobiverseChairHost))
}

function Disable-BobiverseStrayChairService {
    <#
      FR #6947: on a non-chair host leave ircJeeves stopped+disabled, never delete.
    #>
    param(
        [Parameter(Mandatory)][string]$Name
    )
    $svc = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if (-not $svc) {
        Write-Host ("INFO FR #6947 service {0} absent (not created on this host)" -f $Name)
        return
    }
    try { Stop-Service -Name $Name -Force -ErrorAction SilentlyContinue } catch {}
    try { Set-Service -Name $Name -StartupType Disabled -ErrorAction SilentlyContinue } catch {}
    Write-Host ("INFO FR #6947 left {0} stopped+disabled (not deleted)" -f $Name)
}

function Resolve-BobiverseAircServiceControlScript {
    <# FR #9132 / AIRC-HIDE-04: locate Invoke-AircServiceControl.ps1 (repo or flat airc install). #>
    $candidates = [System.Collections.Generic.List[string]]::new()
    # FR #11382: MSI / Install-Airc flat scripts union (t773u) co-locates this beside Bobiverse-Common.ps1.
    [void]$candidates.Add((Join-Path $PSScriptRoot 'Invoke-AircServiceControl.ps1'))
    [void]$candidates.Add((Join-Path $PSScriptRoot '..\airc\scripts\Invoke-AircServiceControl.ps1'))
    $parent = Split-Path -Parent $PSScriptRoot
    [void]$candidates.Add((Join-Path $parent 'airc\scripts\Invoke-AircServiceControl.ps1'))
    # FR #11411: split-repo common\scripts -> repo root airc\scripts (not stale <ai root>\airc).
    $repoRoot = Split-Path -Parent $parent
    if ($repoRoot) {
        [void]$candidates.Add((Join-Path $repoRoot 'airc\scripts\Invoke-AircServiceControl.ps1'))
    }
    try {
        $ai = Get-BobiverseAiRoot
        [void]$candidates.Add((Join-Path $ai 'airc\scripts\Invoke-AircServiceControl.ps1'))
    } catch { }
    foreach ($raw in $candidates) {
        try {
            $p = [System.IO.Path]::GetFullPath($raw)
            if (Test-Path -LiteralPath $p) { return $p }
        } catch { }
    }
    return ''
}

function Resolve-BobiverseServiceScmScript {
    <#
      FR #9129 / FR #11397: locate Invoke-BobiverseServiceScm.ps1 (flat MSI, sparse worktree, split repo).
      FR #11780: Register loads that helper at file scope; an in-function dot-source does not stick.
      Flat install scripts live at InstallRoot\scripts; tracked common stays at InstallRoot\common\scripts
      (not only <ai root>\common when flat scripts omit the helper).
    #>
    param(
        [string]$ScriptsDir = '',
        [string]$InstallRoot = ''
    )
    $candidates = [System.Collections.Generic.List[string]]::new()
    if ($ScriptsDir) {
        [void]$candidates.Add((Join-Path $ScriptsDir 'Invoke-BobiverseServiceScm.ps1'))
        $installRootGuess = Split-Path -Parent $ScriptsDir
        if ($installRootGuess) {
            [void]$candidates.Add((Join-Path $installRootGuess 'common\scripts\Invoke-BobiverseServiceScm.ps1'))
            [void]$candidates.Add((Join-Path $installRootGuess 'scripts\Invoke-BobiverseServiceScm.ps1'))
            $grand = Split-Path -Parent $installRootGuess
            if ($grand) {
                [void]$candidates.Add((Join-Path $grand 'common\scripts\Invoke-BobiverseServiceScm.ps1'))
            }
        }
    }
    if ($PSScriptRoot) {
        [void]$candidates.Add((Join-Path $PSScriptRoot 'Invoke-BobiverseServiceScm.ps1'))
        [void]$candidates.Add((Join-Path $PSScriptRoot '..\common\scripts\Invoke-BobiverseServiceScm.ps1'))
        [void]$candidates.Add((Join-Path $PSScriptRoot '..\..\common\scripts\Invoke-BobiverseServiceScm.ps1'))
    }
    if ($InstallRoot) {
        [void]$candidates.Add((Join-Path $InstallRoot 'scripts\Invoke-BobiverseServiceScm.ps1'))
        [void]$candidates.Add((Join-Path $InstallRoot 'common\scripts\Invoke-BobiverseServiceScm.ps1'))
    }
    try {
        $ai = Get-BobiverseAiRoot
        [void]$candidates.Add((Join-Path $ai 'common\scripts\Invoke-BobiverseServiceScm.ps1'))
        [void]$candidates.Add((Join-Path $ai 'airc\scripts\Invoke-BobiverseServiceScm.ps1'))
    } catch { }
    $seen = @{}
    foreach ($raw in $candidates) {
        if (-not $raw) { continue }
        try {
            $p = [System.IO.Path]::GetFullPath($raw)
            if ($seen.ContainsKey($p.ToLowerInvariant())) { continue }
            $seen[$p.ToLowerInvariant()] = $true
            if (Test-Path -LiteralPath $p) { return $p }
        } catch { }
    }
    return ''
}

function Get-BobiverseAircFleetServiceControlGlobalNames {
    <# FR #11411 / FR #11420: full call chain must be global after Import (PS 5.1: not Get-Command -Scope Global). #>
    return @(
        'Get-AircServiceState',
        'Invoke-AircServiceControlAction',
        'Get-BobiverseServiceScState',
        'Invoke-BobiverseServiceSc',
        'Invoke-BobiverseScExe',
        'Invoke-BobiverseServiceScViaSystem',
        'Test-BobiverseServiceCmdletDenied',
        'Test-BobiverseScAccessDenied',
        'ConvertFrom-BobiverseScQueryOutput'
    )
}

function Test-BobiverseAircFleetServiceControlGlobalsComplete {
    <# FR #11420: call only before dot-source inside Import (Import scope empty). WinPS: not Get-Item function:global: or Get-Command -Scope Global.
       FR #11626: under Set-StrictMode, a direct $global:... read throws when the stamp was never set; use Get-Variable. #>
    $expected = Get-BobiverseAircFleetServiceControlGlobalNames
    # FR #11579: bare $global: read throws when unset under ErrorAction Stop (quiet MSI install).
    $stampVar = Get-Variable -Name BobiverseAircFleetServiceControlGlobalsPublished -Scope Global -ErrorAction SilentlyContinue
    $stamp = if ($stampVar) { $stampVar.Value } else { $null }
    if ($null -eq $stamp -or $stamp.Count -ne $expected.Count) { return $false }
    foreach ($n in $expected) {
        if ($stamp -notcontains $n) { return $false }
        if (-not (Get-Command -Name $n -CommandType Function -ErrorAction SilentlyContinue)) {
            return $false
        }
    }
    return $true
}

function Import-BobiverseAircFleetControlPublishGlobal {
    <# FR #11411: fleet helpers dot-sourced inside Import stay function-local unless promoted. #>
    param([Parameter(Mandatory)][string[]]$Names)
    foreach ($n in $Names) {
        $cmd = Get-Command $n -CommandType Function -ErrorAction SilentlyContinue
        if (-not $cmd) { throw "Airc fleet helper missing after dot-source: $n (FR #11411)" }
        Set-Item -Path "function:global:$n" -Value $cmd.ScriptBlock -Force
    }
    $global:BobiverseAircFleetServiceControlGlobalsPublished = (Get-BobiverseAircFleetServiceControlGlobalNames)
}

function Import-BobiverseAircFleetServiceControl {
    <# FR #9132: dot-source AIRC-HIDE-01 control + native SCM helpers once. #>
    if (Test-BobiverseAircFleetServiceControlGlobalsComplete) { return }
    $ctrl = Resolve-BobiverseAircServiceControlScript
    if (-not $ctrl) { throw 'Invoke-AircServiceControl.ps1 missing (AIRC-HIDE-04)' }
    # FR #11411: dot-source here (not via a child function) so helpers sit in this scope for publish.
    . $ctrl
    Import-BobiverseAircFleetControlPublishGlobal (Get-BobiverseAircFleetServiceControlGlobalNames)
    $native = Join-Path $PSScriptRoot 'Register-BobiverseNativeOwnProcessService.ps1'
    if (Test-Path -LiteralPath $native) { . $native }
}

function Get-BobiverseAircFleetServiceState {
    Import-BobiverseAircFleetServiceControl
    $s = Get-AircServiceState -Name 'Airc'
    return [string]$s.State
}

function Get-BobiverseAircFleetServiceObject {
    <# psCustomObject with Status for recover/update probes when Get-Service Access Denied. #>
    $st = Get-BobiverseAircFleetServiceState
    if ($st -eq 'MISSING') { return $null }
    $status = switch ($st) {
        'RUNNING' { 'Running' }
        'STOPPED' { 'Stopped' }
        default { $st }
    }
    return [pscustomobject]@{ Name = 'Airc'; Status = $status }
}

function Test-BobiverseAircFleetServiceRunning {
    # FR #11730: a hidden service makes sc query access-denied, and the SYSTEM scheduled-task
    # fallback timed out for 90s inside the MSI custom action (airc 3.0.2478).
    $hostProc = Get-Process -Name 'airc-service-net' -ErrorAction SilentlyContinue
    if ($hostProc) { return $true }
    try { return (Get-BobiverseAircFleetServiceState -eq 'RUNNING') } catch { return $false }
}

function Test-BobiverseAircFleetServicePresent {
    $key = 'HKLM:\SYSTEM\CurrentControlSet\Services\Airc'
    if (Test-Path -LiteralPath $key) { return $true }
    try { return (Get-BobiverseAircFleetServiceState -ne 'MISSING') } catch { return $false }
}

function Wait-BobiverseAircFleetServiceState {
    param(
        [Parameter(Mandatory)][string]$Want,
        [int]$Seconds = 60
    )
    $target = $Want.ToUpperInvariant()
    if ($target -eq 'RUNNING') { $target = 'RUNNING' }
    if ($target -eq 'STOPPED') { $target = 'STOPPED' }
    $deadline = [datetime]::UtcNow.AddSeconds($Seconds)
    while ([datetime]::UtcNow -lt $deadline) {
        if ((Get-BobiverseAircFleetServiceState) -eq $target) { return $true }
        Start-Sleep -Milliseconds 400
    }
    return $false
}

function Invoke-BobiverseAircFleetServiceControl {
    param(
        [Parameter(Mandatory)][ValidateSet('start', 'stop', 'restart')][string]$Action,
        [int]$TimeoutSec = 90
    )
    Import-BobiverseAircFleetServiceControl
    # FR #11573: stamp can outlive removed globals (UPDATE Apply late-dots Common); re-import once.
    if (-not (Get-Command Invoke-AircServiceControlAction -CommandType Function -ErrorAction SilentlyContinue)) {
        $global:BobiverseAircFleetServiceControlGlobalsPublished = $null
        Import-BobiverseAircFleetServiceControl
    }
    if (-not (Get-Command Invoke-AircServiceControlAction -CommandType Function -ErrorAction SilentlyContinue)) {
        throw 'Invoke-AircServiceControlAction missing after Import-BobiverseAircFleetServiceControl (FR #11573)'
    }
    switch ($Action) {
        'start' {
            $rc = Invoke-AircServiceControlAction -Verb 'start'
            if ($rc -ne 0) { throw "Airc start failed exit=$rc" }
        }
        'stop' {
            $rc = Invoke-AircServiceControlAction -Verb 'stop'
            if ($rc -ne 0) { throw "Airc stop failed exit=$rc" }
        }
        'restart' {
            $null = Invoke-AircServiceControlAction -Verb 'stop'
            $deadline = [datetime]::UtcNow.AddSeconds($TimeoutSec)
            while ([datetime]::UtcNow -lt $deadline) {
                $st = Get-BobiverseAircFleetServiceState
                if ($st -eq 'STOPPED' -or $st -eq 'MISSING') { break }
                Start-Sleep -Milliseconds 400
            }
            $rc = Invoke-AircServiceControlAction -Verb 'start'
            if ($rc -ne 0) { throw "Airc restart start failed exit=$rc" }
        }
    }
}

function Remove-BobiverseAircFleetService {
    <# FR #9132: stop/delete Airc via helper + native sc; nssm only when ImagePath still nssm-hosted. #>
    param(
        [string]$Name = 'Airc',
        [string]$Nssm = '',
        [int]$TimeoutSeconds = 45
    )
    Import-BobiverseAircFleetServiceControl
    $nssmHosted = $false
    if (Get-Command Test-BobiverseServiceHostedByNssm -ErrorAction SilentlyContinue) {
        $nssmHosted = [bool](Test-BobiverseServiceHostedByNssm -Name $Name)
    }
    if ($nssmHosted) {
        if (-not $Nssm) { $Nssm = Resolve-BobiverseNssm }
        if ($Nssm -and (Test-Path -LiteralPath $Nssm)) {
            Remove-BobiverseService -Nssm $Nssm -Name $Name -TimeoutSeconds $TimeoutSeconds
            return
        }
    }
    if (-not (Test-BobiverseAircFleetServicePresent)) {
        if (Get-Command Test-BobiverseServiceDeletePending -ErrorAction SilentlyContinue) {
            if (Test-BobiverseServiceDeletePending -Name $Name) {
                throw "service $Name delete pending"
            }
        }
        Write-Host "INFO service $Name absent"
        return
    }
    try { $null = Invoke-AircServiceControlAction -Verb 'stop' -ForceSystem } catch { }
    Remove-BobiverseServiceScOnly -Name $Name -TimeoutSeconds $TimeoutSeconds
}

function Remove-BobiverseService {
    param(
        [Parameter(Mandatory)][string]$Nssm,
        [Parameter(Mandatory)][string]$Name,
        [int]$TimeoutSeconds = 30
    )
    $svc = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if (-not $svc) {
        if (Test-BobiverseServiceDeletePending -Name $Name) {
            throw "service $Name is marked for deletion (DeleteFlag=1) and cannot be recreated yet. Close Services.msc / mmc / Task Manager windows (or reboot) and retry."
        }
        Write-Host "INFO service $Name absent"
        return
    }
    Write-Host "INFO removing service $Name"
    [void](Invoke-BobiverseNssm -Exe $Nssm -NssmArgs @('stop', $Name))
    Start-Sleep -Seconds 2
    [void](Invoke-BobiverseNssm -Exe $Nssm -NssmArgs @('remove', $Name, 'confirm'))
    if (-not (Wait-BobiverseServiceGone -Name $Name -TimeoutSeconds $TimeoutSeconds)) {
        # nssm remove can leave the SCM entry; try sc delete once, then wait again.
        Write-Host "WARN service $Name still present after nssm remove; trying sc delete"
        $null = & sc.exe delete $Name 2>&1
        if (-not (Wait-BobiverseServiceGone -Name $Name -TimeoutSeconds $TimeoutSeconds)) {
            throw "service $Name is still present / marked for deletion after $TimeoutSeconds s x2. A process holds an open handle (Services.msc / mmc / Task Manager / sc). Close them (or reboot) and re-run."
        }
    }
    Write-Host "INFO removed service $Name"
}

function Remove-BobiverseLegacyService {
    <#
      Stop + delete a leftover Windows service by name (NSSM or sc).
      Used to remove agentic_irc AircConsole and gh-Jeeves BobJeeves on bobiverse install.
      Leaves on-disk trees (<ai root>\ergo, <ai root>\airc-console) for manual rollback.
    #>
    param(
        [Parameter(Mandatory)][string]$Name,
        [string]$Nssm = ''
    )
    $svc = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if (-not $svc) {
        Write-Host "INFO legacy service $Name absent"
        return
    }
    Write-Host "INFO removing legacy service $Name"
    if (-not $Nssm) { $Nssm = Resolve-BobiverseNssm }
    if ($Nssm -and (Test-Path -LiteralPath $Nssm)) {
        Remove-BobiverseService -Nssm $Nssm -Name $Name
    }
    # sc delete if nssm remove left the SCM entry (non-nssm or wrong nssm binary)
    $still = Get-Service -Name $Name -ErrorAction SilentlyContinue
    if ($still) {
        try { Stop-Service -Name $Name -Force -ErrorAction SilentlyContinue } catch { }
        $r = cmd.exe /c "sc stop $Name & sc delete $Name"
        Write-Host ("INFO sc delete $Name -> {0}" -f (($r | Out-String).Trim()))
    }
}

function Disable-BobiverseLegacyBobJeeves {
    # Back-compat alias: remove, do not merely disable (operator asked for SCM cleanup).
    Remove-BobiverseLegacyService -Name 'BobJeeves'
}

function Resolve-BobiverseNssm {
    param([string]$Preferred = '', [string]$ScriptDir = '')
    if ($Preferred -and (Test-Path -LiteralPath $Preferred)) {
        return (Resolve-Path -LiteralPath $Preferred).Path
    }
    if (-not $ScriptDir) { $ScriptDir = Get-BobiverseScriptDir }
    $pack = Join-Path (Split-Path -Parent $ScriptDir) 'third_party\nssm\win64\nssm.exe'
    $aiRoot = Get-BobiverseAiRoot   # t780u: discovered <drive>:\ai, never a hard-coded C:\ai
    foreach ($c in @(
            $pack,
            (Join-Path $aiRoot 'ergo\nssm.exe'),
            (Join-Path $aiRoot 'bob\third_party\nssm\win64\nssm.exe'),
            (Join-Path $aiRoot 'jeeves\third_party\nssm\win64\nssm.exe')
        )) {
        if (Test-Path -LiteralPath $c) { return (Resolve-Path -LiteralPath $c).Path }
    }
    $onPath = Get-Command nssm.exe -ErrorAction SilentlyContinue
    if ($onPath) { return $onPath.Source }
    return $null
}

function Resolve-BobiversePython {
    <#
    .SYNOPSIS
      FR #7020: resolve a real python.exe for services (SYSTEM-safe).
      Order: BOBIVERSE_PYTHON/BOB_PYTHON; InstallRoot\config\python.path;
      HKLM PythonCore InstallPath; py -3; PATH (skip WindowsApps); well-known paths.
    #>
    param(
        [switch]$AllowMissing,
        [string]$InstallRoot = ''
    )
    $cands = New-Object System.Collections.Generic.List[string]
    foreach ($e in @($env:BOBIVERSE_PYTHON, $env:BOB_PYTHON)) {
        if ($e -and "$e".Trim()) { [void]$cands.Add(("$e").Trim().Trim('"')) }
    }
    $root = $InstallRoot
    if (-not $root) { $root = [string]$env:BOB_INSTALL_ROOT }
    if ($root) {
        $stamp = Join-Path $root 'config\python.path'
        if (Test-Path -LiteralPath $stamp -PathType Leaf) {
            try {
                $line = (Get-Content -LiteralPath $stamp -TotalCount 1 -ErrorAction Stop)
                if ($line -and "$line".Trim()) { [void]$cands.Add(("$line").Trim().Trim('"')) }
            } catch { }
        }
        # FR #10591: LocalSystem sync may only have install scripts\ on AppDirectory.
        $pyShim = Join-Path $root 'scripts\python.cmd'
        if (Test-Path -LiteralPath $pyShim -PathType Leaf) { [void]$cands.Add($pyShim) }
    }
    if ($env:OS -match 'Windows') {
        foreach ($base in @(
                'HKLM:\SOFTWARE\Python\PythonCore',
                'HKLM:\SOFTWARE\WOW6432Node\Python\PythonCore'
            )) {
            if (-not (Test-Path -LiteralPath $base)) { continue }
            try {
                foreach ($ver in @(Get-ChildItem -LiteralPath $base -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
                    $ip = Join-Path $ver.PSPath 'InstallPath'
                    if (-not (Test-Path -LiteralPath $ip)) { continue }
                    try {
                        $val = (Get-ItemProperty -LiteralPath $ip -ErrorAction Stop).'(default)'
                        if ($val) { [void]$cands.Add((Join-Path "$val" 'python.exe')) }
                    } catch { }
                }
            } catch { }
        }
    }
    try {
        $pyl = Get-Command py.exe -ErrorAction SilentlyContinue
        if ($pyl) {
            $exe = (& $pyl.Source -3 -c 'import sys;print(sys.executable)' 2>$null | Select-Object -First 1)
            if ($exe) { [void]$cands.Add([string]$exe) }
        }
    } catch { }
    try {
        foreach ($cmd in @(Get-Command python.exe -All -ErrorAction SilentlyContinue)) {
            if ($cmd.Source -and $cmd.Source -notmatch '\\WindowsApps\\') { [void]$cands.Add($cmd.Source) }
        }
    } catch { }
    foreach ($ver in @('313', '312', '311', '310')) {
        [void]$cands.Add("C:\Python\Python$ver\python.exe")
        [void]$cands.Add("C:\Python$ver\python.exe")
        if ($env:ProgramFiles) { [void]$cands.Add((Join-Path $env:ProgramFiles "Python$ver\python.exe")) }
        if ($env:LOCALAPPDATA) {
            [void]$cands.Add((Join-Path $env:LOCALAPPDATA "Programs\Python\Python$ver\python.exe"))
        }
    }
    foreach ($c in $cands) {
        if ($c -and (Test-Path -LiteralPath $c -PathType Leaf) -and ($c -notmatch '\\WindowsApps\\')) {
            return (Resolve-Path -LiteralPath $c).Path
        }
    }
    if ($AllowMissing) { return $null }
    throw 'python.exe not found (run Install-BootstrapTools.ps1)'
}

function Write-BobiversePythonStamp {
    # FR #7020: path-only stamp so LocalSystem can resolve without PATH.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][string]$PythonExe
    )
    if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) { return $false }
    $dir = Join-Path $InstallRoot 'config'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $stamp = Join-Path $dir 'python.path'
    [IO.File]::WriteAllText($stamp, ((Resolve-Path -LiteralPath $PythonExe).Path + "`n"), (New-Object Text.UTF8Encoding($false)))
    return $true
}

function Install-BobiverseSkills {
    param(
        [Parameter(Mandatory)][string]$RepoSkillsRoot,
        [Parameter(Mandatory)][string[]]$SkillNames
    )
    $destRoot = Join-Path $env:USERPROFILE '.grok\skills'
    New-Item -ItemType Directory -Force -Path $destRoot | Out-Null
    foreach ($name in $SkillNames) {
        $src = Join-Path $RepoSkillsRoot $name
        if (-not (Test-Path -LiteralPath $src)) {
            Write-Host "WARN skill missing in pack: $name"
            continue
        }
        $dest = Join-Path $destRoot $name
        if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
        Copy-Item -LiteralPath $src -Destination $dest -Recurse -Force
        Write-Host "INFO installed skill $name -> $dest"
    }
}

function New-BobiverseShortcut {
    param(
        [Parameter(Mandatory)][string]$LinkPath,
        [Parameter(Mandatory)][string]$TargetPath,
        [string]$Arguments = '',
        [string]$WorkingDirectory = '',
        [string]$Description = '',
        [string]$IconLocation = ''
    )
    $dir = Split-Path -Parent $LinkPath
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $w = New-Object -ComObject WScript.Shell
    $sc = $w.CreateShortcut($LinkPath)
    $sc.TargetPath = $TargetPath
    if ($Arguments) { $sc.Arguments = $Arguments }
    if ($WorkingDirectory) { $sc.WorkingDirectory = $WorkingDirectory }
    if ($Description) { $sc.Description = $Description }
    if ($IconLocation) { $sc.IconLocation = $IconLocation }
    $sc.Save()
    Write-Host "INFO shortcut $LinkPath"
}

# ---------------------------------------------------------------------------------------------------------------------------
# Repo layout (t773u). The git repo is split per service (common\ jeeves\ bob\ airc\, each with scripts\ .grok\skills\ docs\ ...)
# but every STAGED / INSTALLED tree stays FLAT (<root>\scripts, <root>\.grok\skills, <root>\docs ...). These helpers let one
# piece of code read either: a split repo checkout, or a flat tree (a stage dir / an install root). Callers keep using the
# legacy flat relative paths ('scripts\x.ps1', 'src\VERSION', 'bob-agents\worker', 'AGENTS.bob.md', 'third_party\nssm' ...).
# ---------------------------------------------------------------------------------------------------------------------------
$script:BobiverseServiceDirs = @('common', 'jeeves', 'bob', 'airc')

# ---------------------------------------------------------------------------------------------------------------------------
# The "<drive>:\ai" root (t780u). Fleet boxes keep services/trees under <drive>:\ai, but the drive is NOT always C: (MarchHare had
# repos + agent homes on D:\ai). Never assume C:\ai: scan the FIXED physical disks (Win32_LogicalDisk DriveType 3; removable,
# network and CD/DVD are ignored) and use the \ai folder that exists. Several -> prefer the one already holding bob/jeeves/airc/
# ergo installs, then the one the fleet services (ircBob/ircJeeves/BobIrcd/Airc) already point at, then the system drive, then
# drive-letter order. None -> <SystemDrive>\ai, created ONLY by -Create. Env BOB_AI_ROOT overrides everything.
# ---------------------------------------------------------------------------------------------------------------------------
$script:BobiverseAiProducts = @('bob', 'jeeves', 'airc', 'ergo')
$script:BobiverseAiServices = @('ircBob', 'ircJeeves', 'BobIrcd', 'Airc')

function Initialize-BobiverseAiRootScriptDefaults {
    <# FR #11627: Install-AircConsole may skip dot-sourcing Common when helpers exist from the caller scope,
       but $script: variables stay in the dot-sourcing script's scope. #>
    if (-not (Get-Variable -Name BobiverseAiProducts -Scope Script -ErrorAction SilentlyContinue)) {
        $script:BobiverseAiProducts = @('bob', 'jeeves', 'airc', 'ergo')
    }
    if (-not (Get-Variable -Name BobiverseAiServices -Scope Script -ErrorAction SilentlyContinue)) {
        $script:BobiverseAiServices = @('ircBob', 'ircJeeves', 'BobIrcd', 'Airc')
    }
}

function Select-BobiverseAiRoot {
    # Pure selection (tests inject Disks / ServiceDirs). Disks: objects with .Root (e.g. 'D:\') and .DriveType (3 = fixed).
    param(
        [object[]]$Disks = @(),
        [string[]]$ServiceDirs = @(),
        [string]$SystemDrive = 'C:',
        [string]$Override = ''
    )
    Initialize-BobiverseAiRootScriptDefaults
    if ($Override) {
        return [pscustomobject]@{ Path = $Override.TrimEnd('\'); Found = $true; Reason = 'BOB_AI_ROOT override'; Candidates = @() }
    }
    $sysRoot = ($SystemDrive.TrimEnd('\') + '\')
    $fixed = @($Disks | Where-Object { $_ -and [int]$_.DriveType -eq 3 })
    $cands = @()
    foreach ($d in $fixed) {
        $root = ([string]$d.Root)
        if (-not $root.EndsWith('\')) { $root += '\' }
        $ai = Join-Path $root 'ai'
        if (Test-Path -LiteralPath $ai -PathType Container) { $cands += $ai }
    }
    if ($cands.Count -eq 0) {
        return [pscustomobject]@{ Path = ($sysRoot + 'ai'); Found = $false; Reason = 'no fixed disk has an ai folder; default is <SystemDrive>\ai'; Candidates = @() }
    }
    if ($cands.Count -eq 1) {
        return [pscustomobject]@{ Path = $cands[0]; Found = $true; Reason = 'only fixed disk with an ai folder'; Candidates = $cands }
    }
    $scored = foreach ($c in $cands) {
        $inst = @($script:BobiverseAiProducts | Where-Object { Test-Path -LiteralPath (Join-Path $c $_) -PathType Container }).Count
        $svc = @($ServiceDirs | Where-Object { $_ -and ($_.TrimEnd('\') -ieq $c.TrimEnd('\') -or $_.StartsWith($c.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) }).Count
        $isSys = [int]((Split-Path -Qualifier $c) -ieq $SystemDrive.TrimEnd('\'))
        [pscustomobject]@{ Path = $c; Inst = $inst; Svc = $svc; Sys = $isSys }
    }
    $best = $scored | Sort-Object @{Expression = 'Inst'; Descending = $true }, @{Expression = 'Svc'; Descending = $true }, @{Expression = 'Sys'; Descending = $true }, @{Expression = 'Path'; Descending = $false } | Select-Object -First 1
    $why = if ($best.Inst -gt 0) { "holds $($best.Inst) bob/jeeves/airc/ergo install folder(s)" } elseif ($best.Svc -gt 0) { 'fleet services point at it' } elseif ($best.Sys) { 'system drive' } else { 'first by drive letter' }
    return [pscustomobject]@{ Path = $best.Path; Found = $true; Reason = "several fixed disks have ai; chose: $why"; Candidates = $cands }
}

function Get-BobiverseFixedDisks {
    # Fixed physical disks only (DriveType 3). Falls back to [IO.DriveInfo] when CIM is unavailable.
    $out = @()
    try {
        $out = @(Get-CimInstance -ClassName Win32_LogicalDisk -Filter 'DriveType=3' -ErrorAction Stop | ForEach-Object { [pscustomobject]@{ Root = ($_.DeviceID + '\'); DriveType = 3 } })
    } catch { }
    if ($out.Count -eq 0) {
        try { $out = @([IO.DriveInfo]::GetDrives() | Where-Object { $_.DriveType -eq 'Fixed' } | ForEach-Object { [pscustomobject]@{ Root = $_.Name; DriveType = 3 } }) } catch { }
    }
    return $out
}

function Get-BobiverseServiceAiDirs {
    # Directories the fleet services already run from (NSSM AppDirectory / service image path), for the tie-break.
    Initialize-BobiverseAiRootScriptDefaults
    $dirs = @()
    foreach ($n in $script:BobiverseAiServices) {
        try {
            $k = "HKLM:\SYSTEM\CurrentControlSet\Services\$n"
            $img = (Get-ItemProperty -LiteralPath $k -ErrorAction Stop).ImagePath
            if ($img) { $dirs += ([string]$img).Trim('"') }
            $ad = (Get-ItemProperty -LiteralPath "$k\Parameters" -ErrorAction SilentlyContinue).AppDirectory
            if ($ad) { $dirs += [string]$ad }
        } catch { }
    }
    return $dirs
}

function Get-BobiverseAiRoot {
    # The <drive>:\ai root to use. -Create makes <SystemDrive>\ai ONLY when no fixed disk has one (never when found).
    param(
        [switch]$Create,
        [object[]]$Disks = $null,
        [string[]]$ServiceDirs = $null,
        [string]$SystemDrive = '',
        [string]$Override = $null
    )
    # [string]$Override = $null binds as '' (not $null), so test whether the caller passed it.
    if (-not $PSBoundParameters.ContainsKey('Override')) { $Override = [string]$env:BOB_AI_ROOT }
    if (-not $SystemDrive) { $SystemDrive = if ($env:SystemDrive) { $env:SystemDrive } else { 'C:' } }
    if ($null -eq $Disks) { $Disks = if ($Override) { @() } else { @(Get-BobiverseFixedDisks) } }
    if ($null -eq $ServiceDirs) { $ServiceDirs = if ($Override) { @() } else { @(Get-BobiverseServiceAiDirs) } }
    $sel = Select-BobiverseAiRoot -Disks $Disks -ServiceDirs $ServiceDirs -SystemDrive $SystemDrive -Override $Override
    if ($Create -and -not (Test-Path -LiteralPath $sel.Path)) {
        New-Item -ItemType Directory -Force -Path $sel.Path | Out-Null
    }
    return $sel.Path
}

function Get-BobiverseProductRoot {
    # <ai root>\<product>  (bob | jeeves | airc | ergo ...). Does not create anything.
    param([Parameter(Mandatory)][string]$Product)
    return [IO.Path]::Combine((Get-BobiverseAiRoot), $Product)   # not Join-Path: it throws for a drive that does not exist (yet)
}

# FR #4988: job FR/MRB/UAT worktrees under <data drive>\ai\worktrees\<repo>\<job>, never at a drive root.
function Test-BobiverseIsDriveRoot {
    param([Parameter(Mandatory)][string]$Path)
    if (-not $Path) { return $false }
    try {
        $full = [IO.Path]::GetFullPath($Path).TrimEnd('\')
    } catch {
        return $false
    }
    # "D:" or "D:\" (GetFullPath of "D:\" stays "D:\")
    if ($full -match '^[A-Za-z]:$') { return $true }
    $root = [IO.Path]::GetPathRoot($full)
    if (-not $root) { return $false }
    return ($full.TrimEnd('\') -ieq $root.TrimEnd('\'))
}

function Get-BobiverseDataDriveRoot {
    <#
      Prefer a non-system fixed disk (D: when present), else the system drive.
      Returns e.g. "D:\" --- callers append ai\worktrees (FR #4988).
    #>
    param(
        [object[]]$Disks = $null,
        [string]$SystemDrive = ''
    )
    if (-not $SystemDrive) { $SystemDrive = if ($env:SystemDrive) { $env:SystemDrive } else { 'C:' } }
    $sys = ($SystemDrive.TrimEnd('\') + '\')
    if ($null -eq $Disks) { $Disks = @(Get-BobiverseFixedDisks) }
    $fixed = @($Disks | Where-Object { [int]($_.DriveType) -eq 3 -or [string]$_.DriveType -eq '3' })
    # Prefer literal D: among non-system fixed disks.
    foreach ($d in $fixed) {
        $r = [string]$d.Root
        if (-not $r) { continue }
        if (-not $r.EndsWith('\')) { $r = $r + '\' }
        if ($r -ieq $sys) { continue }
        if ($r -match '^[Dd]:\\$') { return $r }
    }
    foreach ($d in $fixed) {
        $r = [string]$d.Root
        if (-not $r) { continue }
        if (-not $r.EndsWith('\')) { $r = $r + '\' }
        if ($r -ieq $sys) { continue }
        return $r
    }
    return $sys
}

function Get-BobiverseJobWorktreeBase {
    <#
      FR #4988 / #9692: base directory for job worktrees / scratch.
      Override order:
        1. -Override
        2. env BOB_JOB_WORKTREE_BASE (dedicated; kept even on the system drive)
        3. -BridgeHome / env BOB_BRIDGE_HOME -> <bridge>\worktrees, but when that
           lands on the system drive and a data disk exists, prefer
           <data drive>\ai\worktrees (FR #9692 - flamingo C: filled with bridge orphans)
        4. default <data drive>\ai\worktrees
      Never returns a drive root.
    #>
    param(
        [string]$Override = $null,
        [string]$BridgeHome = $null,
        [object[]]$Disks = $null,
        [string]$SystemDrive = '',
        [double]$AssumeFreeGB = -1,
        [switch]$Create
    )
    $chosen = $null
    $fromBridge = $false
    $fromExplicit = $false
    if ($PSBoundParameters.ContainsKey('Override') -and $Override) {
        $chosen = [string]$Override
        $fromExplicit = $true
    } elseif ($env:BOB_JOB_WORKTREE_BASE -and $env:BOB_JOB_WORKTREE_BASE.Trim()) {
        $chosen = $env:BOB_JOB_WORKTREE_BASE.Trim()
        $fromExplicit = $true
    } else {
        if (-not $PSBoundParameters.ContainsKey('BridgeHome')) {
            $BridgeHome = [string]$env:BOB_BRIDGE_HOME
        }
        if ($BridgeHome -and $BridgeHome.Trim()) {
            $bh = $BridgeHome.Trim()
            if (Test-BobiverseIsDriveRoot $bh) {
                throw "FR #4988: BOB_BRIDGE_HOME / -BridgeHome must not be a drive root ($bh); set BOB_JOB_WORKTREE_BASE to <drive>\\ai\\worktrees"
            }
            $chosen = [IO.Path]::Combine(([IO.Path]::GetFullPath($bh)).TrimEnd('\'), 'worktrees')
            $fromBridge = $true
        }
    }
    if (-not $chosen) {
        $dataRoot = Get-BobiverseDataDriveRoot -Disks $Disks -SystemDrive $SystemDrive
        # FR #6257: TrimEnd('\') on 'C:\' yields 'C:'. Path.Combine('C:', 'ai', ...) is
        # cwd-relative on that drive (Win32), so worker CWD became ...\bob\worker\ai\worktrees.
        # Keep a trailing slash on drive-only roots before Combine.
        $root = [string]$dataRoot
        if ($root -match '^[A-Za-z]:$') { $root = $root + '\' }
        elseif ($root -match '^[A-Za-z]:\\+$') { $root = $root.Substring(0, 2) + '\' }
        else { $root = $root.TrimEnd('\') }
        $chosen = [IO.Path]::Combine($root, 'ai', 'worktrees')
    }
    $full = [IO.Path]::GetFullPath($chosen)
    if (Test-BobiverseIsDriveRoot $full) {
        throw "FR #4988: job worktree base must not be a drive root ($full); use <drive>\\ai\\worktrees or set BOB_JOB_WORKTREE_BASE"
    }
    # FR #9692: BridgeHome on the system volume must not pin job trees to C: when a
    # data disk exists. Explicit BOB_JOB_WORKTREE_BASE / -Override still win.
    # Compare with a path prefix (not only GetPathRoot) so tests can pass fake
    # -SystemDrive / -Disks roots under a real volume.
    if ($fromBridge -and -not $fromExplicit) {
        if (-not $SystemDrive) { $SystemDrive = if ($env:SystemDrive) { $env:SystemDrive } else { 'C:' } }
        try {
            $sysPrefix = [IO.Path]::GetFullPath(($SystemDrive.TrimEnd('\') + '\')).TrimEnd('\')
        } catch {
            $sysPrefix = ($SystemDrive.TrimEnd('\') + '\').TrimEnd('\')
        }
        $underSystem = $false
        if ($sysPrefix) {
            $underSystem = $full.StartsWith($sysPrefix + '\', [StringComparison]::OrdinalIgnoreCase) -or
                ($full.TrimEnd('\') -ieq $sysPrefix)
        }
        if ($underSystem) {
            $dataRoot = Get-BobiverseDataDriveRoot -Disks $Disks -SystemDrive $SystemDrive
            $root = [string]$dataRoot
            if ($root -match '^[A-Za-z]:$') { $root = $root + '\' }
            elseif ($root -match '^[A-Za-z]:\\+$') { $root = $root.Substring(0, 2) + '\' }
            else { $root = $root.TrimEnd('\') }
            $alt = [IO.Path]::GetFullPath([IO.Path]::Combine($root, 'ai', 'worktrees'))
            $altUnderSystem = $alt.StartsWith($sysPrefix + '\', [StringComparison]::OrdinalIgnoreCase) -or
                ($alt.TrimEnd('\') -ieq $sysPrefix)
            if ((-not $altUnderSystem) -and -not (Test-BobiverseIsDriveRoot $alt)) {
                $full = $alt
            }
        }
    }
    # FR #8493: a resolved base on a volume under MinFreeGB (default 2) moves to
    # <data drive>\ai\worktrees when that drive is a different volume. A roomy
    # explicit -Override stays. -AssumeFreeGB skips the live measurement (tests).
    $minFree = 2.0
    if ($env:BOB_JOB_WORKTREE_MIN_FREE_GB) {
        $parsedMin = 0.0
        if ([double]::TryParse([string]$env:BOB_JOB_WORKTREE_MIN_FREE_GB, [ref]$parsedMin) -and $parsedMin -ge 0) {
            $minFree = $parsedMin
        }
    }
    $freeGb = -1.0
    if ($AssumeFreeGB -ge 0) {
        $freeGb = $AssumeFreeGB
    } else {
        try {
            $letter = [IO.Path]::GetPathRoot($full).Substring(0, 1)
            $drive = Get-PSDrive -Name $letter -PSProvider FileSystem -ErrorAction Stop
            $freeGb = [double]$drive.Free / 1GB
        } catch {
            $freeGb = -1.0
        }
    }
    if ($freeGb -ge 0 -and $freeGb -lt $minFree) {
        $dataRoot = Get-BobiverseDataDriveRoot -Disks $Disks -SystemDrive $SystemDrive
        $root = [string]$dataRoot
        if ($root -match '^[A-Za-z]:$') { $root = $root + '\' }
        elseif ($root -match '^[A-Za-z]:\\+$') { $root = $root.Substring(0, 2) + '\' }
        else { $root = $root.TrimEnd('\') }
        $alt = [IO.Path]::GetFullPath([IO.Path]::Combine($root, 'ai', 'worktrees'))
        $curLetter = [IO.Path]::GetPathRoot($full).TrimEnd('\').ToUpperInvariant()
        $altLetter = [IO.Path]::GetPathRoot($alt).TrimEnd('\').ToUpperInvariant()
        if ($altLetter -and $curLetter -and ($altLetter -ne $curLetter) -and -not (Test-BobiverseIsDriveRoot $alt)) {
            $full = $alt
        }
    }
    # FR #6257: default/override must never land under the live bob\worker seat CWD.
    if ($full -match '(?i)[\\/]bob[\\/]worker([\\/]|$)') {
        throw "FR #6257: job worktree base resolved under bob\worker ($full); refuse cwd-relative drive Combine"
    }
    if ($Create -and -not (Test-Path -LiteralPath $full)) {
        New-Item -ItemType Directory -Force -Path $full | Out-Null
    }
    return $full.TrimEnd('\')
}

function Get-BobiverseJobBareClonePath {
    <#
      FR #14025 / #13752: seat-owned bare mirror for fetch/worktree when install .git is
      SYSTEM-locked. Path: <base>\<repo-leaf>\<repo-leaf>.git
      e.g. D:\ai\worktrees\bobiverse\bobiverse.git
    #>
    param(
        [Parameter(Mandatory)][string]$Repo,
        [string]$Base = '',
        [switch]$Create
    )
    if (-not $Base) { $Base = Get-BobiverseJobWorktreeBase }
    if (Test-BobiverseIsDriveRoot $Base) {
        throw "FR #14025: -Base must not be a drive root ($Base)"
    }
    $repoLeaf = ($Repo -replace '\\', '/').Trim().TrimEnd('/')
    if ($repoLeaf -match '/') { $repoLeaf = ($repoLeaf -split '/')[-1] }
    $repoLeaf = ($repoLeaf -replace '[^A-Za-z0-9._-]+', '-').Trim('-')
    if (-not $repoLeaf) { $repoLeaf = 'job' }
    $path = [IO.Path]::Combine($Base.TrimEnd('\'), $repoLeaf, ($repoLeaf + '.git'))
    $full = [IO.Path]::GetFullPath($path)
    if (Test-BobiverseIsDriveRoot $full) {
        throw "FR #14025: bare clone path must not be a drive root ($full)"
    }
    if ($Create -and -not (Test-Path -LiteralPath $full)) {
        New-Item -ItemType Directory -Force -Path $full | Out-Null
    }
    return $full.TrimEnd('\')
}

function Get-BobiverseJobRepoClonePath {
    <#
      FR #14025 / #13581: seat-owned full clone store when install fetch is blocked.
      Path: <base>\_repo-clones\<repo-leaf> (same layout as repo_clone_store.py).
      Export BOB_REPO_CLONE_<leaf> after gh repo clone into this folder.
    #>
    param(
        [Parameter(Mandatory)][string]$Repo,
        [string]$Base = '',
        [switch]$Create
    )
    if (-not $Base) { $Base = Get-BobiverseJobWorktreeBase }
    if (Test-BobiverseIsDriveRoot $Base) {
        throw "FR #14025: -Base must not be a drive root ($Base)"
    }
    $repoLeaf = ($Repo -replace '\\', '/').Trim().TrimEnd('/')
    if ($repoLeaf -match '/') { $repoLeaf = ($repoLeaf -split '/')[-1] }
    $repoLeaf = ($repoLeaf -replace '[^A-Za-z0-9._-]+', '-').Trim('-')
    if (-not $repoLeaf) { $repoLeaf = 'job' }
    $path = [IO.Path]::Combine($Base.TrimEnd('\'), '_repo-clones', $repoLeaf)
    $full = [IO.Path]::GetFullPath($path)
    if (Test-BobiverseIsDriveRoot $full) {
        throw "FR #14025: repo clone path must not be a drive root ($full)"
    }
    if ($Create -and -not (Test-Path -LiteralPath $full)) {
        New-Item -ItemType Directory -Force -Path $full | Out-Null
    }
    return $full.TrimEnd('\')
}

function Get-BobiverseJobWorktreePath {
    <#
      FR #4988: <base>\<repo-leaf>\<job> e.g. D:\ai\worktrees\bobiverse\fr-4988.
      -Repo may be owner/name or a leaf; -Job is the leaf folder (fr-N / mrb-N / ...).
    #>
    param(
        [Parameter(Mandatory)][string]$Repo,
        [Parameter(Mandatory)][string]$Job,
        [string]$Base = '',
        [switch]$Create
    )
    if (-not $Base) { $Base = Get-BobiverseJobWorktreeBase }
    if (Test-BobiverseIsDriveRoot $Base) {
        throw "FR #4988: -Base must not be a drive root ($Base)"
    }
    $repoLeaf = ($Repo -replace '\\', '/').Trim().TrimEnd('/')
    if ($repoLeaf -match '/') { $repoLeaf = ($repoLeaf -split '/')[-1] }
    $repoLeaf = ($repoLeaf -replace '[^A-Za-z0-9._-]+', '-').Trim('-')
    if (-not $repoLeaf) { $repoLeaf = 'job' }
    $jobLeaf = ($Job.Trim() -replace '[^A-Za-z0-9._-]+', '-').Trim('-')
    if (-not $jobLeaf) { throw 'FR #4988: -Job is required' }
    $path = [IO.Path]::Combine($Base.TrimEnd('\'), $repoLeaf, $jobLeaf)
    $full = [IO.Path]::GetFullPath($path)
    if (Test-BobiverseIsDriveRoot $full) {
        throw "FR #4988: resolved job worktree path must not be a drive root ($full)"
    }
    if ($Create -and -not (Test-Path -LiteralPath $full)) {
        New-Item -ItemType Directory -Force -Path $full | Out-Null
    }
    return $full.TrimEnd('\')
}

function Get-BobiverseJobScratchPath {
    # FR #4988: scratch / temp job folders share the same base: <base>\scratch\<name>
    param(
        [Parameter(Mandatory)][string]$Name,
        [string]$Base = '',
        [switch]$Create
    )
    if (-not $Base) { $Base = Get-BobiverseJobWorktreeBase }
    if (Test-BobiverseIsDriveRoot $Base) {
        throw "FR #4988: -Base must not be a drive root ($Base)"
    }
    $leaf = ($Name.Trim() -replace '[^A-Za-z0-9._-]+', '-').Trim('-')
    if (-not $leaf) { throw 'FR #4988: -Name is required' }
    $path = [IO.Path]::Combine($Base.TrimEnd('\'), 'scratch', $leaf)
    $full = [IO.Path]::GetFullPath($path)
    if (Test-BobiverseIsDriveRoot $full) {
        throw "FR #4988: scratch path must not be a drive root ($full)"
    }
    if ($Create -and -not (Test-Path -LiteralPath $full)) {
        New-Item -ItemType Directory -Force -Path $full | Out-Null
    }
    return $full.TrimEnd('\')
}

function Repair-BobiverseJobWorktreeAdmin {
    <#
      FR #10244: a live job worktree whose `.git` gitfile points at an admin dir that lost
      `gitdir` / `commondir` / `HEAD` makes every git command fail ("gitfile does not point to a
      valid repository"). `git worktree prune` then drops that admin dir and the tree is stranded.
      Rebuild only the missing files (never overwrite a complete admin dir), then verify git works.
      Returns: no-path | no-gitfile | bad-gitfile | admin-not-worktrees | common-missing |
      branch-missing | ok | repaired | git-still-broken.
    #>
    param(
        [AllowNull()][AllowEmptyString()][string]$WorktreePath,
        [switch]$WhatIf
    )
    if ([string]::IsNullOrWhiteSpace($WorktreePath)) { return 'no-path' }
    $wt = [IO.Path]::GetFullPath($WorktreePath.Trim()).TrimEnd('\')
    $gitFile = Join-Path $wt '.git'
    if (-not (Test-Path -LiteralPath $gitFile -PathType Leaf)) { return 'no-gitfile' }
    $raw = Get-Content -LiteralPath $gitFile -Raw -ErrorAction SilentlyContinue
    if ($raw -notmatch 'gitdir:\s*(.+)') { return 'bad-gitfile' }
    $admin = [IO.Path]::GetFullPath(($Matches[1].Trim() -replace '/', '\')).TrimEnd('\')
    $worktreesDir = Split-Path -Parent $admin
    if ((Split-Path -Leaf $worktreesDir) -ne 'worktrees') { return 'admin-not-worktrees' }
    $common = Split-Path -Parent $worktreesDir
    if (-not (Test-Path -LiteralPath (Join-Path $common 'HEAD') -PathType Leaf)) { return 'common-missing' }
    $leaf = Split-Path -Leaf $admin
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    $gitdirFile = Join-Path $admin 'gitdir'
    $commondirFile = Join-Path $admin 'commondir'
    $headFile = Join-Path $admin 'HEAD'
    $complete = (Test-Path -LiteralPath $gitdirFile -PathType Leaf) -and
        (Test-Path -LiteralPath $commondirFile -PathType Leaf) -and
        (Test-Path -LiteralPath $headFile -PathType Leaf)
    if (-not $complete) {
        $branchRef = "refs/heads/$leaf"
        $branchOk = (Test-Path -LiteralPath (Join-Path $common ($branchRef -replace '/', '\')) -PathType Leaf)
        if (-not $branchOk -and (Test-Path -LiteralPath (Join-Path $common 'packed-refs') -PathType Leaf)) {
            $branchOk = [bool](Select-String -LiteralPath (Join-Path $common 'packed-refs') -SimpleMatch -Pattern " $branchRef" -Quiet)
        }
        if (-not $branchOk -and -not (Test-Path -LiteralPath $headFile -PathType Leaf)) { return 'branch-missing' }
        if ($WhatIf) { return 'repaired' }
        if (-not (Test-Path -LiteralPath $admin -PathType Container)) {
            New-Item -ItemType Directory -Force -Path $admin | Out-Null
        }
        if (-not (Test-Path -LiteralPath $gitdirFile -PathType Leaf)) {
            [IO.File]::WriteAllText($gitdirFile, (($gitFile -replace '\\', '/') + "`n"), $utf8)
        }
        if (-not (Test-Path -LiteralPath $commondirFile -PathType Leaf)) {
            [IO.File]::WriteAllText($commondirFile, "../..`n", $utf8)
        }
        if (-not (Test-Path -LiteralPath $headFile -PathType Leaf)) {
            [IO.File]::WriteAllText($headFile, ("ref: $branchRef" + "`n"), $utf8)
        }
        $gitOut = & git -C $wt rev-parse --git-dir 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Warning ("FR #10244: git still fails in {0} after admin repair: {1}" -f $wt, ($gitOut -join ' '))
            return 'git-still-broken'
        }
        return 'repaired'
    }
    $gitOk = & git -C $wt rev-parse --git-dir 2>$null
    if ($LASTEXITCODE -ne 0) { return 'git-still-broken' }
    return 'ok'
}

function Assert-BobiverseJobWorktreePath {
    <#
      FR #8852: refuse empty / relative / install-relative job-wt before `git worktree add`.
      When Get-BobiverseJobWorktreePath was never loaded (wrong Common path) and `$wt` was empty,
      `git -C <install> worktree add -b fr-N $wt origin/main` created `<install>\origin\main`.
      Dot `common\scripts\Bobiverse-Common.ps1` (repo tree) or `<install>\scripts\Bobiverse-Common.ps1`
      (composed flat runtime) --- never `common\Bobiverse-Common.ps1`.
    #>
    param(
        [AllowNull()][AllowEmptyString()][string]$Path,
        [string]$InstallRoot = ''
    )
    if ([string]::IsNullOrWhiteSpace($Path)) {
        throw 'FR #8852: job worktree path is empty; dot common\scripts\Bobiverse-Common.ps1 (or <install>\scripts\Bobiverse-Common.ps1) and call Get-BobiverseJobWorktreePath before git worktree add'
    }
    $trimmed = $Path.Trim()
    if (-not [IO.Path]::IsPathRooted($trimmed)) {
        throw "FR #8852: job worktree path must be absolute (got relative '$trimmed'); refuse git worktree add under the install"
    }
    if ($trimmed -match '(?i)(^|[/\\])origin[/\\]main[/\\]?$') {
        throw "FR #8852: refusing install-relative origin/main worktree path '$trimmed'"
    }
    $full = [IO.Path]::GetFullPath($trimmed)
    if (Test-BobiverseIsDriveRoot $full) {
        throw "FR #4988/#8852: job worktree path must not be a drive root ($full)"
    }
    if (-not [string]::IsNullOrWhiteSpace($InstallRoot)) {
        $root = [IO.Path]::GetFullPath($InstallRoot.TrimEnd('\', '/'))
        if ([string]::Equals($full, $root, [StringComparison]::OrdinalIgnoreCase)) {
            throw "FR #8852: job worktree path must not be the install root ($full)"
        }
        $prefix = $root.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
        $alt = $root.TrimEnd('\', '/') + [IO.Path]::AltDirectorySeparatorChar
        if ($full.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) -or $full.StartsWith($alt, [StringComparison]::OrdinalIgnoreCase)) {
            throw "FR #8852: job worktree path must not be under the install root ($full under $root)"
        }
    }
    return $full.TrimEnd('\')
}

# ---------------------------------------------------------------------------------------------------------------------------
# The install dir as a git work tree (t781u/t782u). On every service start (Start-Bob / Start-Jeeves / Start-AircConsole ->
# Sync-BobiverseFromRepo.ps1 -> Sync-BobiverseWorkTree) <ai root>\<product> is made a SPARSE checkout of the bobiverse repo that holds
# ONLY that product's subtree plus common\ (bob -> bob\ + common\; jeeves -> jeeves\ + common\; airc -> airc\ + common\) and is
# fast-forwarded to origin/main. Rules: ff-only; never reset/stash/checkout -f/clean (local edits, commits and branches survive);
# never blocks or fails the start (timeouts, every error is a WARN and the installed files keep running); the flat runtime files
# (scripts\ third_party\ docs\ ...) are composed FROM the work tree by Sync-BobiverseFromRepo.ps1 and hidden from git via
# .git\info\exclude, so `git status` shows only real edits under <product>\ and common\.
# FR #1157 / #4895: leftover fix/* tips (merged / upstream gone) auto-switch back to main before ff;
# #4895 also when dirty vs HEAD but work tree already equals origin/main (hotpatch). BOBIVERSE_KEEP_BRANCH=1 opts out.
# FR #11873: stale mid-rebase install roots (not a live seat) run rebase --quit/--abort then continue return-to-main ff.
# ---------------------------------------------------------------------------------------------------------------------------
$script:BobiverseDefaultRemote = 'https://github.com/SimonBarnett/bobiverse.git'

function Resolve-BobiverseGitExe {
    foreach ($c in @(
            (Get-Command git.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1),
            (Join-Path $env:ProgramFiles 'Git\cmd\git.exe'),
            (Join-Path $env:ProgramFiles 'Git\bin\git.exe'),
            (Join-Path ${env:ProgramFiles(x86)} 'Git\cmd\git.exe'),
            (Join-Path $env:LOCALAPPDATA 'grok\git\2.55.0.windows.5\cmd\git.exe')
        )) {
        if ($c -and (Test-Path -LiteralPath $c)) { return $c }
    }
    return $null
}

function Get-BobiverseGitSafeDirectory {
    # FR #7301: scoped safe.directory for this checkout (never a star glob).
    param([Parameter(Mandatory)][string]$Root)
    $full = [IO.Path]::GetFullPath($Root)
    if ($full.Length -gt 3) { $full = $full.TrimEnd('\', '/') }
    return ($full -replace '\\', '/')
}

function Get-BobiverseInstallGitFetchMutexName {
    <# FR #13697: same mutex name as common/scripts/install_git_fetch_lock.py #>
    param([Parameter(Mandatory)][string]$InstallRoot)
    $full = (Get-BobiverseGitSafeDirectory -Root $InstallRoot).ToLowerInvariant()
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($full)
        $hash = $sha.ComputeHash($bytes)
        $hex = ([BitConverter]::ToString($hash) -replace '-', '').Substring(0, 16).ToLowerInvariant()
        return "Global\bobiverse-install-git-fetch-$hex"
    } finally {
        $sha.Dispose()
    }
}

function Invoke-BobiverseInstallGitFetchSerialized {
    <# FR #13697: ircBob sync fetch vs shop seat fetch on the same install .git. #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][scriptblock]$Body,
        [int]$TimeoutMs = 120000
    )
    $name = Get-BobiverseInstallGitFetchMutexName -InstallRoot $InstallRoot
    $mutex = New-Object System.Threading.Mutex($false, $name)
    $held = $false
    try {
        try { $held = $mutex.WaitOne([Math]::Max(1000, $TimeoutMs)) } catch [System.Threading.AbandonedMutexException] { $held = $true }
        if (-not $held) { throw 'FR#13697: timed out waiting for install git fetch mutex' }
        & $Body
    } finally {
        if ($held) { try { $mutex.ReleaseMutex() } catch { } }
        try { $mutex.Dispose() } catch { }
    }
}

function Invoke-BobiverseGit {
    # Run git with a hard timeout and no prompts. Returns Code / Out / TimedOut. Never throws.
    param(
        [Parameter(Mandatory)][string]$Git,
        [Parameter(Mandatory)][string[]]$GitArgs,
        [string]$WorkDir = '',
        [int]$TimeoutSec = 60
    )
    $q = ($GitArgs | ForEach-Object { if ($_ -match '[\s"]' -or $_ -eq '') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' '
    $so = [IO.Path]::GetTempFileName(); $se = [IO.Path]::GetTempFileName()
    $prevPrompt = $env:GIT_TERMINAL_PROMPT; $env:GIT_TERMINAL_PROMPT = '0'
    $prevPager = $env:GIT_PAGER; $env:GIT_PAGER = 'cat'
    try {
        $sp = @{ FilePath = $Git; ArgumentList = $q; NoNewWindow = $true; PassThru = $true; RedirectStandardOutput = $so; RedirectStandardError = $se }
        if ($WorkDir) { $sp.WorkingDirectory = $WorkDir }
        $p = Start-Process @sp
        $null = $p.Handle   # keep the handle so ExitCode is readable after WaitForExit
        $timedOut = $false
        if (-not $p.WaitForExit($TimeoutSec * 1000)) {
            $timedOut = $true
            try { & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null } catch { }
        } else { $p.WaitForExit() }
        $out = @((Get-Content -LiteralPath $so -ErrorAction SilentlyContinue) + (Get-Content -LiteralPath $se -ErrorAction SilentlyContinue)) | Where-Object { "$_".Trim() }
        return [pscustomobject]@{ Code = $(if ($timedOut) { 124 } else { [int]$p.ExitCode }); Out = @($out); TimedOut = $timedOut }
    } catch {
        return [pscustomobject]@{ Code = 125; Out = @($_.Exception.Message); TimedOut = $false }
    } finally {
        $env:GIT_TERMINAL_PROMPT = $prevPrompt
        if ($null -ne $prevPager) { $env:GIT_PAGER = $prevPager } else { Remove-Item Env:\GIT_PAGER -ErrorAction SilentlyContinue }
        Remove-Item -LiteralPath $so, $se -Force -ErrorAction SilentlyContinue
    }
}

function Get-BobiverseMachineLocalConfigRelPaths {
    # FR #6773 / #6970: tracked machine-local configs that must not block ff-only.
    param([Parameter(Mandatory)][ValidateSet('bob', 'jeeves', 'airc')][string]$Product)
    switch ($Product) {
        # bobiverse.json: tray machine overlay. build.yml: BUILD host recipe edits (FR #6970 flamingo stall).
        'bob' { return @('bob/tray/config/bobiverse.json', '.bobiverse/build.yml') }
        default { return @() }
    }
}

function Get-BobiverseMachineLocalOverlayName {
    param([Parameter(Mandatory)][string]$UnixRel)
    $unix = ($UnixRel -replace '\\', '/')
    if ($unix -match '(?i)bobiverse\.json$') { return 'bobiverse.local.json' }
    if ($unix -match '(?i)build\.yml$') { return 'build.local.yml' }
    $leaf = Split-Path -Leaf $unix
    $base = [IO.Path]::GetFileNameWithoutExtension($leaf)
    $ext = [IO.Path]::GetExtension($leaf)
    return ($base + '.local' + $ext)
}

function Clear-BobiverseMachineLocalConfigForSync {
    <#
    .SYNOPSIS
      FR #6773 / #6970: park dirty tracked machine-local configs into untracked *.local.* overlays,
      restore tracked files, copy bobiverse overlay to flat config\.
      Never logs file contents (secrets). Uses git checkout -- path (no -f / stash / reset --hard).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][ValidateSet('bob', 'jeeves', 'airc')][string]$Product,
        [Parameter(Mandatory)][string]$Git,
        [Parameter(Mandatory)][string[]]$GitArgsBase,
        [System.Collections.IList]$Log = $null
    )
    $parked = New-Object System.Collections.Generic.List[string]
    foreach ($rel in @(Get-BobiverseMachineLocalConfigRelPaths -Product $Product)) {
        $unix = ($rel -replace '\\', '/')
        $full = Join-Path $InstallRoot ($unix -replace '/', [IO.Path]::DirectorySeparatorChar)
        if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { continue }
        $st = Invoke-BobiverseGit -Git $Git -GitArgs ($GitArgsBase + @('status', '--porcelain', '--', $unix)) -TimeoutSec 20
        $dirty = ($st.Code -eq 0 -and (@($st.Out | Where-Object { "$_".Trim() }).Count -gt 0))
        if (-not $dirty) { continue }
        try {
            $raw = [IO.File]::ReadAllText($full)
            $dir = Split-Path -Parent $full
            $overlayName = Get-BobiverseMachineLocalOverlayName -UnixRel $unix
            $overlay = Join-Path $dir $overlayName
            [IO.File]::WriteAllText($overlay, $raw, (New-Object Text.UTF8Encoding($false)))
            if ($overlayName -eq 'bobiverse.local.json') {
                $flatDir = Join-Path $InstallRoot 'config'
                New-Item -ItemType Directory -Force -Path $flatDir | Out-Null
                $flatOverlay = Join-Path $flatDir 'bobiverse.local.json'
                [IO.File]::WriteAllText($flatOverlay, $raw, (New-Object Text.UTF8Encoding($false)))
            }
            $co = Invoke-BobiverseGit -Git $Git -GitArgs ($GitArgsBase + @('checkout', '--', $unix)) -TimeoutSec 30
            if ($co.Code -eq 0) {
                [void]$parked.Add($unix)
                if ($Log) { $Log.Add("INFO sync-park-local-config FR#6773/#6970 path=$unix -> $overlayName") }
            } else {
                if ($Log) { $Log.Add("WARN sync-park-local-config restore failed path=$unix exit=$($co.Code)") }
            }
        } catch {
            if ($Log) { $Log.Add("WARN sync-park-local-config error path=$unix") }
        }
    }
    return @($parked)
}

function Test-BobiverseSyncParkSecretPath {
    # FR #6989: never copy secret-named tracked files into the parked overlay.
    param([Parameter(Mandatory)][string]$Rel)
    $n = [string]$Rel
    if ($n -match '(?i)\.password(\.|$)') { return $true }
    if ($n -match '(?i)(github\.token|identity\.json|nickserv)') { return $true }
    return $false
}

function Test-BobiverseSyncParkHotpatchPath {
    # FR #6989 / #7024: park only known install hotpatches. Arbitrary dirty
    # tracked files must keep blocking ff-only (VISION 020 / FR #1074).
    param([Parameter(Mandatory)][string]$Rel)
    $n = ([string]$Rel -replace '\\', '/').Trim().TrimStart('/')
    return [bool]($n -match '(?i)^(bob/tray/tools/BobTrayRecycleSeat\.ps1|common/scripts/gitclaim\.py|common/scripts/recycleseat\.py)$')
}

function Clear-BobiverseDirtyTrackedForSync {
    <#
    .SYNOPSIS
      FR #6989 / #7024: park dirty known hotpatches (not secrets, not arbitrary scripts)
      then git checkout -- path so ff-only can proceed. VISION 020 overlapping edits stay.
      Copies to untracked .bobiverse-parked/<stamp>/... ; never logs file contents.
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][string]$Git,
        [Parameter(Mandatory)][string[]]$GitArgsBase,
        [System.Collections.IList]$Log = $null
    )
    $st = Invoke-BobiverseGit -Git $Git -GitArgs ($GitArgsBase + @('status', '--porcelain', '-uall')) -TimeoutSec 30
    if ($st.Code -ne 0) { return @() }
    $stamp = [datetime]::UtcNow.ToString('yyyyMMdd-HHmmss')
    $parkRoot = Join-Path $InstallRoot (Join-Path '.bobiverse-parked' $stamp)
    $parked = New-Object System.Collections.Generic.List[string]
    foreach ($raw in @($st.Out)) {
        $line = [string]$raw
        if ($line.Length -lt 4) { continue }
        $code = $line.Substring(0, 2)
        if ($code -eq '??' -or $code -eq '!!') { continue }
        $pathPart = $line.Substring(3).Trim()
        if ($pathPart -match ' -> ') { $pathPart = ($pathPart -split ' -> ', 2)[-1] }
        $unix = ($pathPart.Trim('"') -replace '\\', '/')
        if (-not $unix) { continue }
        if ($unix -eq 'bob/tray/config/bobiverse.json') { continue }
        if (Test-BobiverseSyncParkSecretPath -Rel $unix) {
            if ($Log) { $Log.Add("INFO sync-park-dirty skip-secret FR#6989 path=$unix") }
            continue
        }
        if (-not (Test-BobiverseSyncParkHotpatchPath -Rel $unix)) {
            if ($Log) { $Log.Add("INFO sync-park-dirty skip-not-hotpatch FR#7024 path=$unix") }
            continue
        }
        $full = Join-Path $InstallRoot ($unix -replace '/', [IO.Path]::DirectorySeparatorChar)
        if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { continue }
        try {
            $dest = Join-Path $parkRoot ($unix -replace '/', [IO.Path]::DirectorySeparatorChar)
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
            [IO.File]::Copy($full, $dest, $true)
            $co = Invoke-BobiverseGit -Git $Git -GitArgs ($GitArgsBase + @('checkout', '--', $unix)) -TimeoutSec 30
            if ($co.Code -eq 0) {
                [void]$parked.Add($unix)
                if ($Log) { $Log.Add("INFO sync-park-dirty FR#6989 path=$unix") }
            } else {
                if ($Log) { $Log.Add("WARN sync-park-dirty restore failed path=$unix exit=$($co.Code)") }
            }
        } catch {
            if ($Log) { $Log.Add("WARN sync-park-dirty error path=$unix") }
        }
    }
    return @($parked)
}


function Clear-BobiverseMainEqualDirtyForSync {
    <#
    .SYNOPSIS
      FR #7161: park dirty tracked paths that already equal origin/<Branch> (tip overlay
      / hotpatch already on tip) then git checkout -- so merge --ff-only is not blocked.
      Tip overlay of Common/Sync (FR #7008) dirties the worktree vs HEAD even when bytes
      match tip; without this, park-hotpatch alone cannot ff a behind install.
      Never parks secrets; never parks paths that differ from tip. Never logs bodies.
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][string]$Git,
        [Parameter(Mandatory)][string[]]$GitArgsBase,
        [string]$Branch = 'main',
        [System.Collections.IList]$Log = $null
    )
    $st = Invoke-BobiverseGit -Git $Git -GitArgs ($GitArgsBase + @('status', '--porcelain', '-uall')) -TimeoutSec 30
    if ($st.Code -ne 0) { return @() }
    $stamp = [datetime]::UtcNow.ToString('yyyyMMdd-HHmmss')
    $parkRoot = Join-Path $InstallRoot (Join-Path '.bobiverse-parked' ("maineq-$stamp"))
    $parked = New-Object System.Collections.Generic.List[string]
    foreach ($raw in @($st.Out)) {
        $line = [string]$raw
        if ($line.Length -lt 4) { continue }
        $code = $line.Substring(0, 2)
        if ($code -eq '??' -or $code -eq '!!') { continue }
        $pathPart = $line.Substring(3).Trim()
        if ($pathPart -match ' -> ') { $pathPart = ($pathPart -split ' -> ', 2)[-1] }
        $unix = ($pathPart.Trim('"') -replace '\\', '/')
        if (-not $unix) { continue }
        if (Test-BobiverseSyncParkSecretPath -Rel $unix) {
            if ($Log) { $Log.Add("INFO sync-park-maineq skip-secret FR#7161 path=$unix") }
            continue
        }
        $dp = Invoke-BobiverseGit -Git $Git -GitArgs ($GitArgsBase + @('diff', '--quiet', "origin/$Branch", '--', $unix)) -TimeoutSec 20
        if ($dp.Code -ne 0) {
            if ($Log) { $Log.Add("INFO sync-park-maineq skip-differs-tip FR#7161 path=$unix") }
            continue
        }
        $full = Join-Path $InstallRoot ($unix -replace '/', [IO.Path]::DirectorySeparatorChar)
        if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { continue }
        try {
            $dest = Join-Path $parkRoot ($unix -replace '/', [IO.Path]::DirectorySeparatorChar)
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
            [IO.File]::Copy($full, $dest, $true)
            $co = Invoke-BobiverseGit -Git $Git -GitArgs ($GitArgsBase + @('checkout', '--', $unix)) -TimeoutSec 30
            if ($co.Code -eq 0) {
                [void]$parked.Add($unix)
                if ($Log) { $Log.Add("INFO sync-park-maineq FR#7161 path=$unix") }
            } else {
                if ($Log) { $Log.Add("WARN sync-park-maineq restore failed path=$unix exit=$($co.Code)") }
            }
        } catch {
            if ($Log) { $Log.Add("WARN sync-park-maineq error path=$unix") }
        }
    }
    return @($parked)
}

function Get-BobiverseSyncDirtyPathSummary {
    # FR #6970: path names only for stall reason (never file contents / secrets).
    param(
        [Parameter(Mandatory)][string]$Git,
        [Parameter(Mandatory)][string[]]$GitArgsBase,
        [int]$MaxPaths = 5
    )
    $st = Invoke-BobiverseGit -Git $Git -GitArgs ($GitArgsBase + @('status', '--porcelain', '-uall')) -TimeoutSec 20
    if ($st.Code -ne 0) { return '' }
    $names = New-Object System.Collections.Generic.List[string]
    foreach ($line in @($st.Out)) {
        $raw = ("$line").TrimEnd()
        if ([string]::IsNullOrWhiteSpace($raw) -or $raw.Length -lt 4) { continue }
        # porcelain: XY PATH or XY ORIG -> PATH
        $path = $raw.Substring(3).Trim()
        if ($path -match ' -> ') { $path = ($path -split ' -> ', 2)[1].Trim() }
        $path = $path.Trim('"')
        if ([string]::IsNullOrWhiteSpace($path)) { continue }
        # Drop obvious secret filenames from the summary (keep path class only).
        if ($path -match '(?i)(password|token|secret|credential|\.pem$|\.key$)') { continue }
        if (-not $names.Contains($path)) { [void]$names.Add($path) }
        if ($names.Count -ge $MaxPaths) { break }
    }
    if ($names.Count -eq 0) { return '' }
    return ('dirty: ' + ($names -join ', '))
}

function Write-BobiverseSyncStatus {
    # FR #6773: digest sync stamp (behind N, reason). Never writes secrets.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [int]$Behind = 0,
        [string]$Reason = '',
        [switch]$Ok
    )
    $py = Join-Path $PSScriptRoot 'sync_ff_stall.py'
    $python = $null
    foreach ($c in @('python', 'py')) {
        $cmd = Get-Command $c -ErrorAction SilentlyContinue
        if ($cmd) { $python = $cmd.Source; break }
    }
    if ($python -and (Test-Path -LiteralPath $py)) {
        try {
            $code = @(
                'import sys'
                'sys.path.insert(0, r"""' + $PSScriptRoot + '""")'
                'import sync_ff_stall'
                'sync_ff_stall.write_sync_status(behind=int(sys.argv[1]), reason=sys.argv[2], ok=(sys.argv[3]=="1"), install_root=sys.argv[4])'
            ) -join '; '
            $okFlag = if ($Ok) { '1' } else { '0' }
            & $python -c $code "$Behind" "$Reason" $okFlag $InstallRoot 2>&1 | Out-Null
            return
        } catch { }
    }
    # Fallback stamp without python
    try {
        $mid = if ($env:BOB_MACHINE_ID) { $env:BOB_MACHINE_ID.ToLowerInvariant() } elseif ($env:COMPUTERNAME) { $env:COMPUTERNAME.ToLowerInvariant() } else { 'unknown' }
        $why = if ($Reason) { ($Reason -replace '(?i)(password|token|secret|api[_-]?key)\s*[:=]\s*\S+', '$1=***') } else { '' }
        if ($why.Length -gt 160) { $why = $why.Substring(0, 157) + '...' }
        $sync = if ($Ok) { '' } else { "behind $Behind, $(if ($why) { $why } else { 'ff-only not possible' })" }
        $doc = @{ machine = $mid; ok = [bool]$Ok; behind = [int]$Behind; reason = $(if ($Ok) { '' } else { $why }); sync = $sync; at = [DateTime]::UtcNow.ToString('o') }
        $dirs = @()
        if ($env:BOB_SYNC_STATUS_DIR) { $dirs += $env:BOB_SYNC_STATUS_DIR }
        $dirs += (Join-Path $InstallRoot 'logs')
        foreach ($d in $dirs) {
            New-Item -ItemType Directory -Force -Path $d | Out-Null
            $name = if ($d -eq (Join-Path $InstallRoot 'logs')) { 'sync-status.json' } else { "$mid.json" }
            $json = ($doc | ConvertTo-Json -Compress)
            [IO.File]::WriteAllText((Join-Path $d $name), $json, (New-Object Text.UTF8Encoding($false)))
        }
    } catch { }
}

function Report-BobiverseSyncFfStall {
    # FR #6773: one deduped stall intake; repeats comment. Never throws; never logs secrets.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [int]$Behind = 0,
        [string]$Reason = ''
    )
    Write-BobiverseSyncStatus -InstallRoot $InstallRoot -Behind $Behind -Reason $Reason
    $py = Join-Path $PSScriptRoot 'sync_ff_stall.py'
    $python = $null
    foreach ($c in @('python', 'py')) {
        $cmd = Get-Command $c -ErrorAction SilentlyContinue
        if ($cmd) { $python = $cmd.Source; break }
    }
    if (-not $python -or -not (Test-Path -LiteralPath $py)) { return }
    try {
        $code = @(
            'import sys'
            'sys.path.insert(0, r"""' + $PSScriptRoot + '""")'
            'import sync_ff_stall'
            'r = sync_ff_stall.report(behind=int(sys.argv[1]), reason=sys.argv[2])'
            'print(r.get("deduped"), r.get("sig"), r.get("ok"))'
        ) -join '; '
        & $python -c $code "$Behind" "$Reason" 2>&1 | Out-Null
    } catch { }
}

function Test-BobiverseLiveJobSeatAtRoot {
    <# FR #11873 / #3641: true when a fresh or live .bobiverse-seat protects this checkout from install heal. #>
    param([Parameter(Mandatory)][string]$Root)
    $marker = Join-Path $Root '.bobiverse-seat'
    if (-not (Test-Path -LiteralPath $marker)) { return $false }
    try {
        $raw = [IO.File]::ReadAllText($marker)
        $obj = $raw | ConvertFrom-Json
        $seatPid = 0
        if ($obj.PSObject.Properties.Name -contains 'pid') { $seatPid = [int]$obj.pid }
        if ($seatPid -gt 0) {
            $alive = Get-Process -Id $seatPid -ErrorAction SilentlyContinue
            if ($null -ne $alive) {
                try {
                    $fullRoot = [IO.Path]::GetFullPath($Root).TrimEnd('\')
                    $proc = Get-CimInstance Win32_Process -Filter ("ProcessId={0}" -f $seatPid) -ErrorAction SilentlyContinue
                    if ($proc) {
                        $cl = [string]$proc.CommandLine
                        if ($cl -and $cl.IndexOf($fullRoot, [StringComparison]::OrdinalIgnoreCase) -ge 0) { return $true }
                    }
                } catch { return $true }
            }
        }
        $mtime = (Get-Item -LiteralPath $marker).LastWriteTimeUtc
        if (([datetime]::UtcNow - $mtime).TotalHours -lt 48) { return $true }
    } catch { return $true }
    return $false
}

function Test-BobiverseSeatOnlyPorcelainDirty {
    param([AllowEmptyCollection()][string[]]$Lines)
    $lines = @($Lines | Where-Object { "$_".Trim() })
    if (-not $lines.Count) { return $true }
    foreach ($line in $lines) {
        $raw = "$line"
        if ($raw.Length -lt 4) { return $false }
        $path = $raw.Substring(3).Trim()
        if ($path.Contains(' -> ')) { $path = ($path -split ' -> ', 2)[1].Trim() }
        if ($path -ne '.bobiverse-seat') { return $false }
    }
    return $true
}

function Sync-BobiverseWorkTree {
    <#
    .SYNOPSIS
      Make <InstallRoot> a sparse git work tree of the repo (product subtree + common\) and fast-forward it. Never throws.
    .OUTPUTS
      Ok (the work tree is usable as the file source), Pulled (HEAD moved), Bootstrapped, Branch, Reason, Log (lines to print).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][ValidateSet('bob', 'jeeves', 'airc')][string]$Product,
        [string]$Branch = 'main',
        [string]$Remote = '',
        [string]$GitExe = '',
        [int]$FetchTimeoutSec = 120,
        [int]$FetchRetries = 2,
        [switch]$DryRun
    )
    # FR #1074: allow ops override without editing the script (seconds / retry count).
    if ($env:BOBIVERSE_FETCH_TIMEOUT_SEC -match '^\d+$') {
        $FetchTimeoutSec = [int]$env:BOBIVERSE_FETCH_TIMEOUT_SEC
    }
    if ($env:BOBIVERSE_FETCH_RETRIES -match '^\d+$') {
        $FetchRetries = [int]$env:BOBIVERSE_FETCH_RETRIES
    }
    $log = New-Object System.Collections.Generic.List[string]
    $res = [ordered]@{ Ok = $false; Pulled = $false; Bootstrapped = $false; Branch = ''; Reason = ''; Log = $log }
    function Done([string]$why) { $res.Reason = $why; return [pscustomobject]$res }
    try {
        if (Get-BobiverseNoUpdateReason -InstallRoot $InstallRoot) { return (Done 'BOBIVERSE_NO_UPDATE=1') }
        $git = if ($GitExe) { $GitExe } else { Resolve-BobiverseGitExe }
        if (-not $git) { return (Done 'git.exe missing') }
        if (-not $Remote) { $Remote = [string]$env:BOBIVERSE_REMOTE }
        if (-not $Remote) { $Remote = $script:BobiverseDefaultRemote }
        $root = [IO.Path]::GetFullPath($InstallRoot)
        if (-not (Test-Path -LiteralPath $root -PathType Container)) { return (Done "install root missing: $root") }
        $safeDir = Get-BobiverseGitSafeDirectory -Root $root
        $G = @('-c', ('safe.directory=' + $safeDir), '-c', 'core.autocrlf=false', '-C', $root)   # FR #7301: scoped; SYSTEM != repo owner
        $hasGit = Test-Path -LiteralPath (Join-Path $root '.git')
        $created = $false
        if (-not $hasGit) {
            if ($DryRun) { $log.Add("INFO worktree-dry-run would bootstrap $root (sparse: $Product + common) from $Remote"); return (Done 'dry-run') }
            $r = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('init', '-q')) -TimeoutSec 30
            if ($r.Code -ne 0) { return (Done ("git init failed: " + ($r.Out -join ' '))) }
            $created = $true
            $sparsePaths = Get-BobiverseSparseCheckoutPaths -Product $Product
            foreach ($step in @(
                    @('remote', 'add', 'origin', $Remote),
                    @('config', 'core.longpaths', 'true'),
                    @('sparse-checkout', 'set', '--no-cone') + $sparsePaths)) {
                $r = Invoke-BobiverseGit -Git $git -GitArgs ($G + $step) -TimeoutSec 30
                if ($r.Code -ne 0) { Remove-Item -LiteralPath (Join-Path $root '.git') -Recurse -Force -ErrorAction SilentlyContinue; return (Done ("git $($step[0]) failed: " + ($r.Out -join ' '))) }
            }
            Write-BobiverseInstallGitExclude -InstallRoot $root -Product $Product
            $log.Add("INFO worktree-bootstrap $root sparse=$Product,common origin=$Remote")
        } else {
            # Refresh exclude on existing installs so FR #132 un-ignores land without re-bootstrap.
            try { Write-BobiverseInstallGitExclude -InstallRoot $root -Product $Product } catch { }
            if (-not $DryRun) {
                try {
                    $sparse = Ensure-BobiverseSparseIncludesAgentBase -InstallRoot $root -Git $git -GitPrefix $G
                    if ($sparse.added) { $log.Add('INFO FR #14278 sparse-checkout added /agentBase/') }
                } catch {
                    $log.Add('WARN FR #14278 sparse-checkout agentBase add failed')
                }
            }
        }
        if ($DryRun) { $log.Add('INFO worktree-dry-run skip fetch/merge'); $res.Ok = $true; return (Done 'dry-run') }

        # FR #7301: diverged/ff-failed already reported for this HEAD - do not fetch/ff in a loop.
        $divergedStamp = Join-Path $root 'logs\sync-diverged.json'
        if ($hasGit -and (Test-Path -LiteralPath $divergedStamp)) {
            $stampHead = ''
            try {
                $sj = ([IO.File]::ReadAllText($divergedStamp)) | ConvertFrom-Json
                $stampHead = ([string]$sj.head).Trim()
            } catch { $stampHead = '' }
            $curHead = ((Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rev-parse', 'HEAD')) -TimeoutSec 20).Out | Select-Object -First 1)
            $curHead = ("$curHead").Trim()
            if ($stampHead -and $curHead -and ($stampHead -eq $curHead)) {
                $log.Add("INFO sync-skip-diverged FR#7301: already reported for $curHead; not retrying ff-only")
                # FR #8863: still overlay allowlisted runtime scripts from the already-fetched origin tip.
                try {
                    $tipFiles = Sync-BobiverseAllowlistedTipFiles -InstallRoot $root -Branch $Branch -GitExe $git
                    $log.Add("INFO sync-tip-file FR#8863 ok=$($tipFiles.Ok) $($tipFiles.Reason)")
                } catch {
                    $log.Add("WARN sync-tip-file FR#8863 error")
                }
                $res.Ok = $true
                return (Done 'ff-only not possible (diverged; reported; not looping)')
            }
        }

        # a merge/rebase/cherry-pick/bisect in progress is somebody's work - leave it completely alone
        # FR #4444 / harvest: install roots are linked worktrees (.git is a file). Test-Path
        # <root>\.git\MERGE_HEAD is always false there. Ask git for the real git-dir path.
        foreach ($m in 'MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD') {
            $vr = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rev-parse', '-q', '--verify', $m)) -TimeoutSec 15
            if ($vr.Code -eq 0 -and (($vr.Out | Select-Object -First 1) + '').Trim()) {
                $res.Ok = $true
                return (Done "operation in progress ($m); not touching the work tree")
            }
        }
        $rebaseKind = ''
        foreach ($m in 'rebase-merge', 'rebase-apply') {
            $gp = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rev-parse', '--git-path', $m)) -TimeoutSec 15
            $p = (($gp.Out | Select-Object -First 1) + '').Trim()
            if ($p -and -not [IO.Path]::IsPathRooted($p)) {
                try { $p = [IO.Path]::GetFullPath((Join-Path $root $p)) } catch { }
            }
            if ($p -and (Test-Path -LiteralPath $p)) {
                $rebaseKind = $m
                break
            }
        }
        if ($rebaseKind) {
            $rebaseCleared = $false
            if ($env:BOBIVERSE_KEEP_BRANCH -ne '1') {
                $stRb = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('status', '--porcelain')) -TimeoutSec 20
                $porcelainRb = @($stRb.Out | Where-Object { "$_".Trim() })
                $liveSeat = Test-BobiverseLiveJobSeatAtRoot -Root $root
                $seatOnlyDirty = Test-BobiverseSeatOnlyPorcelainDirty -Lines $porcelainRb
                $cleanEnough = (-not $porcelainRb.Count) -or $seatOnlyDirty
                if ($cleanEnough -and (-not $liveSeat)) {
                    $rq = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rebase', '--quit')) -TimeoutSec 120
                    $cleared = ($rq.Code -eq 0)
                    if (-not $cleared) {
                        foreach ($l in ($rq.Out | Select-Object -First 3)) { $log.Add("  $l") }
                        $ra = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rebase', '--abort')) -TimeoutSec 120
                        $cleared = ($ra.Code -eq 0)
                        if (-not $cleared) {
                            foreach ($l in ($ra.Out | Select-Object -First 3)) { $log.Add("  $l") }
                        }
                    }
                    if ($cleared) {
                        $chk = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rev-parse', '--git-path', $rebaseKind)) -TimeoutSec 15
                        $cp = (($chk.Out | Select-Object -First 1) + '').Trim()
                        if ($cp -and (Test-Path -LiteralPath $cp)) {
                            $cleared = $false
                            $log.Add("WARN worktree-rebase-quit FR#11873: $rebaseKind still present after quit/abort")
                        } else {
                            $log.Add("INFO worktree-rebase-quit stale $rebaseKind (not live seat; FR #11873)")
                            $rebaseCleared = $true
                            $swMain = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('switch', '-q', $Branch)) -TimeoutSec 60
                            if ($swMain.Code -ne 0) {
                                foreach ($l in ($swMain.Out | Select-Object -First 3)) { $log.Add("  $l") }
                                $log.Add("WARN worktree-rebase-quit FR#11873 switch $Branch failed; continuing fetch/ff")
                            }
                        }
                    }
                }
            }
            if (-not $rebaseCleared) {
                $res.Ok = $true
                return (Done "operation in progress ($rebaseKind); not touching the work tree")
            }
        }
        # FR #1074: longer default timeout + retries so transient GitHub slowness does not leave offer gates stale.
        $attempts = 1 + [Math]::Max(0, $FetchRetries)
        $f = $null
        $mutexName = Get-BobiverseInstallGitFetchMutexName -InstallRoot $root
        $fetchMutex = New-Object System.Threading.Mutex($false, $mutexName)
        $fetchHeld = $false
        try {
            $waitMs = [Math]::Max(1000, $FetchTimeoutSec * 1000 * [Math]::Max(1, $attempts))
            try { $fetchHeld = $fetchMutex.WaitOne($waitMs) } catch [System.Threading.AbandonedMutexException] { $fetchHeld = $true }
            if (-not $fetchHeld) {
                $log.Add('ALERT sync-fetch-failed: install git fetch mutex timeout (FR #13697)')
                $f = [pscustomobject]@{ Code = 125; Out = @('install git fetch mutex timeout'); TimedOut = $true }
            } else {
                for ($attempt = 1; $attempt -le $attempts; $attempt++) {
                    $f = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('-c', 'http.lowSpeedLimit=1000', '-c', 'http.lowSpeedTime=45', 'fetch', '--prune', '-q', 'origin')) -TimeoutSec $FetchTimeoutSec
                    if ($f.Code -eq 0) { break }
                    foreach ($l in ($f.Out | Select-Object -First 3)) { $log.Add("  $l") }
                    if ($f.TimedOut -and $attempt -lt $attempts) {
                        $log.Add("WARN sync-fetch timed out after ${FetchTimeoutSec}s (attempt $attempt/$attempts); retrying")
                        Start-Sleep -Seconds ([Math]::Min(5 * $attempt, 15))
                        continue
                    }
                    break
                }
            }
        } finally {
            if ($fetchHeld) { try { $fetchMutex.ReleaseMutex() } catch { } }
            try { $fetchMutex.Dispose() } catch { }
        }
        if ($f.Code -ne 0) {
            if ($created) { Remove-Item -LiteralPath (Join-Path $root '.git') -Recurse -Force -ErrorAction SilentlyContinue }
            else { $res.Ok = $true }
            $why = if ($f.TimedOut) { "fetch timed out after ${FetchTimeoutSec}s x$attempts" } else { "fetch failed (exit $($f.Code)); keeping the installed version" }
            $log.Add("ALERT sync-fetch-failed: $why; live tree not refreshed from origin")
            return (Done $why)
        }
        if ($created) {
            $c = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('checkout', '-q', '-B', $Branch, '--track', "origin/$Branch")) -TimeoutSec 120
            if ($c.Code -ne 0) {
                foreach ($l in ($c.Out | Select-Object -First 3)) { $log.Add("  $l") }
                Remove-Item -LiteralPath (Join-Path $root '.git') -Recurse -Force -ErrorAction SilentlyContinue
                return (Done "initial checkout failed (exit $($c.Code)); keeping the installed version")
            }
            $res.Bootstrapped = $true; $res.Pulled = $true; $res.Ok = $true; $res.Branch = $Branch
            return (Done "bootstrapped on $Branch")
        }
        # FR #2944: existing .git with unborn/empty HEAD (e.g. leftover `master` with "No commits yet")
        # never enters the bootstrap checkout path above. Heal like first bootstrap when origin/$Branch
        # is reachable - empty HEAD is not agent work, so KEEP_BRANCH does not preserve it.
        $hv = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rev-parse', '--verify', 'HEAD')) -TimeoutSec 20
        if ($hv.Code -ne 0) {
            $sparsePaths = Get-BobiverseSparseCheckoutPaths -Product $Product
            $sc = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('sparse-checkout', 'set', '--no-cone') + $sparsePaths) -TimeoutSec 30
            if ($sc.Code -ne 0) {
                foreach ($l in ($sc.Out | Select-Object -First 3)) { $log.Add("  $l") }
                $res.Ok = $true
                return (Done ("unborn HEAD heal sparse-checkout failed (exit $($sc.Code)); keeping the installed version"))
            }
            try { Write-BobiverseInstallGitExclude -InstallRoot $root -Product $Product } catch { }
            $c = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('checkout', '-q', '-B', $Branch, '--track', "origin/$Branch")) -TimeoutSec 120
            if ($c.Code -ne 0) {
                foreach ($l in ($c.Out | Select-Object -First 3)) { $log.Add("  $l") }
                $res.Ok = $true
                $log.Add("ALERT worktree-heal-unborn failed (exit $($c.Code)); keeping the installed version")
                return (Done ("unborn HEAD heal checkout failed (exit $($c.Code)); keeping the installed version"))
            }
            $res.Bootstrapped = $true; $res.Pulled = $true; $res.Ok = $true; $res.Branch = $Branch
            $log.Add("INFO worktree-heal-unborn HEAD -> $Branch (FR #2944)")
            return (Done "healed unborn HEAD onto $Branch")
        }
        $res.Ok = $true
        $br = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('symbolic-ref', '--short', '-q', 'HEAD')) -TimeoutSec 20
        $cur = if ($br.Code -eq 0 -and $br.Out.Count) { "$($br.Out[0])".Trim() } else { '' }
        $res.Branch = $cur
        if ($cur -ne $Branch) {
            # FR #1157: install trees left on a merged/deleted feature branch skip ff forever and robocopy
            # drifts from that tip. When safe, return to main (never destroys dirty work or never-pushed branches).
            # Opt out: BOBIVERSE_KEEP_BRANCH=1 (or BOBIVERSE_NO_UPDATE=1 already returned above).
            $keepBranch = ($env:BOBIVERSE_KEEP_BRANCH -eq '1')
            $st = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('status', '--porcelain')) -TimeoutSec 20
            $dirty = ($st.Code -eq 0 -and (@($st.Out | Where-Object { "$_".Trim() }).Count -gt 0))
            $anc = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('merge-base', '--is-ancestor', 'HEAD', "origin/$Branch")) -TimeoutSec 20
            $mergedOrBehind = ($anc.Code -eq 0)
            $cfgRemote = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('config', '--get', "branch.$cur.remote")) -TimeoutSec 15
            $hadUpstream = ($cfgRemote.Code -eq 0 -and @($cfgRemote.Out | Where-Object { "$_".Trim() }).Count -gt 0)
            $up = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rev-parse', '--abbrev-ref', '@{u}')) -TimeoutSec 15
            $upstreamGone = ($hadUpstream -and $up.Code -ne 0)
            # FR #4895: dirty vs HEAD but every dirty tracked path already equals origin/main
            # (hotpatch onto a stale fr tip while other files lag) is safe to discard with
            # switch -f; unique dirty or untracked work still left alone.
            $dirtyMatchesMain = $false
            if ($dirty -and -not $keepBranch -and ($mergedOrBehind -or $upstreamGone)) {
                $dirtyMatchesMain = $true
                foreach ($line in @($st.Out | Where-Object { "$_".Trim() })) {
                    $raw = "$line"
                    if ($raw.Length -lt 4) { $dirtyMatchesMain = $false; break }
                    $xy = $raw.Substring(0, 2)
                    $path = $raw.Substring(3).Trim()
                    if ($path.Contains(' -> ')) { $path = ($path -split ' -> ', 2)[1].Trim() }
                    if ($xy -match '\?' -or $xy -eq 'A ' -or $xy -eq 'A?' ) {
                        # untracked or index-add: not a main-equal hotpatch
                        $dirtyMatchesMain = $false
                        break
                    }
                    if (-not $path) { $dirtyMatchesMain = $false; break }
                    $dp = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('diff', '--quiet', "origin/$Branch", '--', $path)) -TimeoutSec 20
                    if ($dp.Code -ne 0) { $dirtyMatchesMain = $false; break }
                }
            }
            if (-not $keepBranch -and ($mergedOrBehind -or $upstreamGone) -and ((-not $dirty) -or $dirtyMatchesMain)) {
                $whyReturn = if ($upstreamGone) { "upstream gone" } else { "HEAD ancestor of origin/$Branch" }
                if ($dirtyMatchesMain) {
                    $log.Add("INFO worktree-return-$Branch from '$cur' (dirty matches origin/$Branch; $whyReturn) FR#4895")
                    $sw = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('switch', '-f', '-q', $Branch)) -TimeoutSec 60
                } else {
                    $log.Add("INFO worktree-return-$Branch from '$cur' (clean; $whyReturn) FR#1157")
                    $sw = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('switch', '-q', $Branch)) -TimeoutSec 60
                }
                if ($sw.Code -eq 0) {
                    $res.Branch = $Branch
                    $cur = $Branch
                } else {
                    foreach ($l in ($sw.Out | Select-Object -First 3)) { $log.Add("  $l") }
                    $log.Add("WARN worktree-return-$Branch switch failed; staying on '$cur'")
                }
            }
            if ($cur -ne $Branch) {
                # FR #1074: still off-main after #1157 gates - alert so operators notice offer gates may lag.
                # FR #3622: append "; dirty" when porcelain is non-empty so Sync-BobiverseFromRepo can
                # tip-ok compose a clean agent branch while still sync-skip-stale for dirty trees (FR #2982).
                $why = if ($cur) { "on branch '$cur' (not $Branch); fetched only, work tree untouched" } else { 'detached HEAD; fetched only, work tree untouched' }
                if ($dirty) { $why = "$why; dirty" }
                $behindOff = Get-BobiverseWorkTreeBehindCount -Git $git -GitArgsBase $G -Branch $Branch
                if ($behindOff -gt 0) {
                    $why = "$why; HEAD behind origin/$Branch by $behindOff commit(s)"
                }
                $log.Add("ALERT sync-worktree-off-main: $why")
                return (Done $why)
            }
        }
        $before = (Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rev-parse', 'HEAD')) -TimeoutSec 20).Out | Select-Object -First 1
        $behindPre = Get-BobiverseWorkTreeBehindCount -Git $git -GitArgsBase $G -Branch $Branch
        if ($behindPre -gt 0) {
            $log.Add("INFO sync-behind-pre: HEAD behind origin/$Branch by $behindPre commit(s); attempting ff-only")
        }
        # FR #6773: park dirty tracked bobiverse.json into untracked overlay so ff is not blocked by machine-local edits.
        try {
            [void](Clear-BobiverseMachineLocalConfigForSync -InstallRoot $root -Product $Product -Git $git -GitArgsBase $G -Log $log)
        } catch { }
        # FR #6989: park remaining dirty tracked files (redqueen RecycleSeat/gitclaim/recycleseat hotpatches) so ff-only is not blocked.
        try {
            [void](Clear-BobiverseDirtyTrackedForSync -InstallRoot $root -Git $git -GitArgsBase $G -Log $log)
        } catch { }
        # FR #7161: park dirty paths that already equal origin tip (Common/Sync tip overlay).
        try {
            [void](Clear-BobiverseMainEqualDirtyForSync -InstallRoot $root -Git $git -GitArgsBase $G -Branch $Branch -Log $log)
        } catch { }
        $m = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('merge', '--ff-only', '-q', "origin/$Branch")) -TimeoutSec 60
        if ($m.Code -ne 0) {
            foreach ($l in ($m.Out | Select-Object -First 3)) { $log.Add("  $l") }
            # FR #7008: install may be behind the park tip so the already-loaded Common lacks
            # Clear-BobiverseDirtyTrackedForSync (chicken-and-egg). Overlay Common from origin,
            # re-dot, re-park, retry ff-only once. Never log parked file bodies.
            $tipRetryOk = $false
            try {
                $tipCommon = Sync-BobiverseScriptTipFromOrigin -InstallRoot $root -Branch $Branch -GitExe $git `
                    -RelPath 'common/scripts/Bobiverse-Common.ps1' `
                    -ContentMustMatch 'Clear-BobiverseDirtyTrackedForSync'
                if ($tipCommon.Ok) {
                    $commonPath = Join-Path $root 'common\scripts\Bobiverse-Common.ps1'
                    if (-not (Test-Path -LiteralPath $commonPath -PathType Leaf)) {
                        $commonPath = Join-Path $root 'scripts\Bobiverse-Common.ps1'
                    }
                    if (Test-Path -LiteralPath $commonPath -PathType Leaf) {
                        . $commonPath
                        $log.Add("INFO sync-tip-overlay-common FR#7008 $($tipCommon.Reason)")
                        try {
                            [void](Clear-BobiverseMachineLocalConfigForSync -InstallRoot $root -Product $Product -Git $git -GitArgsBase $G -Log $log)
                        } catch { }
                        try {
                            [void](Clear-BobiverseDirtyTrackedForSync -InstallRoot $root -Git $git -GitArgsBase $G -Log $log)
                        } catch { }
                        try {
                            [void](Clear-BobiverseMainEqualDirtyForSync -InstallRoot $root -Git $git -GitArgsBase $G -Branch $Branch -Log $log)
                        } catch { }
                        $m2 = Invoke-BobiverseGit -Git $git -GitArgs ($G + @('merge', '--ff-only', '-q', "origin/$Branch")) -TimeoutSec 60
                        if ($m2.Code -eq 0) {
                            $tipRetryOk = $true
                            $m = $m2
                        } else {
                            foreach ($l in ($m2.Out | Select-Object -First 3)) { $log.Add("  $l") }
                            $log.Add("WARN sync-tip-overlay-common FR#7008 ff-retry still failed")
                        }
                    }
                } else {
                    $log.Add("WARN sync-tip-overlay-common FR#7008 $($tipCommon.Reason)")
                }
            } catch {
                $log.Add("WARN sync-tip-overlay-common FR#7008 error")
            }
            if (-not $tipRetryOk) {
                $behindFail = Get-BobiverseWorkTreeBehindCount -Git $git -GitArgsBase $G -Branch $Branch
                $behindMsg = if ($behindFail -gt 0) { "; HEAD behind origin/$Branch by $behindFail commit(s)" } else { '' }
                # FR #6970: name dirty paths in the stall reason (path names only; never file bodies).
                $dirtySummary = ''
                try { $dirtySummary = Get-BobiverseSyncDirtyPathSummary -Git $git -GitArgsBase $G } catch { }
                $whyFail = 'ff-only not possible (local commits or edits in the way)'
                if ($dirtySummary) { $whyFail = "$whyFail; $dirtySummary" }
                $log.Add("ALERT sync-ff-failed: $whyFail; live flat scripts may lag origin/$Branch until resolved$behindMsg")
                # FR #6773: digest sync field + one deduped stall intake (no secrets).
                try {
                    Report-BobiverseSyncFfStall -InstallRoot $root -Behind $(if ($behindFail -gt 0) { $behindFail } else { 0 }) -Reason $whyFail
                } catch { }
                try {
                    $logsDir = Join-Path $root 'logs'
                    New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
                    $headNow = ("$before").Trim()
                    if (-not $headNow) {
                        $headNow = ((Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rev-parse', 'HEAD')) -TimeoutSec 20).Out | Select-Object -First 1)
                        $headNow = ("$headNow").Trim()
                    }
                    $stamp = @{ v = 1; head = $headNow; reason = $whyFail; at = [DateTime]::UtcNow.ToString('o') } | ConvertTo-Json -Compress
                    [IO.File]::WriteAllText((Join-Path $logsDir 'sync-diverged.json'), $stamp, (New-Object Text.UTF8Encoding($false)))
                } catch { }
                return (Done ("$whyFail; local work kept as is$behindMsg"))
            }
        }
        $after = (Invoke-BobiverseGit -Git $git -GitArgs ($G + @('rev-parse', 'HEAD')) -TimeoutSec 20).Out | Select-Object -First 1
        $res.Pulled = ("$before" -ne "$after")
        # FR #2470: verify tip after ff - a silent miss left marchhare common/scripts 403 commits behind origin/main.
        $behind = Get-BobiverseWorkTreeBehindCount -Git $git -GitArgsBase $G -Branch $Branch
        if ($behind -gt 0) {
            $log.Add("ALERT sync-behind: HEAD behind origin/$Branch by $behind commit(s) after ff-only; live common/scripts may lag tip (FR #2470)")
            try {
                Report-BobiverseSyncFfStall -InstallRoot $root -Behind $behind -Reason "still behind origin/$Branch after ff-only"
            } catch { }
            return (Done "still behind origin/$Branch by $behind")
        }
        try { Write-BobiverseSyncStatus -InstallRoot $root -Behind 0 -Reason '' -Ok } catch { }
        try {
            $gone = Join-Path $root 'logs\sync-diverged.json'
            if (Test-Path -LiteralPath $gone) { Remove-Item -LiteralPath $gone -Force -ErrorAction SilentlyContinue }
        } catch { }
        return (Done $(if ($res.Pulled) { "fast-forwarded origin/$Branch" } else { 'already up to date' }))
    } catch {
        $res.Reason = "work tree sync error: $($_.Exception.Message)"
        return [pscustomobject]$res
    }
}

function Get-BobiverseWorkTreeBehindCount {
    # FR #2470: commits on origin/<Branch> not in HEAD (0 = tip; -1 = git error).
    param(
        [Parameter(Mandatory)][string]$Git,
        [Parameter(Mandatory)][string[]]$GitArgsBase,
        [Parameter(Mandatory)][string]$Branch
    )
    $c = Invoke-BobiverseGit -Git $Git -GitArgs ($GitArgsBase + @('rev-list', '--count', "HEAD..origin/$Branch")) -TimeoutSec 30
    if ($c.Code -ne 0) { return -1 }
    $raw = if ($c.Out.Count) { "$($c.Out[0])".Trim() } else { '' }
    if ($raw -match '^\d+$') { return [int]$raw }
    return -1
}


function Test-BobiverseScriptNewlines {
    # FR #4783: True when file has at least one LF (0x0A). Zero-lf scripts are
    # the collapsed WriteAllText(git-show String[]) footgun.
    param(
        [Parameter(Mandatory)][string]$Path,
        [int]$MinBytes = 40
    )
    if (-not (Test-Path -LiteralPath $Path)) {
        return [pscustomobject]@{ Ok = $false; Path = $Path; Lf = 0; Bytes = 0; Reason = 'missing' }
    }
    $bytes = [IO.File]::ReadAllBytes($Path)
    $lf = 0
    foreach ($b in $bytes) { if ($b -eq 10) { $lf++ } }
    $ok = ($lf -gt 0) -or ($bytes.Length -lt $MinBytes)
    $reason = if ($ok) { 'ok' } else { 'lf=0' }
    return [pscustomobject]@{ Ok = [bool]$ok; Path = $Path; Lf = $lf; Bytes = $bytes.Length; Reason = $reason }
}

function Sync-BobiverseTraySrcFromCanonical {
    # FR #9035: bob\tray\src is canonical. A stripped third_party\bob-tray\src
    # must not survive to the install src robocopy (a1a94bd7 class).
    param([Parameter(Mandatory)][string]$CloneRoot)
    $canon = Join-Path $CloneRoot 'bob\tray\src'
    $legacy = Join-Path $CloneRoot 'third_party\bob-tray\src'
    if (-not (Test-Path -LiteralPath $canon -PathType Container)) {
        return [pscustomobject]@{ Ok = $true; Source = $legacy; Reason = 'no bob\tray\src' }
    }
    if (Test-Path -LiteralPath $legacy -PathType Container) {
        $root = $canon.TrimEnd('\')
        Get-ChildItem -LiteralPath $canon -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object {
            $rel = $_.FullName.Substring($root.Length).TrimStart('\')
            $dest = Join-Path $legacy $rel
            $parent = Split-Path -Parent $dest
            if (-not (Test-Path -LiteralPath $parent)) {
                New-Item -ItemType Directory -Force -Path $parent | Out-Null
            }
            Copy-Item -LiteralPath $_.FullName -Destination $dest -Force
        }
    }
    return [pscustomobject]@{ Ok = $true; Source = $canon; Reason = 'canonical bob\tray\src' }
}

function Assert-BobiverseInvokeBobFleetParses {
    # FR #9035: refuse promote when src\Private\Invoke-BobFleet.ps1 has a nameless
    # param([string]) or Parser::ParseFile errors (dollar-name strip).
    param([Parameter(Mandatory)][string]$InstallRoot)
    $path = Join-Path $InstallRoot 'src\Private\Invoke-BobFleet.ps1'
    if (-not (Test-Path -LiteralPath $path)) {
        return [pscustomobject]@{ Ok = $true; Reason = 'Invoke-BobFleet.ps1 absent'; Path = $path }
    }
    $text = [IO.File]::ReadAllText($path)
    $nameless = [regex]::IsMatch($text, 'param\s*\(\s*\[string\]\s*\)')
    $tokens = $null
    $errs = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($path, [ref]$tokens, [ref]$errs)
    $nErr = @($errs).Count
    if ($nameless -or $nErr -gt 0) {
        $reason = "FR #9035 nameless param([string]) or parse errors in $path nameless=$nameless parseErrors=$nErr"
        return [pscustomobject]@{ Ok = $false; Reason = $reason; Path = $path }
    }
    return [pscustomobject]@{ Ok = $true; Reason = 'Invoke-BobFleet.ps1 parses'; Path = $path }
}

function Assert-BobiverseScriptsHaveNewlines {
    # FR #4783: compose/Sync gate - fail when any .ps1 under scripts\ or
    # common\scripts\ is larger than MinBytes and has lf=0.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [int]$MinBytes = 40
    )
    $bad = @()
    foreach ($rel in @('scripts', 'common\scripts')) {
        $dir = Join-Path $InstallRoot $rel
        if (-not (Test-Path -LiteralPath $dir)) { continue }
        foreach ($f in @(Get-ChildItem -LiteralPath $dir -File -Filter '*.ps1' -ErrorAction SilentlyContinue)) {
            $r = Test-BobiverseScriptNewlines -Path $f.FullName -MinBytes $MinBytes
            if (-not $r.Ok) { $bad += $r }
        }
    }
    if ($bad.Count -gt 0) {
        $names = ($bad | ForEach-Object { Split-Path -Leaf $_.Path }) -join ', '
        return [pscustomobject]@{
            Ok     = $false
            Reason = ("lf=0 scripts (FR #4783): " + $names)
            Bad    = $bad
        }
    }
    return [pscustomobject]@{ Ok = $true; Reason = 'all .ps1 have newlines'; Bad = @() }
}

function Sync-BobiverseScriptTipFromOrigin {
    # FR #2581 / FR #4297: dirty install trees block ff-only, so robocopy can
    # compose a stale common/scripts blob. After fetch, overlay origin/<Branch>
    # tip into flat scripts\ and common\scripts\ without waiting for a clean ff.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][string]$RelPath,
        [string]$Branch = 'main',
        [string]$GitExe = '',
        [string]$ContentMustMatch = '',
        [int]$MinBytes = 40,
        [switch]$Optional
    )
    $git = if ($GitExe) { $GitExe } else {
        $cmd = Get-Command git -ErrorAction SilentlyContinue
        if ($cmd) { $cmd.Source } else { '' }
    }
    if (-not $git) { return [pscustomobject]@{ Ok = $false; Reason = 'no git' } }
    if (-not (Test-Path -LiteralPath (Join-Path $InstallRoot '.git'))) {
        return [pscustomobject]@{ Ok = $false; Reason = 'install is not a git work tree' }
    }
    $rel = ($RelPath -replace '\\', '/').TrimStart('/')
    # FR #4606: tip overlay may refresh common/scripts/*.py (gitclaim) as well as *.ps1.
    if ($rel -notmatch '^common/scripts/[^/]+\.(ps1|py)$') {
        return [pscustomobject]@{ Ok = $false; Reason = "RelPath must be common/scripts/*.(ps1|py) (got $rel)" }
    }
    $leaf = Split-Path -Leaf $rel
    $spec = "origin/${Branch}:${rel}"
    $tmp = Join-Path $env:TEMP ("bobiverse-tip-" + [guid]::NewGuid().ToString('n') + '.ps1')
    try {
        $p = Start-Process -FilePath $git -ArgumentList @('-C', $InstallRoot, 'show', $spec) `
            -RedirectStandardOutput $tmp -RedirectStandardError ($tmp + '.err') `
            -NoNewWindow -Wait -PassThru
        if ($p.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $tmp)) {
            $err = ''
            if (Test-Path -LiteralPath ($tmp + '.err')) {
                $err = (Get-Content -LiteralPath ($tmp + '.err') -Raw -ErrorAction SilentlyContinue)
            }
            # FR #5480: optional harvest overlays (intake.py) must not fail Sync when
            # origin/<branch> never had that path (old remotes / 4297 fixtures).
            if ($Optional -and $err -match 'does not exist|exists on disk|pathspec|invalid object name') {
                return [pscustomobject]@{
                    Ok     = $true
                    Reason = "skip missing $spec (FR #5480)"
                    Bytes  = 0
                }
            }
            return [pscustomobject]@{ Ok = $false; Reason = "git show $spec failed: $err" }
        }
        $bytes = [IO.File]::ReadAllBytes($tmp)
        if ($bytes.Length -lt $MinBytes) {
            return [pscustomobject]@{ Ok = $false; Reason = "tip blob too small ($($bytes.Length))" }
        }
        # FR #4783: refuse tip blobs with all newlines stripped (WinPS `$x = git show`
        # then WriteAllText($x) joins String[] with spaces -> lf=0). Never publish those.
        $lfCount = 0
        foreach ($b in $bytes) { if ($b -eq 10) { $lfCount++ } }
        if ($lfCount -eq 0 -and $bytes.Length -ge $MinBytes) {
            return [pscustomobject]@{ Ok = $false; Reason = "tip blob has lf=0 (newline stripped); refuse publish (FR #4783)" }
        }
        $text = [Text.Encoding]::UTF8.GetString($bytes)
        if ($ContentMustMatch -and ($text -notmatch $ContentMustMatch)) {
            return [pscustomobject]@{ Ok = $false; Reason = 'tip blob unexpected content' }
        }
        $targets = @(
            (Join-Path $InstallRoot ("scripts\$leaf")),
            (Join-Path $InstallRoot ("common\scripts\$leaf"))
        )
        foreach ($t in $targets) {
            $dir = Split-Path -Parent $t
            if (-not (Test-Path -LiteralPath $dir)) {
                New-Item -ItemType Directory -Force -Path $dir | Out-Null
            }
            # WriteAllBytes preserves exact tip newlines (no String[] join footgun).
            [IO.File]::WriteAllBytes($t, $bytes)
        }
        return [pscustomobject]@{
            Ok     = $true
            Reason = "overlay $spec"
            Bytes  = $bytes.Length
        }
    } finally {
        Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath ($tmp + '.err') -Force -ErrorAction SilentlyContinue
    }
}

function Sync-BobiverseUpdaterFromOrigin {
    # FR #2581: dirty install trees block ff-only, so robocopy composes a stale
    # Update-BobiverseService.ps1 (pre-#2563 soft-fail / MaxAttempts / NoCount).
    # Overlay origin/<Branch>:common/scripts/Update-BobiverseService.ps1 tip into
    # flat scripts\Update-BobiverseService.ps1 and common\scripts\Update-BobiverseService.ps1
    # so Apply soft-fail lands without waiting for a clean worktree.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$Branch = 'main',
        [string]$GitExe = ''
    )
    return Sync-BobiverseScriptTipFromOrigin -InstallRoot $InstallRoot -Branch $Branch -GitExe $GitExe `
        -RelPath 'common/scripts/Update-BobiverseService.ps1' `
        -ContentMustMatch 'MaxAttempts|FR #2563|Update-Bobiverse|NoCount'
}

function Sync-BobiverseHarvestScriptsFromOrigin {
    # FR #4297 / FR #4783: same dirty-ff class as FR #2581. Flat scripts\Invoke-BobiverseHarvest.ps1
    # (and Report-BobiverseIntakeIssue.ps1) lag tip after merges like FR #4288 ExistingPrUrl / FR #4419 Protect-HarvestBodyClosesKeywords
    # when the install worktree cannot ff. Overlay origin tip into flat + common.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$Branch = 'main',
        [string]$GitExe = ''
    )
    $results = @()
    $ok = $true
    $reasons = @()
    $bytes = 0
    # FR #4783 / FR #4780: also tip-heal intake.py (is_lesson_review_meta_loop) -
    # same dirty-ff lag class; never hand WriteAllText of `git show` String[].
    # FR #5480: intake.py overlay is Optional - missing origin blob is skip, not FAIL.
    foreach ($pair in @(
            @{ Rel = 'common/scripts/Invoke-BobiverseHarvest.ps1'; Match = 'Protect-HarvestBodyClosesKeywords|FR #4371|FR #4419|ExistingPrUrl|Invoke-BobiverseHarvest|FR #4780'; Optional = $false },
            @{ Rel = 'common/scripts/Report-BobiverseIntakeIssue.ps1'; Match = 'Report-BobiverseIntakeIssue|/bob/v1/intake'; Optional = $false },
            @{ Rel = 'common/scripts/intake.py'; Match = 'is_lesson_review_meta_loop|FR #4780|/bob/v1/intake'; Optional = $true }
        )) {
        $opt = [bool]$pair.Optional
        $r = Sync-BobiverseScriptTipFromOrigin -InstallRoot $InstallRoot -Branch $Branch -GitExe $GitExe `
            -RelPath $pair.Rel -ContentMustMatch $pair.Match -Optional:$opt
        $results += $r
        if (-not $r.Ok) {
            $ok = $false
            $reasons += $r.Reason
        } else {
            $bytes += [int]$r.Bytes
            $reasons += $r.Reason
        }
    }
    return [pscustomobject]@{
        Ok      = $ok
        Reason  = ($reasons -join '; ')
        Bytes   = $bytes
        Results = $results
    }
}

function Sync-BobiverseGitclaimFromOrigin {
    # FR #4606: dirty-ff leaves compose/dev gitclaim.py stale (MRB exact-seat / no
    # dead-author inherit). Overlay origin tip into flat scripts\ and common\scripts\.
    # Frozen jeeves.exe still embeds build-time copy until rebuild.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$Branch = 'main',
        [string]$GitExe = ''
    )
    return Sync-BobiverseScriptTipFromOrigin -InstallRoot $InstallRoot -Branch $Branch -GitExe $GitExe `
        -RelPath 'common/scripts/gitclaim.py' `
        -ContentMustMatch 'FR #10999|review_blocked_for_author'
}

function Get-BobiverseTipFileAllowlist {
    # FR #8863: diverged installs (sync-skip-diverged, FR #7301) and MSI VERSION newer
    # than clone (FR #7167) must still land these runtime scripts from origin tip.
    # A frozen bob-worker.exe does not execute the .py until the next MSI rebuild.
    # FR #9136: skill_dag_index/bound are import siblings of skill_dag_mcp (--once / MCP host).
    return @(
        'bob/scripts/bob_worker.py',
        'bob/scripts/skill_dag_mcp.py',
        'bob/scripts/skill_dag_index.py',
        'bob/scripts/skill_dag_bound.py'
    )
}

function Get-BobiverseSkillDagScriptNames {
    # FR #9136: flat install scripts\ must ship the MCP trio (mcp imports index; bound is the seat binder).
    return @('skill_dag_mcp.py', 'skill_dag_index.py', 'skill_dag_bound.py')
}

function Ensure-BobiverseSkillDagScripts {
    <#
      FR #9136: copy skill_dag_{mcp,index,bound}.py onto InstallRoot\scripts from a
      split-repo or flat source. Never invent C:\ai\bob paths. Returns Ok when every
      leaf is present under scripts\ after the pass (copied or already there).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$SourceRoot = '',
        [string]$SourceScripts = ''
    )
    $destDir = Join-Path $InstallRoot 'scripts'
    New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    $copied = @()
    $missing = @()
    foreach ($name in @(Get-BobiverseSkillDagScriptNames)) {
        $dest = Join-Path $destDir $name
        $src = $null
        if ($SourceScripts) {
            $c = Join-Path $SourceScripts $name
            if (Test-Path -LiteralPath $c -PathType Leaf) { $src = $c }
        }
        if (-not $src -and $SourceRoot) {
            foreach ($rel in @(
                    (Join-Path 'bob\scripts' $name),
                    (Join-Path 'scripts' $name),
                    (Join-Path 'common\scripts' $name)
                )) {
                $c = Join-Path $SourceRoot $rel
                if (Test-Path -LiteralPath $c -PathType Leaf) { $src = $c; break }
                try {
                    $via = Get-BobiverseRepoPath -Root $SourceRoot -Rel $rel
                    if ($via -and (Test-Path -LiteralPath $via -PathType Leaf)) { $src = $via; break }
                } catch { }
            }
        }
        if (-not $src) {
            $localBob = Join-Path $InstallRoot (Join-Path 'bob\scripts' $name)
            if (Test-Path -LiteralPath $localBob -PathType Leaf) { $src = $localBob }
        }
        if ($src) {
            if (-not (Test-Path -LiteralPath $dest -PathType Leaf) -or
                ((Get-Item -LiteralPath $src).Length -ne (Get-Item -LiteralPath $dest).Length) -or
                ((Get-Item -LiteralPath $src).LastWriteTimeUtc -gt (Get-Item -LiteralPath $dest).LastWriteTimeUtc)) {
                Copy-Item -LiteralPath $src -Destination $dest -Force
                $copied += $name
            }
        }
        if (-not (Test-Path -LiteralPath $dest -PathType Leaf)) {
            $missing += $name
        }
    }
    if ($missing.Count -gt 0) {
        return [pscustomobject]@{
            Ok      = $false
            Reason  = ("missing scripts\{0} (FR #9136)" -f ($missing -join ','))
            Copied  = $copied
            Missing = $missing
        }
    }
    $why = if ($copied.Count -gt 0) { ("copied {0}" -f ($copied -join ',')) } else { 'already present' }
    return [pscustomobject]@{
        Ok      = $true
        Reason  = ("skill-dag scripts ok: {0}" -f $why)
        Copied  = $copied
        Missing = @()
    }
}

function Write-BobiverseInstallSkillDagMcp {
    <#
      FR #9136: write/merge InstallRoot\.cursor\mcp.json skill-dag stdio server.
      command = install python (or 'python'); args = scripts\skill_dag_mcp.py --root
      InstallRoot\.grok\skills. Never hardcode C:\ai\bob.
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$Python = ''
    )
    $scriptPath = Join-Path $InstallRoot 'scripts\skill_dag_mcp.py'
    if (-not (Test-Path -LiteralPath $scriptPath -PathType Leaf)) {
        return [pscustomobject]@{
            Ok     = $false
            Reason = 'scripts\skill_dag_mcp.py missing (FR #9136)'
            Path   = ''
        }
    }
    $skillsRoot = Join-Path $InstallRoot '.grok\skills'
    New-Item -ItemType Directory -Force -Path $skillsRoot | Out-Null
    $cmd = ([string]$Python).Trim().Trim('"')
    if (-not $cmd) {
        try { $cmd = [string](Resolve-BobiversePython -InstallRoot $InstallRoot -AllowMissing) } catch { $cmd = '' }
    }
    if (-not $cmd) { $cmd = 'python' }
    $cfgDir = Join-Path $InstallRoot '.cursor'
    New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null
    $cfgPath = Join-Path $cfgDir 'mcp.json'
    $server = [ordered]@{
        command = $cmd
        args    = @($scriptPath, '--root', $skillsRoot)
    }
    $data = @{ mcpServers = @{} }
    if (Test-Path -LiteralPath $cfgPath -PathType Leaf) {
        try {
            $existing = Get-Content -LiteralPath $cfgPath -Raw -Encoding utf8 | ConvertFrom-Json
            if ($existing -and $existing.mcpServers) {
                $servers = @{}
                foreach ($p in @($existing.mcpServers.PSObject.Properties)) {
                    $servers[$p.Name] = $p.Value
                }
                $data.mcpServers = $servers
            }
        } catch {
            $data = @{ mcpServers = @{} }
        }
    }
    $data.mcpServers['skill-dag'] = $server
    $json = ($data | ConvertTo-Json -Depth 6)
    [IO.File]::WriteAllText($cfgPath, $json + [Environment]::NewLine, (New-Object Text.UTF8Encoding $false))
    return [pscustomobject]@{
        Ok     = $true
        Reason = 'wrote skill-dag mcp.json (FR #9136)'
        Path   = $cfgPath
    }
}

function Sync-BobiverseTipFile {
    # FR #8863: copy one allowlisted origin/<Branch> blob onto the install path
    # and the flat scripts\ leaf. Does not fetch, merge, checkout, or touch VERSION.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][string]$RelPath,
        [string]$Branch = 'main',
        [string]$GitExe = '',
        [string]$ContentMustMatch = '',
        [int]$MinBytes = 40
    )
    $git = if ($GitExe) { $GitExe } else {
        $cmd = Get-Command git -ErrorAction SilentlyContinue
        if ($cmd) { $cmd.Source } else { '' }
    }
    if (-not $git) { return [pscustomobject]@{ Ok = $false; Reason = 'no git' } }
    if (-not (Test-Path -LiteralPath (Join-Path $InstallRoot '.git'))) {
        return [pscustomobject]@{ Ok = $false; Reason = 'install is not a git work tree' }
    }
    $rel = ($RelPath -replace '\\', '/').TrimStart('/')
    if ($rel -match '\.\.|^\s*$') {
        return [pscustomobject]@{ Ok = $false; Reason = "RelPath refused (got $rel)" }
    }
    $allow = @(Get-BobiverseTipFileAllowlist)
    if ($allow -notcontains $rel) {
        return [pscustomobject]@{ Ok = $false; Reason = "RelPath not allowlisted (FR #8863): $rel" }
    }
    $spec = "origin/${Branch}:${rel}"
    $tmp = Join-Path $env:TEMP ("bobiverse-tipfile-" + [guid]::NewGuid().ToString('n'))
    try {
        $p = Start-Process -FilePath $git -ArgumentList @('-C', $InstallRoot, 'show', $spec) `
            -RedirectStandardOutput $tmp -RedirectStandardError ($tmp + '.err') `
            -NoNewWindow -Wait -PassThru
        if ($p.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $tmp)) {
            $err = ''
            if (Test-Path -LiteralPath ($tmp + '.err')) {
                $err = (Get-Content -LiteralPath ($tmp + '.err') -Raw -ErrorAction SilentlyContinue)
            }
            if ($err -match 'does not exist|exists on disk|pathspec|invalid object name') {
                return [pscustomobject]@{ Ok = $true; Reason = "skip missing $spec (FR #8863)"; Bytes = 0 }
            }
            return [pscustomobject]@{ Ok = $false; Reason = "git show $spec failed: $err" }
        }
        $bytes = [IO.File]::ReadAllBytes($tmp)
        if ($bytes.Length -lt $MinBytes) {
            return [pscustomobject]@{ Ok = $false; Reason = "tip blob too small ($($bytes.Length))" }
        }
        $lfCount = 0
        foreach ($b in $bytes) { if ($b -eq 10) { $lfCount++ } }
        if ($lfCount -eq 0) {
            return [pscustomobject]@{ Ok = $false; Reason = 'tip blob has lf=0; refuse publish (FR #4783)' }
        }
        $text = [Text.Encoding]::UTF8.GetString($bytes)
        if ($ContentMustMatch -and ($text -notmatch $ContentMustMatch)) {
            return [pscustomobject]@{ Ok = $false; Reason = 'tip blob unexpected content' }
        }
        $relWin = $rel -replace '/', '\'
        $leaf = Split-Path -Leaf $relWin
        $targets = @(
            (Join-Path $InstallRoot $relWin),
            (Join-Path $InstallRoot ("scripts\$leaf"))
        )
        foreach ($t in $targets) {
            $dir = Split-Path -Parent $t
            if (-not (Test-Path -LiteralPath $dir)) {
                New-Item -ItemType Directory -Force -Path $dir | Out-Null
            }
            [IO.File]::WriteAllBytes($t, $bytes)
        }
        return [pscustomobject]@{
            Ok      = $true
            Reason  = "overlay $spec"
            Bytes   = $bytes.Length
            Targets = $targets
        }
    } finally {
        Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath ($tmp + '.err') -Force -ErrorAction SilentlyContinue
    }
}

function Sync-BobiverseAllowlistedTipFiles {
    # FR #8863: heal the allowlist even when sync-skip-diverged skips fetch/ff.
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$Branch = 'main',
        [string]$GitExe = ''
    )
    $match = @{
        'bob/scripts/bob_worker.py'     = 'FR #7000|bob_worker'
        'bob/scripts/skill_dag_mcp.py'  = 'skill-dag-mcp|FR #7000'
        'bob/scripts/skill_dag_index.py' = 'skill_dag_index|FR #7000'
        'bob/scripts/skill_dag_bound.py' = 'skill_dag_bound|FR #7000'
    }
    $results = @()
    $ok = $true
    $reasons = @()
    $bytes = 0
    foreach ($rel in @(Get-BobiverseTipFileAllowlist)) {
        $needle = [string]$match[$rel]
        $r = Sync-BobiverseTipFile -InstallRoot $InstallRoot -Branch $Branch -GitExe $GitExe `
            -RelPath $rel -ContentMustMatch $needle
        $results += $r
        if (-not $r.Ok) {
            $ok = $false
            $reasons += $r.Reason
        } else {
            $bytes += [int]$r.Bytes
            $reasons += $r.Reason
        }
    }
    return [pscustomobject]@{
        Ok      = $ok
        Reason  = ($reasons -join '; ')
        Bytes   = $bytes
        Results = $results
    }
}


function Get-BobiverseInstallGitExcludeText {
    # Shared by install bootstrap and sync refresh (FR #132). Linked FR worktrees use this exclude.
    # FR #7432: also un-ignore /.github/ so workflow FRs do not need git add -f for CI yml.
    param([Parameter(Mandatory)][string]$Product)
    return (
        "# bobiverse install work tree (t781u): runtime files are composed from <product>/ and common/`n" +
        "# FR worktrees sharing this git dir: sibling products + .github un-ignored; else git add -f (FR #132 / #7432)`n" +
        "/*`n!/$Product/`n!/common/`n!/agentBase/`n!/airc/`n!/jeeves/`n" +
        "!/.github/`n!/.github/**`n" +
        "# FR #6773 / #6970: machine-local config overlays (never commit)`n" +
        "bobiverse.local.json`n**/bobiverse.local.json`n" +
        ".bobiverse-parked/`n**/.bobiverse-parked/`n" +
        "build.local.yml`n**/.bobiverse/build.local.yml`n"
    )
}

function Write-BobiverseInstallGitExclude {
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][string]$Product
    )
    $ex = Join-Path $InstallRoot '.git\info\exclude'
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $ex) | Out-Null
    [IO.File]::WriteAllText($ex, (Get-BobiverseInstallGitExcludeText -Product $Product), (New-Object Text.UTF8Encoding($false)))
}

function Test-BobiverseSplitRepo {
    param([Parameter(Mandatory)][string]$Root)
    return [bool](Test-Path -LiteralPath (Join-Path $Root 'common\VERSION'))
}

function Get-BobiverseRepoRoot {
    # <repo>\<service>\scripts -> <repo> (split checkout);  <root>\scripts -> <root> (flat stage / install tree).
    param([Parameter(Mandatory)][string]$ScriptDir)
    $p = Split-Path -Parent $ScriptDir
    $g = if ($p) { Split-Path -Parent $p } else { '' }
    if ($g -and (Test-BobiverseSplitRepo -Root $g)) { return $g }
    return $p
}

function Get-BobiverseRepoDirs {
    # Every existing <service>\<Sub> directory of a split repo (common first), or the single <Root>\<Sub> of a flat tree.
    param([Parameter(Mandatory)][string]$Root, [Parameter(Mandatory)][string]$Sub)
    if (Test-BobiverseSplitRepo -Root $Root) {
        foreach ($s in $script:BobiverseServiceDirs) {
            $d = Join-Path $Root (Join-Path $s $Sub)
            if (Test-Path -LiteralPath $d -PathType Container) { $d }
        }
    } else {
        $d = Join-Path $Root $Sub
        if (Test-Path -LiteralPath $d -PathType Container) { $d }
    }
}

function Copy-BobiverseRepoDirs {
    # Compose <Dest> from every <service>\<Sub> (the staged flat layout is exactly this union).
    param([Parameter(Mandatory)][string]$Root, [Parameter(Mandatory)][string]$Sub, [Parameter(Mandatory)][string]$Dest)
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    foreach ($d in @(Get-BobiverseRepoDirs -Root $Root -Sub $Sub)) {
        Copy-Item -Path (Join-Path $d '*') -Destination $Dest -Recurse -Force
    }
}

function Get-BobiverseRepoPath {
    # Resolve a LEGACY flat relative path to where it lives now. Flat trees: plain Join-Path. Split repo: alias table, else the
    # first <service>\<Rel> that exists, else <Root>\<Rel> (config\, dist\ ... stay at the repo root).
    param([Parameter(Mandatory)][string]$Root, [Parameter(Mandatory)][string]$Rel)
    $r = $Rel.TrimStart('\', '/').Replace('/', '\')
    if (-not (Test-BobiverseSplitRepo -Root $Root)) { return (Join-Path $Root $r) }
    $alias = $null
    if ($r -ieq 'src\VERSION' -or $r -ieq 'VERSION') { $alias = 'common\VERSION' }
    elseif ($r -imatch '^bob-agents(\\.*)?$') { $alias = 'bob\agents' + $Matches[1] }
    elseif ($r -imatch '^AGENTS\.(jeeves|bob|airc)\.md$') { $alias = $Matches[1] + '\AGENTS.md' }
    elseif ($r -imatch '^packaging\\airc\\(.+)$') { $alias = 'airc\packaging\' + $Matches[1] }
    # t829u: the systray and the agent watcher are first-class bob sources (bob\tray, bob\agentwatcher); the legacy flat spellings keep resolving.
    elseif ($r -imatch '^third_party\\bob-tray(\\.*)?$') { $alias = 'bob\tray' + $Matches[1] }
    elseif ($r -imatch '^third_party\\Watch-AgentHealth(\\.*)?$') { $alias = 'bob\agentwatcher' + $Matches[1] }
    elseif ($r -imatch '^(tray|agentwatcher)(\\.*)?$') { $alias = 'bob\' + $Matches[1] + $Matches[2] }
    elseif ($r -imatch '^third_party\\(nssm|ergo|wix|bootstrap)(\\.*)?$') { $alias = 'common\third_party\' + $Matches[1] + $Matches[2] }
    if ($alias) { return (Join-Path $Root $alias) }
    foreach ($s in $script:BobiverseServiceDirs) {
        $c = Join-Path $Root (Join-Path $s $r)
        if (Test-Path -LiteralPath $c) { return $c }
    }
    return (Join-Path $Root $r)
}

function Get-BobTrayLifecycleDotSourcePath {
    # FR #12153 pid 51320 flamingo.
    <#
      FR #12104 / #12109 / #12122 / #12126 / #12130 / #12136 / #12144 / #12146: pre-sync tray ForceNew must dot-source the newest BobTrayLifecycle on disk.
      The git worktree under InstallRoot can lead flat tools\ until sync recomposes; scripts\Start-Bob.ps1 can
      also lead the composed copy while no-update suppresses sync (receipts #12104 pid 33104, #12109 pid 30268,
      #12122 pid 41892, #12126 pid 47472, #12130 pid 33112, #12136 pid 24520, #12144 pid 22104, #12146 pid 13616 flamingo).
      #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12506 pid 27692, #12647 pid 19020 flamingo).
      #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12506 pid 27692, #12647 pid 19020, #12655 pid 44820 flamingo).
      #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12506 pid 27692 flamingo).
      FR #12104 / #12109 / #12122 / #12130 / #12144 / #12146 / #12155 / #12323: pre-sync tray ForceNew must dot-source the newest BobTrayLifecycle on disk.
      #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12155 pid 44048, #12323 pid 27744 flamingo).
      FR #12104 / #12109 / #12122 / #12130 / #12144 / #12146 / #12168 / #12228: pre-sync tray ForceNew must dot-source the newest BobTrayLifecycle on disk.
      #12122 pid 41892, #12130 pid 33112, #12144 pid 22104, #12146 pid 13616, #12168 pid 33244, #12228 pid 36212 flamingo).
      FR #12104 / #12109 / #12122 / #12130 / #12146 / #12155 / #12168: pre-sync tray ForceNew must dot-source the newest BobTrayLifecycle on disk.
      #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12155 pid 44048, #12168 pid 33244 flamingo).
      FR #12104 / #12109 / #12122 / #12130 / #12146 / #12155: pre-sync tray ForceNew must dot-source the newest BobTrayLifecycle on disk.
      #12122 pid 41892, #12130 pid 33112, #12146 pid 13616, #12155 pid 44048 flamingo).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$ScriptDir = ''
    )
    $seen = @{}
    $best = $null
    $bestUtc = [datetime]::MinValue
    $addCandidate = {
        param([string]$Path)
        if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return }
        try { $Path = [string](Resolve-Path -LiteralPath $Path).Path } catch { }
        if ($seen.ContainsKey($Path)) { return }
        $seen[$Path] = $true
        try {
            $utc = (Get-Item -LiteralPath $Path).LastWriteTimeUtc
            if (-not $best -or $utc -gt $bestUtc) {
                $best = $Path
                $bestUtc = $utc
            }
        } catch { }
    }
    try { $root = [IO.Path]::GetFullPath($InstallRoot) } catch { $root = $InstallRoot }
    foreach ($rel in @(
            'bob\tray\tools\BobTrayLifecycle.ps1',
            'tray\tools\BobTrayLifecycle.ps1',
            'tools\BobTrayLifecycle.ps1')) {
        $p = $null
        try {
            if (Get-Command Get-BobiverseRepoPath -ErrorAction SilentlyContinue) {
                $p = Get-BobiverseRepoPath -Root $root -Rel $rel
            } else {
                $p = Join-Path $root $rel
            }
        } catch { continue }
        & $addCandidate $p
    }
    if ($ScriptDir) {
        try {
            $fromScript = [IO.Path]::GetFullPath((Join-Path $ScriptDir '..\tray\tools\BobTrayLifecycle.ps1'))
            & $addCandidate $fromScript
        } catch { }
    }
    if ($best) { return $best }
    $flat = Join-Path $root 'tools\BobTrayLifecycle.ps1'
    if (Test-Path -LiteralPath $flat) { return $flat }
    return ''
}

function Get-BobiverseRepoMergedDir {
    # A flat tree: <Root>\<Sub>.  A split repo: a temp dir holding the union of every <service>\<Sub>.
    param([Parameter(Mandatory)][string]$Root, [Parameter(Mandatory)][string]$Sub)
    if (-not (Test-BobiverseSplitRepo -Root $Root)) { return (Join-Path $Root $Sub) }
    $t = Join-Path ([IO.Path]::GetTempPath()) ('bobiverse-' + ($Sub -replace '[^A-Za-z0-9]', '-') + '-' + [Guid]::NewGuid().ToString('N'))
    Copy-BobiverseRepoDirs -Root $Root -Sub $Sub -Dest $t
    return $t
}

function Copy-BobiverseVersion {
    <#
      Lay InstallRoot\VERSION from the repo/stage VERSION source.
      FR #2948: MSI RunInstall must not overwrite the MSI-laid VERSION with a stale
      InstallRoot\common\VERSION when RepoRoot == InstallRoot (sparse work tree that
      could not ff). When -MsiProductVersion is set, that value wins. When RepoRoot
      is the install tree and VERSION already exists, keep it (do not copy common\VERSION).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][string]$RepoRoot,
        [string]$MsiProductVersion = ''
    )
    New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null
    $dest = Join-Path $InstallRoot 'VERSION'
    $want = ([string]$MsiProductVersion).Trim()
    if ($want -match '^\d+\.\d+\.\d+') {
        [IO.File]::WriteAllText($dest, $want + [Environment]::NewLine, (New-Object Text.UTF8Encoding $false))
        Write-Host ("INFO Copy-BobiverseVersion MSI ProductVersion={0} -> {1}" -f $want, $dest)
        return
    }
    if (Test-BobiverseSamePath $InstallRoot $RepoRoot) {
        if (Test-Path -LiteralPath $dest) {
            $laid = ''
            try { $laid = (Get-Content -LiteralPath $dest -Raw -ErrorAction Stop).Trim() } catch { }
            $srcSame = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'src\VERSION'
            $gitV = ''
            if (Test-Path -LiteralPath $srcSame) {
                try { $gitV = (Get-Content -LiteralPath $srcSame -Raw -ErrorAction Stop).Trim() } catch { }
            }
            if ($laid -and $gitV -and ($laid -ne $gitV)) {
                Write-Host ("INFO Copy-BobiverseVersion skip stale git VERSION={0} keep laid={1} (RepoRoot==InstallRoot; FR #2948)" -f $gitV, $laid)
                return
            }
            if ($laid) {
                Write-Host ("INFO Copy-BobiverseVersion skip: VERSION already present at InstallRoot ({0}; FR #2948)" -f $laid)
                return
            }
        }
    }
    $src = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'src\VERSION'
    if (-not (Test-Path -LiteralPath $src)) { throw "missing $src" }
    Copy-Item -LiteralPath $src -Destination $dest -Force
}

function Get-BobiverseFullPath([string]$Path) {
    if (-not $Path) { return $null }
    try { return [IO.Path]::GetFullPath($Path) } catch { return $Path }
}

function Test-BobiverseSamePath([string]$A, [string]$B) {
    $fa = Get-BobiverseFullPath $A
    $fb = Get-BobiverseFullPath $B
    if (-not $fa -or -not $fb) { return $false }
    return ($fa.TrimEnd('\') -ieq $fb.TrimEnd('\'))
}

function Copy-BobiverseTree {
    <#
      Copy source tree to dest. No-op when source and dest are the same path
      (MSI heat already laid files under InstallRoot - issue #2).
    #>
    param(
        [Parameter(Mandatory)][string]$Source,
        [Parameter(Mandatory)][string]$Destination,
        [switch]$ContentsOnly
    )
    if (-not (Test-Path -LiteralPath $Source)) {
        Write-Host "WARN copy-skip missing source $Source"
        return
    }
    $srcFull = Get-BobiverseFullPath $Source
    $dstFull = Get-BobiverseFullPath $Destination
    if (Test-BobiverseSamePath $srcFull $dstFull) {
        Write-Host "INFO copy-skip same-path $srcFull (MSI staged)"
        return
    }
    # Also skip when Source is Dest\* already (scripts -> InstallRoot\scripts and $here is that scripts dir)
    if ($ContentsOnly) {
        $parentOfSrc = Split-Path -Parent $srcFull
        if (Test-BobiverseSamePath $parentOfSrc $dstFull) {
            Write-Host "INFO copy-skip source already under dest $dstFull"
            return
        }
    }
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    if ($ContentsOnly) {
        Copy-Item -Path (Join-Path $Source '*') -Destination $Destination -Recurse -Force
    } else {
        Copy-Item -LiteralPath $Source -Destination $Destination -Recurse -Force
    }
}

function Test-BobiverseIsLocalSystem {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $sid = $id.User.Value
    return ($sid -eq 'S-1-5-18') -or ($id.Name -match 'SYSTEM$')
}

function Test-BobiverseMsiOrQuiet {
    <#
      True under msiexec custom actions / quiet installs (issue #6).
      MSI Impersonate=yes still reports UserInteractive=$true, so Get-Credential hangs forever under /qn.
    #>
    if ($env:BOBIVERSE_NONINTERACTIVE -eq '1') { return $true }
    if ($env:MsiLogFileLocation) { return $true }
    if ($env:WINDOWS_INSTALLER -eq '1') { return $true }
    try {
        $pidWalk = $PID
        for ($i = 0; $i -lt 8 -and $pidWalk; $i++) {
            $p = Get-CimInstance Win32_Process -Filter "ProcessId=$pidWalk" -ErrorAction Stop
            if ($p.Name -match '(?i)^msiexec') { return $true }
            $pidWalk = $p.ParentProcessId
            if (-not $pidWalk -or $pidWalk -eq 0) { break }
        }
    } catch { }
    return $false
}

# --- FR #2564: MSI UI 1603 / rollback logging + service recover ---

function Get-BobiverseAircMsiVerboseLogPath {
    <#
      FR #10030 / AIRC-HIDE-06: default verbose msiexec log beside the MSI (drop-folder install).
      Pass the local MSI path (or URL already downloaded); optional leaf overrides airc-install.log.
    #>
    param(
        [Parameter(Mandatory)][string]$MsiPath,
        [string]$Leaf = 'airc-install.log'
    )
    $msi = ([string]$MsiPath).Trim().Trim('"')
    if (-not $msi) { throw 'Get-BobiverseAircMsiVerboseLogPath: empty MsiPath' }
    $dir = Split-Path -Parent -Path $msi
    if (-not $dir) { throw "Get-BobiverseAircMsiVerboseLogPath: no parent for $msi" }
    return (Join-Path $dir $Leaf)
}

function Get-BobiverseMsiLogDir {
    <#
      Canonical verbose / CA log directory for UI and quiet msiexec (FR #2564).
      Prefer %ProgramData%\Bobiverse\logs so a UI install without /l*v still leaves a known trail.
      FR #3394 / #3554: Ensure locks root+logs once per process (LogsOnly), not Full -Recurse
      on every append (fleet ProgramData trees are GB-scale).
      Honours BOBIVERSE_PROGRAMDATA_ROOT for tests.
    #>
    # FR #3554: pytest sets BOBIVERSE_PROGRAMDATA_ROOT - create dirs only (Protect would
    # Users-RX the tmp tree and unelevated AppendAllText fails). Live MSI uses LogsOnly.
    $mode = 'LogsOnly'
    if ($env:BOBIVERSE_PROGRAMDATA_ROOT -and ([string]$env:BOBIVERSE_PROGRAMDATA_ROOT).Trim()) {
        $mode = 'None'
    }
    $root = Ensure-BobiverseProgramDataRoot -ProtectMode $mode
    if ($root) {
        return (Join-Path $root 'logs')
    }
    $pd = if ($env:ProgramData) { $env:ProgramData } else { 'C:\ProgramData' }
    $dir = Join-Path $pd 'Bobiverse\logs'
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    return $dir
}

function Write-BobiverseMsiInstallLog {
    <#
      Append one UTF-8 (no BOM) line to ProgramData\Bobiverse\logs\install-<product>.log (FR #2564).
      FR #3554: uses Get-BobiverseMsiLogDir (LogsOnly + process Protect cache).
    #>
    param(
        [Parameter(Mandatory)][ValidateSet('bob', 'jeeves', 'airc')][string]$Product,
        [Parameter(Mandatory)][string]$Message,
        [string]$Leaf = ''
    )
    try {
        $dir = Get-BobiverseMsiLogDir
        if (-not $Leaf) { $Leaf = "install-$Product.log" }
        $path = Join-Path $dir $Leaf
        $line = '{0:o} {1}' -f [datetime]::UtcNow, ($Message -replace '[\r\n]+', ' ')
        $utf8 = New-Object System.Text.UTF8Encoding $false
        [IO.File]::AppendAllText($path, $line + [Environment]::NewLine, $utf8)
        Write-Host ("INFO msi-log {0}: {1}" -f $Leaf, $Message)
    } catch {
        Write-Host ("WARN msi-log-write-failed: {0}" -f $_.Exception.Message)
    }
}

function ConvertTo-BobiverseMsiProductVersion {
    <#
      FR #4389: WiX/MSI Product/@Version compares only major.minor.build (3 fields).
      A four-part marketing version like 1.0.0.1 is equal to 1.0.0 for MajorUpgrade, so
      msiexec installs side-by-side (two ARP entries). Fold a.b.c.d -> a.b.(c+d) so
      1.0.0.1 becomes 1.0.1 (greater than 1.0.0). Exact three-part versions pass through.
    #>
    param(
        [Parameter(Mandatory)][string]$Version
    )
    $v = ([string]$Version).Trim().TrimStart('v', 'V')
    if ($v -match '^(\d+)\.(\d+)\.(\d+)$') {
        return $v
    }
    if ($v -match '^(\d+)\.(\d+)\.(\d+)\.(\d+)$') {
        $a = [int]$Matches[1]; $b = [int]$Matches[2]; $c = [int]$Matches[3]; $d = [int]$Matches[4]
        $third = $c + $d
        if ($third -gt 65535) {
            throw ("ConvertTo-BobiverseMsiProductVersion: folded third field {0} exceeds MSI max 65535 (from '{1}')" -f $third, $Version)
        }
        $out = '{0}.{1}.{2}' -f $a, $b, $third
        Write-Host ("INFO FR #4389 MSI ProductVersion fold {0} -> {1}" -f $v, $out)
        return $out
    }
    throw ("ConvertTo-BobiverseMsiProductVersion: VERSION '{0}' must be x.y.z or x.y.z.w (digits only)" -f $Version)
}

function Assert-BobiverseStageVersionAligned {
    <#
      FR #3686: pack-time gate. Stage VERSION, src\VERSION, and BUILD.json.version
      must equal the MSI ProductVersion ($ExpectedVersion). Fail the pack if not.
    #>
    param(
        [Parameter(Mandatory)][string]$Stage,
        [Parameter(Mandatory)][string]$ExpectedVersion,
        [string]$Product = ''
    )
    $want = ([string]$ExpectedVersion).Trim()
    if ($want -notmatch '^\d+\.\d+\.\d+$') {
        throw "Assert-BobiverseStageVersionAligned: bad ExpectedVersion '$want' (FR #4389: MSI ProductVersion is exactly 3-part)"
    }
    foreach ($rel in @('VERSION', 'src\VERSION')) {
        $p = Join-Path $Stage $rel
        if (-not (Test-Path -LiteralPath $p)) {
            throw "Assert-BobiverseStageVersionAligned: missing $p (expected $want)"
        }
        $got = (Get-Content -LiteralPath $p -Raw -ErrorAction Stop).Trim()
        if ($got -ne $want) {
            throw ("Assert-BobiverseStageVersionAligned: {0}='{1}' expected '{2}' (FR #3686)" -f $rel, $got, $want)
        }
    }
    $buildPath = Join-Path $Stage 'BUILD.json'
    if (-not (Test-Path -LiteralPath $buildPath)) {
        throw "Assert-BobiverseStageVersionAligned: missing $buildPath"
    }
    $build = Get-Content -LiteralPath $buildPath -Raw -ErrorAction Stop | ConvertFrom-Json
    $bv = [string]$build.version
    if ($bv.Trim() -ne $want) {
        throw ("Assert-BobiverseStageVersionAligned: BUILD.json.version='{0}' expected '{1}' (FR #3686)" -f $bv, $want)
    }
    $label = if ($Product) { $Product } else { 'pack' }
    Write-Host ("INFO FR #3686 stage version aligned product={0} version={1}" -f $label, $want)
}

function Compare-BobiverseVersion {
    <#
      FR #6423: compare two marketing/MSI versions after ConvertTo-BobiverseMsiProductVersion fold.
      Returns -1 (Left < Right), 0 (equal), 1 (Left > Right).
    #>
    param(
        [Parameter(Mandatory)][string]$Left,
        [Parameter(Mandatory)][string]$Right
    )
    $a = [version](ConvertTo-BobiverseMsiProductVersion -Version $Left)
    $b = [version](ConvertTo-BobiverseMsiProductVersion -Version $Right)
    if ($a -lt $b) { return -1 }
    if ($a -gt $b) { return 1 }
    return 0
}

function Import-BobiverseGhTokenEnv {
    <#
      FR #6949: load GH_TOKEN for gh.exe from env or config\github.token (never print the value).
    #>
    if (([string]$env:GH_TOKEN).Trim() -or ([string]$env:GITHUB_TOKEN).Trim()) {
        if (-not ([string]$env:GH_TOKEN).Trim() -and ([string]$env:GITHUB_TOKEN).Trim()) {
            $env:GH_TOKEN = $env:GITHUB_TOKEN.Trim()
        }
        return
    }
    $cands = New-Object System.Collections.Generic.List[string]
    if (($env:BOB_CONFIG_DIR) -and (Test-Path -LiteralPath $env:BOB_CONFIG_DIR)) {
        [void]$cands.Add((Join-Path $env:BOB_CONFIG_DIR 'github.token'))
    }
    try {
        $ai = Get-BobiverseAiRoot
        foreach ($prod in @('bob', 'jeeves', 'airc')) {
            [void]$cands.Add((Join-Path $ai "$prod\config\github.token"))
        }
    } catch {}
    foreach ($p in $cands) {
        if (-not $p -or -not (Test-Path -LiteralPath $p)) { continue }
        try {
            $line = (Get-Content -LiteralPath $p -TotalCount 1 -ErrorAction Stop)
            $tok = ([string]$line).Trim()
            if ($tok) {
                $env:GH_TOKEN = $tok
                return
            }
        } catch {}
    }
}


function Get-BobiverseInteractiveUserHome {
    <#
      FR #7006 / #7256: interactive console home that owns .grok (path only; never secrets).
      Order: BOB_GROK_WEEKLY_USER_HOME; live console/explorer user; HKLM LastLoggedOnUser
      (works with nobody logged on); <InstallRoot>\run\interactive-user-home.txt stamp.
      BOBIVERSE_SKIP_LIVE_INTERACTIVE_HOME=1 skips CIM/registry (tests).
    #>
    param([string]$InstallRoot = '')
    $override = ([string]$env:BOB_GROK_WEEKLY_USER_HOME).Trim().TrimEnd('\')
    if ($override -and (Test-Path -LiteralPath $override)) { return $override }

    $serviceLeaves = @('SYSTEM', 'LOCAL SERVICE', 'NETWORK SERVICE', 'systemprofile', 'DefaultAccount')
    function Get-BobiverseUsersHomeFromAccount([string]$Account) {
        if (-not $Account) { return $null }
        $user = ($Account.Trim() -split '\\')[-1].Trim()
        if (-not $user) { return $null }
        foreach ($leaf in $serviceLeaves) {
            if ($user -ieq $leaf) { return $null }
        }
        $drive = if ($env:SystemDrive) { $env:SystemDrive } else { 'C:' }
        $cand = Join-Path $drive (Join-Path 'Users' $user)
        if (Test-Path -LiteralPath $cand) { return $cand }
        return $null
    }

    $skipLive = (([string]$env:BOBIVERSE_SKIP_LIVE_INTERACTIVE_HOME).Trim() -eq '1')
    if (-not $skipLive) {
        try {
            $u = $null
            try { $u = (Get-CimInstance Win32_ComputerSystem -ErrorAction Stop).UserName } catch { }
            $h = Get-BobiverseUsersHomeFromAccount $u
            if ($h) { return $h }
        } catch { }
        try {
            $key = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\LogonUI' -ErrorAction SilentlyContinue
            if ($key) {
                foreach ($n in @('LastLoggedOnSAMUser', 'LastLoggedOnUser')) {
                    $val = [string]$key.$n
                    $h = Get-BobiverseUsersHomeFromAccount $val
                    if ($h) { return $h }
                }
            }
        } catch { }
    }
    if ($InstallRoot) {
        $stamp = Join-Path $InstallRoot 'run\interactive-user-home.txt'
        if (Test-Path -LiteralPath $stamp) {
            $line = ([string](Get-Content -LiteralPath $stamp -TotalCount 1 -ErrorAction SilentlyContinue)).Trim().Trim('"')
            if ($line -and (Test-Path -LiteralPath $line)) { return $line }
        }
    }
    return $null
}

function Get-BobiverseLatestPublishedVersion {
    <#
      FR #6423: highest published GitHub release tag for Repo (strips leading v; folds 4-part).
      -LatestPublishedVersion overrides network (unit tests). Empty override uses gh release list.
      Fail-closed for callers that require a value: returns '' only when override empty and gh yields none.
      FR #6949: Import-BobiverseGhTokenEnv so SYSTEM pack (no interactive gh auth) can list releases.
    #>
    param(
        [string]$Repo = 'SimonBarnett/bobiverse',
        [string]$LatestPublishedVersion = ''
    )
    $override = ([string]$LatestPublishedVersion).Trim()
    if ($override) {
        return (ConvertTo-BobiverseMsiProductVersion -Version $override)
    }
    Import-BobiverseGhTokenEnv
    $gh = Get-Command gh -ErrorAction SilentlyContinue
    if (-not $gh) { return '' }
    # WinPS 5.1: capture as a single string via Out-String; ConvertFrom-Json -InputObject
    # so a JSON array does not collapse to one row whose .tagName is space-joined.
    $raw = ((& gh release list -R $Repo --limit 50 --json tagName) | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $raw) { return '' }
    try {
        $parsed = ConvertFrom-Json -InputObject $raw
    } catch {
        return ''
    }
    $best = $null
    foreach ($row in @($parsed)) {
        if ($null -eq $row) { continue }
        $tag = [string]$row.tagName
        if ($null -eq $tag) { continue }
        $tag = $tag.Trim()
        if (-not $tag -or $tag.Contains(' ')) { continue }
        try {
            $v = [version](ConvertTo-BobiverseMsiProductVersion -Version $tag)
        } catch {
            continue
        }
        if ($null -eq $best -or $v -gt $best) { $best = $v }
    }
    if ($null -eq $best) { return '' }
    return $best.ToString()
}

function Assert-BobiversePackVersionNotDowngrade {
    <#
      FR #6423: pack ProductVersion must be >= latest published GitHub release.
      Pass -LatestPublishedVersion in tests; omit to resolve via Get-BobiverseLatestPublishedVersion.
      When latest cannot be resolved and -AllowMissingPublished is set, warn and return; else throw.
    #>
    param(
        [Parameter(Mandatory)][string]$Version,
        [string]$Repo = 'SimonBarnett/bobiverse',
        [string]$LatestPublishedVersion = '',
        [switch]$AllowMissingPublished
    )
    $want = ConvertTo-BobiverseMsiProductVersion -Version $Version
    $latest = Get-BobiverseLatestPublishedVersion -Repo $Repo -LatestPublishedVersion $LatestPublishedVersion
    if (-not $latest) {
        if ($AllowMissingPublished) {
            Write-Host 'WARN FR #6423 no published release resolved; skip downgrade gate'
            return
        }
        throw ("FR #6423 pack cannot resolve latest published version for {0} (refuse to pack without downgrade gate)" -f $Repo)
    }
    if ((Compare-BobiverseVersion -Left $want -Right $latest) -lt 0) {
        throw ("FR #6423 pack refuses ProductVersion downgrade: pack={0} latestPublished={1}" -f $want, $latest)
    }
    Write-Host ("INFO FR #6423 pack version ok pack={0} latestPublished={1}" -f $want, $latest)
}

function Assert-BobiverseInstallVersion {
    <#
      FR #2564: when MSI forwards ProductVersion, InstallRoot\VERSION must match.
      Prevents a "success" that left binaries / ARP on a different build.
      Empty ExpectedVersion = no-op (repo/script installs without the MSI property).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$ExpectedVersion = '',
        [ValidateSet('bob', 'jeeves', 'airc', '')][string]$Product = ''
    )
    if (-not $ExpectedVersion -or -not $ExpectedVersion.Trim()) { return }
    $want = $ExpectedVersion.Trim()
    if ($want -notmatch '^\d+\.\d+\.\d+$') {
        Write-Host ("WARN Assert-BobiverseInstallVersion skip bad ExpectedVersion '{0}'" -f $want)
        return
    }
    $verPath = Join-Path $InstallRoot 'VERSION'
    if (-not (Test-Path -LiteralPath $verPath)) {
        throw "Assert-BobiverseInstallVersion: missing $verPath (expected $want)"
    }
    $got = (Get-Content -LiteralPath $verPath -Raw -ErrorAction Stop).Trim()
    if ($got -ne $want) {
        throw "Assert-BobiverseInstallVersion: InstallRoot VERSION='$got' expected '$want' (FR #2564)"
    }
    if ($Product) {
        Write-BobiverseMsiInstallLog -Product $Product -Message ("version-ok file={0}" -f $got)
    }
}

function Format-BobiverseServiceStartError {
    <# FR #7877: SCM text for the MSI log, not only "Cannot start service". #>
    param(
        [Parameter(Mandatory)][string]$ServiceName,
        [string]$ErrorMessage = '',
        [string]$Extra = ''
    )
    $parts = New-Object System.Collections.Generic.List[string]
    $msg = ([string]$ErrorMessage).Trim()
    if ($msg) { [void]$parts.Add($msg) }
    $more = ([string]$Extra).Trim()
    if ($more) { [void]$parts.Add($more) }
    if (-not $more) {
        try {
            $q = (& sc.exe query $ServiceName 2>&1 | Out-String)
            if ($q -match 'STATE\s+:\s+\d+\s+(\S+)') {
                [void]$parts.Add(('scm_state={0}' -f $Matches[1]))
            }
            $qc = (& sc.exe qc $ServiceName 2>&1 | Out-String)
            if ($qc -match 'BINARY_PATH_NAME\s+:\s+(.+)') {
                $bin = $Matches[1].Trim()
                if ($bin.Length -gt 180) { $bin = $bin.Substring(0, 180) }
                [void]$parts.Add(('bin={0}' -f $bin))
            }
        } catch { }
    }
    $text = ($parts -join ' | ').Trim()
    if (-not $text) { $text = "Start-Service $ServiceName failed" }
    if ($text.Length -gt 500) { $text = $text.Substring(0, 500) }
    return $text
}

function Get-BobiverseUpdateStateDir {
    <# ProgramData state dir shared with Update-BobiverseService.ps1 (-StateDir default). #>
    param([ValidateSet('bob', 'jeeves', 'airc')][string]$Product = 'airc')
    $pd = if ($env:ProgramData) { $env:ProgramData } else { 'C:\ProgramData' }
    return (Join-Path $pd ("bobiverse\update\{0}" -f $Product))
}

function Invoke-BobiverseReregisterServiceFromInstallRoot {
  param(
    [Parameter(Mandatory)][string]$ServiceName,
    [ValidateSet('bob', 'jeeves', 'airc')][string]$Product,
    [Parameter(Mandatory)][string]$InstallRoot,
    [scriptblock]$ServiceProbe,
    [scriptblock]$RegisterFromBackup
  )
  $verPath = Join-Path $InstallRoot 'VERSION'
  if (-not (Test-Path -LiteralPath $verPath)) { return $false }
  if (-not $ServiceProbe) { $ServiceProbe = { param($Name) Get-Service -Name $Name -ErrorAction SilentlyContinue } }
  $again = & $ServiceProbe $ServiceName
  if ($again) { return $true }
  if ($RegisterFromBackup) {
    & $RegisterFromBackup $InstallRoot $InstallRoot
  } else {
    $title = (Get-Culture).TextInfo.ToTitleCase($Product)
    $inst = Join-Path $InstallRoot ("scripts\Install-{0}.ps1" -f $title)
    if (-not (Test-Path -LiteralPath $inst)) { return $false }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $inst -NoStart -SkipCopy -InstallRoot $InstallRoot
  }
  $again = & $ServiceProbe $ServiceName
  return [bool]$again
}

function Find-BobiverseLatestUpdateBackup {
    <# Newest updater backup dir that contains tree\VERSION (FR #7877). #>
    param(
        [ValidateSet('bob', 'jeeves', 'airc')][string]$Product = 'airc',
        [string]$BackupRoot = ''
    )
    $root = $BackupRoot
    if (-not $root) {
        $root = Join-Path (Get-BobiverseUpdateStateDir -Product $Product) 'backup'
    }
    if (-not (Test-Path -LiteralPath $root)) { return $null }
    $dirs = @(Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending)
    foreach ($d in $dirs) {
        $ver = Join-Path $d.FullName 'tree\VERSION'
        if (Test-Path -LiteralPath $ver) { return $d.FullName }
    }
    return $null
}

function Publish-BobiverseShopNotice {
    param(
        [string]$ShopOutbox = '',
        [string]$ShopChannel = '',
        [Parameter(Mandatory)][string]$Text
    )
    # FR #7877: MSI rollback and the updater do not run inside a worker seat, so they
    # have no BOB_OUTBOX. Fall back to that env, then the ear home the ircBob service drains.
    if (-not $ShopOutbox) { $ShopOutbox = ([string]$env:BOB_OUTBOX).Trim() }
    if (-not $ShopOutbox) {
        try {
            $earHome = Get-BobiverseEarServiceHome
            if ($earHome) { $ShopOutbox = Join-Path $earHome 'outbox.txt' }
        } catch { }
    }
    if (-not $ShopOutbox) { return $false }
    $chan = ([string]$ShopChannel).Trim()
    if (-not $chan) {
        $mid = [string]$env:BOB_MACHINE_ID
        if (-not $mid) { $mid = [string]$env:COMPUTERNAME }
        $mid = ($mid.ToLowerInvariant() -replace '[^a-z0-9-]', '')
        if (-not $mid) { return $false }
        $chan = '#' + $mid
    }
    if ($chan -notmatch '^#') { $chan = '#' + $chan }
    $safe = ([string]$Text).Trim()
    if ($safe.Length -gt 400) { $safe = $safe.Substring(0, 400) }
    $line = ('PRIVMSG {0} :{1}' -f $chan, $safe)
    $dir = Split-Path -Parent $ShopOutbox
    if ($dir -and -not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    $utf8 = New-Object System.Text.UTF8Encoding $false
    $bytes = $utf8.GetBytes($line + "`n")
    $fs = [IO.File]::Open($ShopOutbox, [IO.FileMode]::Append, [IO.FileAccess]::Write, [IO.FileShare]::ReadWrite)
    try { $fs.Write($bytes, 0, $bytes.Length) } finally { $fs.Dispose() }
    return $true
}

function Restore-BobiverseServiceAfterFailedInstall {
    <#
      FR #2564: after Install-*.ps1 / MSI RunInstall failure or WiX rollback, best-effort Start-Service
      so a failed upgrade does not leave ircBob/Airc/ircJeeves Stopped.
      FR #7877: when the SCM entry is gone, restore the updater backup tree, re-register, and start
      the previous version. Log the start error and file intake plus a shop line.
    #>
    param(
        [Parameter(Mandatory)][string]$ServiceName,
        [ValidateSet('bob', 'jeeves', 'airc')][string]$Product = 'bob',
        [string]$Why = 'install-failed',
        [string]$InstallRoot = '',
        [string]$BackupDir = '',
        [string]$StateDir = '',
        [string]$StartError = '',
        [string]$ShopOutbox = '',
        [string]$ShopChannel = '',
        [scriptblock]$ServiceProbe,
        [scriptblock]$CopyTree,
        [scriptblock]$RegisterFromBackup,
        [scriptblock]$StartService,
        [scriptblock]$ReportFailure
    )
    $leaf = "recover-$Product.log"
    # FR #9132 / AIRC-HIDE-04: airc recover uses fleet helper when BA Get-Service would deny.
    if ($Product -eq 'airc' -and $ServiceName -eq 'Airc') {
        if (-not $ServiceProbe -and (Get-Command Get-BobiverseAircFleetServiceObject -ErrorAction SilentlyContinue)) {
            $ServiceProbe = { param($Name) Get-BobiverseAircFleetServiceObject }
        }
        if (-not $StartService -and (Get-Command Invoke-BobiverseAircFleetServiceControl -ErrorAction SilentlyContinue)) {
            $StartService = { param($Name) Invoke-BobiverseAircFleetServiceControl -Action 'start' }
        }
    }
    if (-not $ServiceProbe) {
        $ServiceProbe = { param($Name) Get-Service -Name $Name -ErrorAction SilentlyContinue }
    }
    $svc = & $ServiceProbe $ServiceName
    if ($svc -and [string]$svc.Status -eq 'Running') {
        Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-ok already-running $ServiceName why=$Why") -Leaf $leaf
        return $true
    }
    $startErr = ''
    if ($svc) {
        try {
            # FR #11689: fleet probe objects have Status and no StartType. Strict mode throws on the missing property.
            $startProp = $svc.PSObject.Properties['StartType']
            if ($startProp -and [string]$startProp.Value -eq 'Disabled') {
                try { Set-Service -Name $ServiceName -StartupType Automatic -ErrorAction SilentlyContinue } catch { }
            }
            if ($StartService) { & $StartService $ServiceName }
            else { Start-Service -Name $ServiceName -ErrorAction Stop }
            if (-not $StartService) { Start-Sleep -Seconds 2 }
            $after = & $ServiceProbe $ServiceName
            $ok = $after -and [string]$after.Status -eq 'Running'
            if (-not $ok -and $StartService) { $ok = $true }
            Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-start service=$ServiceName ok=$ok why=$Why") -Leaf $leaf
            if ($ok) { return $true }
        } catch {
            $startErr = Format-BobiverseServiceStartError -ServiceName $ServiceName -ErrorMessage $_.Exception.Message -Extra $StartError
            Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-fail service=$ServiceName err=$startErr why=$Why") -Leaf $leaf
        }
    }
    $backup = $BackupDir
    if (-not $backup) {
        $backupRoot = ''
        if ($StateDir) { $backupRoot = Join-Path $StateDir 'backup' }
        $backup = Find-BobiverseLatestUpdateBackup -Product $Product -BackupRoot $backupRoot
    }
    $tree = ''
    if ($backup) { $tree = Join-Path $backup 'tree' }
    if (-not $tree -or -not (Test-Path -LiteralPath (Join-Path $tree 'VERSION'))) {
        # FR #13967: only when the updater/installer passed InstallRoot (never discover C:\ai\airc here).
        $reregistered = $false
        if ($InstallRoot -and (Test-Path -LiteralPath (Join-Path $InstallRoot 'VERSION'))) {
            $reregistered = Invoke-BobiverseReregisterServiceFromInstallRoot -ServiceName $ServiceName -Product $Product `
                -InstallRoot $InstallRoot -ServiceProbe $ServiceProbe -RegisterFromBackup $RegisterFromBackup
        }
        if ($reregistered) {
            $ver = ''
            try { $ver = (Get-Content -LiteralPath (Join-Path $InstallRoot 'VERSION') -TotalCount 1).Trim() } catch { }
            Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-install-tree service=$ServiceName version=$ver why=$Why (FR #13967)") -Leaf $leaf
            try {
                if ($StartService) { & $StartService $ServiceName }
                else { Start-Service -Name $ServiceName -ErrorAction Stop }
                $running = & $ServiceProbe $ServiceName
                $ok = ($running -and [string]$running.Status -eq 'Running') -or [bool]$StartService
                Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-install-tree-start service=$ServiceName version=$ver ok=$ok why=$Why") -Leaf $leaf
                return [bool]$ok
            } catch {
                $startErr = Format-BobiverseServiceStartError -ServiceName $ServiceName -ErrorMessage $_.Exception.Message -Extra $StartError
                Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-install-tree-fail service=$ServiceName err=$startErr why=$Why") -Leaf $leaf
            }
        }
        $detail = Format-BobiverseServiceStartError -ServiceName $ServiceName -ErrorMessage $(if ($startErr) { $startErr } else { 'service absent and no updater backup' }) -Extra $StartError
        Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-skip service=$ServiceName absent why=$Why err=$detail") -Leaf $leaf
        Write-Host "WARN recover: service $ServiceName absent and no backup ($Why)"
        if ($ReportFailure) { & $ReportFailure $ServiceName $detail }
        else {
            try {
                [void](Send-BobiverseUpdateFailureIntake -Product $Product -Result 'service-start-failed' -Detail $detail -InstallRoot $InstallRoot)
            } catch { }
        }
        [void](Publish-BobiverseShopNotice -ShopOutbox $ShopOutbox -ShopChannel $ShopChannel -Text ("{0} update failed to start {1}: {2}" -f $Product, $ServiceName, $detail))
        return $false
    }
    $ver = ''
    try { $ver = (Get-Content -LiteralPath (Join-Path $tree 'VERSION') -TotalCount 1).Trim() } catch { }
    Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-restore service=$ServiceName backup=$backup version=$ver why=$Why") -Leaf $leaf
    if (-not $InstallRoot) {
        try { $InstallRoot = Join-Path (Get-BobiverseAiRoot) $Product } catch { $InstallRoot = '' }
    }
    if ($InstallRoot) {
        if ($CopyTree) { & $CopyTree $tree $InstallRoot }
        else {
            New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null
            & robocopy.exe $tree $InstallRoot /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null
            $global:LASTEXITCODE = 0
        }
    }
    $again = & $ServiceProbe $ServiceName
    if (-not $again) {
        if ($RegisterFromBackup) { & $RegisterFromBackup $tree $InstallRoot }
        else {
            [void](Invoke-BobiverseReregisterServiceFromInstallRoot -ServiceName $ServiceName -Product $Product `
                -InstallRoot $InstallRoot -ServiceProbe $ServiceProbe)
        }
        $again = & $ServiceProbe $ServiceName
    }
    if (-not $again) {
        $detail = Format-BobiverseServiceStartError -ServiceName $ServiceName -ErrorMessage 'backup restore did not re-register the service' -Extra $(if ($startErr) { $startErr } else { $StartError })
        Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-reregister-fail service=$ServiceName err=$detail why=$Why") -Leaf $leaf
        if ($ReportFailure) { & $ReportFailure $ServiceName $detail }
        [void](Publish-BobiverseShopNotice -ShopOutbox $ShopOutbox -ShopChannel $ShopChannel -Text ("{0} update failed to re-register {1}: {2}" -f $Product, $ServiceName, $detail))
        return $false
    }
    try {
        if ($StartService) { & $StartService $ServiceName }
        else { Start-Service -Name $ServiceName -ErrorAction Stop }
        $running = & $ServiceProbe $ServiceName
        $ok = ($running -and [string]$running.Status -eq 'Running') -or [bool]$StartService
        Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-restored service=$ServiceName version=$ver ok=$ok why=$Why") -Leaf $leaf
        $detail = Format-BobiverseServiceStartError -ServiceName $ServiceName -ErrorMessage $(if ($StartError) { $StartError } elseif ($startErr) { $startErr } else { 'new service failed to start' }) -Extra ''
        if ($ReportFailure) { & $ReportFailure $ServiceName $detail }
        else {
            try {
                [void](Send-BobiverseUpdateFailureIntake -Product $Product -Result 'service-start-failed' -Detail ("restored={0} {1}" -f $ver, $detail) -InstallRoot $InstallRoot)
            } catch { }
        }
        [void](Publish-BobiverseShopNotice -ShopOutbox $ShopOutbox -ShopChannel $ShopChannel -Text ("{0} update failed to start {1}; restored {2}. {3}" -f $Product, $ServiceName, $ver, $detail))
        return [bool]$ok
    } catch {
        $detail = Format-BobiverseServiceStartError -ServiceName $ServiceName -ErrorMessage $_.Exception.Message -Extra $StartError
        Write-BobiverseMsiInstallLog -Product $Product -Message ("recover-restored-start-fail service=$ServiceName err=$detail why=$Why") -Leaf $leaf
        if ($ReportFailure) { & $ReportFailure $ServiceName $detail }
        return $false
    }
}

function Resolve-BobiverseServiceUser {
    <# Prefer interactive / install user over LocalSystem (MSI deferred CA). #>
    if (-not (Test-BobiverseIsLocalSystem)) {
        return [Security.Principal.WindowsIdentity]::GetCurrent().Name
    }
    if ($env:BOBIVERSE_SERVICE_USER) { return $env:BOBIVERSE_SERVICE_USER.Trim() }
    try {
        $cs = Get-CimInstance -ClassName Win32_ComputerSystem -ErrorAction Stop
        if ($cs.UserName) { return $cs.UserName }
    } catch { }
    try {
        $explorer = Get-CimInstance Win32_Process -Filter "Name='explorer.exe'" -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($explorer) {
            $owner = Invoke-CimMethod -InputObject $explorer -MethodName GetOwner -ErrorAction SilentlyContinue
            if ($owner -and $owner.User) {
                if ($owner.Domain) { return "$($owner.Domain)\$($owner.User)" }
                return $owner.User
            }
        }
    } catch { }
    return $null
}

function Get-BobiverseErgoPasswordPath {
    <# FR #3904: also look beside sibling fleet products (airc/jeeves) under the same <ai root>.
       Public MSI never embeds PASS (issue #4); flamingo 0.1.30 left bob without it while airc had one. #>
    param([string]$InstallRoot = '', [string]$HomeDir = '')
    $siblings = @()
    if ($InstallRoot) {
        try {
            $aiRoot = Split-Path -Parent ([IO.Path]::GetFullPath($InstallRoot.TrimEnd('\')))
            if ($aiRoot) {
                $siblings += @(
                    (Join-Path $aiRoot 'airc\config\ergo.password'),
                    (Join-Path $aiRoot 'jeeves\config\ergo.password')
                )
            }
        } catch { }
    }
    # FR #3967 / MRB #3688: New-Object (PS 5 type ctor is forbidden on airc PS 4.0 client path).
    $candidates = New-Object 'System.Collections.Generic.List[string]'
    if ($HomeDir) { [void]$candidates.Add((Join-Path $HomeDir 'ergo.password')) }
    if ($InstallRoot) { [void]$candidates.Add((Join-Path $InstallRoot 'config\ergo.password')) }
    foreach ($s in $siblings) { if ($s) { [void]$candidates.Add($s) } }
    [void]$candidates.Add((Join-Path $env:USERPROFILE '.grok\ergo\connect.password'))
    [void]$candidates.Add((Join-Path $env:USERPROFILE '.grok\ergo\ergo.password'))
    foreach ($c in $candidates) {
        if ($c -and (Test-Path -LiteralPath $c)) { return $c }
    }
    return $null
}

function Seed-BobiverseErgoPassword {
    <# FR #3904: when InstallRoot\config\ergo.password is missing, copy from the resolved path
       (sibling airc/jeeves / home / .grok) so the next start does not depend on airc still being present. #>
    param([string]$InstallRoot = '', [string]$HomeDir = '')
    if (-not $InstallRoot) { return $false }
    $dest = Join-Path $InstallRoot 'config\ergo.password'
    if ((Test-Path -LiteralPath $dest) -and ((Get-Content -LiteralPath $dest -Raw -ErrorAction SilentlyContinue).Trim())) {
        return $true
    }
    $src = Get-BobiverseErgoPasswordPath -InstallRoot $InstallRoot -HomeDir $HomeDir
    if (-not $src) { return $false }
    if ([IO.Path]::GetFullPath($src) -ieq [IO.Path]::GetFullPath($dest)) { return $true }
    $secret = (Get-Content -LiteralPath $src -Raw).Trim()
    if (-not $secret) { return $false }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
    [IO.File]::WriteAllText($dest, $secret + "`n", (New-Object System.Text.UTF8Encoding $false))
    try { Protect-BobiverseSecretPath -Path $dest } catch { }
    Write-Host "INFO FR #3904 seeded config\ergo.password from $src"
    return $true
}

function Import-BobiverseErgoPassword {
    param([string]$InstallRoot = '', [string]$HomeDir = '')
    if ($env:BOB_IRC_PASSWORD) { return $true }
    if ($InstallRoot) { [void](Seed-BobiverseErgoPassword -InstallRoot $InstallRoot -HomeDir $HomeDir) }
    $path = Get-BobiverseErgoPasswordPath -InstallRoot $InstallRoot -HomeDir $HomeDir
    if (-not $path) { return $false }
    $secret = (Get-Content -LiteralPath $path -Raw).Trim()
    if (-not $secret) { return $false }
    $env:BOB_IRC_PASSWORD = $secret
    Write-Host "INFO loaded BOB_IRC_PASSWORD from $path"
    return $true
}

function Ensure-BobiverseBobNickServPassword {
    <# FR #3904: migrate home\nickserv.password into BobHome from prior/legacy homes.
       On upgrade (-FailIfMissing) throw when the file cannot be found (MSI 1603).
       Never mint a fresh GUID for a reserved Bob-* account. Never print the secret. #>
    param(
        [Parameter(Mandatory)][string]$BobHome,
        [string]$InstallRoot = '',
        [string[]]$LegacyHomes = @(),
        [switch]$FailIfMissing
    )
    New-Item -ItemType Directory -Force -Path $BobHome | Out-Null
    $dest = Join-Path $BobHome 'nickserv.password'
    $existing = ''
    if (Test-Path -LiteralPath $dest) {
        $existing = (Get-Content -LiteralPath $dest -Raw -ErrorAction SilentlyContinue).Trim()
    }
    if ($existing) {
        return [pscustomobject]@{ Ok = $true; Migrated = $false; Path = $dest; Reason = 'present' }
    }
    # FR #3967 / MRB #3688: New-Object (PS 5 type ctor is forbidden on airc PS 4.0 client path).
    $cands = New-Object 'System.Collections.Generic.List[string]'
    foreach ($h in @($LegacyHomes)) {
        if ($h) { [void]$cands.Add((Join-Path $h 'nickserv.password')) }
    }
    if ($InstallRoot) {
        $ih = Join-Path $InstallRoot 'home\nickserv.password'
        if ($ih -notin $cands) { [void]$cands.Add($ih) }
    }
    # FR #4315: under !build suite isolation never fall back to the live
    # C:\Users\Administrator\.bobiverse (would read/write the chair digest home).
    $adminBobiverse = $null
    $buildSuite = ($env:BOBIVERSE_BUILD_SUITE -as [string])
    if (-not ($buildSuite -match '^(1|true|yes|on)$')) {
        if ($env:SystemDrive) {
            $adminBobiverse = Join-Path $env:SystemDrive 'Users\Administrator\.bobiverse'
        }
    }
    foreach ($base in @(
            $(if ($env:USERPROFILE) { Join-Path $env:USERPROFILE '.bobiverse' } else { $null }),
            $adminBobiverse
        )) {
        if ($base) {
            $p = Join-Path $base 'nickserv.password'
            if ($p -notin $cands) { [void]$cands.Add($p) }
        }
    }
    foreach ($src in $cands) {
        if (-not $src -or -not (Test-Path -LiteralPath $src)) { continue }
        try {
            if ([IO.Path]::GetFullPath($src) -ieq [IO.Path]::GetFullPath($dest)) { continue }
        } catch { }
        $secret = (Get-Content -LiteralPath $src -Raw -ErrorAction SilentlyContinue).Trim()
        if (-not $secret) { continue }
        [IO.File]::WriteAllText($dest, $secret + "`n", (New-Object System.Text.UTF8Encoding $false))
        try { Protect-BobiverseSecretPath -Path $dest } catch { }
        Write-Host "INFO FR #3904 migrated nickserv.password from $src -> $dest (len=$($secret.Length))"
        return [pscustomobject]@{ Ok = $true; Migrated = $true; Path = $dest; Reason = "from:$src" }
    }
    $msg = "FR #3904 nickserv.password missing under $BobHome (and no legacy home had one). Restore the NickServ password for bob-<machine> or oper SAREGISTER/RESETPASS; never mint a fresh GUID for a reserved account. MSI exits 1603 on upgrade when this file cannot be migrated."
    if ($FailIfMissing) { throw $msg }
    Write-Host "WARN $msg"
    return [pscustomobject]@{ Ok = $false; Migrated = $false; Path = $dest; Reason = 'missing' }
}

function Get-BobiverseServicePasswordSecure {
    param(
        [string]$InstallRoot = '',
        [SecureString]$Password = $null,
        [switch]$PromptIfMissing,
        [string]$User = ''
    )
    if ($Password) { return $Password }
    if ($env:BOBIVERSE_SERVICE_PASSWORD) {
        return (ConvertTo-SecureString -String $env:BOBIVERSE_SERVICE_PASSWORD -AsPlainText -Force)
    }
    $fileCandidates = @(
        $env:BOBIVERSE_SERVICE_PASSWORD_FILE,
        $(if ($InstallRoot) { Join-Path $InstallRoot 'config\service.password' } else { $null })
    )
    foreach ($f in $fileCandidates) {
        if ($f -and (Test-Path -LiteralPath $f)) {
            $raw = (Get-Content -LiteralPath $f -Raw).Trim()
            if ($raw) {
                Write-Host "INFO loaded service password from file $f"
                return (ConvertTo-SecureString -String $raw -AsPlainText -Force)
            }
        }
    }
    $dpapi = if ($InstallRoot) { Join-Path $InstallRoot 'config\service.cred' } else { $null }
    if ($dpapi -and (Test-Path -LiteralPath $dpapi)) {
        try {
            $enc = Get-Content -LiteralPath $dpapi -Raw
            $ss = ConvertTo-SecureString -String $enc
            Write-Host "INFO loaded service password from DPAPI $dpapi"
            return $ss
        } catch {
            Write-Host "WARN DPAPI service.cred unreadable: $($_.Exception.Message)"
        }
    }
    # Never prompt under msiexec / quiet (issue #6) - Get-Credential has no UI and hangs the CA.
    if ($PromptIfMissing -and -not (Test-BobiverseMsiOrQuiet) -and [Environment]::UserInteractive -and -not (Test-BobiverseIsLocalSystem)) {
        $who = if ($User) { $User } else { [Security.Principal.WindowsIdentity]::GetCurrent().Name }
        $cred = Get-Credential -UserName $who -Message 'Password for bobiverse Windows service (ObjectName / DPAPI user)'
        if ($cred) { return $cred.Password }
    }
    return $null
}

function Save-BobiverseServicePassword {
    param([Parameter(Mandatory)][string]$InstallRoot, [Parameter(Mandatory)][SecureString]$Password)
    $cfg = Join-Path $InstallRoot 'config'
    New-Item -ItemType Directory -Force -Path $cfg | Out-Null
    $dpapi = Join-Path $cfg 'service.cred'
    $enc = ConvertFrom-SecureString -SecureString $Password
    [IO.File]::WriteAllText($dpapi, $enc)
    Write-Host "INFO saved DPAPI service.cred under config\"
}

function Request-BobiverseUacRelaunch {
    <#
      FR #4013: self-elevate via UAC. On cancel/failure exit 740 (ERROR_ELEVATION_REQUIRED)
      with a clear message --- never bare-throw (PS 4.0 -File would exit 0) and never write
      install fail-reported flags (caller must exit before fail-flag paths).
    #>
    param([Parameter(Mandatory)]$Bound)
    $self = $PSCommandPath
    if (-not $self) { $self = $MyInvocation.MyCommand.Path }
    if (-not $self) {
        Write-Host 'ERROR install needs administrator rights (cannot resolve script path for UAC)'
        exit 740
    }
    Write-Host 'INFO not elevated; requesting UAC (FR #4013)'
    $list = New-Object System.Collections.Generic.List[string]
    [void]$list.Add('-NoProfile'); [void]$list.Add('-ExecutionPolicy'); [void]$list.Add('Bypass')
    [void]$list.Add('-File'); [void]$list.Add($self)
    foreach ($key in $Bound.Keys) {
        $val = $Bound[$key]
        if ($val -is [System.Management.Automation.SwitchParameter]) {
            if ($val.IsPresent) { [void]$list.Add("-$key") }
            continue
        }
        # Never re-pass plaintext passwords on the UAC command line.
        if ($key -eq 'ServicePassword') { continue }
        [void]$list.Add("-$key")
        if ($val -is [System.Array]) {
            foreach ($item in $val) { [void]$list.Add([string]$item) }
        } else {
            [void]$list.Add([string]$val)
        }
    }
    try {
        $p = Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $list.ToArray() -Wait -PassThru
    } catch {
        Write-Host ("ERROR install needs administrator rights (UAC failed: {0})" -f $_.Exception.Message)
        exit 740
    }
    if ($null -eq $p) {
        Write-Host 'ERROR install needs administrator rights (UAC cancelled)'
        exit 740
    }
    exit [int]$p.ExitCode
}

function Set-BobiverseServiceObjectName {
    <#
      Set NSSM ObjectName to the fleet user (DPAPI). Password from:
        1) -Password SecureString
        2) env BOBIVERSE_SERVICE_PASSWORD
        3) BOBIVERSE_SERVICE_PASSWORD_FILE or InstallRoot\config\service.password
        4) InstallRoot\config\service.cred (DPAPI)
        5) interactive Get-Credential when -PromptIfMissing
      Without a password, leaves LocalSystem and writes Complete-BobiverseServiceLogon shortcut path.
    #>
    param(
        [Parameter(Mandatory)][string]$Nssm,
        [Parameter(Mandatory)][string]$ServiceName,
        [string]$User = '',
        [SecureString]$Password = $null,
        [string]$InstallRoot = '',
        [switch]$PromptIfMissing,
        [switch]$AllowLocalSystem
    )
    if (-not $User) { $User = Resolve-BobiverseServiceUser }
    $Password = Get-BobiverseServicePasswordSecure -InstallRoot $InstallRoot -Password $Password -PromptIfMissing:$PromptIfMissing -User $User
    $plain = $null
    try {
        if ($Password -and $User) {
            $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Password)
            try {
                $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
            } finally {
                [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
            }
            $r = Invoke-BobiverseNssm -Exe $Nssm -NssmArgs @('set', $ServiceName, 'ObjectName', $User, $plain)
            if ($r.ExitCode -ne 0) {
                throw "nssm set ObjectName failed ($($r.ExitCode)): $($r.Output -join ' ')"
            }
            Write-Host "INFO ObjectName=$User (password set)"
            if ($InstallRoot) {
                try { Save-BobiverseServicePassword -InstallRoot $InstallRoot -Password $Password } catch {
                    Write-Host "WARN could not save service.cred: $($_.Exception.Message)"
                }
            }
            return $true
        }
        if ($AllowLocalSystem -or -not $User) {
            Write-Host 'WARN ObjectName left as service default (LocalSystem) - run Complete-BobiverseServiceLogon.ps1 or set BOBIVERSE_SERVICE_PASSWORD'
            return $false
        }
        [void](Invoke-BobiverseNssm -Exe $Nssm -NssmArgs @('set', $ServiceName, 'ObjectName', $User))
        Write-Host ('WARN ObjectName={0} without password - service may fail logon. Run Complete-BobiverseServiceLogon.ps1 or set BOBIVERSE_SERVICE_PASSWORD' -f $User)
        return $false
    } finally {
        $plain = $null
    }
}

function Install-BobiversePythonDeps {
    param([Parameter(Mandatory)][string]$Python)
    $pkgs = @('cryptography')
    foreach ($pkg in $pkgs) {
        $code = & $Python -c "import $pkg" 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "INFO python-dep-present $pkg"
            continue
        }
        Write-Host "INFO python-dep-install $pkg"
        & $Python -m pip install --upgrade $pkg
        if ($LASTEXITCODE -ne 0) { throw "pip install $pkg failed ($LASTEXITCODE)" }
    }
    # FR #6553 / #6487: freeze host needs PyYAML so Build-Jeeves --collect-all yaml embeds it.
    $here = $PSScriptRoot
    if (-not $here) { $here = Split-Path -Parent $MyInvocation.MyCommand.Path }
    $freeze = Join-Path $here 'requirements-freeze.txt'
    if (-not (Test-Path -LiteralPath $freeze)) {
        $freeze = Join-Path (Split-Path -Parent $here) 'requirements-freeze.txt'
    }
    if (-not (Test-Path -LiteralPath $freeze)) {
        $repo = Split-Path -Parent (Split-Path -Parent $here)
        $freeze = Join-Path $repo 'common\requirements-freeze.txt'
    }
    if (Test-Path -LiteralPath $freeze) {
        Write-Host "INFO python-dep-freeze $freeze (PyYAML for jeeves/ear freeze)"
        & $Python -m pip install -r $freeze
        if ($LASTEXITCODE -ne 0) { throw "pip install -r requirements-freeze.txt failed ($LASTEXITCODE)" }
        & $Python -c "import yaml" 2>$null
        if ($LASTEXITCODE -ne 0) { throw 'FR #6553: PyYAML missing after requirements-freeze install' }
        Write-Host 'INFO python-dep-present PyYAML'
    } else {
        Write-Host 'WARN FR #6553: requirements-freeze.txt missing; attempting pip install PyYAML'
        & $Python -m pip install --upgrade 'PyYAML>=6.0'
        if ($LASTEXITCODE -ne 0) { throw "pip install PyYAML failed ($LASTEXITCODE)" }
    }
}

function Get-BobiverseHardlinkCount {
    <# Number of NTFS names for a file (1 = plain file). 0 when it cannot be determined. #>
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return 0 }
    try {
        $names = @(& fsutil.exe hardlink list $Path 2>$null | Where-Object { $_ -and $_.Trim() })
        if ($LASTEXITCODE -ne 0) { return 0 }
        return $names.Count
    } catch { return 0 }
}

function Repair-BobiverseErgoHardlink {
    <#
    .SYNOPSIS
      #70: give a hard-linked ergo.exe its own physical file WITHOUT stopping Ergo.
    .DESCRIPTION
      A running image can be renamed but not overwritten/deleted, so: copy to a temp name, rename the linked
      name aside (the running process keeps the old file), then move the copy into place. The next BobIrcd start
      picks up the independent copy; the pack's ergo\ergo.exe is no longer the same file. Never stops a service.
    #>
    param([Parameter(Mandatory = $true)][string]$ErgoExe)
    $n = Get-BobiverseHardlinkCount -Path $ErgoExe
    if ($n -lt 2) { return $false }
    $stamp = (Get-Date).ToString('yyyyMMddHHmmss')
    $tmp = "$ErgoExe.copy-$stamp"
    $aside = "$ErgoExe.linked-$stamp"
    Copy-Item -LiteralPath $ErgoExe -Destination $tmp -Force
    Move-Item -LiteralPath $ErgoExe -Destination $aside -Force
    Move-Item -LiteralPath $tmp -Destination $ErgoExe -Force
    try { Remove-Item -LiteralPath $aside -Force -ErrorAction Stop } catch { Write-Host "INFO ergo.exe was hard-linked ($n names); independent copy made, old name left at $aside (in use; delete after the next Ergo restart)" }
    Write-Host "INFO ergo.exe was hard-linked ($n names) to the MSI payload: now its own file (#70); Ergo not restarted"
    return $true
}

# ---------------------------------------------------------------------------------------------------------------
# Start Menu: ONE all-users folder "Bobiverse" holds every Bobiverse shortcut (t761u). Older installers / the
# agentic_build tray left top-level "Bob Systray" / "Bobiverse Tray" links and per-user "Bobiverse" folders: those
# are removed on every install/upgrade. Every shortcut here carries the Bobiverse systray icon when it is available.
# ---------------------------------------------------------------------------------------------------------------
function Get-BobiverseProgramsRoot {
    $p = ''
    try { $p = [Environment]::GetFolderPath('CommonPrograms') } catch { }
    if (-not $p) { $p = Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs' }
    return $p
}

function Get-BobiverseStartMenuDir {
    param([string]$ProgramsRoot = '')
    if (-not $ProgramsRoot) { $ProgramsRoot = Get-BobiverseProgramsRoot }
    return (Join-Path $ProgramsRoot 'Bobiverse')
}

# FR #11416: Agents > Jeeves and Start Jeeves Monitor use vendor\jeeves\JeevesAgent.exe.
# The systray icon stays assets\bob-systray.ico. Do not swap it for the Jeeves exe icon.
function Resolve-BobiverseJeevesVendorIconExe {
    param([Parameter(Mandatory)][string]$InstallRoot)
    $exe = Join-Path $InstallRoot 'vendor\jeeves\JeevesAgent.exe'
    if (Test-Path -LiteralPath $exe -PathType Leaf) { return $exe }
    return ''
}

function Resolve-BobiverseJeevesVendorIconLocation {
    param([Parameter(Mandatory)][string]$InstallRoot)
    $exe = Resolve-BobiverseJeevesVendorIconExe -InstallRoot $InstallRoot
    if ($exe) { return ($exe + ',0') }
    return ''
}

function Resolve-BobiverseHoursVendorIconExe {
    param([Parameter(Mandatory)][string]$InstallRoot)
    $exe = Join-Path $InstallRoot 'vendor\hours\HoursAgent.exe'
    if (Test-Path -LiteralPath $exe -PathType Leaf) { return $exe }
    return ''
}

function Resolve-BobiverseHoursVendorIconLocation {
    param([Parameter(Mandatory)][string]$InstallRoot)
    $exe = Resolve-BobiverseHoursVendorIconExe -InstallRoot $InstallRoot
    if ($exe) { return ($exe + ',0') }
    return ''
}

function Resolve-BobiverseAskVendorIconExe {
    param([Parameter(Mandatory)][string]$InstallRoot)
    $exe = Join-Path $InstallRoot 'vendor\ask\AskAgent.exe'
    if (Test-Path -LiteralPath $exe -PathType Leaf) { return $exe }
    return ''
}

function Resolve-BobiverseAskVendorIconLocation {
    param([Parameter(Mandatory)][string]$InstallRoot)
    $exe = Resolve-BobiverseAskVendorIconExe -InstallRoot $InstallRoot
    if ($exe) { return ($exe + ',0') }
    return ''
}

# FR #13958: Start Menu Priority target/icon match tray Agents > Priority (FR #13928 resolver).
function Resolve-BobiverseShortcutPriorityAgentExe {
    param([Parameter(Mandatory)][string]$InstallRoot)
    $resolvePs1 = Join-Path $InstallRoot 'tray\src\Public\Resolve-BobTrayPriorityAgentExe.ps1'
    if (-not (Test-Path -LiteralPath $resolvePs1 -PathType Leaf)) {
        return Join-Path $InstallRoot 'vendor\priority\PriorityAgent.exe'
    }
    if (-not (Get-Command Resolve-BobTrayPriorityAgentExe -ErrorAction SilentlyContinue)) {
        . $resolvePs1
    }
    return Resolve-BobTrayPriorityAgentExe -InstallRoot $InstallRoot
}

function Get-BobiverseIconPixelBytesFromFile {
    param(
        [Parameter(Mandatory)][string]$Path,
        [int]$Index = 0,
        [int]$Size = 16
    )
    if ($Size -lt 1) { $Size = 16 }
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "FR #11416: icon source missing: $Path"
    }
    Add-Type -AssemblyName System.Drawing
    $ico = $null
    $bmp = $null
    try {
        if ($Path -match '\.exe$') {
            $ico = [System.Drawing.Icon]::ExtractAssociatedIcon($Path)
        } else {
            $ico = New-Object System.Drawing.Icon $Path, $Index
        }
        if (-not $ico) { throw "FR #11416: could not load icon from $Path" }
        $bmp = New-Object System.Drawing.Bitmap -ArgumentList $Size, $Size, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.Clear([System.Drawing.Color]::Transparent)
        $drawRect = New-Object System.Drawing.Rectangle 0, 0, $Size, $Size
        $g.DrawIcon($ico, $drawRect)
        $g.Dispose()
        $rect = New-Object System.Drawing.Rectangle 0, 0, $Size, $Size
        $data = $bmp.LockBits($rect, [System.Drawing.Imaging.ImageLockMode]::ReadOnly, $bmp.PixelFormat)
        try {
            $len = [Math]::Abs($data.Stride) * $Size
            $bytes = New-Object byte[] $len
            [void][System.Runtime.InteropServices.Marshal]::Copy($data.Scan0, $bytes, 0, $len)
            return ,$bytes
        } finally {
            $bmp.UnlockBits($data)
        }
    } finally {
        if ($bmp) { $bmp.Dispose() }
        if ($ico) { $ico.Dispose() }
    }
}

function Test-BobiverseIconPixelBytesEqual {
    param(
        [Parameter(Mandatory)][byte[]]$Expected,
        [Parameter(Mandatory)][byte[]]$Actual
    )
    if ($Expected.Length -ne $Actual.Length) { return $false }
    for ($i = 0; $i -lt $Expected.Length; $i++) {
        if ($Expected[$i] -ne $Actual[$i]) { return $false }
    }
    return $true
}

function Get-BobiversePsTrayNotifyIconPixelBytes {
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [int]$Size = 16
    )
    $exe = Resolve-BobiverseJeevesVendorIconExe -InstallRoot $InstallRoot
    if (-not $exe) {
        throw 'FR #11416: PowerShell tray notify icon requires vendor\jeeves\JeevesAgent.exe'
    }
    return (Get-BobiverseIconPixelBytesFromFile -Path $exe -Size $Size)
}

function Get-BobiverseShortcutIconPixelBytes {
    param(
        [Parameter(Mandatory)][string]$LinkPath,
        [int]$Size = 16
    )
    if (-not (Test-Path -LiteralPath $LinkPath -PathType Leaf)) {
        throw "FR #11416: shortcut missing: $LinkPath"
    }
    $wsh = New-Object -ComObject WScript.Shell
    $sc = $wsh.CreateShortcut($LinkPath)
    $loc = [string]$sc.IconLocation
    if (-not $loc) { throw "FR #11416: shortcut has no IconLocation: $LinkPath" }
    $path = $loc
    $idx = 0
    $comma = $loc.LastIndexOf(',')
    if ($comma -ge 0) {
        $path = $loc.Substring(0, $comma).Trim()
        [void][int]::TryParse($loc.Substring($comma + 1).Trim(), [ref]$idx)
    }
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "FR #11416: shortcut IconLocation target missing: $loc"
    }
    return (Get-BobiverseIconPixelBytesFromFile -Path $path -Index $idx -Size $Size)
}

function Assert-BobiverseBobJeevesSystrayIcon {
    param(
        [Parameter(Mandatory)][string]$Stage,
        [int]$IconSize = 16,
        [int]$ProbeTimeoutSec = 90
    )
    $vendorExe = Join-Path $Stage 'vendor\jeeves\JeevesAgent.exe'
    if (-not (Test-Path -LiteralPath $vendorExe -PathType Leaf)) {
        throw 'FR #11416: staged vendor\jeeves\JeevesAgent.exe missing'
    }
    $manPath = Join-Path $Stage 'jeeves\JeevesAgent.MANIFEST.json'
    if (Test-Path -LiteralPath $manPath) {
        try {
            $man = Get-Content -LiteralPath $manPath -Raw -Encoding UTF8 | ConvertFrom-Json
            $tag = [string]$man.tag
            if ($tag -eq 'ci-missing-release' -or $tag -eq 'skip-test') {
                throw ("FR #11416: bob MSI pack refuses non-release JeevesAgent.exe (tag={0})" -f $tag)
            }
        } catch {
            if ($_.Exception.Message -match '^FR #11416:') { throw }
        }
    }
    $expect = Get-BobiverseIconPixelBytesFromFile -Path $vendorExe -Size $IconSize
    $trayExe = Join-Path $Stage 'tools\bob-tray.exe'
    if (-not (Test-Path -LiteralPath $trayExe -PathType Leaf)) {
        throw 'FR #11416: staged tools\bob-tray.exe missing (needed for NotifyIcon probe)'
    }
    $outFile = Join-Path ([IO.Path]::GetTempPath()) ('bob-tray-notify-icon-{0}.bin' -f [Guid]::NewGuid().ToString('n'))
    try {
        $args = @(
            '--root', $Stage,
            '--dump-notify-icon', $outFile,
            '--dump-notify-icon-size', ([string]$IconSize)
        )
        $p = Start-Process -FilePath $trayExe -ArgumentList $args -PassThru -WindowStyle Hidden -Wait
        if ($p.ExitCode -ne 0) {
            throw ("FR #11416: bob-tray --dump-notify-icon exit {0}" -f $p.ExitCode)
        }
        if (-not (Test-Path -LiteralPath $outFile -PathType Leaf)) {
            throw 'FR #11416: bob-tray --dump-notify-icon produced no output'
        }
        if ((Get-Item -LiteralPath $outFile).Length -lt 1) {
            throw 'FR #11416: bob-tray --dump-notify-icon produced an empty icon'
        }
    } finally {
        Remove-Item -LiteralPath $outFile -Force -ErrorAction SilentlyContinue
    }
    $progRoot = Join-Path ([IO.Path]::GetTempPath()) ('bob-sm-{0}' -f [Guid]::NewGuid().ToString('n'))
    $smd = Join-Path $progRoot 'Programs\Bobiverse'
    New-Item -ItemType Directory -Force -Path $smd | Out-Null
    try {
        $jeevesRoot = Join-Path (Split-Path -Parent $Stage) ('jeeves-sm-' + [Guid]::NewGuid().ToString('n'))
        New-Item -ItemType Directory -Force -Path (Join-Path $jeevesRoot 'scripts') | Out-Null
        Set-Content -LiteralPath (Join-Path $jeevesRoot 'scripts\Start-JeevesMonitor.ps1') -Value '# stub' -Encoding ascii
        [void](Install-BobiverseStartMenu -Product bob -InstallRoot $Stage -MachineId 'pack' -IncludeTray `
            -StartMenuDir $smd -ProgramsRoots @($progRoot))
        [void](Install-BobiverseStartMenu -Product jeeves -InstallRoot $jeevesRoot -MachineId 'pack' `
            -StartMenuDir $smd -ProgramsRoots @($progRoot) -BobInstallRoot $Stage)
        foreach ($name in @('Start Systray', 'Start Jeeves Monitor')) {
            $lnk = Join-Path $smd ($name + '.lnk')
            if (-not (Test-Path -LiteralPath $lnk)) {
                throw ("FR #11416: expected Start Menu shortcut missing: {0}" -f $name)
            }
            $wshChk = New-Object -ComObject WScript.Shell
            $loc = $wshChk.CreateShortcut($lnk).IconLocation
            if ($name -eq 'Start Systray') {
                if ($loc -match '(?i)JeevesAgent\.exe') {
                    throw ("FR #11416: Start Systray must keep the tray icon, not JeevesAgent.exe (got {0})" -f $loc)
                }
                continue
            }
            if ($loc -notmatch '(?i)JeevesAgent\.exe,0\s*$') {
                throw ("FR #11416: shortcut {0} IconLocation must be vendor JeevesAgent.exe,0 (got {1})" -f $name, $loc)
            }
            $got = Get-BobiverseShortcutIconPixelBytes -LinkPath $lnk -Size $IconSize
            if (-not (Test-BobiverseIconPixelBytesEqual -Expected $expect -Actual $got)) {
                throw ("FR #11416: shortcut {0} icon pixels differ from vendor\jeeves\JeevesAgent.exe" -f $name)
            }
        }
    } finally {
        Remove-Item -LiteralPath $progRoot -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $jeevesRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
    Write-Host 'INFO FR #11416 bob jeeves systray icon gate OK'
}

function Resolve-BobiverseTrayIcon {
    param([string]$InstallRoot = '')
    $cands = @()
    if ($InstallRoot) { $cands += (Join-Path $InstallRoot 'assets\bob-systray.ico') }
    $aiRoot = Get-BobiverseAiRoot   # t780u
    foreach ($p in 'bob', 'jeeves', 'airc') { $cands += (Join-Path $aiRoot "$p\assets\bob-systray.ico") }
    foreach ($c in $cands) { if (Test-Path -LiteralPath $c) { return $c } }
    return ''
}

# Pure data: the shortcuts a product contributes to the single Start Menu folder.
# t794u / FR #787: Bobiverse folder holds "Start Systray" (bob) and "Start Jeeves Monitor" (jeeves).
# Start Systray uses assets\bob-systray.ico. Start Jeeves Monitor uses vendor\jeeves\JeevesAgent.exe when Bob is present.
# The only other link is the transient "Complete bobiverse service logon (<product>)" helper while a service still needs its password.
function Get-BobiverseShortcutSpec {
    param(
        [Parameter(Mandatory)][ValidateSet('bob', 'jeeves', 'airc')][string]$Product,
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$MachineId = '',
        [switch]$NeedLogon,
        [switch]$IncludeTray,
        [string]$Icon = '',
        [string]$BobInstallRoot = ''
    )
    $ico = if ($Icon) { "$Icon,0" } else { '' }
    $butler = Join-Path $InstallRoot 'assets\jeeves-butler.ico'
    if (-not (Test-Path -LiteralPath $butler)) {
        $aiRoot = Split-Path -Parent $InstallRoot
        $alt = Join-Path $aiRoot 'jeeves\assets\jeeves-butler.ico'
        if (Test-Path -LiteralPath $alt) { $butler = $alt }
    }
    $butlerIco = if (Test-Path -LiteralPath $butler) { "$butler,0" } else { $ico }
    $ps = 'powershell.exe'
    $scr = Join-Path $InstallRoot 'scripts'
    $list = New-Object System.Collections.Generic.List[object]
    function Add-Spec($name, $target, $cmdArgs, $wd, $desc, $iconLoc = $ico) {
        $list.Add([pscustomobject]@{ Name = $name; Target = $target; Arguments = $cmdArgs; WorkingDirectory = $wd; Description = $desc; Icon = $iconLoc })
    }
    if ($Product -eq 'bob' -and $IncludeTray) {
        $tray = Join-Path $scr 'Start-BobTray.ps1'
        $trayIco = Resolve-BobiverseTrayIcon -InstallRoot $InstallRoot
        $trayIcoLoc = if ($trayIco) { "$trayIco,0" } else { $ico }
        # FR #1636: Start Menu shortcut uses -SkipTidy so operators do not wipe seats/Grok Bot.
        # TipForm menu Restart remains the explicit tidy path (Start-BobFleetTray -ForceNew without SkipTidy).
        Add-Spec 'Start Systray' $ps "-NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$tray`" -InstallRoot `"$InstallRoot`" -MachineId $MachineId -ForceNew -SkipTidy" $InstallRoot 'Start the Bobiverse systray (ForceNew tray only; SkipTidy keeps seats)' $trayIcoLoc
        # Every Agents submenu item in Watch-BobTray.ps1 must have a matching Bobiverse Start Menu link.
        # CI: common/tests/test_agent_startmenu_links.py
        $planExe = Join-Path $InstallRoot 'vendor\plan\PlanAgent.exe'
        $planRoot = Join-Path $InstallRoot 'plan'
        Add-Spec 'Plan' $planExe "--root `"$planRoot`"" $planRoot 'Agents > Plan (same PlanAgent.exe as the systray)' $ico
        # Priority Agent: embedded exe icon (never bob-systray.ico). FR #13958: tray resolver picks exe.
        $priExe = Resolve-BobiverseShortcutPriorityAgentExe -InstallRoot $InstallRoot
        $priIcoLoc = if (Test-Path -LiteralPath $priExe -PathType Leaf) { ($priExe + ',0') } else { $ico }
        Add-Spec 'Priority' $priExe '' (Split-Path -Parent $priExe) 'Agents > Priority (PriorityAgent.exe embedded icon)' $priIcoLoc
        $jeevesExe = Join-Path $InstallRoot 'vendor\jeeves\JeevesAgent.exe'
        $jeevesRoot = 'J:\'
        $jeevesIcoLoc = Resolve-BobiverseJeevesVendorIconLocation -InstallRoot $InstallRoot
        if (-not $jeevesIcoLoc) { $jeevesIcoLoc = $butlerIco }
        Add-Spec 'Jeeves' $jeevesExe "--root `"$jeevesRoot`"" $jeevesRoot 'Agents > Jeeves (same JeevesAgent.exe as the systray)' $jeevesIcoLoc
        $askExe = Join-Path $InstallRoot 'vendor\ask\AskAgent.exe'
        $askIcoLoc = Resolve-BobiverseAskVendorIconLocation -InstallRoot $InstallRoot
        if (-not $askIcoLoc) { $askIcoLoc = $ico }
        Add-Spec 'Ask' $askExe '' (Split-Path -Parent $askExe) 'Agents > Ask (AskAgent.exe embedded question-mark icon)' $askIcoLoc
        $hoursExe = Join-Path $InstallRoot 'vendor\hours\HoursAgent.exe'
        $hoursIcoLoc = Resolve-BobiverseHoursVendorIconLocation -InstallRoot $InstallRoot
        if (-not $hoursIcoLoc) { $hoursIcoLoc = $ico }
        Add-Spec 'Hours' $hoursExe '' (Split-Path -Parent $hoursExe) 'Agents > Hours (HoursAgent.exe embedded clock icon)' $hoursIcoLoc
    }
    if ($Product -eq 'jeeves') {
        $mon = Join-Path $scr 'Start-JeevesMonitor.ps1'
        # FR #8577: pass -BobInstallRoot so MSI / drive-root layouts never Join-Path an empty parent.
        $bobRoot = [string]$BobInstallRoot
        $aiParent = Split-Path -Parent $InstallRoot
        if (-not [string]::IsNullOrWhiteSpace($aiParent) -and $aiParent -ne $InstallRoot) {
            $sibBob = Join-Path $aiParent 'bob'
            if (Test-Path -LiteralPath (Join-Path $sibBob 'worker\bob-worker.exe')) {
                $bobRoot = $sibBob
            }
        }
        if (-not $bobRoot) {
            $sysDrive = if ($env:SystemDrive) { $env:SystemDrive } else { 'C:' }
            foreach ($cand in @((Join-Path $sysDrive 'ai\bob'), 'C:\ai\bob', 'D:\ai\bob')) {
                if (Test-Path -LiteralPath (Join-Path $cand 'worker\bob-worker.exe')) {
                    $bobRoot = $cand
                    break
                }
            }
        }
        $monArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$mon`" -InstallRoot `"$InstallRoot`""
        if ($bobRoot) {
            $monArgs = $monArgs + " -BobInstallRoot `"$bobRoot`""
        }
        $monIcoLoc = ''
        if ($bobRoot) {
            $monIcoLoc = Resolve-BobiverseJeevesVendorIconLocation -InstallRoot $bobRoot
        }
        if (-not $monIcoLoc) { $monIcoLoc = $ico }
        Add-Spec 'Start Jeeves Monitor' $ps $monArgs $InstallRoot 'Start a NEW Jeeves MONITORING agent (never resume; CWD = Jeeves install; runs monitor-start immediately)' $monIcoLoc
    }
    if ($NeedLogon) {
        Add-Spec "Complete bobiverse service logon ($Product)" $ps "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $scr 'Complete-BobiverseServiceLogon.ps1')`" -Product $Product -InstallRoot `"$InstallRoot`"" $scr "Set the $Product service ObjectName password (required once after MSI)" $ico
    }
    return $list.ToArray()
}

# t794u: the systray runs as the interactive user and must be able to stop/start ircBob (Exit stops it, Start Systray restarts
# it). Services default to read-only for interactive users, so the installer adds start/stop/pause/interrogate for IU to the SDDL.
# Pure: Sddl in, Sddl out (unchanged when IU already has the rights).
function Get-BobiverseServiceSddlWithUserControl {
    param([Parameter(Mandatory)][string]$Sddl)
    $need = @('RP', 'WP', 'DT', 'LO', 'LC', 'CR')   # start, stop, pause/continue, interrogate, query status, read control
    $m = [regex]::Match($Sddl, '\(A;;([A-Z]+);;;IU\)')
    if ($m.Success) {
        $have = @(); $r = $m.Groups[1].Value
        for ($i = 0; $i + 1 -lt $r.Length; $i += 2) { $have += $r.Substring($i, 2) }
        $all = @($have)
        foreach ($n in $need) { if ($all -notcontains $n) { $all += $n } }
        if ($all.Count -eq $have.Count) { return $Sddl }
        return $Sddl.Substring(0, $m.Index) + '(A;;' + ($all -join '') + ';;;IU)' + $Sddl.Substring($m.Index + $m.Length)
    }
    $ace = '(A;;' + ($need -join '') + ';;;IU)'
    $s = $Sddl.IndexOf('S:')
    if ($s -ge 0) { return $Sddl.Substring(0, $s) + $ace + $Sddl.Substring($s) }
    return $Sddl + $ace
}

# Needs an elevated caller (installer / hotpatch). Returns $true when the service now grants the interactive user start/stop.
function Grant-BobiverseServiceUserControl {
    param([Parameter(Mandatory)][string]$Name)
    try {
        if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { return $false }
        $sc = Join-Path $env:SystemRoot 'System32\sc.exe'
        $cur = (@(& $sc sdshow $Name 2>&1) | Where-Object { $_ -match '^D:' } | Select-Object -First 1)
        if (-not $cur) { return $false }
        $new = Get-BobiverseServiceSddlWithUserControl -Sddl ([string]$cur).Trim()
        if ($new -ceq ([string]$cur).Trim()) { return $true }
        $out = & $sc sdset $Name $new 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) { Write-Host ("WARN service ACL for {0}: {1}" -f $Name, ($out -replace '\s+', ' ').Trim()); return $false }
        Write-Host "INFO $Name : interactive users may start/stop the service (systray Exit / Start Systray)"
        return $true
    } catch {
        Write-Host ("WARN service ACL for {0}: {1}" -f $Name, $_.Exception.Message)
        return $false
    }
}

# Remove the scattered / duplicate Bobiverse Start Menu entries left by older installers. Returns removed paths.
function Remove-BobiverseStartMenuDuplicates {
    param([string[]]$ProgramsRoots = @(), [string]$KeepDir = '')
    if (-not $ProgramsRoots -or $ProgramsRoots.Count -eq 0) {
        $roots = New-Object System.Collections.Generic.List[string]
        $roots.Add((Get-BobiverseProgramsRoot))
        # t794u: profiles are not always on C: (MarchHare: D:\Users). Take every ProfileList entry, the current user's Programs folder
        # and C:\Users, de-duplicated.
        $profileDirs = New-Object System.Collections.Generic.List[string]
        try {
            foreach ($k in @(Get-ChildItem 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList' -ErrorAction SilentlyContinue)) {
                $pi = [string](Get-ItemProperty -LiteralPath $k.PSPath -Name ProfileImagePath -ErrorAction SilentlyContinue).ProfileImagePath
                if ($pi) { $profileDirs.Add([Environment]::ExpandEnvironmentVariables($pi)) }
            }
        } catch { }
        foreach ($u in @(Get-ChildItem 'C:\Users' -Directory -ErrorAction SilentlyContinue)) { $profileDirs.Add($u.FullName) }
        foreach ($pd in @($profileDirs | Select-Object -Unique)) {
            $p = Join-Path $pd 'AppData\Roaming\Microsoft\Windows\Start Menu\Programs'
            if ((Test-Path -LiteralPath $p) -and -not $roots.Contains($p)) { $roots.Add($p) }
        }
        try { $cu = [Environment]::GetFolderPath('Programs'); if ($cu -and (Test-Path -LiteralPath $cu) -and -not $roots.Contains($cu)) { $roots.Add($cu) } } catch { }
        $ProgramsRoots = $roots.ToArray()
    }
    $legacyTop = '^(Bob Systray.*|Bob Tray.*|Bobiverse Tray.*|Bobiverse.*|Bob Fleet.*|Restart ircBob|Restart ircJeeves|Restart Airc|Bob Services|Start Systray|Start Jeeves Monitor|Complete bobiverse service logon.*)\.lnk$'
    $legacyInKeep = '^(Bob Services|Bobiverse Tray|Bob Systray.*|Restart (ircBob|ircJeeves|Airc)|Jeeves command reference|Logs \(.+\)|Skill books \(.+\)|Agent guide \(.+\))\.lnk$'
    $removed = New-Object System.Collections.Generic.List[string]
    foreach ($root in $ProgramsRoots) {
        if (-not $root -or -not (Test-Path -LiteralPath $root)) { continue }
        # 1) top-level links (never inside Startup: that is the tray autostart)
        foreach ($f in @(Get-ChildItem -LiteralPath $root -File -Filter '*.lnk' -ErrorAction SilentlyContinue)) {
            if ($f.Name -match $legacyTop) {
                Remove-Item -LiteralPath $f.FullName -Force -ErrorAction SilentlyContinue
                $removed.Add($f.FullName)
            }
        }
        # 2) legacy folders: "Bob Systray", and a Bobiverse folder that is NOT the kept all-users one
        foreach ($d in @(Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue)) {
            $isKeep = $KeepDir -and ([IO.Path]::GetFullPath($d.FullName).TrimEnd('\') -ieq [IO.Path]::GetFullPath($KeepDir).TrimEnd('\'))
            if ($isKeep) {
                # t794u: the kept folder holds ONE entry; drop every older per-product / duplicate link inside it
                foreach ($f in @(Get-ChildItem -LiteralPath $d.FullName -File -Filter '*.lnk' -ErrorAction SilentlyContinue)) {
                    if ($f.Name -match $legacyInKeep) {
                        Remove-Item -LiteralPath $f.FullName -Force -ErrorAction SilentlyContinue
                        $removed.Add($f.FullName)
                    }
                }
                continue
            }
            if ($d.Name -match '^(Bob Systray.*|Bob Tray.*|Bobiverse)$') {
                foreach ($f in @(Get-ChildItem -LiteralPath $d.FullName -File -Filter '*.lnk' -ErrorAction SilentlyContinue)) {
                    Remove-Item -LiteralPath $f.FullName -Force -ErrorAction SilentlyContinue
                    $removed.Add($f.FullName)
                }
                if (-not @(Get-ChildItem -LiteralPath $d.FullName -Force -ErrorAction SilentlyContinue)) {
                    Remove-Item -LiteralPath $d.FullName -Force -ErrorAction SilentlyContinue
                    $removed.Add($d.FullName)
                }
            }
        }
    }
    foreach ($r in $removed) { Write-Host "INFO start-menu removed duplicate: $r" }
    return $removed.ToArray()
}

# Create/refresh this product's shortcuts in the single all-users "Bobiverse" folder and dedupe the rest.
function Install-BobiverseStartMenu {
    param(
        [Parameter(Mandatory)][ValidateSet('bob', 'jeeves', 'airc')][string]$Product,
        [Parameter(Mandatory)][string]$InstallRoot,
        [string]$MachineId = '',
        [switch]$NeedLogon,
        [switch]$IncludeTray,
        [string]$StartMenuDir = '',
        [string[]]$ProgramsRoots = @(),
        [string]$BobInstallRoot = ''
    )
    if (-not $StartMenuDir) { $StartMenuDir = Get-BobiverseStartMenuDir }
    $icon = Resolve-BobiverseTrayIcon -InstallRoot $InstallRoot
    if (-not $icon) { Write-Host 'WARN bob-systray.ico not found - shortcuts use default icons' }
    [void](Remove-BobiverseStartMenuDuplicates -ProgramsRoots $ProgramsRoots -KeepDir $StartMenuDir)
    New-Item -ItemType Directory -Force -Path $StartMenuDir | Out-Null
    $specs = @(Get-BobiverseShortcutSpec -Product $Product -InstallRoot $InstallRoot -MachineId $MachineId `
            -NeedLogon:$NeedLogon -IncludeTray:$IncludeTray -Icon $icon -BobInstallRoot $BobInstallRoot)
    $want = @{}
    foreach ($s in $specs) {
        $want[($s.Name + '.lnk').ToLowerInvariant()] = $true
        New-BobiverseShortcut -LinkPath (Join-Path $StartMenuDir ($s.Name + '.lnk')) -TargetPath $s.Target `
            -Arguments $s.Arguments -WorkingDirectory $s.WorkingDirectory -Description $s.Description -IconLocation $s.Icon
    }
    # A completed ObjectName logon no longer needs its helper link.
    if (-not $NeedLogon) {
        $stale = Join-Path $StartMenuDir "Complete bobiverse service logon ($Product).lnk"
        if (Test-Path -LiteralPath $stale) { Remove-Item -LiteralPath $stale -Force -ErrorAction SilentlyContinue }
    }
    return $specs
}

# ---------------------------------------------------------------------------------------------------------------
# Agent-start layer (t759u): AGENTS.md / CLAUDE.md / GROK.md / .cursor/rules/bobiverse-<p>.mdc + the product skill book
# live in the install root, so an agent started there has full service information. The MSI lays them; script installs
# (repo -> install root) and the self-updater use these helpers. Files only - never touches secrets or services.
# ---------------------------------------------------------------------------------------------------------------
function Get-BobiverseSkillNames {
    param([Parameter(Mandatory)][string]$SkillsRoot, [Parameter(Mandatory)][string]$Product)
    if (-not (Test-Path -LiteralPath $SkillsRoot)) { return @() }
    return @(Get-ChildItem -LiteralPath $SkillsRoot -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -eq "bobiverse-$Product" -or $_.Name -like "bobiverse-$Product-*" -or
                $_.Name -in @('bobiverse-fleet-ops', 'harvest', 'harvest-agent-skills') } |
            ForEach-Object { $_.Name })
}

function Assert-BobiversePlanCastIronSkillsVisionary {
    <#
      FR #3667: after Sync/Pack of plan\, CAST IRON examples must use
      -Repo SimonBarnett/skills-visionary (FR #3506 / #3510). Soft WARN only -
      do not hard-fail Sync when a stale dest still shows the bobiverse example;
      operators heal with Sync-BobiverseFromRepo / service ff. Does not re-land #3510 text.
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot
    )
    if (-not $InstallRoot) { return }
    $agentsPath = Join-Path $InstallRoot 'plan\AGENTS.md'
    if (-not (Test-Path -LiteralPath $agentsPath)) {
        Write-Host ("WARN FR #3667 plan AGENTS missing at {0} (run Sync-BobiverseAgentFolders / Sync-BobiverseFromRepo)" -f $agentsPath)
        return
    }
    $text = [IO.File]::ReadAllText($agentsPath)
    $idx = $text.IndexOf('CAST IRON RULE - HARVEST')
    if ($idx -lt 0) {
        Write-Host ("WARN FR #3667 plan AGENTS has no CAST IRON harvest block: {0}" -f $agentsPath)
        return
    }
    $blockLen = [Math]::Min(2500, $text.Length - $idx)
    $block = $text.Substring($idx, $blockLen)
    $goodReport = $block.Contains('Report-BobiverseIntakeIssue.ps1 -Repo SimonBarnett/skills-visionary')
    $goodHarvest = $block.Contains('Invoke-BobiverseHarvest.ps1 -Repo SimonBarnett/skills-visionary')
    $badReport = $block.Contains('Report-BobiverseIntakeIssue.ps1 -Repo SimonBarnett/bobiverse')
    $badHarvest = $block.Contains('Invoke-BobiverseHarvest.ps1 -Repo SimonBarnett/bobiverse')
    if ($goodReport -and $goodHarvest -and -not $badReport -and -not $badHarvest) {
        Write-Host ("INFO FR #3667 plan CAST IRON skills-visionary ok: {0}" -f $agentsPath)
        return
    }
    Write-Host ("WARN FR #3667 plan CAST IRON stale (want skills-visionary Report/Harvest examples; not bobiverse). Heal: Sync-BobiverseFromRepo / Sync-BobiverseAgentFolders / MSI past #3510. path={0}" -f $agentsPath)
}


# FR #11433: canonical Agents > vendored product exe > upstream GitHub release (add a row for each new Agents item).
function Get-BobiverseBobTrayAgentsVendorTable {
    return @(
        [pscustomobject]@{
            Id           = 'plan'
            MenuLabel    = 'Plan'
            VendorRel    = 'vendor\plan\PlanAgent.exe'
            UpstreamRepo = 'SimonBarnett/skills-visionary'
            ReleaseAsset = 'PlanAgent.exe'
            ManifestRel  = 'plan\PlanAgent.MANIFEST.json'
            EnvReleaseTag = 'BOB_PLAN_AGENT_RELEASE_TAG'
            CsStartFn    = 'StartPlanExe'
            WatchStartFn = 'Start-BobTrayPlanExe'
        }
        [pscustomobject]@{
            Id           = 'priority'
            MenuLabel    = 'Priority'
            VendorRel    = 'vendor\priority\PriorityAgent.exe'
            UpstreamRepo = 'SimonBarnett/priority-mcp'
            ReleaseAsset = 'PriorityAgent.exe'
            ManifestRel  = 'priority\PriorityAgent.MANIFEST.json'
            EnvReleaseTag = 'BOB_PRIORITY_AGENT_RELEASE_TAG'
            CsStartFn    = 'StartPriorityExe'
            WatchStartFn = 'Start-BobTrayPriorityExe'
            # FR #13958 / FR #13962: tray + Start Menu resolve newest PriorityAgent; vendor path stays staged + fallback.
            CsLaunchAlt    = 'Common.ResolvePriorityAgentExe'
            WatchLaunchAlt = 'Get-BobTrayPriorityAgentExePath'
            ShortcutAlt    = 'Resolve-BobiverseShortcutPriorityAgentExe'
        }
        [pscustomobject]@{
            Id           = 'jeeves'
            MenuLabel    = 'Jeeves'
            VendorRel    = 'vendor\jeeves\JeevesAgent.exe'
            UpstreamRepo = 'SimonBarnett/jeeves-mcp'
            ReleaseAsset = 'JeevesAgent.exe'
            ManifestRel  = 'jeeves\JeevesAgent.MANIFEST.json'
            EnvReleaseTag = 'BOB_JEEVES_AGENT_RELEASE_TAG'
            CsStartFn    = 'StartJeevesExe'
            WatchStartFn = 'Start-BobTrayJeevesExe'
        }
        [pscustomobject]@{
            Id           = 'ask'
            MenuLabel    = 'Ask'
            VendorRel    = 'vendor\ask\AskAgent.exe'
            UpstreamRepo = 'SimonBarnett/ask-mcp'
            ReleaseAsset = 'AskAgent.exe'
            ManifestRel  = 'ask\AskAgent.MANIFEST.json'
            EnvReleaseTag = 'BOB_ASK_AGENT_RELEASE_TAG'
            CsStartFn    = 'StartAskExe'
            WatchStartFn = 'Start-BobTrayAskExe'
        }
        [pscustomobject]@{
            Id           = 'hours'
            MenuLabel    = 'Hours'
            VendorRel    = 'vendor\hours\HoursAgent.exe'
            UpstreamRepo = 'SimonBarnett/hours-mcp'
            ReleaseAsset = 'HoursAgent.exe'
            ManifestRel  = 'hours\HoursAgent.MANIFEST.json'
            EnvReleaseTag = 'BOB_HOURS_AGENT_RELEASE_TAG'
            CsStartFn    = 'StartHoursExe'
            WatchStartFn = 'Start-BobTrayHoursExe'
        }
    )
}

function Assert-BobiverseJeevesAgentReleaseTagFr12027 {
    <#
      FR #12027: MSI pack must vendor jeeves-mcp JeevesAgent >= v1.0.1 (bob-mcp.ntsa.uk URL,
      soft-fail bob MCP doctor; v1.0.0 FATAL on bob.ntsa.uk/mcp 502).
    #>
    param(
        [Parameter(Mandatory)][string]$Tag
    )
    $tagNorm = ([string]$Tag).Trim()
    if (-not $tagNorm) { throw 'FR #12027: empty jeeves-mcp release tag' }
    if ($tagNorm -eq 'local' -or $tagNorm -eq 'skip-test' -or $tagNorm -eq 'local-skip') { return }
    $min = 'v1.0.1'
    if ((Compare-BobiverseVersion -Left $tagNorm -Right $min) -lt 0) {
        throw ("FR #12027: jeeves-mcp release tag '{0}' is older than {1} (need bob-mcp.ntsa.uk + non-fatal bob doctor)" -f $tagNorm, $min)
    }
}

function Get-BobiverseJeevesAgentInstalledReleaseTag {
    <#
      FR #12270: read jeeves-mcp release tag from vendor\jeeves or jeeves\ MANIFEST (if present).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot
    )
    foreach ($rel in @('vendor\jeeves\JeevesAgent.MANIFEST.json', 'jeeves\JeevesAgent.MANIFEST.json')) {
        $path = Join-Path $InstallRoot $rel
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
        try {
            $raw = [IO.File]::ReadAllText($path)
            if (-not $raw.Trim()) { continue }
            $doc = $raw | ConvertFrom-Json
            $tag = ([string]$doc.tag).Trim()
            if ($tag) { return $tag }
        } catch { }
    }
    return ''
}

function Update-BobiverseJeevesAgentVendorIfStaleFr12270 {
    <#
      FR #12270: fleet installs can keep MSI-staged vendor\jeeves\JeevesAgent.exe at v1.0.0 after
      FR #12027 pack gate. When the on-disk manifest tag is older than v1.0.1 (or missing), download
      jeeves-mcp JeevesAgent.exe via Save-BobiverseGhReleaseVerifiedExe, write MANIFEST, and mirror
      into vendor\ via Copy-BobTrayVendorExes. Failures log WARN only so Sync can continue offline.
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [switch]$WhatIf
    )
    $InstallRoot = [string](Resolve-Path -LiteralPath $InstallRoot).Path
    $min = 'v1.0.1'
    $vendorExe = Join-Path $InstallRoot 'vendor\jeeves\JeevesAgent.exe'
    $tag = Get-BobiverseJeevesAgentInstalledReleaseTag -InstallRoot $InstallRoot
    $stale = $false
    if (-not (Test-Path -LiteralPath $vendorExe -PathType Leaf)) {
        $stale = $true
    } elseif (-not $tag) {
        $stale = $true
    } elseif ((Compare-BobiverseVersion -Left $tag -Right $min) -lt 0) {
        $stale = $true
    }
    if (-not $stale) {
        Write-Host ("INFO FR #12270 jeeves-agent vendor ok tag={0}" -f $tag)
        return $false
    }
    $tagDisp = if ($tag) { $tag } else { 'missing' }
    if ($WhatIf) {
        Write-Host ("INFO FR #12270 jeeves-agent vendor stale tag={0} refresh=needed" -f $tagDisp)
        return $true
    }
    $helpers = Join-Path $PSScriptRoot 'Bobiverse-FetchHelpers.ps1'
    if (-not (Test-Path -LiteralPath $helpers -PathType Leaf)) {
        Write-Host 'WARN FR #12270 jeeves-agent vendor refresh skipped: FetchHelpers missing'
        return $false
    }
    . $helpers
    $jeevesExe = Join-Path $InstallRoot 'jeeves\JeevesAgent.exe'
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $jeevesExe) | Out-Null
    $cache = Join-Path $InstallRoot 'home\vendor-cache\jeeves-mcp'
    $dlTag = ([string]$env:BOB_JEEVES_AGENT_RELEASE_TAG).Trim()
    try {
        $vendor = Save-BobiverseGhReleaseVerifiedExe `
            -Repo 'SimonBarnett/jeeves-mcp' `
            -AssetName 'JeevesAgent.exe' `
            -Destination $jeevesExe `
            -Tag $dlTag `
            -CacheDir $cache `
            -TimeoutSec 900
        Assert-BobiverseJeevesAgentReleaseTagFr12027 -Tag ([string]$vendor.tag)
    } catch {
        Write-Host ("WARN FR #12270 jeeves-agent vendor refresh failed: {0}" -f $_.Exception.Message)
        return $false
    }
    $jeevesMan = Join-Path $InstallRoot 'jeeves\JeevesAgent.MANIFEST.json'
    $null = Write-BobiverseVendoredExeManifest -Path $jeevesMan -Info $vendor -Fr '12270' -Bob ''
    try {
        $null = Copy-BobTrayVendorExes -Root $InstallRoot
    } catch {
        Write-Host ("WARN FR #12270 jeeves-agent vendor mirror failed: {0}" -f $_.Exception.Message)
        return $false
    }
    Write-Host ("INFO FR #12270 refreshed jeeves-agent vendor tag={0}" -f $vendor.tag)
    return $true
}

function Get-BobiverseBobTrayAgentsMenuLabelsFromSources {
    param(
        [Parameter(Mandatory)][string]$BobTrayCsText,
        [Parameter(Mandatory)][string]$WatchTrayPsText
    )
    $labels = New-Object System.Collections.Generic.List[string]
    $iCs = $BobTrayCsText.IndexOf('ToolStripMenuItem miAgents')
    $jCs = -1
    if ($iCs -ge 0) {
        $jCs = $BobTrayCsText.IndexOf('ToolStripMenuItem miWorkers', $iCs)
        # Workers submenu was removed. The Agents dropdown ends when it is added to the menu.
        if ($jCs -lt 0) { $jCs = $BobTrayCsText.IndexOf('menu.Items.Add(miAgents)', $iCs) }
    }
    if ($iCs -ge 0 -and $jCs -gt $iCs) {
        $block = $BobTrayCsText.Substring($iCs, $jCs - $iCs)
        foreach ($m in [regex]::Matches($block, 'MenuItems\.Add\("([^"]+)"\)')) {
            $lab = $m.Groups[1].Value
            if ($lab -ne 'Agents') { [void]$labels.Add($lab) }
        }
    }
    $iPs = $WatchTrayPsText.IndexOf('$miAgents = New-Object')
    $jPs = -1
    if ($iPs -ge 0) {
        $jPs = $WatchTrayPsText.IndexOf('$miWorkers = New-Object', $iPs)
        if ($jPs -lt 0) { $jPs = $WatchTrayPsText.IndexOf('$miExitMenu = New-Object', $iPs) }
    }
    if ($iPs -ge 0 -and $jPs -gt $iPs) {
        $blockPs = $WatchTrayPsText.Substring($iPs, $jPs - $iPs)
        # FR #11467: parent miAgents line uses ToolStripMenuItem('Agents') - same regex as children.
        foreach ($m in [regex]::Matches($blockPs, "ToolStripMenuItem\('([^']+)'\)")) {
            $lab = $m.Groups[1].Value
            if ($lab -ne 'Agents') { [void]$labels.Add($lab) }
        }
    }
    return @($labels | Select-Object -Unique)
}

function Assert-BobiverseBobTrayAgentsVendorGate {
    <#
      FR #11433: Agents submenu, staged vendor\ exes, and Get-BobiverseShortcutSpec must match
      Get-BobiverseBobTrayAgentsVendorTable. FR #13962: Priority may resolve newest exe when vendor\ fallback stays pinned.
      Release MSI path refuses non-release manifest tags.
    #>
    param(
        [Parameter(Mandatory)][string]$RepoRoot,
        [string]$Stage = '',
        [switch]$AllowTestManifestTags,
        [switch]$RequireReleaseManifest
    )
    $table = @(Get-BobiverseBobTrayAgentsVendorTable)
    if ($table.Count -lt 1) { throw 'FR #11433: Agents vendor table is empty' }
    $trayCsPath = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'bob\tray\dialogs\BobTray.cs'
    $watchPath = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'bob\tray\tools\Watch-BobTray.ps1'
    $commonPath = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'common\scripts\Bobiverse-Common.ps1'
    $cs = [IO.File]::ReadAllText($trayCsPath)
    $watch = [IO.File]::ReadAllText($watchPath)
    $common = [IO.File]::ReadAllText($commonPath)
    $menuLabels = @(Get-BobiverseBobTrayAgentsMenuLabelsFromSources -BobTrayCsText $cs -WatchTrayPsText $watch)
    $expected = @($table | ForEach-Object { $_.MenuLabel })
    $missingMenu = @($expected | Where-Object { $menuLabels -notcontains $_ })
    $extraMenu = @($menuLabels | Where-Object { $expected -notcontains $_ })
    if ($missingMenu.Count -gt 0) {
        throw ("FR #11433: Agents menu missing label(s): {0} (have {1})" -f ($missingMenu -join ', '), ($menuLabels -join ', '))
    }
    if ($extraMenu.Count -gt 0) {
        throw ("FR #11433: Agents menu item(s) without vendor table row: {0}" -f ($extraMenu -join ', '))
    }
    foreach ($row in $table) {
        $vEsc = [regex]::Escape($row.VendorRel)
        $fn = $row.CsStartFn
        if ($cs -notmatch [regex]::Escape($fn)) {
            throw ("FR #11433: BobTray.cs missing {0} for Agents > {1}" -f $fn, $row.MenuLabel)
        }
        $fnBody = if ($cs -match "(?s)void $fn\(\)\s*\{(.*?)\n\s*void ") { $Matches[1] } elseif ($cs -match "(?s)void $fn\(\)\s*\{(.*)\z") { $Matches[1] } else { '' }
        $fnVendorOk = $fnBody -match $vEsc
        if (-not $fnVendorOk) {
            $qParts = @(($row.VendorRel -split '\\') | ForEach-Object { [regex]::Escape('"' + $_ + '"') })
            if ($qParts.Count -gt 0) { $fnVendorOk = $fnBody -match ($qParts -join '.*') }
        }
        if (-not $fnVendorOk) {
            $csSlash = $row.VendorRel.Replace('\', '\\')
            $fnVendorOk = $fnBody -match [regex]::Escape($csSlash)
        }
        if (-not $fnVendorOk -and $row.CsLaunchAlt) {
            $fnVendorOk = $fnBody -match [regex]::Escape([string]$row.CsLaunchAlt)
        }
        if (-not $fnVendorOk) {
            throw ("FR #11433: {0} must launch {1}" -f $fn, $row.VendorRel)
        }
        $wFn = $row.WatchStartFn
        if ($watch -notmatch [regex]::Escape($wFn)) {
            throw ("FR #11433: Watch-BobTray.ps1 missing {0} for Agents > {1}" -f $wFn, $row.MenuLabel)
        }
        $wBody = if ($watch -match "(?s)function $wFn \{(.*?)\nfunction ") { $Matches[1] } else { '' }
        $watchVendorOk = $wBody -match $vEsc
        if (-not $watchVendorOk) {
            $wqParts = @(($row.VendorRel -split '\\') | ForEach-Object { [regex]::Escape([char]39 + $_ + [char]39) })
            if ($wqParts.Count -gt 0) { $watchVendorOk = $wBody -match ($wqParts -join '.*') }
        }
        if (-not $watchVendorOk -and $row.WatchLaunchAlt) {
            $watchVendorOk = $wBody -match [regex]::Escape([string]$row.WatchLaunchAlt)
        }
        if (-not $watchVendorOk) {
            throw ("FR #11433: {0} must launch {1}" -f $wFn, $row.VendorRel)
        }
        if (-not ($common -match "Add-Spec '$([regex]::Escape($row.MenuLabel))'")) {
            throw ("FR #11433: Get-BobiverseShortcutSpec missing Start Menu Agents link for {0}" -f $row.MenuLabel)
        }
        $specOk = $common -match [regex]::Escape($row.VendorRel)
        if (-not $specOk) {
            $sq = @(($row.VendorRel -split '\\') | ForEach-Object { [regex]::Escape([char]39 + $_ + [char]39) })
            if ($sq.Count -gt 0) { $specOk = $common -match ("Join-Path `$InstallRoot " + ($sq -join '.*')) }
        }
        if (-not $specOk -and $row.ShortcutAlt) {
            $specOk = $common -match [regex]::Escape([string]$row.ShortcutAlt)
            if ($specOk) {
                $specOk = $common -match [regex]::Escape($row.VendorRel)
            }
        }
        if (-not $specOk) {
            throw ("FR #11433: Start Menu shortcut for {0} must target {1}" -f $row.MenuLabel, $row.VendorRel)
        }
        if ($Stage) {
            $vendorPath = Join-Path $Stage $row.VendorRel
            if (-not (Test-Path -LiteralPath $vendorPath -PathType Leaf)) {
                throw ("FR #11433: bob MSI stage missing {0} (Agents > {1})" -f $row.VendorRel, $row.MenuLabel)
            }
            if ($RequireReleaseManifest -or -not $AllowTestManifestTags) {
                $manPath = Join-Path $Stage $row.ManifestRel
                if (-not (Test-Path -LiteralPath $manPath -PathType Leaf)) {
                    throw ("FR #11433: stage missing manifest {0}" -f $row.ManifestRel)
                }
                try {
                    $man = Get-Content -LiteralPath $manPath -Raw -Encoding UTF8 | ConvertFrom-Json
                    $tag = [string]$man.tag
                    $repo = [string]$man.repo
                    if ($tag -in @('skip-test', 'ci-missing-release', 'local-skip', 'local')) {
                        if (-not $AllowTestManifestTags) {
                            throw ("FR #11433: refuse non-release {0} (tag={1})" -f $row.ReleaseAsset, $tag)
                        }
                    } elseif ($repo -and $repo -ne $row.UpstreamRepo) {
                        throw ("FR #11433: {0} manifest repo={1} expected {2}" -f $row.ReleaseAsset, $repo, $row.UpstreamRepo)
                    }
                } catch {
                    if ($_.Exception.Message -match 'FR #11433:') { throw }
                    throw ("FR #11433: invalid manifest {0}: {1}" -f $row.ManifestRel, $_.Exception.Message)
                }
            }
        }
    }
    return @{ ok = $true; rows = $table.Count; menu = ($menuLabels -join ',') }
}

function Copy-BobTrayVendorExes {
    <#
    .SYNOPSIS
      FR #9468 / #9598 / #9689: mirror Plan/Priority/Jeeves MSI payloads into tray vendor\ paths.
    .DESCRIPTION
      TipForm Agents > Plan starts vendor\plan\PlanAgent.exe (FR #9605 / #9641); Priority starts
      vendor\priority\PriorityAgent.exe; Jeeves starts vendor\jeeves\JeevesAgent.exe (FR #9689);
      Ask starts vendor\ask\AskAgent.exe (FR #14538).
      Pack stages plan\PlanAgent.exe, priority\PriorityAgent.exe, jeeves\JeevesAgent.exe, and ask\AskAgent.exe
      (FR #9354 / #9689). This helper mirrors those into vendor\ (PlanAgent.exe only - never bob-plan.exe;
      FR #9598) plus MANIFEST/sha256 sidecars documenting skills-visionary plan-* / priority-mcp
      launcher-* / jeeves-mcp launcher-* tags. -Require throws when sources are missing (pack/MSI).
      FR #9641: never stage bob-worker.exe bytes as PlanAgent.exe (hash must differ when both exist).
    #>
    param(
        [Parameter(Mandatory)][string]$Root,
        [switch]$Require
    )
    $Root = [string](Resolve-Path -LiteralPath $Root).Path
    $planSrc = Join-Path $Root 'plan\PlanAgent.exe'
    $priSrc = Join-Path $Root 'priority\PriorityAgent.exe'
    $jeevesSrc = Join-Path $Root 'jeeves\JeevesAgent.exe'
    $askSrc = Join-Path $Root 'ask\AskAgent.exe'
    $hoursSrc = Join-Path $Root 'hours\HoursAgent.exe'
    $vendorPlan = Join-Path $Root 'vendor\plan'
    $vendorPri = Join-Path $Root 'vendor\priority'
    $vendorJeeves = Join-Path $Root 'vendor\jeeves'
    $vendorAsk = Join-Path $Root 'vendor\ask'
    $vendorHours = Join-Path $Root 'vendor\hours'
    $missing = New-Object System.Collections.Generic.List[string]

    # Self-contained sha (Sync loads Common only; Pack also has FetchHelpers Get-BobiverseFileSha256).
    $shaOf = {
        param([string]$Path)
        if (Get-Command Get-BobiverseFileSha256 -ErrorAction SilentlyContinue) {
            return [string](Get-BobiverseFileSha256 -Path $Path)
        }
        return ([string](Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash).ToLowerInvariant()
    }

    if (Test-Path -LiteralPath $planSrc -PathType Leaf) {
        New-Item -ItemType Directory -Force -Path $vendorPlan | Out-Null
        # FR #9598: single PlanAgent.exe only - do not stage legacy bob-plan.exe duplicate.
        Copy-Item -LiteralPath $planSrc -Destination (Join-Path $vendorPlan 'PlanAgent.exe') -Force
        $planMan = Join-Path $Root 'plan\PlanAgent.MANIFEST.json'
        if (Test-Path -LiteralPath $planMan -PathType Leaf) {
            Copy-Item -LiteralPath $planMan -Destination (Join-Path $vendorPlan 'PlanAgent.MANIFEST.json') -Force
        }
        $sha = & $shaOf (Join-Path $vendorPlan 'PlanAgent.exe')
        [IO.File]::WriteAllText(
            (Join-Path $vendorPlan 'PlanAgent.exe.sha256'),
            ($sha + '  PlanAgent.exe' + [Environment]::NewLine),
            (New-Object System.Text.UTF8Encoding $false)
        )
        # Drop leftover bob-plan twin from older packs/hotpatches when Sync re-mirrors.
        foreach ($stale in @(
            (Join-Path $vendorPlan 'bob-plan.exe'),
            (Join-Path $vendorPlan 'bob-plan.exe.sha256'),
            (Join-Path $vendorPlan 'bob-plan.MANIFEST.json')
        )) {
            if (Test-Path -LiteralPath $stale -PathType Leaf) {
                Remove-Item -LiteralPath $stale -Force -ErrorAction SilentlyContinue
            }
        }
        Write-Host ('INFO FR #9468/#9598 staged vendor\plan\PlanAgent.exe sha256={0}' -f $sha)
    } else {
        [void]$missing.Add('plan\PlanAgent.exe')
    }

    if (Test-Path -LiteralPath $priSrc -PathType Leaf) {
        New-Item -ItemType Directory -Force -Path $vendorPri | Out-Null
        Copy-Item -LiteralPath $priSrc -Destination (Join-Path $vendorPri 'PriorityAgent.exe') -Force
        $priMan = Join-Path $Root 'priority\PriorityAgent.MANIFEST.json'
        if (Test-Path -LiteralPath $priMan -PathType Leaf) {
            Copy-Item -LiteralPath $priMan -Destination (Join-Path $vendorPri 'PriorityAgent.MANIFEST.json') -Force
        }
        $sha = & $shaOf (Join-Path $vendorPri 'PriorityAgent.exe')
        [IO.File]::WriteAllText(
            (Join-Path $vendorPri 'PriorityAgent.exe.sha256'),
            ($sha + '  PriorityAgent.exe' + [Environment]::NewLine),
            (New-Object System.Text.UTF8Encoding $false)
        )
        Write-Host ('INFO FR #9468 staged vendor\priority\PriorityAgent.exe sha256={0}' -f $sha)
    } else {
        [void]$missing.Add('priority\PriorityAgent.exe')
    }

    if (Test-Path -LiteralPath $jeevesSrc -PathType Leaf) {
        New-Item -ItemType Directory -Force -Path $vendorJeeves | Out-Null
        Copy-Item -LiteralPath $jeevesSrc -Destination (Join-Path $vendorJeeves 'JeevesAgent.exe') -Force
        $jeevesMan = Join-Path $Root 'jeeves\JeevesAgent.MANIFEST.json'
        if (Test-Path -LiteralPath $jeevesMan -PathType Leaf) {
            Copy-Item -LiteralPath $jeevesMan -Destination (Join-Path $vendorJeeves 'JeevesAgent.MANIFEST.json') -Force
        }
        $sha = & $shaOf (Join-Path $vendorJeeves 'JeevesAgent.exe')
        [IO.File]::WriteAllText(
            (Join-Path $vendorJeeves 'JeevesAgent.exe.sha256'),
            ($sha + '  JeevesAgent.exe' + [Environment]::NewLine),
            (New-Object System.Text.UTF8Encoding $false)
        )
        Write-Host ('INFO FR #9689 staged vendor\jeeves\JeevesAgent.exe sha256={0}' -f $sha)
    } else {
        [void]$missing.Add('jeeves\JeevesAgent.exe')
    }

    if (Test-Path -LiteralPath $askSrc -PathType Leaf) {
        New-Item -ItemType Directory -Force -Path $vendorAsk | Out-Null
        Copy-Item -LiteralPath $askSrc -Destination (Join-Path $vendorAsk 'AskAgent.exe') -Force
        $askMan = Join-Path $Root 'ask\AskAgent.MANIFEST.json'
        if (Test-Path -LiteralPath $askMan -PathType Leaf) {
            Copy-Item -LiteralPath $askMan -Destination (Join-Path $vendorAsk 'AskAgent.MANIFEST.json') -Force
        }
        $sha = & $shaOf (Join-Path $vendorAsk 'AskAgent.exe')
        [IO.File]::WriteAllText(
            (Join-Path $vendorAsk 'AskAgent.exe.sha256'),
            ($sha + '  AskAgent.exe' + [Environment]::NewLine),
            (New-Object System.Text.UTF8Encoding $false)
        )
        Write-Host ('INFO FR #14538 staged vendor\ask\AskAgent.exe sha256={0}' -f $sha)
    } else {
        [void]$missing.Add('ask\AskAgent.exe')
    }

    if (Test-Path -LiteralPath $hoursSrc -PathType Leaf) {
        New-Item -ItemType Directory -Force -Path $vendorHours | Out-Null
        Copy-Item -LiteralPath $hoursSrc -Destination (Join-Path $vendorHours 'HoursAgent.exe') -Force
        $hoursMan = Join-Path $Root 'hours\HoursAgent.MANIFEST.json'
        if (Test-Path -LiteralPath $hoursMan -PathType Leaf) {
            Copy-Item -LiteralPath $hoursMan -Destination (Join-Path $vendorHours 'HoursAgent.MANIFEST.json') -Force
        }
        $sha = & $shaOf (Join-Path $vendorHours 'HoursAgent.exe')
        [IO.File]::WriteAllText(
            (Join-Path $vendorHours 'HoursAgent.exe.sha256'),
            ($sha + '  HoursAgent.exe' + [Environment]::NewLine),
            (New-Object System.Text.UTF8Encoding $false)
        )
        Write-Host ('INFO FR #14415 staged vendor\hours\HoursAgent.exe sha256={0}' -f $sha)
    } else {
        [void]$missing.Add('hours\HoursAgent.exe')
    }

    if ($missing.Count -gt 0) {
        $msg = 'FR #9468/#9689/#14538/#14415 vendor tray exes missing sources: ' + ($missing -join ', ')
        if ($Require) { throw $msg }
        Write-Host ('WARN ' + $msg)
        return @{ ok = $false; missing = @($missing) }
    }
    # FR #9641: PlanAgent must not be a renamed bob-worker (Agents > Plan must not open a Workers seat).
    # FR #9843: capture Hashtable return (do not pollute Copy-BobTrayVendorExes callers).
    $null = Assert-BobiversePlanAgentNotBobWorker -Root $Root -Require:$Require
    return @{ ok = $true; missing = @() }
}

function Get-BobiverseSparseCheckoutPaths {
    param([Parameter(Mandatory)][string]$Product)
    return @("/$Product/", '/common/', '/agentBase/')
}

function Get-BobiverseAgentBaseRuntimeFileNames {
    return @(
        'agentBase.dll',
        'agentBase-cli.exe',
        'agentBase-cli.dll',
        'agentBase-cli.deps.json',
        'agentBase-cli.runtimeconfig.json'
    )
}

function Get-BobiverseAgentBaseBesideAgentRelativeDirs {
    return @(
        'worker',
        'plan',
        'priority',
        'jeeves',
        'ask',
        'vendor\plan',
        'vendor\priority',
        'vendor\jeeves',
        'vendor\ask'
    )
}

function Get-BobiverseAgentExeNameForAgentBaseDir {
    param([Parameter(Mandatory)][string]$RelativeDir)
    switch -Regex ($RelativeDir.Replace('/', '\')) {
        '^worker$' { return 'bob-worker.exe' }
        '^plan$' { return 'PlanAgent.exe' }
        '^priority$' { return 'PriorityAgent.exe' }
        '^jeeves$' { return 'JeevesAgent.exe' }
        '^ask$' { return 'AskAgent.exe' }
        '^vendor\\plan$' { return 'PlanAgent.exe' }
        '^vendor\\priority$' { return 'PriorityAgent.exe' }
        '^vendor\\jeeves$' { return 'JeevesAgent.exe' }
        '^vendor\\ask$' { return 'AskAgent.exe' }
        default { return '' }
    }
}

function Ensure-BobiverseSparseIncludesAgentBase {
    param(
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][string]$Git,
        [Parameter(Mandatory)][string[]]$GitPrefix
    )
    $sparseList = Join-Path $InstallRoot '.git\info\sparse-checkout'
    if (-not (Test-Path -LiteralPath $sparseList)) { return @{ ok = $true; added = $false } }
    try {
        $cur = [IO.File]::ReadAllText($sparseList)
    } catch {
        return @{ ok = $false; added = $false; reason = 'read-sparse-failed' }
    }
    if ($cur -match '(?m)^/agentBase/$') { return @{ ok = $true; added = $false } }
    $r = Invoke-BobiverseGit -Git $Git -GitArgs ($GitPrefix + @('sparse-checkout', 'add', '/agentBase/')) -TimeoutSec 30
    if ($r.Code -ne 0) {
        return @{ ok = $false; added = $false; reason = ('sparse-add-exit-' + $r.Code) }
    }
    return @{ ok = $true; added = $true }
}

function Copy-BobiverseAgentBaseRuntimeFromPublish {
    param(
        [Parameter(Mandatory)][string]$PublishDir,
        [Parameter(Mandatory)][string]$DestDir
    )
    New-Item -ItemType Directory -Force -Path $DestDir | Out-Null
    foreach ($name in @(Get-BobiverseAgentBaseRuntimeFileNames)) {
        $src = Join-Path $PublishDir $name
        if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { throw "FR #14278: publish missing $name" }
        Copy-Item -LiteralPath $src -Destination (Join-Path $DestDir $name) -Force
    }
}

function Copy-BobiverseAgentBaseBesideAgents {
    <#
    .SYNOPSIS
      FR #14278: copy agentBase.dll + agentBase-cli beside every packaged fleet agent exe (and vendor copies).
    #>
    param(
        [Parameter(Mandatory)][string]$Root,
        [Parameter(Mandatory)][string]$PublishDir,
        [switch]$Require
    )
    $Root = [string](Resolve-Path -LiteralPath $Root).Path
    $placed = New-Object System.Collections.Generic.List[string]
    $missing = New-Object System.Collections.Generic.List[string]
    foreach ($rel in @(Get-BobiverseAgentBaseBesideAgentRelativeDirs)) {
        $agentDir = Join-Path $Root $rel
        $agentName = Get-BobiverseAgentExeNameForAgentBaseDir -RelativeDir $rel
        if (-not $agentName) { continue }
        $agentExe = Join-Path $agentDir $agentName
        if (-not (Test-Path -LiteralPath $agentExe -PathType Leaf)) { continue }
        try {
            Copy-BobiverseAgentBaseRuntimeFromPublish -PublishDir $PublishDir -DestDir $agentDir
            [void]$placed.Add($rel)
        } catch {
            [void]$missing.Add("$rel agentBase runtime")
        }
    }
    $top = Join-Path $Root 'agentBase'
    Copy-BobiverseAgentBaseRuntimeFromPublish -PublishDir $PublishDir -DestDir $top
    [void]$placed.Add('agentBase')
    if ($placed.Count -lt 1) {
        $msg = 'FR #14278: no agent directories received agentBase runtime'
        if ($Require) { throw $msg }
        Write-Host ('WARN ' + $msg)
        return @{ ok = $false; placed = @($placed); missing = @($missing) }
    }
    if ($missing.Count -gt 0) {
        $msg = 'FR #14278 agentBase copy gaps: ' + ($missing -join ', ')
        if ($Require) { throw $msg }
        Write-Host ('WARN ' + $msg)
        return @{ ok = $false; placed = @($placed); missing = @($missing) }
    }
    Write-Host ('INFO FR #14278 agentBase runtime beside agents: ' + ($placed -join ', '))
    return @{ ok = $true; placed = @($placed); missing = @() }
}

function Assert-BobiverseAgentBaseBesideAgents {
    param(
        [Parameter(Mandatory)][string]$Root,
        [switch]$Require
    )
    $Root = [string](Resolve-Path -LiteralPath $Root).Path
    $gaps = New-Object System.Collections.Generic.List[string]
    foreach ($rel in @(Get-BobiverseAgentBaseBesideAgentRelativeDirs)) {
        $agentDir = Join-Path $Root $rel
        $agentName = Get-BobiverseAgentExeNameForAgentBaseDir -RelativeDir $rel
        if (-not $agentName) { continue }
        $agentExe = Join-Path $agentDir $agentName
        if (-not (Test-Path -LiteralPath $agentExe -PathType Leaf)) { continue }
        foreach ($name in @(Get-BobiverseAgentBaseRuntimeFileNames)) {
            $p = Join-Path $agentDir $name
            if (-not (Test-Path -LiteralPath $p -PathType Leaf)) {
                [void]$gaps.Add("$rel\$name")
            }
        }
    }
    foreach ($name in @(Get-BobiverseAgentBaseRuntimeFileNames)) {
        $p = Join-Path $Root (Join-Path 'agentBase' $name)
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { [void]$gaps.Add("agentBase\$name") }
    }
    if ($gaps.Count -gt 0) {
        $msg = 'FR #14278 agentBase install set missing: ' + ($gaps -join ', ')
        if ($Require) { throw $msg }
        Write-Host ('WARN ' + $msg)
        return @{ ok = $false; missing = @($gaps) }
    }
    return @{ ok = $true; missing = @() }
}

function Install-BobiverseAgentBaseBesideAgents {
    param(
        [Parameter(Mandatory)][string]$Root,
        [Parameter(Mandatory)][string]$RepoRoot,
        [Parameter(Mandatory)][string]$BuildOutDir,
        [switch]$Require,
        [switch]$Stub
    )
    $buildScript = Get-BobiverseRepoPath -Root $RepoRoot -Rel 'scripts\Build-AgentBase.ps1'
    if (-not (Test-Path -LiteralPath $buildScript)) { throw "FR #14278: missing Build-AgentBase.ps1" }
    $null = & $buildScript -RepoRoot $RepoRoot -OutDir $BuildOutDir -Stub:$Stub
    $pub = $BuildOutDir
    if (-not (Test-Path -LiteralPath $pub)) { throw 'FR #14278: Build-AgentBase publish dir missing' }
    return Copy-BobiverseAgentBaseBesideAgents -Root $Root -PublishDir $pub -Require:$Require
}

function Assert-BobiversePlanAgentNotBobWorker {
    <#
    .SYNOPSIS
      FR #9641: fail-closed when PlanAgent.exe bytes match worker\bob-worker.exe.
    .DESCRIPTION
      TipForm Agents > Plan starts vendor\plan\PlanAgent.exe. If Pack/Sync accidentally stages
      bob-worker.exe as PlanAgent.exe, the menu opens a Workers seat. When both files exist,
      their SHA-256 must differ. -Require throws; otherwise WARN.
    #>
    param(
        [Parameter(Mandatory)][string]$Root,
        [switch]$Require
    )
    $Root = [string](Resolve-Path -LiteralPath $Root).Path
    $planCandidates = @(
        (Join-Path $Root 'vendor\plan\PlanAgent.exe'),
        (Join-Path $Root 'plan\PlanAgent.exe')
    )
    $planExe = $planCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
    $workerExe = Join-Path $Root 'worker\bob-worker.exe'
    if (-not $planExe -or -not (Test-Path -LiteralPath $workerExe -PathType Leaf)) {
        return @{ ok = $true; compared = $false }
    }
    $shaOf = {
        param([string]$Path)
        if (Get-Command Get-BobiverseFileSha256 -ErrorAction SilentlyContinue) {
            return [string](Get-BobiverseFileSha256 -Path $Path)
        }
        return ([string](Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash).ToLowerInvariant()
    }
    $planSha = & $shaOf $planExe
    $workerSha = & $shaOf $workerExe
    if ($planSha -eq $workerSha) {
        $msg = 'FR #9641: PlanAgent.exe SHA-256 matches worker\bob-worker.exe - refuse staging worker bytes as PlanAgent (Agents > Plan must start skills-visionary PlanAgent, not a Workers seat)'
        if ($Require) { throw $msg }
        Write-Host ('WARN ' + $msg)
        return @{ ok = $false; compared = $true; planSha = $planSha; workerSha = $workerSha }
    }
    return @{ ok = $true; compared = $true; planSha = $planSha; workerSha = $workerSha }
}

function Sync-BobiverseAgentFolders {
    <#
    .SYNOPSIS
      Build/refresh the bob agent working folder <Destination>\worker from the repo (bob-agents\worker + shared skills).
    .DESCRIPTION
      Used by Pack-BobiverseRelease (Destination = the MSI stage), Install-Bob (repo installs) and Sync-BobiverseFromRepo (dev sync).
      Writes AGENTS.md + CLAUDE.md + GROK.md + .cursor\rules\bobiverse-<n>.mdc + .grok\skills\* (every skill carries the CAST IRON harvest rule) and
      NEVER deletes anything: plan\work\* (the plans' outputs) and a running worker\bob-worker.exe are left alone. The exe is built by Build-BobWorker.ps1.
      FR #8833: plan\ is no longer synced from bob/agents/plan (removed; pointer README only). Pack vendors PlanAgent.exe (FR #9354).
      FR #3667: after sync, Assert-BobiversePlanCastIronSkillsVisionary soft-checks CAST IRON examples when plan\AGENTS.md exists.
    #>
    param(
        [Parameter(Mandatory)][string]$RepoRoot,
        [Parameter(Mandatory)][string]$Destination
    )
    $skillsDirs = @(Get-BobiverseRepoDirs -Root $RepoRoot -Sub '.grok\skills')
    $enc = New-Object System.Text.UTF8Encoding($false)
    $defs = @(
        # FR #8833: drop bobiverse-bob-plan + plan agent folder (skills-visionary owns Plan).
        @{ Name = 'worker'; Shared = @('bobiverse-bob', 'bobiverse-bob-worker', 'bobiverse-bob-job-irc', 'bobiverse-bob-job-fr', 'bobiverse-bob-job-mrb', 'bobiverse-bob-job-uat', 'bobiverse-fleet-ops', 'harvest', 'harvest-agent-skills', 'bob-setup-opencode') } # FR #6159 OpenCode setup on worker seats
    )
    $made = 0
    foreach ($d in $defs) {
        $n = $d.Name
        $src = Get-BobiverseRepoPath -Root $RepoRoot -Rel "bob-agents\$n"
        if (-not (Test-Path -LiteralPath (Join-Path $src 'AGENTS.md'))) { Write-Host "WARN agent folder source missing: bob-agents\$n"; continue }
        $dest = Join-Path $Destination $n
        New-Item -ItemType Directory -Force -Path $dest | Out-Null
        Copy-Item -Path (Join-Path $src '*') -Destination $dest -Recurse -Force
        foreach ($sk in $d.Shared) {
            $from = @($skillsDirs | ForEach-Object { Join-Path $_ $sk } | Where-Object { Test-Path -LiteralPath $_ })[0]
            if (-not $from) { throw "agent folder $n needs .grok\skills\$sk" }
            $to = Join-Path $dest ".grok\skills\$sk"
            New-Item -ItemType Directory -Force -Path $to | Out-Null
            Copy-Item -Path (Join-Path $from '*') -Destination $to -Recurse -Force
            # FR #2835: nested skill-dba\.grok\skills is a foreign skill-book snapshot (SimonBarnett/skill-dba),
            # not a bobiverse agent instruction copy. Drop it from the staged agent folder so CAST IRON /
            # Report-BobiverseIntakeIssue pins stay on real bob books only.
            $nestedDbaGrok = Join-Path $to 'skill-dba\.grok'
            if (Test-Path -LiteralPath $nestedDbaGrok) {
                Remove-Item -LiteralPath $nestedDbaGrok -Recurse -Force
            }
        }
        # The agent runs with cwd = <install>\$n, so the rule's relative '.\scripts\' becomes '..\scripts\' (install-root independent - t780u: no C:\ai baked into the MSI stage).
        Get-ChildItem -LiteralPath (Join-Path $dest '.grok\skills') -Recurse -Filter 'SKILL.md' | ForEach-Object {
            $t = [IO.File]::ReadAllText($_.FullName)
            $t2 = [regex]::Replace($t, '(?<!\.)\.\\scripts\\', '..\scripts\')   # bare '.\scripts\' only; a plain Replace also hit '..\scripts\' -> '...\scripts\' (FR #1704)
            if ($t2 -ne $t) { [IO.File]::WriteAllText($_.FullName, $t2, $enc) }
        }
        $agents = [IO.File]::ReadAllText((Join-Path $dest 'AGENTS.md'))
        [IO.File]::WriteAllText((Join-Path $dest 'CLAUDE.md'), $agents, $enc)
        [IO.File]::WriteAllText((Join-Path $dest 'GROK.md'), $agents, $enc)
        $ruleDir = Join-Path $dest '.cursor\rules'
        New-Item -ItemType Directory -Force -Path $ruleDir | Out-Null
        $mdc = "---`ndescription: Bobiverse $n agent folder briefing (CAST IRON harvest rule, always-new agent, skills first)`nalwaysApply: true`n---`n`n" + $agents
        [IO.File]::WriteAllText((Join-Path $ruleDir "bobiverse-$n.mdc"), $mdc, $enc)
        Write-Host ("INFO agent folder {0}\ refreshed ({1} skills)" -f $n, @(Get-ChildItem -LiteralPath (Join-Path $dest '.grok\skills') -Directory).Count)
        $made++
    }
    # FR #3667: surface stale plan CAST IRON (pre-#3510 bobiverse examples) after refresh.
    Assert-BobiversePlanCastIronSkillsVisionary -InstallRoot $Destination
    return $made
}


function Write-BobiversePlanIdentity {
    <#
      FR #8675 / BOB-10: stamp plan\VERSION + plan\BUILD.json after agent-folder sync.
      Skip when -Version is empty (About then falls back to bob (via bob) / unknown).
    #>
    param(
        [Parameter(Mandatory)][string]$Destination,
        [string]$Version = '',
        [string]$Commit = ''
    )
    if ([string]::IsNullOrWhiteSpace($Version)) { return }
    $plan = Join-Path $Destination 'plan'
    if (-not (Test-Path -LiteralPath $plan)) { return }
    $enc = New-Object System.Text.UTF8Encoding($false)
    $verText = $Version.Trim() + [Environment]::NewLine
    [IO.File]::WriteAllText((Join-Path $plan 'VERSION'), $verText, $enc)
    $sha = ([string]$Commit).Trim()
    $obj = [ordered]@{
        product   = 'plan'
        version   = $Version.Trim()
        built_utc = [datetime]::UtcNow.ToString('o')
        commit    = $sha
    }
    $json = ($obj | ConvertTo-Json -Compress)
    [IO.File]::WriteAllText((Join-Path $plan 'BUILD.json'), $json + [Environment]::NewLine, $enc)
    Write-Host ("INFO FR #8675 plan identity version={0} commit={1}" -f $Version.Trim(), $(if ($sha) { $sha } else { '(none)' }))
}

function Install-BobiverseAgentLayer {
    param(
        [Parameter(Mandatory)][string]$RepoRoot,
        [Parameter(Mandatory)][string]$InstallRoot,
        [Parameter(Mandatory)][string]$Product
    )
    $same = $false
    try { $same = ([IO.Path]::GetFullPath($RepoRoot).TrimEnd('\') -ieq [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\')) } catch { }
    if ($same) { Write-Host "INFO agent layer already in $InstallRoot (laid by the MSI)"; return }
    $n = 0
    foreach ($f in @('AGENTS.md', 'CLAUDE.md', 'GROK.md', ".cursor\rules\bobiverse-$Product.mdc")) {
        $src = Join-Path $RepoRoot $f
        if (-not (Test-Path -LiteralPath $src)) { continue }
        $dst = Join-Path $InstallRoot $f
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
        Copy-Item -LiteralPath $src -Destination $dst -Force
        $n++
    }
    # script installs stage from the repo: AGENTS.<product>.md is the source of AGENTS.md / CLAUDE.md / GROK.md
    $agentsSrc = Get-BobiverseRepoPath -Root $RepoRoot -Rel "AGENTS.$Product.md"
    if ((-not (Test-Path -LiteralPath (Join-Path $InstallRoot 'AGENTS.md'))) -and (Test-Path -LiteralPath $agentsSrc)) {
        foreach ($d in @('AGENTS.md', 'CLAUDE.md', 'GROK.md')) { Copy-Item -LiteralPath $agentsSrc -Destination (Join-Path $InstallRoot $d) -Force; $n++ }
    }
    Write-Host "INFO agent layer files refreshed in ${InstallRoot}: $n"
}

# FR #3392: MSI Stage-Product always lays AGENTS/CLAUDE/GROK/.cursor/.grok and the union of
# common/bob/jeeves agent scripts. Workstation / AIRC_AGENT_LAYER=0 must strip that payload
# after copy (Install-Airc) so the box stays agent-free. Returns paths removed (for manifest).
function Remove-BobiverseAircWorkstationAgentPayload {
    param(
        [Parameter(Mandatory)][string]$InstallRoot
    )
    $removed = New-Object System.Collections.Generic.List[string]
    if (-not $InstallRoot -or -not (Test-Path -LiteralPath $InstallRoot)) {
        return @($removed)
    }
    $root = [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\')
    $targets = New-Object System.Collections.Generic.List[string]
    foreach ($f in @('AGENTS.md', 'CLAUDE.md', 'GROK.md')) {
        [void]$targets.Add((Join-Path $root $f))
    }
    [void]$targets.Add((Join-Path $root '.cursor'))
    [void]$targets.Add((Join-Path $root '.grok'))
    # Fleet / agent launcher scripts laid by Pack union of common+bob+jeeves scripts.
    $agentScripts = @(
        'agent_control.py',
        'startworker.py',
        'grok_talk.py',
        'bobtalk.py',
        'irc_agent.py',
        'chan_workers.py',
        'talk_seat_ghost.py',
        'talk_seat_pid.py',
        'worker_irc_seats.py',
        'Install-BootstrapTools.ps1',
        'Invoke-BobiverseHarvest.ps1',
        'Report-BobiverseIntakeIssue.ps1',
        'Sync-BobiverseFromRepo.ps1',
        'Start-BobCallbackSupervised.ps1',
        'Restart-BobService.ps1'
    )
    $scriptsDir = Join-Path $root 'scripts'
    foreach ($name in $agentScripts) {
        [void]$targets.Add((Join-Path $scriptsDir $name))
    }
    foreach ($path in $targets) {
        if (-not (Test-Path -LiteralPath $path)) { continue }
        try {
            Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction Stop
            [void]$removed.Add($path)
            Write-Host ("INFO FR #3392 removed workstation agent payload: {0}" -f $path)
        } catch {
            Write-Host ("WARN FR #3392 remove {0}: {1}" -f $path, $_.Exception.Message)
        }
    }
    Write-Host ("INFO FR #3392 workstation agent payload purged count={0}" -f $removed.Count)
    return @($removed)
}

function Get-BobiverseAircClientAllowedScriptNames {
    <#
    .SYNOPSIS
      FR #3514: scripts kept under AIRC_PROFILE=client (allow-list, not deny-list).
    #>
    return @(
        'Bobiverse-Common.ps1',
        'Install-Airc.ps1',
        'Install-Airc.cmd',
        'Install-AircConsole.ps1',
        'Install-AircConsole.cmd',
        'Uninstall-Airc.ps1',
        'Uninstall-Airc.cmd',
        'Recover-BobiverseService.ps1',
        'Recover-BobiverseService.cmd',
        'Resolve-AircConsoleNssm.ps1',
        'Resolve-AircConsolePython.ps1',
        # FR #3899: self-heal bundled nssm after MajorUpgrade FileRemove gap
        'Fetch-Nssm.ps1',
        # FR #9129 / #9130: native SCM register + SYSTEM service control (no nssm runtime for airc.exe)
        'Register-BobiverseNativeOwnProcessService.ps1',
        'Invoke-BobiverseServiceScm.ps1',
        'Invoke-AircServiceControl.ps1',
        'Start-AircConsole.ps1',
        'Start-AircConsole.cmd',
        'Start-AircConsole-Fleet.ps1',
        'Update-BobiverseService.ps1',
        # FR #3514 / #3515: install-failure intake + python crash path
        'Report-BobiverseIntakeIssue.ps1',
        # FR #3685: .cmd outer reporter when Install-Airc.ps1 never runs (#Requires refuse)
        'Report-AircInstallCmdFailure.ps1',
        'crash_report.py',
        # Legacy host when airc\airc.exe is absent (SkipAircExe / pre-exe trees)
        'airc_console.py',
        'airc_console_service.py',
        'airc_jobs.py',
        # FR #5288: Priority Client connect/allowlist module (in-service; client+fleet)
        'airc_priority.py',
        # FR #10027: vendored priority-mcp CLI adapter (IRC prepare + verb dispatch)
        'airc_priority_cli.py',
        # FR #5526: native CredReadW helper (PRIORITY/LEGION/EXTENSION; no PS timeout)
        'airc_credman.py',
        # FR #7999: IRC-over-WebSocket transport (stdlib RFC 6455 adapter)
        'airc_ws_transport.py'
    )
}

function Get-BobiverseAircMsiAgentLayerScriptNames {
    <#
    .SYNOPSIS
      FR #3687: scripts that belong in the MSI AgentLayer Feature (not laid for
      AIRC_PROFILE=client|workstation). Omits Report-BobiverseIntakeIssue.ps1 -
      client keeps that for install-failure intake (FR #3514/#3515).
    #>
    return @(
        'agent_control.py',
        'startworker.py',
        'grok_talk.py',
        'bobtalk.py',
        'irc_agent.py',
        'chan_workers.py',
        'talk_seat_ghost.py',
        'talk_seat_pid.py',
        'worker_irc_seats.py',
        'Install-BootstrapTools.ps1',
        'Invoke-BobiverseHarvest.ps1',
        'Sync-BobiverseFromRepo.ps1',
        'Start-BobCallbackSupervised.ps1',
        'Restart-BobService.ps1'
    )
}

function Test-BobiverseAircMsiAgentLayerSource {
    <#
    .SYNOPSIS
      FR #3687: true when a heat File Source path is agent-layer (briefings/skills/launchers).
    #>
    param([Parameter(Mandatory)][string]$Source)
    $s = ([string]$Source).Replace('/', '\')
    if ($s -match '(?i)[\\/](AGENTS|CLAUDE|GROK)\.md$') { return $true }
    if ($s -match '(?i)[\\/]\.cursor([\\/]|$)') { return $true }
    if ($s -match '(?i)[\\/]\.grok([\\/]|$)') { return $true }
    $leaf = [IO.Path]::GetFileName($s)
    if (-not $leaf) { return $false }
    if ((Get-BobiverseAircMsiAgentLayerScriptNames) -contains $leaf -and $s -match '(?i)[\\/]scripts[\\/]') {
        return $true
    }
    return $false
}

function Remove-BobiverseAircMsiAgentLayerFromStage {
    <#
    .SYNOPSIS
      FR #3687: apply the MSI AgentLayer Feature exclusion to a staged tree without
      running Install-Airc.ps1 (defence-in-depth purge remains separate).
    #>
    param([Parameter(Mandatory)][string]$InstallRoot)
    $removed = New-Object System.Collections.Generic.List[string]
    if (-not $InstallRoot -or -not (Test-Path -LiteralPath $InstallRoot)) {
        return @($removed)
    }
    $root = [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\')
    $targets = New-Object System.Collections.Generic.List[string]
    foreach ($f in @('AGENTS.md', 'CLAUDE.md', 'GROK.md')) {
        [void]$targets.Add((Join-Path $root $f))
    }
    [void]$targets.Add((Join-Path $root '.cursor'))
    [void]$targets.Add((Join-Path $root '.grok'))
    $scriptsDir = Join-Path $root 'scripts'
    foreach ($name in @(Get-BobiverseAircMsiAgentLayerScriptNames)) {
        [void]$targets.Add((Join-Path $scriptsDir $name))
    }
    foreach ($path in $targets) {
        if (-not (Test-Path -LiteralPath $path)) { continue }
        try {
            Remove-Item -LiteralPath $path -Recurse -Force -ErrorAction Stop
            [void]$removed.Add($path)
            Write-Host ("INFO FR #3687 removed MSI agent-layer path: {0}" -f $path)
        } catch {
            Write-Host ("WARN FR #3687 remove {0}: {1}" -f $path, $_.Exception.Message)
        }
    }
    Write-Host ("INFO FR #3687 MSI agent-layer stripped count={0}" -f $removed.Count)
    return @($removed)
}

function Move-BobiverseAircMsiAgentLayerComponents {
    <#
    .SYNOPSIS
      FR #3740 / #3687: move agent-layer WiX Components into BobiverseAircAgentLayerFiles.

    .DESCRIPTION
      heat dir -cg emits Component elements under DirectoryRef and only ComponentRef
      elements inside the ComponentGroup. The original FR #3687 loop selected
      w:Component under the group and moved 0. This helper finds agent File Sources
      anywhere in the harvest, then retargets matching ComponentRef (heat shape) or
      nested Component (synthetic) nodes into $AgentGroupId.
    #>
    param(
        [Parameter(Mandatory)][xml]$HarvestXml,
        [Parameter(Mandatory)][System.Xml.XmlNamespaceManager]$NamespaceManager,
        [Parameter(Mandatory)][string]$MainGroupId,
        [Parameter(Mandatory)][string]$AgentGroupId,
        [switch]$FailIfNone
    )
    $wns = $NamespaceManager
    $hx = $HarvestXml
    $mainGroup = $hx.SelectSingleNode("//w:ComponentGroup[@Id='$MainGroupId']", $wns)
    if (-not $mainGroup) {
        throw "FR #3740: heat ComponentGroup $MainGroupId missing after harvest"
    }
    $existingAgent = $hx.SelectSingleNode("//w:ComponentGroup[@Id='$AgentGroupId']", $wns)
    if ($existingAgent) {
        $agentGroup = $existingAgent
    } else {
        $agentGroup = $hx.CreateElement('ComponentGroup', $mainGroup.NamespaceURI)
        $agentGroup.SetAttribute('Id', $AgentGroupId)
        [void]$mainGroup.ParentNode.AppendChild($agentGroup)
    }

    $agentIds = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    foreach ($comp in @($hx.SelectNodes('//w:Component', $wns))) {
        $isAgent = $false
        foreach ($f in @($comp.SelectNodes('w:File', $wns))) {
            if (Test-BobiverseAircMsiAgentLayerSource -Source ([string]$f.GetAttribute('Source'))) {
                $isAgent = $true
                break
            }
        }
        if ($isAgent) {
            $cid = [string]$comp.GetAttribute('Id')
            if ($cid) { [void]$agentIds.Add($cid) }
        }
    }

    $moved = 0
    # Heat shape: ComponentRef children of the main group.
    foreach ($cref in @($mainGroup.SelectNodes('w:ComponentRef', $wns))) {
        $rid = [string]$cref.GetAttribute('Id')
        if (-not $rid -or -not $agentIds.Contains($rid)) { continue }
        [void]$mainGroup.RemoveChild($cref)
        [void]$agentGroup.AppendChild($cref)
        $moved++
    }
    # Synthetic / alternate shape: Component elements nested under the main group.
    $nestedMove = New-Object System.Collections.Generic.List[System.Xml.XmlElement]
    foreach ($comp in @($mainGroup.SelectNodes('w:Component', $wns))) {
        $cid = [string]$comp.GetAttribute('Id')
        if ($cid -and $agentIds.Contains($cid)) {
            [void]$nestedMove.Add($comp)
        }
    }
    foreach ($comp in $nestedMove) {
        [void]$mainGroup.RemoveChild($comp)
        [void]$agentGroup.AppendChild($comp)
        $moved++
    }

    Write-Host ("INFO FR #3687 moved {0} agent-layer component(s) to {1}" -f $moved, $AgentGroupId)
    if ($moved -lt 1) {
        $msg = 'FR #3740 / #3687: no agent-layer File components matched (stage may lack AGENTS/.grok)'
        if ($FailIfNone) {
            throw $msg
        }
        Write-Host ("WARN {0}" -f $msg)
    }
    return $moved
}

function Remove-BobiverseAircClientExtraPayload {
    <#
    .SYNOPSIS
      FR #3514 / #3582: AIRC_PROFILE=client keep-only tree (airc.exe + service + install tooling).

    .DESCRIPTION
      The MSI stages the 4-product script union. Workstation uses a deny-list strip
      (Remove-BobiverseAircWorkstationAgentPayload) that still leaves Jeeves/Bob/docs.
      Client uses this allow-list: keep VERSION/BUILD.json, config\ (install-generated
      only), logs\, airc\, third_party\nssm\, and Get-BobiverseAircClientAllowedScriptNames;
      delete the rest. FR #3582: always drop config\fleet-operators.txt - client never
      reads the fleet roster (Install sets Operators=@(); file header says client ignores it).
    #>
    param(
        [Parameter(Mandatory)][string]$InstallRoot
    )
    $removed = New-Object System.Collections.Generic.List[string]
    if (-not $InstallRoot -or -not (Test-Path -LiteralPath $InstallRoot)) {
        return @($removed)
    }
    $root = [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\')

    function Add-RemovedPath([string]$Path) {
        if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return }
        try {
            Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction Stop
            [void]$removed.Add($Path)
            Write-Host ("INFO FR #3514 removed client extra: {0}" -f $Path)
        } catch {
            Write-Host ("WARN FR #3514 remove {0}: {1}" -f $Path, $_.Exception.Message)
        }
    }

    # Top-level files/dirs that must go (docs/src/assets/agent briefings).
    foreach ($name in @(
            'AGENTS.md', 'CLAUDE.md', 'GROK.md',
            '.cursor', '.grok',
            'docs', 'src', 'assets'
        )) {
        Add-RemovedPath (Join-Path $root $name)
    }

    # Any other unexpected top-level entry outside the keep set.
    $keepTop = @{
        'version'      = $true
        'build.json'   = $true
        'config'       = $true
        'logs'         = $true
        'scripts'      = $true
        'airc'         = $true
        'third_party'  = $true
        'home'         = $true  # rare; ConsoleHome is usually separate
    }
    Get-ChildItem -LiteralPath $root -Force -ErrorAction SilentlyContinue | ForEach-Object {
        $key = $_.Name.ToLowerInvariant()
        if (-not $keepTop.ContainsKey($key)) {
            Add-RemovedPath $_.FullName
        }
    }

    # third_party: keep only nssm (win64\nssm.exe tree).
    $tp = Join-Path $root 'third_party'
    if (Test-Path -LiteralPath $tp) {
        Get-ChildItem -LiteralPath $tp -Force -ErrorAction SilentlyContinue | ForEach-Object {
            if ($_.Name -ne 'nssm') {
                Add-RemovedPath $_.FullName
            }
        }
    }

    # scripts: allow-list only.
    $allowed = @{}
    foreach ($n in @(Get-BobiverseAircClientAllowedScriptNames)) {
        $allowed[$n.ToLowerInvariant()] = $true
    }
    $scriptsDir = Join-Path $root 'scripts'
    if (Test-Path -LiteralPath $scriptsDir) {
        Get-ChildItem -LiteralPath $scriptsDir -Force -ErrorAction SilentlyContinue | ForEach-Object {
            if ($_.PSIsContainer) {
                Add-RemovedPath $_.FullName
                return
            }
            if (-not $allowed.ContainsKey($_.Name.ToLowerInvariant())) {
                Add-RemovedPath $_.FullName
            }
        }
    }

    # FR #3582: fleet roster is dead weight on client (never read; leaks seat nicks).
    Add-RemovedPath (Join-Path $root 'config\fleet-operators.txt')

    Write-Host ("INFO FR #3514 client allow-list purge count={0}" -f $removed.Count)
    return @($removed)
}


function Get-BobiversePublicBase {
    <#
      FR #5272: fleet public HTTP origin for webhooks (not IRC).
      Env BOB_PUBLIC_BASE overrides; default https://bob.ntsa.uk
    #>
    $raw = [string]$env:BOB_PUBLIC_BASE
    if ($raw -and $raw.Trim()) {
        return $raw.Trim().TrimEnd('/')
    }
    return 'https://bob.ntsa.uk'
}

function Get-BobiversePublicUrl {
    param([Parameter(Mandatory)][string]$Path)
    $base = Get-BobiversePublicBase
    if (-not $Path.StartsWith('/')) { $Path = '/' + $Path }
    return ($base + $Path)
}

