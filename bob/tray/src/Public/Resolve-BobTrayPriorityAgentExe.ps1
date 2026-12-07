# FR #13928 / priority-mcp #1026: prefer newest tools PriorityAgent over stale vendor\priority.
function Get-BobTrayPriorityAgentProductVersion {
    param([string]$ExePath)
    if (-not (Test-Path -LiteralPath $ExePath -PathType Leaf)) { return $null }
    try {
        $raw = [string](Get-Item -LiteralPath $ExePath).VersionInfo.ProductVersion
        if ([string]::IsNullOrWhiteSpace($raw)) {
            $raw = [string](Get-Item -LiteralPath $ExePath).VersionInfo.FileVersion
        }
        $raw = $raw.Trim().Split('+')[0].Trim()
        if ([string]::IsNullOrWhiteSpace($raw)) { return $null }
        $parts = @($raw.Split('.', [StringSplitOptions]::RemoveEmptyEntries))
        if ($parts.Count -lt 2) { return $null }
        $major = [int]$parts[0]
        $minor = [int]$parts[1]
        $build = 0
        $rev = 0
        if ($parts.Count -gt 2) { [void][int]::TryParse($parts[2], [ref]$build) }
        if ($parts.Count -gt 3) { [void][int]::TryParse($parts[3], [ref]$rev) }
        return [version]::new($major, $minor, $build, $rev)
    }
    catch {
        return $null
    }
}

function Add-BobTrayPriorityAgentCandidate {
    param(
        [System.Collections.Generic.List[string]]$List,
        [string]$Path
    )
    if ([string]::IsNullOrWhiteSpace($Path)) { return }
    try {
        $full = [IO.Path]::GetFullPath($Path.Trim())
    }
    catch {
        return
    }
    foreach ($existing in $List) {
        if ($existing.Equals($full, [StringComparison]::OrdinalIgnoreCase)) { return }
    }
    $List.Add($full)
}

function Get-BobTrayPriorityAgentInstallCandidates {
    param(
        [Parameter(Mandatory)]
        [string]$InstallRoot,
        [string]$ToolsRootOverride
    )
    $list = New-Object 'System.Collections.Generic.List[string]'
    Add-BobTrayPriorityAgentCandidate $list $env:PRIORITY_AGENT_EXE
    $toolsRoot = if ($ToolsRootOverride) { $ToolsRootOverride } elseif ($env:PRIORITY_AGENT_TOOLS_ROOT) { $env:PRIORITY_AGENT_TOOLS_ROOT } else { 'D:\tools' }
    $toolsRoot = $toolsRoot.Trim()
    Add-BobTrayPriorityAgentCandidate $list (Join-Path $toolsRoot 'PriorityAgent\PriorityAgent.exe')
    try {
        if (Test-Path -LiteralPath $toolsRoot -PathType Container) {
            foreach ($dir in Get-ChildItem -LiteralPath $toolsRoot -Directory -Filter 'PriorityAgent*' -ErrorAction Stop) {
                Add-BobTrayPriorityAgentCandidate $list (Join-Path $dir.FullName 'PriorityAgent.exe')
            }
        }
    }
    catch { }
    Add-BobTrayPriorityAgentCandidate $list 'C:\tools\PriorityAgent\PriorityAgent.exe'
    try {
        if (Test-Path -LiteralPath 'C:\tools' -PathType Container) {
            foreach ($dir in Get-ChildItem -LiteralPath 'C:\tools' -Directory -Filter 'PriorityAgent*' -ErrorAction Stop) {
                Add-BobTrayPriorityAgentCandidate $list (Join-Path $dir.FullName 'PriorityAgent.exe')
            }
        }
    }
    catch { }
    Add-BobTrayPriorityAgentCandidate $list (Join-Path $InstallRoot 'vendor\priority\PriorityAgent.exe')
    return ,$list
}

function Select-BobTrayNewestPriorityAgentExe {
    param([string[]]$Candidates)
    $bestPath = $null
    $bestVer = $null
    foreach ($p in @($Candidates)) {
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { continue }
        $full = $null
        try { $full = (Resolve-Path -LiteralPath $p).Path } catch { continue }
        $ver = Get-BobTrayPriorityAgentProductVersion -ExePath $full
        if (-not $ver) {
            if (-not $bestPath) { $bestPath = $full }
            continue
        }
        if (-not $bestVer -or $ver -gt $bestVer) {
            $bestVer = $ver
            $bestPath = $full
        }
    }
    return $bestPath
}

function Invoke-BobTrayPriorityAgentPrintNewestInstall {
    param([string]$ProbeExe)
    if (-not (Test-Path -LiteralPath $ProbeExe -PathType Leaf)) { return $null }
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $ProbeExe
        $psi.Arguments = '--print-newest-install'
        $psi.UseShellExecute = $false
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.CreateNoWindow = $true
        $p = [Diagnostics.Process]::Start($psi)
        if (-not $p) { return $null }
        $stdout = $p.StandardOutput.ReadToEnd()
        [void]$p.WaitForExit(15000)
        if ($p.ExitCode -ne 0) { return $null }
        $line = ([string]$stdout).Trim()
        if ([string]::IsNullOrWhiteSpace($line)) { return $null }
        $line = $line.Split([char[]]@("`r", "`n"), [StringSplitOptions]::RemoveEmptyEntries)[0].Trim()
        if (-not (Test-Path -LiteralPath $line -PathType Leaf)) { return $null }
        return ([IO.Path]::GetFullPath($line))
    }
    catch {
        return $null
    }
}

function Resolve-BobTrayPriorityAgentExe {
    param(
        [Parameter(Mandatory)]
        [string]$InstallRoot
    )
    $root = [IO.Path]::GetFullPath($InstallRoot)
    $vendor = Join-Path $root 'vendor\priority\PriorityAgent.exe'
    $override = $env:PRIORITY_AGENT_EXE
    if (-not [string]::IsNullOrWhiteSpace($override) -and (Test-Path -LiteralPath $override.Trim() -PathType Leaf)) {
        return ([IO.Path]::GetFullPath($override.Trim()))
    }
    $candidates = @(Get-BobTrayPriorityAgentInstallCandidates -InstallRoot $root)
    $probe = $null
    foreach ($c in $candidates) {
        if (Test-Path -LiteralPath $c -PathType Leaf) { $probe = $c; break }
    }
    if ($probe) {
        $fromCli = Invoke-BobTrayPriorityAgentPrintNewestInstall -ProbeExe $probe
        if ($fromCli) { return $fromCli }
    }
    $picked = Select-BobTrayNewestPriorityAgentExe -Candidates $candidates
    if ($picked) { return $picked }
    if (Test-Path -LiteralPath $vendor -PathType Leaf) {
        return ([IO.Path]::GetFullPath($vendor))
    }
    return $vendor
}