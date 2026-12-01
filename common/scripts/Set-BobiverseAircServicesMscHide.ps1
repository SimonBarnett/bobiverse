#Requires -Version 5.1
# AIRC-HIDE-03 / FR #9131, redesign FR #11024: Services.msc hide SDDL for service Airc.
# FR #11024 supersedes #9131 BA/SU deny ACEs. Install-Airc still calls Set-BobiverseAircServicesMscHide;
# the LOCKED descriptor below is IU-only deny (SYSTEM/BA remain queryable per #11051).
[CmdletBinding()]
param(
    [Parameter(ParameterSetName = 'SelfTest')]
    [switch]$SelfTest
)

Set-StrictMode -Version Latest

# LOCKED (feature-request-airc-hide-03-sddl-msc-2026-11-22.md; FR #11024 supersedes SO BA/SU deny ACEs)
function Get-BobiverseAircServicesMscHideSddl {
    # IU-only deny: EnumServicesStatusEx omits without LC for interactive callers; BA/SU deny broke SYSTEM via Administrators/SERVICE (FR #11024).
    return 'D:(D;;DCLCWPDTSD;;;IU)(A;;CCLCSWLOCRRC;;;IU)(A;;CCLCSWLOCRRC;;;SU)(A;;CCLCSWRPWPDTLOCRRC;;;SY)(A;;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;BA)S:(AU;FA;CCDCLCSWRPWPDTLOCRSDRCWDWO;;;WD)'
}

function Test-BobiverseAircHideSddlAllowsSystemStatusQuery {
    <# FR #11051: reject descriptors that deny BA/SU/SY SERVICE_QUERY_STATUS (LC). #>
    param([Parameter(Mandatory)][string]$Sddl)
    if ($Sddl -match '\(D;;[^)]*;;;BA\)') { return $false }
    if ($Sddl -match '\(D;;[^)]*;;;SU\)') { return $false }
    if ($Sddl -match '\(D;;[^)]*LC[^)]*;;;SY\)') { return $false }
    return $true
}

function Get-BobiverseServiceSdshowDescriptor {
    param([Parameter(Mandatory)][string]$Name)
    if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { return '' }
    $sc = Join-Path $env:SystemRoot 'System32\sc.exe'
    $chunks = New-Object System.Collections.Generic.List[string]
    foreach ($line in @(& $sc sdshow $Name 2>&1)) {
        $t = ([string]$line).Trim()
        if ($t -match '^(D:|S:)') { [void]$chunks.Add($t) }
    }
    if ($chunks.Count -eq 0) { return '' }
    return ($chunks -join '')
}

function Test-BobiverseAircServicesMscHideApplied {
    param(
        [Parameter(Mandatory)][string]$Name,
        [string]$ExpectedSddl = ''
    )
    if (-not $ExpectedSddl) { $ExpectedSddl = Get-BobiverseAircServicesMscHideSddl }
    $cur = Get-BobiverseServiceSdshowDescriptor -Name $Name
    if (-not $cur) { return $false }
    return ($cur.Trim() -ceq $ExpectedSddl.Trim())
}

function Set-BobiverseAircServicesMscHide {
    <# Apply SO hide SDDL via sc.exe sdset; idempotent when already applied. Fail install on non-zero sdset. #>
    param(
        [Parameter(Mandatory)][string]$Name = 'Airc'
    )
    if ($Name -notmatch '^[A-Za-z0-9_.-]{1,64}$') { throw 'bad service name' }
    $want = Get-BobiverseAircServicesMscHideSddl
    if (-not (Test-BobiverseAircHideSddlAllowsSystemStatusQuery -Sddl $want)) {
        throw 'FR #11051 hide SDDL denies SYSTEM status query (LC); refuse sdset'
    }
    if (Test-BobiverseAircServicesMscHideApplied -Name $Name -ExpectedSddl $want) {
        Write-Host "INFO FR #9131 Services.msc hide SDDL already applied to $Name"
        return
    }
    $sc = Join-Path $env:SystemRoot 'System32\sc.exe'
    $out = & $sc sdset $Name $want 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0) {
        throw ("FR #9131 sc sdset $Name failed ($LASTEXITCODE): " + ($out -replace '\s+', ' ').Trim())
    }
    if (-not (Test-BobiverseAircServicesMscHideApplied -Name $Name -ExpectedSddl $want)) {
        throw "FR #9131 post-sdset verify: sdshow does not match LOCKED hide SDDL for $Name"
    }
    Write-Host "INFO FR #9131 Services.msc hide SDDL applied to $Name"
}

function Set-BobiverseAircServicesMscHideSelfTest {
    $script:fail = 0
    function Assert([bool]$ok, [string]$label) {
        if (-not $ok) { Write-Host "FAIL $label"; $script:fail++ }
    }
    $sddl = Get-BobiverseAircServicesMscHideSddl
    Assert ($sddl -match '^D:\(D;;DCLCWPDTSD;;;IU\)') 'sddl-shape'
    Assert ($sddl -notmatch '\(D;;[^)]*;;;BA\)') 'no-ba-deny'
    Assert ($sddl -notmatch '\(D;;[^)]*;;;SU\)') 'no-su-deny'
    Assert (Test-BobiverseAircHideSddlAllowsSystemStatusQuery -Sddl $sddl) 'system-status-query-allowed'
    Assert ($sddl -match 'S:\(AU;FA;') 'sddl-sacl'
    Assert ($null -ne (Get-Command Set-BobiverseAircServicesMscHide -ErrorAction SilentlyContinue)) 'fn-set'
    Assert ($null -ne (Get-Command Test-BobiverseAircServicesMscHideApplied -ErrorAction SilentlyContinue)) 'fn-test'
    if ($script:fail -gt 0) { exit 1 }
    Write-Host 'SELFTEST OK'
    exit 0
}

if ($SelfTest) {
    Set-BobiverseAircServicesMscHideSelfTest
    return
}

if ($MyInvocation.InvocationName -ne '.') {
    Write-Error 'Dot-source Set-BobiverseAircServicesMscHide.ps1 or run -SelfTest.'
}