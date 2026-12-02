function Resolve-BobiverseCimHealthTimeoutSec {
    param([int]$TimeoutSec = 5)
    # FR #10482: tray and worker health CIM never exceeds 5s.
    return [Math]::Max(1, [Math]::Min(5, $TimeoutSec))
}

function Get-BobiverseCimInstanceTimed {
    <#
      FR #10482: Win32_Process, Win32_OperatingSystem, and Win32_Processor via Get-CimInstance
      with -OperationTimeoutSec. Returns @() on timeout (skip is a log line, not a hung host).
    #>
    param(
        [Parameter(Mandatory)][string]$ClassName,
        [string]$Filter = '',
        [int]$TimeoutSec = 5,
        [string]$LogSite = ''
    )
    $to = Resolve-BobiverseCimHealthTimeoutSec -TimeoutSec $TimeoutSec
    try {
        if ($Filter) {
            return @(Get-CimInstance -ClassName $ClassName -Filter $Filter -OperationTimeoutSec $to -ErrorAction Stop)
        }
        return @(Get-CimInstance -ClassName $ClassName -OperationTimeoutSec $to -ErrorAction Stop)
    }
    catch {
        $site = if ($LogSite) { $LogSite } else { 'cim-health' }
        Write-Output ("cim-skip site={0} class={1} timeoutSec={2}" -f $site, $ClassName, $to)
        return @()
    }
}

function Get-BobWin32OperatingSystemTimed {
    param(
        [int]$TimeoutSec = 5,
        [string]$LogSite = ''
    )
    return @(Get-BobiverseCimInstanceTimed -ClassName 'Win32_OperatingSystem' -TimeoutSec $TimeoutSec -LogSite $LogSite)
}

function Get-BobWin32ProcessorTimed {
    param(
        [int]$TimeoutSec = 5,
        [string]$LogSite = ''
    )
    return @(Get-BobiverseCimInstanceTimed -ClassName 'Win32_Processor' -TimeoutSec $TimeoutSec -LogSite $LogSite)
}

function Get-BobWin32ProcessFilteredTimed {
    param(
        [Parameter(Mandatory)][string]$Filter,
        [int]$TimeoutSec = 5,
        [string]$LogSite = ''
    )
    return @(Get-BobiverseCimInstanceTimed -ClassName 'Win32_Process' -Filter $Filter -TimeoutSec $TimeoutSec -LogSite $LogSite)
}

function Get-BobWorkerSeatHealthCimSnapshot {
    <#
      FR #10482: services/disk/memory/CPU unfuxor-style snapshot without unbounded CIM.
      Tray engine steps and worker health probes dot this helper (or the leaf functions).
    #>
    param(
        [string]$LogSite = 'tray',
        [int]$TimeoutSec = 5
    )
    $to = Resolve-BobiverseCimHealthTimeoutSec -TimeoutSec $TimeoutSec
    $os = @(Get-BobWin32OperatingSystemTimed -TimeoutSec $to -LogSite $LogSite)
    $cpu = @(Get-BobWin32ProcessorTimed -TimeoutSec $to -LogSite $LogSite)
    $workers = @(Get-BobWin32ProcessFilteredTimed -Filter "Name like 'bob-worker%'" -TimeoutSec $to -LogSite $LogSite)
    return [pscustomobject]@{
        TimeoutSec      = $to
        OperatingSystem = $os
        Processors      = $cpu
        WorkerProcesses = $workers
    }
}