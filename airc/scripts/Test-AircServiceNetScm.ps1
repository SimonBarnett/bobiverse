#Requires -Version 5.1
# FR #11049: live SCM lifecycle smoke for airc-service-net.exe (unique test service name).
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ExePath,
    [string]$ServiceName = ''
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$reserved = @('Airc', 'AircConsole', 'AircNet')
if (-not $ServiceName) {
    $ServiceName = 'AircNetCi_' + ([guid]::NewGuid().ToString('N').Substring(0, 12))
}
if ($ServiceName -in $reserved) { throw "refusing reserved service name $ServiceName" }
if ($ServiceName -notmatch '^[A-Za-z0-9_.-]{1,64}$') { throw "bad service name $ServiceName" }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { throw 'Test-AircServiceNetScm requires elevation (Administrator)' }

$exe = (Resolve-Path -LiteralPath $ExePath).Path
if (-not (Test-Path -LiteralPath $exe)) { throw "missing exe $exe" }

$binPath = '"' + $exe + '" --service --service-name ' + $ServiceName
$startUtc = [DateTime]::UtcNow
$created = $false

function Invoke-Sc {
    param([string[]]$Argv)
    $out = & sc.exe @Argv 2>&1
    $code = $LASTEXITCODE
    return @{ Out = ($out | Out-String); Code = $code }
}

function Remove-TestService {
    param([string]$Name)
    $null = Invoke-Sc @('stop', $Name)
    Start-Sleep -Seconds 2
    $null = Invoke-Sc @('delete', $Name)
    for ($i = 0; $i -lt 30; $i++) {
        $q = Invoke-Sc @('query', $Name)
        if ($q.Code -ne 0) { break }
        Start-Sleep -Milliseconds 500
    }
}

try {
    $existing = Invoke-Sc @('query', $ServiceName)
    if ($existing.Code -eq 0) { throw "service $ServiceName already exists" }

    $c = Invoke-Sc @(
        'create', $ServiceName,
        'binPath=', $binPath,
        'start=', 'demand',
        'type=', 'own',
        'DisplayName=', 'Airc CS01 CI'
    )
    if ($c.Code -ne 0) { throw "sc create failed ($($c.Code)): $($c.Out)" }
    $created = $true

    $qc = Invoke-Sc @('qc', $ServiceName)
    if ($qc.Code -ne 0) { throw "sc qc failed: $($qc.Out)" }
    if ($qc.Out -notmatch [regex]::Escape($exe)) { throw "ImagePath missing exe: $($qc.Out)" }

    $null = Invoke-Sc @('start', $ServiceName)
    $running = $false
    $svcPid = 0
    $sw = [Diagnostics.Stopwatch]::StartNew()
    while ($sw.Elapsed.TotalSeconds -lt 30) {
        $qx = Invoke-Sc @('queryex', $ServiceName)
        if ($qx.Out -match 'STATE\s*:\s*4\s+RUNNING') {
            $running = $true
            if ($qx.Out -match 'PID\s*:\s*(\d+)') { $svcPid = [int]$Matches[1] }
            break
        }
        Start-Sleep -Milliseconds 500
    }
    if (-not $running) { throw "not RUNNING within 30s: $($qx.Out)" }
    Write-Host ("INFO RUNNING in {0:F1}s pid={1}" -f $sw.Elapsed.TotalSeconds, $svcPid)
    if ($svcPid -le 0) { throw 'missing PID from queryex' }

    $proc = Get-Process -Id $svcPid -ErrorAction Stop
    $procPath = $proc.Path
    if (-not $procPath) { throw 'process path unavailable' }
    if ($procPath -ine $exe) { throw "PID image mismatch: $procPath expected $exe" }

    $sameImage = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
            $_.Path -and ($_.Path -ieq $exe)
        })
    if ($sameImage.Count -ne 1) {
        throw ("expected exactly one process for exe; count={0}" -f $sameImage.Count)
    }
    $children = @(Get-CimInstance Win32_Process -Filter ("ParentProcessId={0}" -f $svcPid) -ErrorAction SilentlyContinue)
    if ($children.Count -gt 0) {
        throw ("service PID has child processes (count={0})" -f $children.Count)
    }

    $evtFilter = @"
<QueryList>
  <Query Id="0" Path="System">
    <Select Path="System">
      *[System[Provider[@Name='Service Control Manager'] and EventID=7039 and TimeCreated[@SystemTime&gt;='$($startUtc.ToString("o"))']]]
    </Select>
  </Query>
</QueryList>
"@
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $evts = Get-WinEvent -FilterXml $evtFilter -ErrorAction SilentlyContinue
    $evtErr = $ErrorActionPreference
    $ErrorActionPreference = $prevEap
    if ($evts) {
        foreach ($e in $evts) {
            if ($e.Message -match [regex]::Escape($ServiceName)) {
                throw "Event 7039 for $ServiceName : $($e.Message)"
            }
        }
    }
    Write-Host 'INFO no 7039 for test service'
}
finally {
    if ($created) {
        Remove-TestService -Name $ServiceName
    }
    $gone = Invoke-Sc @('query', $ServiceName)
    if ($gone.Code -eq 0) { throw "cleanup failed: service still present" }
    $regKey = "HKLM:\SYSTEM\CurrentControlSet\Services\$ServiceName"
    if (Test-Path -LiteralPath $regKey) { throw "cleanup failed: registry key remains" }
    Write-Host 'INFO cleanup ok'
}

exit 0