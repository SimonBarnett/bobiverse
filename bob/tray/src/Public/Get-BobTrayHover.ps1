function Test-BobTrayLooksLikeSha {
    param([string]$Value)
    if (-not $Value) { return $true }
    $s = [string]$Value.Trim()
    if ($s -match '^(HEAD|[0-9a-fA-F]{7,40})$') { return $true }
    return $false
}

function Get-GitHubSlugFromCwd {
    param([string]$Cwd)
    $slug = $null
    if ($Cwd) {
        try {
            if (Get-Command git -ErrorAction SilentlyContinue) {
                $url = & git -C $Cwd remote get-url origin 2>$null
                if ($url -match 'github\.com[:/](?<slug>.+?)(?:\.git)?\s*$') {
                    $slug = $Matches['slug'].Trim().TrimEnd('/').Replace('\', '/')
                }
            }
        }
        catch { }
    }
    if ($slug -and ($slug -match '/') -and -not (Test-BobTrayLooksLikeSha $slug)) {
        return $slug
    }
    if ($Cwd) {
        try {
            $leaf = Split-Path $Cwd -Leaf
            if ($leaf -and -not (Test-BobTrayLooksLikeSha $leaf)) { return $leaf }
        }
        catch { }
    }
    return '?'
}

function Get-BobJobAge {
    param($ClaimedAt)
    if (-not $ClaimedAt) { return '?' }
    try {
        $t = [datetime]::Parse([string]$ClaimedAt, $null, [Globalization.DateTimeStyles]::RoundtripKind)
        if ($t.Kind -eq [DateTimeKind]::Unspecified) { $t = [datetime]::SpecifyKind($t, [DateTimeKind]::Utc) }
        $ts = [datetime]::UtcNow - $t.ToUniversalTime()
        if ($ts.TotalHours -ge 1) { return ('{0}h{1}m' -f [int]$ts.TotalHours, $ts.Minutes) }
        if ($ts.TotalMinutes -ge 1) { return ('{0}m' -f [int]$ts.TotalMinutes) }
        return ('{0}s' -f [int][math]::Max(0, $ts.TotalSeconds))
    }
    catch { return '?' }
}

function Format-BobTrayQueueIdleCaption {
    <#
    FR #8536: TipForm caption when seats are idle because the offerable queue is
    empty (often needs_human-only). Distinguishes healthy idle from hung seats.
    #>
    param($DigestQueue)
    if (-not $DigestQueue) { return $null }
    $offerable = $null
    try {
        if ($null -ne $DigestQueue.offerable_count) { $offerable = [int]$DigestQueue.offerable_count }
    } catch { $offerable = $null }
    $needsOnly = $false
    try { $needsOnly = [bool]$DigestQueue.queue_needs_human_only } catch { $needsOnly = $false }
    $unaccepted = 0
    try {
        if ($null -ne $DigestQueue.unaccepted_count) { $unaccepted = [int]$DigestQueue.unaccepted_count }
        elseif ($DigestQueue.unaccepted) { $unaccepted = @($DigestQueue.unaccepted).Count }
    } catch { $unaccepted = 0 }
    if ($null -eq $offerable) { return $null }
    if ($offerable -gt 0) { return $null }
    if ($needsOnly) {
        return ('queue needs_human-only (unaccepted={0}; healthy idle — do not recycle)' -f $unaccepted)
    }
    return ('offerable=0 (unaccepted={0}; healthy idle — do not recycle)' -f $unaccepted)
}

function Get-ContextWindowTokens {
    try {
        $p = Join-Path $env:USERPROFILE '.grok\models_cache.json'
        if (-not (Test-Path $p)) { return 500000 }
        $d = Get-Content $p -Raw -Encoding UTF8 | ConvertFrom-Json
        $m = $d.models
        foreach ($name in @('grok-4.7', 'grok-4.6', 'grok-4.5', 'grok-4')) {
            if ($m.$name -and $m.$name.info -and $m.$name.info.context_window) {
                return [int]$m.$name.info.context_window
            }
        }
    }
    catch { }
    return 500000
}

function Get-SessionContextRemaining {
    param([string]$Cwd, [string]$SessionId)
    if (-not $Cwd -or -not $SessionId) { return $null }
    $leaf = ([string]$Cwd).Replace('\', '%5C').Replace(':', '%3A')
    $usagePath = Join-Path $env:USERPROFILE (Join-Path '.grok\sessions' (Join-Path $leaf (Join-Path $SessionId 'usage.json')))
    if (-not (Test-Path $usagePath)) { return $null }
    try {
        $u = Get-Content $usagePath -Raw -Encoding UTF8 | ConvertFrom-Json
        $s = $u.session
        if (-not $s) { return $null }
        $input = [int64]$s.inputTokens
        $cached = 0
        if ($s.cachedReadTokens) { $cached = [int64]$s.cachedReadTokens }
        $used = [math]::Max(0, $input - $cached)
        $window = Get-ContextWindowTokens
        if ($window -le 0) { return $null }
        $remain = [int][math]::Round(100.0 * [math]::Max(0, $window - $used) / $window)
        if ($remain -gt 100) { $remain = 100 }
        return [pscustomobject]@{
            remaining_pct = $remain
            used          = $used
            window        = $window
        }
    }
    catch { return $null }
}

function Test-BobWeeklyProcessLooksLikeSystemHome {
    <#
    .SYNOPSIS
      FR #6270: true when this process should not trust USERPROFILE\.grok (LocalSystem /
      service profile). Tests may force via BOB_WEEKLY_FORCE_SYSTEM_PROFILE=1.
    #>
    if ($env:BOB_WEEKLY_FORCE_SYSTEM_PROFILE -and ($env:BOB_WEEKLY_FORCE_SYSTEM_PROFILE -match '^(?i)1|true|yes|on$')) {
        return $true
    }
    try {
        $id = [Security.Principal.WindowsIdentity]::GetCurrent()
        if ($id.User -and [string]$id.User.Value -eq 'S-1-5-18') { return $true }
        if ($id.Name -and ($id.Name -match 'SYSTEM$')) { return $true }
    } catch { }
    $up = [string]$env:USERPROFILE
    if (-not $up) { return $false }
    if ($up -match '(?i)\\System32\\Config\\SystemProfile$') { return $true }
    if ($up -match '(?i)\\Windows\\SystemProfile$') { return $true }
    if ($up -match '(?i)\\Windows\\ServiceProfiles\\') { return $true }
    return $false
}

function Resolve-BobGrokWeeklyUserHome {
    <#
    .SYNOPSIS
      FR #6270: resolve which Windows user home owns the Grok CLI unified.jsonl weekly
      reading. Service/SYSTEM must read the signed-in interactive profile (never invent
      a %; never copy credentials). Returns home_role / acquisition for digest diag.
    #>
    [CmdletBinding()]
    param()
    $exe = [string]$env:BOB_GROK_EXE
    if ($exe -and ($exe -match '(?i)Fake-Grok')) {
        return [pscustomobject]@{
            home_path   = $null
            log_path    = $null
            home_role   = 'test'
            acquisition = 'fake-grok'
            account     = $null
        }
    }
    if ($env:BOB_WEEKLY_LOG -and $env:BOB_WEEKLY_LOG.Trim()) {
        $lp = $env:BOB_WEEKLY_LOG.Trim()
        $hp = $null
        try { $hp = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $lp)) } catch { }
        return [pscustomobject]@{
            home_path   = $hp
            log_path    = $lp
            home_role   = $(if (Test-BobWeeklyProcessLooksLikeSystemHome) { 'service' } else { 'interactive' })
            acquisition = 'env-override'
            account     = $null
        }
    }
    $isSystem = [bool](Test-BobWeeklyProcessLooksLikeSystemHome)
    $overrideHome = $null
    if ($env:BOB_GROK_WEEKLY_USER_HOME -and $env:BOB_GROK_WEEKLY_USER_HOME.Trim()) {
        $overrideHome = $env:BOB_GROK_WEEKLY_USER_HOME.Trim().TrimEnd('\')
    }
    if ($overrideHome) {
        $log = Join-Path $overrideHome '.grok\logs\unified.jsonl'
        $acct = $null
        try { $acct = Split-Path -Leaf $overrideHome } catch { }
        $has = Test-Path -LiteralPath $log
        return [pscustomobject]@{
            home_path   = $overrideHome
            log_path    = $(if ($has) { $log } else { $null })
            home_role   = $(if ($isSystem) { 'service' } else { 'interactive' })
            acquisition = $(if ($has) { 'interactive-profile' } else { 'system-profile-skipped' })
            account     = $acct
        }
    }
    $localHome = $null
    if ($env:USERPROFILE -and $env:USERPROFILE.Trim()) {
        $localHome = $env:USERPROFILE.Trim().TrimEnd('\')
    }
    if (-not $isSystem -and $localHome) {
        $log = Join-Path $localHome '.grok\logs\unified.jsonl'
        $acct = $null
        try { $acct = Split-Path -Leaf $localHome } catch { }
        return [pscustomobject]@{
            home_path   = $localHome
            log_path    = $(if (Test-Path -LiteralPath $log) { $log } else { $log })
            home_role   = 'interactive'
            acquisition = $(if (Test-Path -LiteralPath $log) { 'local-profile' } else { 'local-profile-missing' })
            account     = $acct
        }
    }
    # Service / SYSTEM: prefer the console interactive user home (no credential read).
    # Forced system-profile tests (BOB_WEEKLY_FORCE_SYSTEM_PROFILE) skip WMI auto-resolve
    # unless BOB_GROK_WEEKLY_USER_HOME was already handled above.
    $userHome = $null
    $account = $null
    $forceSystem = [bool]($env:BOB_WEEKLY_FORCE_SYSTEM_PROFILE -and ($env:BOB_WEEKLY_FORCE_SYSTEM_PROFILE -match '^(?i)1|true|yes|on$'))
    $liveSystem = $false
    try {
        $un = [string]$env:USERNAME
        if ($un -and ($un -eq 'SYSTEM' -or $un.EndsWith('$'))) { $liveSystem = $true }
    } catch { }
    if (-not $forceSystem -and $liveSystem) {
        try {
            $cs = Get-CimInstance -ClassName Win32_ComputerSystem -ErrorAction Stop
            if ($cs.UserName) {
                $parts = ([string]$cs.UserName) -split '\\'
                $account = if ($parts.Count -gt 1) { $parts[-1] } else { [string]$cs.UserName }
            }
        } catch { }
        if (-not $account) {
            try {
                $explorer = Get-CimInstance Win32_Process -Filter "Name='explorer.exe'" -ErrorAction SilentlyContinue |
                    Select-Object -First 1
                if ($explorer) {
                    $owner = Invoke-CimMethod -InputObject $explorer -MethodName GetOwner -ErrorAction SilentlyContinue
                    if ($owner -and $owner.User) { $account = [string]$owner.User }
                }
            } catch { }
        }
        if ($account) {
            $drive = if ($env:SystemDrive) { $env:SystemDrive } else { 'C:' }
            $cand = Join-Path $drive (Join-Path 'Users' $account)
            if (Test-Path -LiteralPath $cand) { $userHome = $cand }
        }
    }
    if ($userHome) {
        $log = Join-Path $userHome '.grok\logs\unified.jsonl'
        if (Test-Path -LiteralPath $log) {
            return [pscustomobject]@{
                home_path   = $userHome
                log_path    = $log
                home_role   = 'service'
                acquisition = 'interactive-profile'
                account     = $account
            }
        }
    }
    return [pscustomobject]@{
        home_path   = $localHome
        log_path    = $null
        home_role   = 'service'
        acquisition = 'system-profile-skipped'
        account     = $account
    }
}

function Get-BobWeeklyLogPath {
    # FR #6270: service/SYSTEM reads the signed-in interactive profile log when present.
    $resolved = Resolve-BobGrokWeeklyUserHome
    if ($resolved -and $resolved.log_path) { return [string]$resolved.log_path }
    if ($resolved -and $resolved.home_path -and $resolved.acquisition -ne 'system-profile-skipped') {
        return (Join-Path $resolved.home_path '.grok\logs\unified.jsonl')
    }
    if ($resolved -and $resolved.acquisition -eq 'system-profile-skipped') { return $null }
    if ($env:USERPROFILE) { return (Join-Path $env:USERPROFILE '.grok\logs\unified.jsonl') }
    return $null
}

function Format-BobTrayFuelStaleAge {
    <#
    .SYNOPSIS
      FR #5032: human age label for a stale peer Grok pool (never a confident current %).
    #>
    param([int]$AgeSec)
    if ($AgeSec -lt 0) { return 'stale' }
    if ($AgeSec -lt 120) { return ('stale {0}s' -f $AgeSec) }
    $mins = [int][math]::Floor($AgeSec / 60.0)
    if ($mins -lt 120) { return ('stale {0}m' -f $mins) }
    $hours = [int][math]::Floor($AgeSec / 3600.0)
    if ($hours -lt 48) { return ('stale {0}h' -f $hours) }
    $days = [int][math]::Floor($AgeSec / 86400.0)
    return ('stale {0}d' -f $days)
}

function Resolve-BobSeatMateWeekly {
    <#
    .SYNOPSIS
      Weekly % for a machine whose own Grok reading is stale/unmeasured (t785u): a seat-mate on the SAME Grok account
      (seat) whose reading is for the SAME weekly period (identical period_end instant) is the same pool.
    .OUTPUTS
      [int] or $null. Never used when the local reading is current (that stays authoritative, CAST IRON #150).
      FR #5032: mates marked fuel-stale (FuelStaleBy) are skipped.
    #>
    param([string]$MachineId, $LocalWeek, $Seats, $WeeklyBy, $PeriodEndBy, $FuelStaleBy = $null)
    if (-not $LocalWeek -or -not $LocalWeek.stale -or -not $LocalWeek.period_end) { return $null }
    $mine = $null
    try { $mine = [datetime]::Parse([string]$LocalWeek.period_end, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind).ToUniversalTime() } catch { return $null }
    foreach ($seat in @($Seats)) {
        $mates = @($seat.machines | ForEach-Object { [string]$_ })
        if ($mates -notcontains $MachineId) { continue }
        foreach ($sm in $mates) {
            if (-not $sm -or $sm -eq $MachineId) { continue }
            if ($FuelStaleBy -and $FuelStaleBy.ContainsKey($sm) -and $FuelStaleBy[$sm]) { continue }
            if (-not $WeeklyBy.ContainsKey($sm) -or $null -eq $WeeklyBy[$sm]) { continue }
            if (-not $PeriodEndBy.ContainsKey($sm) -or -not $PeriodEndBy[$sm]) { continue }
            try {
                $theirs = [datetime]::Parse([string]$PeriodEndBy[$sm], [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind).ToUniversalTime()
            } catch { continue }
            if ([math]::Abs(($theirs - $mine).TotalSeconds) -lt 2) { return [int]$WeeklyBy[$sm] }
        }
    }
    return $null
}

function Select-BobTrayFleetWeeklyPct {
    <#
    .SYNOPSIS
      FR #6267: when a digest is present, fleet Cursor/xAI weekly comes only from that
      machine's digest record. Non-digest candidates (peer peek, peCache, bridge) never
      paint a confident % and never fabricate zero for unknown.
    #>
    param(
        $DigestWeeklyPct,
        $NonDigestPct = $null,
        [switch]$DigestPresent
    )
    if ($DigestPresent) {
        if ($null -ne $DigestWeeklyPct -and (Test-BobTrayRemainingKnown $DigestWeeklyPct)) {
            return [pscustomobject]@{ remaining_pct = [int]$DigestWeeklyPct; source = 'digest' }
        }
        return [pscustomobject]@{ remaining_pct = $null; source = 'none' }
    }
    if ($null -ne $NonDigestPct -and (Test-BobTrayRemainingKnown $NonDigestPct)) {
        return [pscustomobject]@{ remaining_pct = [int]$NonDigestPct; source = 'fallback' }
    }
    return [pscustomobject]@{ remaining_pct = $null; source = 'none' }
}

function Resolve-BobTrayDigestAccountLabel {
    <#
    .SYNOPSIS
      FR #6267: prefer digest cursor_pools.account (or nick) over bob-seats.json labels
      such as hardcoded 'ntsa' when painting fleet Grok/xAI rows.
    #>
    param($DigestEnt, $SeatInfo = $null)
    if ($DigestEnt) {
        foreach ($row in @($DigestEnt.cursor_pools)) {
            if (-not $row) { continue }
            $acct = [string]$row.account
            if ($acct) { return $acct }
        }
        $nick = [string]$DigestEnt.nick
        if ($nick) { return $nick }
    }
    if ($SeatInfo) {
        if ($SeatInfo.label) { return [string]$SeatInfo.label }
        if ($SeatInfo.email) { return [string]$SeatInfo.email }
    }
    return $null
}

function Step-BobWeeklyPeriodForward {
    <#
    .SYNOPSIS
      A Grok weekly reading whose period has ended is not a current figure (t785u).
    .NOTES
      The Grok CLI only logs 'billing: fetched credits config' while it is used. After the weekly period rolls over the
      last event describes the PREVIOUS period: its % is not this week's, and its period_end is in the past (the tray hid
      the whole row and the digest carried a stale 8% + a past reset). The weekly clock is exact (7 days), so the
      reading is rolled to the current period: remaining_pct = $null (unmeasured, never invented), period_end = the next
      reset, stale = $true (last_remaining_pct / last_period_end keep the old values). Current readings pass through.
    #>
    param($Weekly, [datetime]$UtcNow = [datetime]::UtcNow)
    if (-not $Weekly -or -not $Weekly.period_end) { return $Weekly }
    $pe = $null
    try { $pe = [datetime]::Parse([string]$Weekly.period_end, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind).ToUniversalTime() } catch { return $Weekly }
    $now = $UtcNow.ToUniversalTime()
    if ($pe -gt $now) { return $Weekly }
    $weeks = [int][math]::Ceiling(($now - $pe).TotalDays / 7.0)
    if ($weeks -lt 1) { $weeks = 1 }
    $next = $pe.AddDays(7 * $weeks)
    if ($next -le $now) { $next = $next.AddDays(7) }
    return [pscustomobject]@{
        remaining_pct      = $null
        used_pct           = $null
        fetched_at         = [string]$Weekly.fetched_at
        period_end         = $next.ToString('o')
        source             = ([string]$Weekly.source + ':period-rolled')
        kind               = 'weekly'
        format             = [string]$Weekly.format
        stale              = $true
        last_remaining_pct = $Weekly.remaining_pct
        last_period_end    = [string]$Weekly.period_end
    }
}

function Format-BobPeerPoolHeading {
    <#
      Peer row. A published xAI meter names provider, window, and direction.
      A bare percent stays unlabeled. The seat alias is not the meter account.
    #>
    param(
        [string]$MachineId,
        [string]$SeatLabel = '',
        $RemainingPct = $null,
        [string]$ResetLabel = '',
        [bool]$FuelStale = $false,
        [string]$Provider = '',
        [string]$Window = '',
        [string]$Direction = '',
        $UsedPct = $null,
        [string]$Account = '',
        [string]$PeriodEnd = '',
        [string]$Source = ''
    )
    $id = ([string]$MachineId).ToUpperInvariant()
    if ($Provider -and $Direction) {
        $win = if ($Window) { $Window } else { 'weekly' }
        $bits = @($id, $Provider, $win, $Direction)
        if ($null -ne $RemainingPct -and [string]$RemainingPct -ne '' -and $Direction -eq 'remaining') {
            $bits += ('{0}%' -f [int]$RemainingPct)
        }
        if ($null -ne $UsedPct -and [string]$UsedPct -ne '') {
            $bits += ('used {0}%' -f [int]$UsedPct)
        }
        if ($Account) { $bits += ('account {0}' -f $Account) }
        if ($PeriodEnd) { $bits += ('reset {0}' -f $PeriodEnd) }
        elseif ($ResetLabel) { $bits += [string]$ResetLabel }
        if ($FuelStale) { $bits += '[stale]' }
        if ($Source) { $bits += [string]$Source }
        return ($bits -join '  ')
    }
    $name = $id
    if ($SeatLabel) { $name = ('{0}  -  {1}' -f $id, $SeatLabel) }
    $line = $name
    if (-not $FuelStale -and $null -ne $RemainingPct -and [string]$RemainingPct -ne '') {
        $line = ('{0} ({1}%)' -f $name, [int]$RemainingPct)
    }
    if ($FuelStale) { $line = ('{0} [stale]' -f $line) }
    if ($ResetLabel -and (($null -ne $RemainingPct -and [string]$RemainingPct -ne '') -or $FuelStale)) {
        $line = ('{0} - {1}' -f $line, $ResetLabel)
    }
    return $line
}



function Test-BobTrayHttpPoolError {
    <#
    .SYNOPSIS
      FR #8049: true when the meter error is a raw HTTP / provider-http status (never paint it).
    #>
    param([string]$Error)
    $e = ([string]$Error).Trim()
    if (-not $e) { return $false }
    if ($e -match '(?i)^provider-http-\d{3}$') { return $true }
    if ($e -match '^\d{3}$') { return $true }
    if ($e -match '(?i)^HTTP\s*\d{3}$') { return $true }
    return $false
}

function Get-BobTrayCursorHeadingArgs {
    <#
    .SYNOPSIS
      FR #7907: optional Format-BobTrayXaiWeeklyRow params from machines.<id> only.
    #>
    param($Node)
    $out = @{}
    if (-not $Node) { return $out }
    $map = @{
        cursor_account        = 'CursorAccount'
        cursor_account_user   = 'CursorAccountUser'
        cursor_account_source = 'CursorAccountSource'
    }
    foreach ($name in @($map.Keys)) {
        $prop = $null
        try { $prop = $Node.PSObject.Properties[$name] } catch { $prop = $null }
        if ($null -eq $prop) { continue }
        $out[$map[$name]] = [string]$prop.Value
    }
    return $out
}

function Format-BobTrayXaiWeeklyRow {
    <#
    .SYNOPSIS
      FR #6285 / #7498: one TipForm/Status xAI weekly row from digest machines.<m>.xai_weekly only.
    .NOTES
      remaining_pct is the digest meter value (never recomputed from used, never local log).
      fresh=false => stale mark (age_s / fetched_at) + error when present; last % only with that mark.
      FR #7498: age_s > 120 or fetched_at older than 2 minutes forces stale even if meter.fresh.
      FR #7580 -AsPublished: TipForm/Status digest paint trusts meter.fresh as published (no local age).
      null meter => clear 'no reading' (never empty bar, never another source).
      FR #6314 / FR #7345: grok-login-expired or xai_auth=expired expands to
      'xAI sign-in expired, sign in once on <m>' (channel xAI weekly row, red [stale]).
      FR #8049: provider-http-N / bare HTTP status codes are never painted in the heading;
      keep last % and show [stale] only when the meter is genuinely stale.
      .error stays the class string for diagnostics.
    #>
    param(
        [string]$MachineId,
        $XaiWeekly = $null,
        [string]$NoReadingReason = '',
        [switch]$AsPublished,
        [string]$CursorAccount,
        [string]$CursorAccountUser,
        [string]$CursorAccountSource
    )
    $id = ([string]$MachineId).ToUpperInvariant()
    if ($null -eq $XaiWeekly) {
        $why = if ($NoReadingReason) { [string]$NoReadingReason } else { 'digest xai_weekly null' }
        return [pscustomobject]@{
            heading       = ('{0}  unknown  ({1})' -f $id, $why)
            remaining_pct = $null
            fuel_stale    = $false
            bar_pct       = $null
            account       = $null
            period_end    = $null
            reset_label   = $null
            error         = $why
            source        = 'none'
        }
    }
    $pct = ConvertTo-BobTrayIntOrNull $XaiWeekly.remaining_pct
    $wk = $null
    try {
        if ($null -ne $XaiWeekly.PSObject.Properties['weekly_known']) { $wk = $XaiWeekly.weekly_known }
    } catch { $wk = $null }
    $errEarly = ''
    try { if ($XaiWeekly.error) { $errEarly = [string]$XaiWeekly.error } } catch { }
    if (-not (Test-BobTrayPoolHasRealRemaining -Remaining $pct -Error $errEarly -WeeklyKnown $wk)) {
        $pct = $null
    }
    $hasFetchedAt = $false
    try {
        if ($XaiWeekly.fetched_at -and -not [string]::IsNullOrWhiteSpace([string]$XaiWeekly.fetched_at)) {
            $hasFetchedAt = $true
        }
    } catch { $hasFetchedAt = $false }
    $fresh = $null
    try {
        if ($null -ne $XaiWeekly.PSObject.Properties['fresh']) {
            $fresh = [bool]$XaiWeekly.fresh
        }
    } catch { $fresh = $true }
    $fetchedAt = ''
    try { if ($XaiWeekly.fetched_at) { $fetchedAt = [string]$XaiWeekly.fetched_at } } catch { }
    if (-not $AsPublished) {
        # FR #7299 / #7326: missing fetched_at is stale (never default fresh=true).
        # FR #7510: fetched_at older than Get-BobPoolStaleAfterSec (2 min) is stale even when fresh=true.
        if (-not $fetchedAt) { $fresh = $false }
        elseif (Get-Command Get-BobPoolReadingFreshness -ErrorAction SilentlyContinue) {
            try {
                $frAge = Get-BobPoolReadingFreshness -FetchedAt $fetchedAt
                if ($frAge -and [string]$frAge.state -ne 'fresh') { $fresh = $false }
            } catch { }
        }
    }
    elseif ($null -eq $fresh) {
        # FR #7580: digest omitted fresh — do not invent local age stale.
        $fresh = $true
    }
    $err = ''
    try { if ($XaiWeekly.error) { $err = [string]$XaiWeekly.error } } catch { }
    # FR #6314 / #7345: expand login-expired on the channel xAI weekly row (not a per-seat alert).
    $errDisplay = $err
    $midLower = ([string]$MachineId).ToLowerInvariant()
    if (-not $midLower) { $midLower = ([string]$id).ToLowerInvariant() }
    $xaiAuth = ''
    try { if ($XaiWeekly.xai_auth) { $xaiAuth = [string]$XaiWeekly.xai_auth } } catch { }
    $expiredSignin = ($err -eq 'grok-login-expired') -or ($xaiAuth -eq 'expired')
    if ($expiredSignin) {
        $who = if ($midLower) { $midLower } else { 'this machine' }
        $errDisplay = ('xAI sign-in expired, sign in once on {0}' -f $who)
        $fresh = $false
    }
    # FR #8049: never paint raw HTTP / provider-http status into the pool row.
    elseif (Test-BobTrayHttpPoolError -Error $err) {
        $errDisplay = ''
    }
    $age = $null
    try {
        if ($null -ne $XaiWeekly.age_s -and [string]$XaiWeekly.age_s -ne '') {
            $age = [int]$XaiWeekly.age_s
        }
    } catch { $age = $null }
    if ($null -eq $age -and $XaiWeekly.fetched_at) {
        try {
            $age = Get-BobLastSeenAgeSec -Record ([pscustomobject]@{ lastSeen = [string]$XaiWeekly.fetched_at })
        } catch { $age = $null }
    }
    $acct = ''
    try { if ($XaiWeekly.account) { $acct = [string]$XaiWeekly.account } } catch { }
    $periodEnd = ''
    try { if ($XaiWeekly.period_end) { $periodEnd = [string]$XaiWeekly.period_end } } catch { }
    if (-not $AsPublished) {
        # FR #7498: age_s > 120 or fetched_at older than 2 minutes (UTC) => force stale
        # even when meter.fresh was true (display must not treat aged remaining as live).
        if ($null -ne $age -and [int]$age -gt 120) {
            $fresh = $false
        }
        # FR #7522: recompute freshness with remaining + period_end (0% + future reset is not stale).
        try {
            $fr = Get-BobPoolReadingFreshness -FetchedAt $fetchedAt -RemainingPct $pct -PeriodEnd $periodEnd
            if ($fr -and $fr.state -eq 'fresh') { $fresh = $true }
            elseif ($fr -and $fr.state -eq 'stale') { $fresh = $false }
        } catch { }
    }
    $resetLabel = $null
    if ($periodEnd) {
        try {
            $resetLabel = Format-BobResetLabel -PeriodEnd $periodEnd -FetchedAt $null
        } catch { $resetLabel = $null }
    }
    $parts = @()
    if ($id) { $parts += [string]$id }
    # [stale] stays next to the machine name so the red token is on screen.
    if (-not $fresh) { $parts += (Format-BobTrayStaleToken) }
    # FR #7372: machine, percent left, account, reset only (one xAI weekly pool).
    if ($null -ne $pct) {
        $parts += ('{0}% left' -f [int]$pct)
    } else {
        $parts += 'unknown'
        if ($errDisplay) { $parts += ('({0})' -f $errDisplay) }
        elseif ($NoReadingReason) { $parts += ('({0})' -f [string]$NoReadingReason) }
    }
    # FR #7595: [stale] sits immediately after the %, then account, then the timer.
    # A 0% pool with a known future reset is never stale.
    # FR #6285: the heading keeps the last %. The bar is empty while the row is stale.
    if (-not $fresh -and $null -ne $pct) {
        if (Test-BobPoolExhaustedUntilReset -RemainingPct $pct -PeriodEnd $periodEnd) { $fresh = $true }
    }
    if ($null -ne $pct) {
        $pctBit = ('{0}% left' -f [int]$pct)
        if (-not $fresh) { $pctBit = [string]$pctBit }
        # Replace the percent part already pushed above.
        if ($parts.Count -gt 0 -and [string]$parts[-1] -like '*% left') { $parts[-1] = $pctBit }
        else { $parts += $pctBit }
    } elseif (-not $fresh) {
        if ($errDisplay -and ($parts -notcontains $errDisplay)) { $parts += $errDisplay }
    }
    if ($acct) { $parts += [string]$acct }
    if (-not $fresh -and $errDisplay -and ($null -ne $pct)) { $parts += $errDisplay }
    if ($resetLabel -and ($null -ne $pct -or -not $fresh)) {
        $parts += [string]$resetLabel
    }
    # FR #10002: do not append a Cursor account or api_key suffix. Grok account above stays.
    return [pscustomobject]@{
        heading       = ($parts -join '  ')
        remaining_pct = $pct
        fuel_stale    = (-not $fresh)
        bar_pct       = $(if ($fresh -and $null -ne $pct) { $pct } else { $null })
        account       = $(if ($acct) { $acct } else { $null })
        period_end    = $(if ($periodEnd) { $periodEnd } else { $null })
        reset_label   = $resetLabel
        error         = $(if ($err) { $err } else { $null })
        source        = 'digest-xai_weekly'
    }
}


function Test-BobTrayDigestEarOffline {
    <#
    .SYNOPSIS
      FR #9144: True when a digest/pools machine node reports ear offline (online=false / I am offline).
    #>
    param($Node)
    if (-not $Node) { return $false }
    try {
        if ($null -ne $Node.online -and [bool]$Node.online -eq $false) { return $true }
    } catch { }
    try {
        $st = [string]$Node.status
        if ($st -and ($st -match '(?i)i am offline|(?i)^\s*offline\s*$')) { return $true }
    } catch { }
    return $false
}

function Get-BobTrayIrcBobServiceStatus {
    <#
    .SYNOPSIS
      FR #9144 / #9496 / #9743 / #9863: local ircBob Status
      (Running/Running-no-child/Running-duplicate/Paused/Stopped/missing/skipped).
      Token-free. Running-no-child when nssm says Running but bob-ear.exe / irc_agent is absent.
      Running-duplicate when more than one bob-ear / irc_agent child shares the machine (FR #9743).
      Paused = NSSM AppThrottle after unexpected ear death (FR #9863); heal with Resume/Restart, never Stop-Process.
    #>
    if ($env:OS -notmatch 'Windows') { return 'skipped' }
    try {
        $svc = Get-Service -Name 'ircBob' -ErrorAction SilentlyContinue
        if (-not $svc) { return 'missing' }
        $st = [string]$svc.Status
        if ($st -ieq 'Running') {
            # FR #10807 / #8891: bounded WMI — never scan every Win32_Process.
            $child = 0
            $wmiSec = 3
            try {
                $earRows = @(Get-BobWin32ProcessTimed -WqlWhere "Name='bob-ear.exe'" -TimeoutSec $wmiSec)
                $child += @($earRows).Count
            } catch { }
            try {
                foreach ($row in @(Get-BobWin32ProcessTimed -WqlWhere "Name='python.exe'" -TimeoutSec $wmiSec)) {
                    $cmd = [string]$row.CommandLine
                    if ($cmd -and $cmd -match 'irc_agent\.py' -and $cmd -match 'bobiverse') { $child++ }
                }
            } catch { }
            if ($child -lt 1) { return 'Running-no-child' }
            if ($child -gt 1) { return 'Running-duplicate' }
        }
        return $st
    } catch {
        return 'error'
    }
}

function Resolve-BobTrayDigestFailNote {
    <#
    .SYNOPSIS
      FR #9144 / #9496: Prefer ear-offline wording over GetResponse unreachable when ear is down.
      Running-no-child (nssm Running, no bob-ear process) paints ear-offline.
      Running-duplicate (FR #9743) also paints ear-offline so a dead twin cannot hide.
    #>
    param(
        [string]$DigestErr,
        $Doc,
        [string]$LocalMachineId = '',
        [string]$IrcBobStatus = ''
    )
    $err = [string]$DigestErr
    if ($err.Length -gt 240) { $err = $err.Substring(0, 240) }
    $svc = ([string]$IrcBobStatus).Trim()
    # Exact Running/skipped/missing/error stay non-offline; Running-no-child,
    # Running-duplicate and Stopped paint ear-offline.
    if ($svc -and $svc -notmatch '(?i)^(Running|skipped|missing|error)?$') {
        return ('digest ear-offline: ircBob Status={0}; HTTP fail: {1}' -f $svc, $err)
    }
    $hit = $false
    $localHit = $false
    if ($Doc -and $Doc.machines) {
        try {
            foreach ($prop in @($Doc.machines.PSObject.Properties)) {
                if (Test-BobTrayDigestEarOffline -Node $prop.Value) {
                    $hit = $true
                    if ($LocalMachineId -and ([string]$prop.Name -ieq $LocalMachineId)) {
                        $localHit = $true
                        return ('digest ear-offline: {0} online=false (HTTP fail: {1})' -f $prop.Name, $err)
                    }
                }
            }
        } catch { }
    }
    if ($localHit -or $hit) {
        return ('digest ear-offline: digest shows machine(s) offline (HTTP fail: {0})' -f $err)
    }
    return ('digest unreachable: {0}' -f $err)
}

function Get-BobTrayHoverXaiPoolLabel {
    <#
    .SYNOPSIS
      FR #8987 / BOB-HOVER-XAI: NotifyIcon hover labels the xAI weekly pool "xAI"
      (never "SG"). Premium stays "P+".
    #>
    param([string]$SubscriptionTierDisplay = '')
    $t = [string]$SubscriptionTierDisplay
    if ($t -match 'Premium') { return 'P+' }
    if ($t -match 'SuperGrok' -or $t -match '(?i)^xAI' -or -not $t) { return 'xAI' }
    if ($t -eq 'SG') { return 'xAI' }
    $out = $t
    if ($out.Length -gt 8) { $out = $out.Substring(0, 8) }
    if ($out -eq 'SG') { return 'xAI' }
    return $out
}

function Format-BobTrayHoverXaiShort {
    <#
    .SYNOPSIS
      FR #8987: hover NotifyIcon.Text short line - xAI label + same remaining_pct as Status.
    #>
    param(
        [string]$TierLabel = 'xAI',
        $RemainingPct = $null,
        [int]$RunningCount = 0,
        [string]$IdleCaption = ''
    )
    $tier = Get-BobTrayHoverXaiPoolLabel -SubscriptionTierDisplay $TierLabel
    if ($tier -eq '?' -or -not $tier) { $tier = 'xAI' }
    if ($RunningCount -le 0) {
        if ($IdleCaption -match 'needs_human') { $short = '{0} idle · needs_human queue' -f $tier }
        elseif ($IdleCaption) { $short = '{0} idle · offerable=0' -f $tier }
        elseif ($null -eq $RemainingPct -or [string]$RemainingPct -eq '') { $short = '{0} idle' -f $tier }
        else { $short = '{0} idle  {1}%' -f $tier, [int]$RemainingPct }
    }
    elseif ($null -eq $RemainingPct -or [string]$RemainingPct -eq '') {
        $short = '{0} {1} run' -f $tier, $RunningCount
    }
    else {
        $short = '{0} {1} run  {2}%' -f $tier, $RunningCount, [int]$RemainingPct
    }
    if ($short.Length -gt 63) { $short = $short.Substring(0, 63) }
    return $short
}

function Select-BobTrayXaiWeeklyFromDigestNode {

    <#
    .SYNOPSIS
      FR #6285: return machines.<m>.xai_weekly only. Ignore node.weekly / local log.
    #>
    param($Node)
    if (-not $Node) { return $null }
    try {
        $names = @($Node.PSObject.Properties.Name)
        if ($names -notcontains 'xai_weekly') { return $null }
        return $Node.xai_weekly
    } catch {
        return $null
    }
}

function Get-BobWeeklyRemaining {
    [CmdletBinding()]
    param([string]$LogPath, [datetime]$UtcNow = [datetime]::UtcNow)
    $w = Get-BobWeeklyRemainingRaw -LogPath $LogPath
    if (-not $w) { return $null }
    return (Step-BobWeeklyPeriodForward -Weekly $w -UtcNow $UtcNow)
}

function Get-BobWeeklyRemainingRaw {
    <#
    .SYNOPSIS
      Parse Grok CLI weekly remaining from unified.jsonl billing events.
    .NOTES
      FR #427: Grok 1.0.41 removed creditUsagePercent; keep period_end even when
      remaining_pct is unknown. Legacy ≤1.0.40 still uses creditUsagePercent.
      prepaidBalance/onDemandUsed/onDemandCap are .val objects on 1.0.41 — we do
      not invent a weekly % from them (out of scope: on-demand-only billing).
    #>
    [CmdletBinding()]
    param([string]$LogPath)
    if (-not $LogPath) { $LogPath = Get-BobWeeklyLogPath }
    if (-not $LogPath -or -not (Test-Path $LogPath)) { return $null }
    $raw = $null
    try {
        $fs = [IO.File]::Open($LogPath, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
        try {
            $pos = $fs.Length
            $chunk = 1MB
            while ($pos -gt 0 -and -not $raw) {
                $take = [int64][Math]::Min($chunk, $pos)
                $pos = $pos - $take
                [void]$fs.Seek($pos, [IO.SeekOrigin]::Begin)
                $buf = New-Object byte[] $take
                $n = $fs.Read($buf, 0, $take)
                $text = [Text.Encoding]::UTF8.GetString($buf, 0, $n)
                $lines = $text -split "`r?`n"
                $start = 0
                if ($pos -gt 0) { $start = 1 }
                for ($i = $lines.Length - 1; $i -ge $start; $i--) {
                    $ln = $lines[$i]
                    if ($ln -and $ln.Contains('billing: fetched credits config')) {
                        $raw = $ln.Trim()
                        break
                    }
                }
            }
        }
        finally { $fs.Dispose() }
    }
    catch { return $null }
    if (-not $raw) { return $null }
    try {
        $j = $raw | ConvertFrom-Json
        $cfg = $null
        if ($j.ctx -and $j.ctx.config) { $cfg = $j.ctx.config }
        elseif ($j.config) { $cfg = $j.config }
        if (-not $cfg) { return $null }
        $ptype = $null
        if ($cfg.currentPeriod -and $cfg.currentPeriod.type) { $ptype = [string]$cfg.currentPeriod.type }
        # Weekly only: accept WEEKLY or USAGE_PERIOD_TYPE_WEEKLY (Grok 1.0.41 enum).
        if (-not $ptype -or ($ptype -notmatch 'WEEKLY')) { return $null }
        $periodEnd = $null
        if ($cfg.currentPeriod -and $cfg.currentPeriod.end) { $periodEnd = [string]$cfg.currentPeriod.end }
        $fetchedAt = [string]$j.ts

        # Legacy Grok ≤1.0.40: scalar creditUsagePercent at config root.
        $usedRaw = $cfg.creditUsagePercent
        if ($null -ne $usedRaw -and -not [string]::IsNullOrWhiteSpace([string]$usedRaw)) {
            $used = [double]$usedRaw
            if ($used -lt 0 -or $used -gt 100) { return $null }
            $remain = [int][math]::Round(100.0 - $used)
            if ($remain -lt 0) { $remain = 0 }
            if ($remain -gt 100) { $remain = 100 }
            return [pscustomobject]@{
                remaining_pct = $remain
                used_pct      = [int][math]::Round($used)
                fetched_at    = $fetchedAt
                period_end    = $periodEnd
                source        = 'unified.jsonl:billing:creditUsagePercent'
                kind          = 'weekly'
                format        = 'legacy-1.0.40'
            }
        }

        # Grok 1.0.41+: no creditUsagePercent. Keep period_end for tray countdown;
        # do not invent remaining_pct from prepaidBalance/onDemand* (ambiguous).
        # Presence of prepaidBalance / onDemandUsed / onDemandCap marks the new shape.
        $has141 = $false
        foreach ($k in @('prepaidBalance', 'onDemandUsed', 'onDemandCap', 'isUnifiedBillingUser')) {
            if ($null -ne $cfg.PSObject.Properties[$k]) { $has141 = $true; break }
        }
        if (-not $has141 -and -not $periodEnd) {
            # Old-shaped event missing usage and end → nothing useful.
            return $null
        }
        return [pscustomobject]@{
            remaining_pct = $null
            used_pct      = $null
            fetched_at    = $fetchedAt
            period_end    = $periodEnd
            source        = 'unified.jsonl:billing:grok-1.0.41-period'
            kind          = 'weekly'
            format        = 'grok-1.0.41'
        }
    }
    catch { return $null }
}

function Get-BobCursorOverspendState {
    # none | over (on-demand spend > 0) | at-limit (spend reached the limit) | unknown (no spend data)
    param($UsedCents, $LimitCents, $OverageGbp, $OverageUsd)
    $c = $null
    if ($null -ne $UsedCents -and [string]$UsedCents -ne '') { try { $c = [double]$UsedCents } catch { } }
    if ($null -eq $c -and $null -ne $OverageUsd -and [string]$OverageUsd -ne '') { try { $c = [double]$OverageUsd * 100.0 } catch { } }
    if ($null -eq $c -and $null -ne $OverageGbp -and [string]$OverageGbp -ne '') { try { $c = [double]$OverageGbp * 100.0 } catch { } }
    if ($null -eq $c) { return 'unknown' }
    if ($c -le 0) { return 'none' }
    if ($null -ne $LimitCents -and [string]$LimitCents -ne '') {
        try { if ([double]$LimitCents -gt 0 -and $c -ge [double]$LimitCents) { return 'at-limit' } } catch { }
    }
    return 'over'
}

function Get-BobTrayDigestMachineSummary {
    # Digest machines.<id> -> grok pools (grok-weekly/grok-chat with period_end), cursor pools and overspend.
    param($Digest, [string]$MachineId)
    $r = [pscustomobject]@{ grok_pools = @(); cursor_pools = @(); overspend_gbp = $null; overspend_state = $null }
    if (-not $Digest -or -not $Digest.machines -or -not $MachineId) { return $r }
    $ent = $null
    foreach ($p in @($Digest.machines.PSObject.Properties)) {
        if ([string]$p.Name -ieq $MachineId) { $ent = $p.Value; break }
    }
    if (-not $ent) { return $r }
    $grok = @(); $cur = @()
    foreach ($row in @($ent.cursor_pools)) {
        if (-not $row) { continue }
        $rid = [string]$row.id
        if (-not $rid) { $rid = [string]$row.group_id }
        $rem = $row.remaining
        if ($null -eq $rem) { $rem = $row.remaining_pct }
        $item = [pscustomobject]@{ id = $rid; label = $(if ($row.label) { [string]$row.label } else { $rid }); remaining_pct = $rem; period_end = $(if ($row.period_end) { [string]$row.period_end } else { $null }) }
        if ($rid -in @('grok-weekly', 'grok-chat', 'sand')) { $grok += ,$item } else { $cur += ,$item }
    }
    $r.grok_pools = $grok
    $r.cursor_pools = $cur
    if ($null -ne $ent.overage_gbp -and [string]$ent.overage_gbp -ne '') { try { $r.overspend_gbp = [double]$ent.overage_gbp } catch { } }
    if ($ent.overspend_state) { $r.overspend_state = [string]$ent.overspend_state }
    return $r
}

function ConvertTo-BobCursorUsageDoc {
    param($j)
    if (-not $j) { return $null }
    $remain = $null
    $used = $null
    $overGbp = $null
    $overUsd = $null
    $cents = $null
    # remaining_pct / used_pct are Spending Cursor Models (not Sand).
    if ($null -ne $j.remaining_pct -and [string]$j.remaining_pct -ne '') {
        $remain = [int]$j.remaining_pct
    }
    if ($null -ne $j.used_pct -and [string]$j.used_pct -ne '') { $used = [double]$j.used_pct }
    if ($null -eq $used) {
        if ($null -ne $j.percentUsed) { $used = [double]$j.percentUsed }
        elseif ($null -ne $j.creditUsagePercent) { $used = [double]$j.creditUsagePercent }
    }
    if ($null -eq $remain -and $null -ne $used) {
        $remain = [int][math]::Round(100.0 - [double]$used)
    }
    # Legacy: usagePercent without used_pct was Sand — do not map to Cursor Models remaining.
    if ($null -ne $j.overage_gbp -and [string]$j.overage_gbp -ne '') { $overGbp = [double]$j.overage_gbp }
    if ($null -ne $j.overage_usd -and [string]$j.overage_usd -ne '') { $overUsd = [double]$j.overage_usd }
    if ($null -ne $j.on_demand_used_cents -and [string]$j.on_demand_used_cents -ne '') { $cents = [int]$j.on_demand_used_cents }
    $odLimit = $null
    $odRemain = $null
    $odUsedPct = $null
    if ($null -ne $j.on_demand_limit_cents -and [string]$j.on_demand_limit_cents -ne '') {
        try { $odLimit = [int]$j.on_demand_limit_cents } catch { }
    }
    if ($null -ne $j.on_demand_remaining_pct -and [string]$j.on_demand_remaining_pct -ne '') {
        try { $odRemain = [int]$j.on_demand_remaining_pct } catch { }
    }
    if ($null -ne $j.on_demand_used_pct -and [string]$j.on_demand_used_pct -ne '') {
        try { $odUsedPct = [int]$j.on_demand_used_pct } catch { }
    }
    if ($null -eq $remain -and $null -eq $used -and $null -eq $overGbp -and $null -eq $overUsd -and $null -eq $odRemain) { return $null }
    if ($null -ne $remain) {
        if ($remain -lt 0) { $remain = 0 }
        if ($remain -gt 100) { $remain = 100 }
    }
    if ($null -eq $used -and $null -ne $remain) { $used = 100 - $remain }
    $periodEnd = $null
    if ($j.period_end) { $periodEnd = [string]$j.period_end }
    $sandUsed = $null
    $sandRemain = $null
    $sandExhausted = $null
    $sandPeriodEnd = $null
    if ($null -ne $j.sand_used_pct -and [string]$j.sand_used_pct -ne '') { $sandUsed = [int]$j.sand_used_pct }
    if ($null -ne $j.sand_remaining_pct -and [string]$j.sand_remaining_pct -ne '') { $sandRemain = [int]$j.sand_remaining_pct }
    if ($null -ne $j.sand_exhausted -and [string]$j.sand_exhausted -ne '') {
        try { $sandExhausted = [bool]$j.sand_exhausted } catch { $sandExhausted = $null }
    }
    if ($j.sand_period_end) { $sandPeriodEnd = [string]$j.sand_period_end }
    $spendGroups = @()
    if ($j.cursor_spending_groups) {
        foreach ($g in @($j.cursor_spending_groups)) {
            if (-not $g) { continue }
            $spendGroups += ,[pscustomobject]@{
                id             = $(if ($g.id) { [string]$g.id } else { $null })
                label          = $(if ($g.label) { [string]$g.label } else { $null })
                used_pct       = $(if ($null -ne $g.used_pct -and [string]$g.used_pct -ne '') { [int]$g.used_pct } else { $null })
                remaining_pct  = $(if ($null -ne $g.remaining_pct -and [string]$g.remaining_pct -ne '') { [int]$g.remaining_pct } else { $null })
                source         = $(if ($g.source) { [string]$g.source } else { $null })
            }
        }
    }
    return [pscustomobject]@{
        remaining_pct = $(if ($null -eq $remain) { $null } else { [int]$remain })
        used_pct      = $(if ($null -eq $used) { $null } else { [int][math]::Round([double]$used) })
        cursor_spending_groups = @($spendGroups)
        overage_gbp   = $overGbp
        overage_usd   = $overUsd
        on_demand_used_cents = $cents
        on_demand_limit_cents = $odLimit
        on_demand_remaining_pct = $odRemain
        on_demand_used_pct = $odUsedPct
        on_demand_enabled = $(if ($null -ne $j.on_demand_enabled -and [string]$j.on_demand_enabled -ne '') { [bool]$j.on_demand_enabled } else { $null })
        bonus_spend_cents = $(if ($null -ne $j.bonus_spend_cents -and [string]$j.bonus_spend_cents -ne '') { [int]$j.bonus_spend_cents } else { $null })
        remaining_bonus = $(if ($null -ne $j.remaining_bonus -and [string]$j.remaining_bonus -ne '') { [bool]$j.remaining_bonus } else { $null })
        bonus_tooltip = $(if ($j.bonus_tooltip) { [string]$j.bonus_tooltip } else { $null })
        overage_source = $(if ($j.overage_source) { [string]$j.overage_source } else { $null })
        overspend_state = $(if ($j.overspend_state) { [string]$j.overspend_state } else { (Get-BobCursorOverspendState -UsedCents $cents -LimitCents $odLimit -OverageGbp $overGbp -OverageUsd $overUsd) })
        period_end    = $periodEnd
        sand_used_pct = $sandUsed
        sand_remaining_pct = $sandRemain
        sand_exhausted = $sandExhausted
        sand_period_end = $sandPeriodEnd
        fetched_at    = $(if ($j.fetched_at) { [string]$j.fetched_at } elseif ($j.ts) { [string]$j.ts } else { $null })
        source        = 'cursor-agent'
        kind          = 'weekly'
    }
}

function ConvertTo-BobCursorSpendingPctPoints {
    param($Raw)
    if ($null -eq $Raw -or [string]$Raw -eq '') { return $null, $null }
    try {
        $usedF = [double]$Raw
        $usedI = [int][math]::Round($usedF)
        $remain = [int][math]::Round(100.0 - $usedF)
        return $usedI, $remain
    }
    catch { return $null, $null }
}

function ConvertTo-BobCursorSandPct {
    # FR #4802: usagePercent is percentage points 0-100 (same as SpendingPctPoints).
    # Never rescale <=1 as a fraction (0.99% used must not become 99% used).
    param($Raw)
    return ConvertTo-BobCursorSpendingPctPoints $Raw
}

function Get-BobCursorSpendingFromApiFixture {
    param([string]$Path)
    if (-not $Path -or -not (Test-Path $Path)) { return $null }
    try {
        $fix = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
    }
    catch { return $null }
    $period = $fix.period
    $sand = $fix.sand
    $pu = $null
    if ($period -and $period.planUsage) { $pu = $period.planUsage }
    $autoUsed = $autoRemain = $apiUsed = $apiRemain = $null
    if ($pu) {
        $autoUsed, $autoRemain = ConvertTo-BobCursorSpendingPctPoints $pu.autoPercentUsed
        $apiUsed, $apiRemain = ConvertTo-BobCursorSpendingPctPoints $pu.apiPercentUsed
    }
    $sandUsed = $sandRemain = $null
    if ($sand) {
        $sandRaw = $sand.usagePercent
        if ($null -eq $sandRaw -or [string]$sandRaw -eq '') { $sandRaw = $sand.percentUsed }
        $sandUsed, $sandRemain = ConvertTo-BobCursorSandPct $sandRaw
    }
    $groups = @(
        [pscustomobject]@{ id = 'grok-chat'; label = 'grok chat'; used_pct = $sandUsed; remaining_pct = $sandRemain; source = 'GetSandUsageStatus.usagePercent' }
        [pscustomobject]@{ id = 'high-cost-models'; label = 'high cost models'; used_pct = $apiUsed; remaining_pct = $apiRemain; source = 'GetCurrentPeriodUsage.planUsage.apiPercentUsed' }
        [pscustomobject]@{ id = 'auto'; label = 'Low cost models'; used_pct = $autoUsed; remaining_pct = $autoRemain; source = 'GetCurrentPeriodUsage.planUsage.autoPercentUsed' }
    )
    $periodEnd = $null
    if ($period -and $period.billingCycleEnd) {
        $periodEnd = [string]$period.billingCycleEnd
        # Cursor sends epoch milliseconds; the digest/tray want ISO-8601 (same as Get-CursorAgentUsage.py).
        $ms = 0.0
        if ([double]::TryParse($periodEnd, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$ms) -and $ms -gt 10000000000) {
            $periodEnd = [DateTimeOffset]::FromUnixTimeMilliseconds([long]$ms).UtcDateTime.ToString('yyyy-MM-ddTHH:mm:ssZ')
        }
    }
    $cents = $null
    $limitCents = $null
    if ($period -and $period.spendLimitUsage) {
        if ($null -ne $period.spendLimitUsage.individualUsed) {
            try { $cents = [int][math]::Round([double]$period.spendLimitUsage.individualUsed) } catch { }
        }
        if ($null -ne $period.spendLimitUsage.individualLimit) {
            try { $limitCents = [int][math]::Round([double]$period.spendLimitUsage.individualLimit) } catch { }
        }
    }
    $overageUsd = $overageGbp = $null
    if ($null -ne $cents) {
        $overageUsd = [math]::Round($cents / 100.0, 2)
        $rateEnv = [string]$env:BOB_CURSOR_USD_GBP_RATE
        if ($rateEnv) {
            try {
                $rate = [double]$rateEnv
                if ($rate -gt 0) { $overageGbp = [math]::Round($overageUsd * $rate, 2) }
            }
            catch { }
        }
    }
    $out = [ordered]@{
        ok                     = $true
        source                 = 'cursor-agent'
        kind                   = 'weekly'
        used_pct               = $autoUsed
        remaining_pct          = $autoRemain
        cursor_models_source   = 'GetCurrentPeriodUsage.planUsage.autoPercentUsed'
        sand_used_pct          = $sandUsed
        sand_remaining_pct     = $sandRemain
        cursor_spending_groups = @($groups)
    }
    if ($periodEnd) { $out.period_end = $periodEnd }
    if ($sandRemain -ne $null -and [int]$sandRemain -le 0) { $out.sand_exhausted = $true }
    if ($null -ne $overageUsd) {
        $out.overage_usd = $overageUsd
        $out.on_demand_used_cents = $cents
        $out.overage_source = 'period.spendLimitUsage.individualUsed'
    }
    if ($null -ne $limitCents) { $out.on_demand_limit_cents = $limitCents }
    if ($null -ne $overageGbp) { $out.overage_gbp = $overageGbp }
    if ($sand -and $sand.nextResetTimestampUtc) { $out.sand_period_end = [string]$sand.nextResetTimestampUtc }
    if ($fix.cursor_spending_groups) { $out.cursor_spending_groups = @($fix.cursor_spending_groups) }
    return [pscustomobject]$out
}

function Get-BobCursorAgentWeeklyRemaining {
    <#
      Cursor-agent account usage (not Grok Build / xAI unified.jsonl).

      FR #6997: TipForm / engine poll must not block on a live provider fetch.
      Default is cache/fixture only. Pass -AllowLiveFetch for rare opt-in gatherers;
      live python is hard-capped (BOB_CURSOR_USAGE_FETCH_TIMEOUT_S, default 8).
    #>
    param(
        [switch]$AllowLiveFetch
    )
    $fixturePath = [string]$env:BOB_CURSOR_AGENT_FIXTURE
    if ($fixturePath -and (Test-Path $fixturePath)) {
        $fromFix = Get-BobCursorSpendingFromApiFixture -Path $fixturePath
        if ($fromFix) { return ConvertTo-BobCursorUsageDoc $fromFix }
    }
    if ($env:BOB_CURSOR_USAGE_FILE) {
        if (-not (Test-Path $env:BOB_CURSOR_USAGE_FILE)) { return $null }
        try {
            $j = Get-Content $env:BOB_CURSOR_USAGE_FILE -Raw -Encoding UTF8 | ConvertFrom-Json
            return ConvertTo-BobCursorUsageDoc $j
        }
        catch { return $null }
    }
    $cache = $null
    try { $cache = Join-Path (Get-BridgeRoot) 'cursor-agent-usage.json' } catch { }
    if ($cache -and (Test-Path $cache)) {
        try {
            $age = [datetime]::UtcNow - [IO.File]::GetLastWriteTimeUtc($cache)
            if ($age.TotalMinutes -lt 15) {
                $j = Get-Content $cache -Raw -Encoding UTF8 | ConvertFrom-Json
                $doc = ConvertTo-BobCursorUsageDoc $j
                if ($doc) { return $doc }
            }
        }
        catch { }
    }
    # FR #6997 / Si 2026-11-13: tray paint reads digest; do not start a live provider
    # fetch from the default path (engine poll / hover).
    if (-not $AllowLiveFetch) { return $null }
    # #60: any machine. The fetcher ships with the tray (tools\Get-CursorAgentUsage.py) and python is
    # discovered (PATH, py launcher, Program Files, per-user, C:\Python*) - not just C:\Python\Python312.
    $py = Resolve-BobCursorPython
    $script = Resolve-BobCursorUsageScript
    $errPath = $null
    try { $errPath = Join-Path (Get-BridgeRoot) 'cursor-agent-usage.error.json' } catch { }
    if (-not $py -or -not $script) {
        $why = $(if (-not $script) { 'fetcher-script-missing' } else { 'python-missing' })
        if ($errPath) { try { Write-JsonFile $errPath ([pscustomobject]@{ ok = $false; error = $why; at = [DateTime]::UtcNow.ToString('o') }) } catch { } }
        return $null
    }
    $timeoutS = 8
    try {
        $rawTo = [string]$env:BOB_CURSOR_USAGE_FETCH_TIMEOUT_S
        if ($rawTo -and $rawTo.Trim()) { $timeoutS = [Math]::Max(1, [Math]::Min(30, [int]$rawTo.Trim())) }
    } catch { $timeoutS = 8 }
    try {
        # Hard wall clock: never let an unreachable provider stall the tray engine (>120s).
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = [string]$py
        $psi.Arguments = ('"{0}"' -f ([string]$script))
        $psi.UseShellExecute = $false
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.CreateNoWindow = $true
        $proc = [Diagnostics.Process]::Start($psi)
        if (-not $proc) { return $null }
        $ok = $proc.WaitForExit([int]($timeoutS * 1000))
        if (-not $ok) {
            try { $proc.Kill() } catch { }
            if ($errPath) {
                try {
                    Write-JsonFile $errPath ([pscustomobject]@{
                            ok = $false; error = 'fetch-timeout'; detail = ('{0}s' -f $timeoutS)
                            at = [DateTime]::UtcNow.ToString('o')
                        })
                } catch { }
            }
            return $null
        }
        $raw = $proc.StandardOutput.ReadToEnd()
        $j = $raw | ConvertFrom-Json
        if ($j -and $j.ok -eq $false) {
            # Stage name only (token-missing, key-unprotect, cryptography-missing, http-401, network ...).
            if ($errPath) { try { Write-JsonFile $errPath ([pscustomobject]@{ ok = $false; error = [string]$j.error; detail = [string]$j.detail; at = [DateTime]::UtcNow.ToString('o') }) } catch { } }
            return $null
        }
        $doc = ConvertTo-BobCursorUsageDoc $j
        if ($doc -and $cache) {
            try { Write-JsonFile $cache $doc } catch { }
        }
        if ($errPath -and (Test-Path $errPath)) { try { Remove-Item -LiteralPath $errPath -Force } catch { } }
        if ($doc) { return $doc }
    }
    catch { }
    return $null
}

function Resolve-BobCursorPython {
    # First python.exe that exists. Skips the Microsoft Store stub (WindowsApps) which opens the Store.
    $cands = New-Object System.Collections.Generic.List[string]
    foreach ($e in @($env:BOB_CURSOR_PYTHON, $env:BOB_PYTHON)) { if ($e) { $cands.Add($e.Trim()) } }
    try {
        foreach ($cmd in @(Get-Command python.exe -All -ErrorAction SilentlyContinue)) {
            if ($cmd.Source -and $cmd.Source -notmatch '\\WindowsApps\\') { $cands.Add($cmd.Source) }
        }
    } catch { }
    try {
        $pyl = Get-Command py.exe -ErrorAction SilentlyContinue
        if ($pyl) {
            $exe = (& $pyl.Source -3 -c 'import sys;print(sys.executable)' 2>$null | Select-Object -First 1)
            if ($exe) { $cands.Add([string]$exe) }
        }
    } catch { }
    foreach ($ver in @('313', '312', '311', '310')) {
        $cands.Add("C:\Python\Python$ver\python.exe")
        $cands.Add("C:\Python$ver\python.exe")
        if ($env:ProgramFiles) { $cands.Add((Join-Path $env:ProgramFiles "Python$ver\python.exe")) }
        if ($env:LOCALAPPDATA) { $cands.Add((Join-Path $env:LOCALAPPDATA "Programs\Python\Python$ver\python.exe")) }
    }
    foreach ($c in $cands) {
        if ($c -and (Test-Path -LiteralPath $c)) { return $c }
    }
    return $null
}

function Resolve-BobCursorUsageScript {
    $rel = 'tools\Get-CursorAgentUsage.py'
    $roots = New-Object System.Collections.Generic.List[string]
    try { $roots.Add((Get-ModuleRoot)) } catch { }
    try { $roots.Add((Split-Path (Get-ModuleRoot) -Parent)) } catch { }
    foreach ($r in $roots) {
        if (-not $r) { continue }
        $cand = Join-Path $r $rel
        if (Test-Path -LiteralPath $cand) { return $cand }
    }
    return $null
}

function Test-BobTrayRemainingKnown {
    param($RemainingPct)
    if ($null -eq $RemainingPct) { return $false }
    if (($RemainingPct -is [string]) -and [string]::IsNullOrWhiteSpace([string]$RemainingPct)) { return $false }
    return $true
}

function Get-BobTrayBarFillRgb {
    param([int]$Pct)
    if ($Pct -lt 0) { $Pct = 0 }
    if ($Pct -gt 100) { $Pct = 100 }
    # 0 = red, 50 = amber, 100 = green.
    $red = @{ r = 248; g = 81; b = 73 }
    $amber = @{ r = 210; g = 153; b = 34 }
    $green = @{ r = 63; g = 185; b = 80 }
    if ($Pct -ge 50) {
        $t = ($Pct - 50) / 50.0
        $a = $amber; $b = $green
    }
    else {
        $t = $Pct / 50.0
        $a = $red; $b = $amber
    }
    return [pscustomobject]@{
        r = [int][math]::Round($a.r + ($b.r - $a.r) * $t)
        g = [int][math]::Round($a.g + ($b.g - $a.g) * $t)
        b = [int][math]::Round($a.b + ($b.b - $a.b) * $t)
    }
}

function Get-BobTrayBarPaint {
    [CmdletBinding()]
    param(
        $RemainingPct,
        [int]$BarWidth = 392
    )
    if (-not (Test-BobTrayRemainingKnown $RemainingPct)) {
        return [pscustomobject]@{
            remaining_pct = $null
            known         = $false
            show_track    = $false
            show_fill     = $false
            fill_width    = $null
            fill_r        = $null
            fill_g        = $null
            fill_b        = $null
            caption       = 'Weekly remaining  n/a'
            pulse         = $false
            kind          = 'unknown'
        }
    }
    $pct = [int]$RemainingPct
    if ($pct -lt 0) { $pct = 0 }
    if ($pct -gt 100) { $pct = 100 }
    $inner = [math]::Max(0, $BarWidth - 2)
    $w = [int]($inner * $pct / 100)
    if ($w -lt 8 -and $pct -gt 0) { $w = 8 }
    if ($pct -eq 0) { $w = 0 }
    $rgb = Get-BobTrayBarFillRgb -Pct $pct
    return [pscustomobject]@{
        remaining_pct = $pct
        known         = $true
        show_track    = $true
        show_fill     = ($w -gt 0)
        fill_width    = $w
        fill_r        = [int]$rgb.r
        fill_g        = [int]$rgb.g
        fill_b        = [int]$rgb.b
        caption       = ('Weekly remaining    {0}%' -f $pct)
        pulse         = ($pct -lt 10)
        kind          = 'weekly'
    }
}

function Get-BobTrayAlertKind {
    [CmdletBinding()]
    param(
        [string[]]$Alerts,
        $RemainingPct
    )
    foreach ($a in @($Alerts)) {
        if (-not $a) { continue }
        if ($a -match 'online_zero_workers') { return 'online_zero_workers' }
        if ($a -match 'watcher_down') { return 'watcher' }
        if ($a -match 'agent_stall') { return 'stall' }
        if ($a -match 'ACTION_REQUIRED') { return 'stall' }
        if ($a -match '(?i)no_tokens|out of tokens|needs Simon') { return 'no_tokens' }
    }
    $paint = Get-BobTrayBarPaint -RemainingPct $RemainingPct
    if ($paint.pulse) { return 'weekly' }
    return 'none'
}


function Get-BobSeatConfig {
    $candidates = @()
    try { $candidates += (Join-Path (Get-ModuleRoot) 'config\bob-seats.json') } catch { }
    if ($env:BOB_SEATS_FILE) { $candidates = @($env:BOB_SEATS_FILE) + $candidates }
    foreach ($p in $candidates) {
        if (-not $p -or -not (Test-Path $p)) { continue }
        try {
            $j = Get-Content $p -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($j.seats) { return @($j.seats) }
        } catch { }
    }
    return @(
        [pscustomobject]@{ id = 'smart-catalogue'; label = 'Smart Catalogue'; email = 'social@smartcatalogue.uk'; machines = @('win-mpre8vi4u6u') },
        [pscustomobject]@{ id = 'club-madeira'; label = 'Club Madeira'; email = 'social@clubmadeira.uk'; machines = @('flamingo') },
        [pscustomobject]@{ id = 'ntsa'; label = 'ntsa'; email = 'si@ntsa.uk'; machines = @('marchhare', 'ce-priority-dev1') }
    )
}

function Get-BobSeatForMachine {
    param([string]$MachineId)
    $mid = [string]$MachineId
    if (-not $mid) { return $null }
    $mid = $mid.ToLowerInvariant()
    foreach ($s in @(Get-BobSeatConfig)) {
        foreach ($m in @($s.machines)) {
            if ([string]$m -and [string]$m.ToLowerInvariant() -eq $mid) { return $s }
        }
    }
    return $null
}

function Get-BobCursorOverageGbp {
    # FR #6997: TipForm overspend from cache/fixture only (no live provider fetch).
    # Never digest GET, never cursor_pools / seat-cache peer GBP labels.
    # Never treat tip_cursor.json as pounds.
    try {
        $doc = Get-BobCursorAgentWeeklyRemaining
        if ($doc -and $null -ne $doc.overage_gbp -and [string]$doc.overage_gbp -ne '') {
            return [double]$doc.overage_gbp
        }
    } catch { }
    return $null
}
function Test-BobCursorOverageLabel {
    param([string]$Label)
    if (-not $Label) { return $false }
    return ($Label -match '^-') -or ($Label -match [char]0x00A3)
}

function Format-BobCursorAccountLabel {
    param($RemainingPct, $UsedPct)
    if ($null -ne $RemainingPct -and [string]$RemainingPct -ne '') {
        return ('{0}%' -f [int]$RemainingPct)
    }
    $gbp = Get-BobCursorOverageGbp
    if ($null -ne $gbp) {
        return ('-{0}{1:N2}' -f [char]0x00A3, [math]::Abs([double]$gbp))
    }
    if ($null -ne $UsedPct -and [double]$UsedPct -gt 100) {
        # no money figure — fall back only if tip missing
        return ('over +{0}%' -f [int][math]::Round([double]$UsedPct - 100.0))
    }
    return 'empty'
}



function ConvertTo-BobUtcDateTime {
    param($Value)
    if ($null -eq $Value -or [string]::IsNullOrWhiteSpace([string]$Value)) { return $null }
    try {
        $raw = [string]$Value
        if ($raw -match '^\d{12,}$') {
            return [DateTimeOffset]::FromUnixTimeMilliseconds([int64]$raw).UtcDateTime
        }
        if ($raw -match '^\d{10}$') {
            return [DateTimeOffset]::FromUnixTimeSeconds([int64]$raw).UtcDateTime
        }
        $dt = [datetime]::Parse($raw, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind)
        if ($dt.Kind -eq [DateTimeKind]::Unspecified) { $dt = [DateTime]::SpecifyKind($dt, [DateTimeKind]::Utc) }
        return $dt.ToUniversalTime()
    }
    catch { return $null }
}

function Format-BobResetCountdownPart {
    param([int]$Value, [string]$Singular, [string]$Plural)
    if ($Value -le 0) { return $null }
    $word = if ($Value -eq 1) { $Singular } else { $Plural }
    return ('{0} {1}' -f $Value, $word)
}

function Format-BobResetLabel {
    <#
    .SYNOPSIS
      TipForm reset line: countdown until period_end (AgentMonitor #148 / FR #445).
    .NOTES
      Hide when FetchedAt >= PeriodEnd (polled since reset). Clamp negative span to zero.
      FR #445: no "Until reset:" prefix. Units:
        days > 0  -> days + hours (no minutes)
        days = 0  -> hours + minutes (no days)
      No polling here - format only from known timestamps.
    #>
    param(
        $PeriodEnd,
        $FetchedAt = $null,
        $Now = $null
    )
    if (-not $PeriodEnd -or [string]::IsNullOrWhiteSpace([string]$PeriodEnd)) { return $null }
    try {
        $dt = ConvertTo-BobUtcDateTime $PeriodEnd
        if (-not $dt) { return $null }
        $fetchedUtc = ConvertTo-BobUtcDateTime $FetchedAt
        # Polled since reset: fetch landed at/after the reset instant → hide line.
        if ($null -ne $fetchedUtc -and $fetchedUtc -ge $dt) { return $null }
        $nowUtc = ConvertTo-BobUtcDateTime $Now
        if (-not $nowUtc) { $nowUtc = [DateTime]::UtcNow }
        $span = $dt - $nowUtc
        # Period already over: the figure is stale/unknown - hide it, do not clamp to "0 minutes".
        if ($span -le [TimeSpan]::Zero) { return $null }
        $days = [int][math]::Floor($span.TotalDays)
        $hours = [int]$span.Hours
        $mins = [int]$span.Minutes
        $parts = @()
        if ($days -ge 1) {
            $parts += ,(Format-BobResetCountdownPart -Value $days -Singular 'day' -Plural 'days')
            $hPart = Format-BobResetCountdownPart -Value $hours -Singular 'hour' -Plural 'hours'
            if ($hPart) { $parts += ,$hPart }
            return (($parts | Where-Object { $_ }) -join ', ')
        }
        $hPart = Format-BobResetCountdownPart -Value $hours -Singular 'hour' -Plural 'hours'
        if ($hPart) { $parts += ,$hPart }
        $mPart = Format-BobResetCountdownPart -Value $mins -Singular 'minute' -Plural 'minutes'
        if ($mPart) { $parts += ,$mPart }
        if ($parts.Count -eq 0) { return '0 minutes' }
        return ($parts -join ', ')
    }
    catch { return $null }
}

function Get-BobTrayPoolPollSec {
    <#
    .SYNOPSIS
      FR #7250: tray re-reads service pool data this often (seconds). Named constant.
    #>
    return 60
}

function Get-BobPoolStaleAfterSec {
    <#
    .SYNOPSIS
      FR #7250: pool reading is stale when older than this many seconds (default 120 / 2 min).
      Override: BOB_TRAY_POOL_STALE_S (clamped 60..86400).
    #>
    $raw = $null
    try { $raw = ($env:BOB_TRAY_POOL_STALE_S) } catch { }
    if (-not $raw -or [string]::IsNullOrWhiteSpace([string]$raw)) { return 120 }
    try {
        $n = [int]$raw
        if ($n -lt 60) { return 60 }
        if ($n -gt 86400) { return 86400 }
        return $n
    } catch { return 120 }
}

function Format-BobTrayStaleToken {
    <#
    .SYNOPSIS
      FR #7299: user-visible stale mark is exactly [stale] (no age / older-than-2-min suffix).
    #>
    return '[stale]'
}

function Get-BobTrayStaleForeColorArgb {
    <#
    .SYNOPSIS
      FR #7299 / #7378: only the [stale] token paints red (248,81,73).
    #>
    return @(248, 81, 73)
}

function Split-BobTrayStaleHeading {
    <#
    .SYNOPSIS
      FR #7378: split a pool heading into prefix / [stale] / suffix for token-only red paint.
    #>
    param([string]$Heading)
    $h = [string]$Heading
    $tok = Format-BobTrayStaleToken
    if (-not $h) {
        return [pscustomobject]@{ Prefix = ''; HasStale = $false; Suffix = ''; Token = $tok }
    }
    $i = $h.IndexOf($tok, [System.StringComparison]::Ordinal)
    if ($i -lt 0) {
        return [pscustomobject]@{ Prefix = $h; HasStale = $false; Suffix = ''; Token = $tok }
    }
    return [pscustomobject]@{
        Prefix   = $h.Substring(0, $i)
        HasStale = $true
        Suffix   = $h.Substring($i + $tok.Length)
        Token    = $tok
    }
}

function Test-BobTrayDigestGithubUrl {
    <#
      FR #11418: only https://github.com/<owner>/<repo>/(issues|pull)/<n> may open from the tray.
    #>
    param([string]$Url)
    $u = ([string]$Url).Trim()
    if (-not $u) { return $false }
    return $u -match '^https://github\.com/[^/]+/[^/]+/(issues|pull)/\d+/?$'
}

function Split-BobTrayDigestLinkSegments {
    <#
      FR #11418: parse ear digest work ``TASK owner/repo[#n](url)`` into plain + link spans.
      Bare ``FR owner/repo#n`` resolves when no markdown link is present.
    #>
    param([string]$Line)
    $line = [string]$Line
    if (-not $line) {
        return ,@([pscustomobject]@{ text = ''; url = '' })
    }
    $segs = New-Object System.Collections.Generic.List[object]
    $i = 0
    while ($i -lt $line.Length) {
        $bi = $line.IndexOf('[', $i)
        if ($bi -lt 0) { break }
        if ($bi -gt $i) {
            [void]$segs.Add([pscustomobject]@{ text = $line.Substring($i, $bi - $i); url = '' })
        }
        $ci = $line.IndexOf('](', $bi)
        if ($ci -lt 0) {
            $i = $bi + 1
            continue
        }
        $label = $line.Substring($bi + 1, $ci - $bi - 1)
        $pi = $line.IndexOf(')', $ci + 2)
        if ($pi -lt 0) {
            $i = $bi + 1
            continue
        }
        $url = $line.Substring($ci + 2, $pi - $ci - 2).Trim()
        if (Test-BobTrayDigestGithubUrl $url) {
            [void]$segs.Add([pscustomobject]@{ text = $label; url = $url })
        }
        else {
            [void]$segs.Add([pscustomobject]@{ text = $line.Substring($bi, $pi - $bi + 1); url = '' })
        }
        $i = $pi + 1
    }
    $tail = if ($i -lt $line.Length) { $line.Substring($i) } else { '' }
    if ($tail) {
        [void](Add-BobTrayDigestBareJobSegment -Tail $tail -Segments $segs)
    }
    elseif ($segs.Count -eq 0) {
        [void](Add-BobTrayDigestBareJobSegment -Tail $line -Segments $segs)
    }
    if ($segs.Count -eq 0) {
        return ,@([pscustomobject]@{ text = $line; url = '' })
    }
    return [object[]]($segs.ToArray())
}

function Add-BobTrayDigestBareJobSegment {
    param([string]$Tail, $Segments)
    $tail = [string]$Tail
    if (-not $tail) { return }
    $m = [regex]::Match($tail, '\b(FR|MRB|UAT|FIX)\s+([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(\d+)\b')
    if (-not $m.Success) {
        [void]$Segments.Add([pscustomobject]@{ text = $tail; url = '' })
        return
    }
    $before = $tail.Substring(0, $m.Index)
    if ($before) { [void]$Segments.Add([pscustomobject]@{ text = $before; url = '' }) }
    $task = $m.Groups[1].Value.ToUpperInvariant()
    $repo = $m.Groups[2].Value
    $num = $m.Groups[3].Value
    $path = if ($task -in @('MRB', 'FIX')) { 'pull' } else { 'issues' }
    $url = ('https://github.com/{0}/{1}/{2}' -f $repo, $path, $num)
    [void]$Segments.Add([pscustomobject]@{ text = $m.Value; url = $url })
    $after = $tail.Substring($m.Index + $m.Length)
    if ($after) { [void]$Segments.Add([pscustomobject]@{ text = $after; url = '' }) }
}

function Format-BobPoolUpdatedLabel {
    <#
    .SYNOPSIS
      FR #7250: tray must not paint an 'updated HH:mm' stamp. Always $null.
    #>
    param($FetchedAt, $Now = $null)
    return $null
}

function Test-BobPoolExhaustedUntilReset {
    <#
    .SYNOPSIS
      FR #7522: remaining 0% with a known future reset/period_end is not stale.
    #>
    param($RemainingPct = $null, $PeriodEnd = $null, $Now = $null)
    $rem = $null
    try {
        if ($null -ne $RemainingPct -and [string]$RemainingPct -ne '') {
            $rem = [double]$RemainingPct
        }
    } catch { $rem = $null }
    if ($null -eq $rem -or $rem -gt 0) { return $false }
    $endRaw = $PeriodEnd
    if (-not $endRaw -or [string]::IsNullOrWhiteSpace([string]$endRaw)) { return $false }
    $endUtc = $null
    try { $endUtc = ConvertTo-BobUtcDateTime $endRaw } catch { $endUtc = $null }
    if (-not $endUtc) { return $false }
    $nowUtc = $null
    if ($null -ne $Now) {
        try { $nowUtc = ConvertTo-BobUtcDateTime $Now } catch { $nowUtc = $null }
    }
    if (-not $nowUtc) { $nowUtc = [DateTime]::UtcNow }
    return ($endUtc -gt $nowUtc)
}

function Get-BobPoolReadingFreshness {
    <#
    .SYNOPSIS
      FR #6371: fresh/stale/none for any pool reading's fetched_at.
      Default threshold Get-BobPoolStaleAfterSec (2 min). Allows 120s future skew.
      FR #7522: 0% remaining with a known future PeriodEnd/ResetAt stays fresh
      even when fetched_at is older than the threshold (Si: not stale at 0% when
      we know when it comes back).
    #>
    param(
        $FetchedAt = $null,
        $Now = $null,
        $StaleAfterSec = $null,
        $RemainingPct = $null,
        $PeriodEnd = $null,
        $ResetAt = $null
    )
    $threshold = if ($null -ne $StaleAfterSec -and [string]$StaleAfterSec -ne '') {
        try { [int]$StaleAfterSec } catch { Get-BobPoolStaleAfterSec }
    } else { Get-BobPoolStaleAfterSec }
    if ($threshold -lt 60) { $threshold = 60 }
    $skew = 120
    $nowUtc = $null
    if ($null -ne $Now) {
        try { $nowUtc = ConvertTo-BobUtcDateTime $Now } catch { $nowUtc = $null }
    }
    if (-not $nowUtc) { $nowUtc = [DateTime]::UtcNow }
    $resetRaw = $PeriodEnd
    if (-not $resetRaw -or [string]::IsNullOrWhiteSpace([string]$resetRaw)) { $resetRaw = $ResetAt }
    # FR #7522: exhausted-until-reset wins even when fetched_at is missing/old.
    if (Test-BobPoolExhaustedUntilReset -RemainingPct $RemainingPct -PeriodEnd $resetRaw -Now $nowUtc) {
        return [pscustomobject]@{ state = 'fresh'; age_s = $null; fresh_until = 0; exhausted_held = $true }
    }
    if (-not $FetchedAt -or [string]::IsNullOrWhiteSpace([string]$FetchedAt)) {
        return [pscustomobject]@{ state = 'none'; age_s = $null; fresh_until = 0 }
    }
    $fetched = ConvertTo-BobUtcDateTime $FetchedAt
    if (-not $fetched) {
        return [pscustomobject]@{ state = 'stale'; age_s = $null; fresh_until = 0 }
    }
    $age = [int][math]::Floor(($nowUtc - $fetched).TotalSeconds)
    if ($age -lt -$skew) {
        return [pscustomobject]@{ state = 'stale'; age_s = $null; fresh_until = 0 }
    }
    if ($age -lt 0) { $age = 0 }
    $until = [int64]([DateTimeOffset]$fetched.AddSeconds($threshold)).ToUnixTimeSeconds()
    if ($age -le $threshold) {
        return [pscustomobject]@{ state = 'fresh'; age_s = $age; fresh_until = $until }
    }
    return [pscustomobject]@{ state = 'stale'; age_s = $age; fresh_until = $until }
}

function Get-BobCopilotFreshness {
    <#
    .SYNOPSIS
      FR #6148 / FR #7250: fresh/stale/none for report.copilot.fetched_at (2 min).
      Never uses snapshot ts or file mtime. Allows up to 120s future skew.
      Future resume_at (cooldown) does not force fresh: age by fetched_at still.
      Delegates age math to Get-BobPoolReadingFreshness.
      FR #7522: passes remaining + reset_at so 0% with known future reset is not stale.
      FR #6317: a genuine unlimited pool is not exhausted. Age it by fetched_at.
    #>
    param($Pool, $Now = $null)
    if (-not $Pool) {
        return [pscustomobject]@{ state = 'none'; age_s = $null; fresh_until = 0 }
    }
    $fa = $null
    try { $fa = [string]$Pool.fetched_at } catch { }
    $rem = $null
    try {
        if ($null -ne $Pool.remaining -and [string]$Pool.remaining -ne '') { $rem = [int]$Pool.remaining }
    } catch { $rem = $null }
    try {
        if ($null -eq $rem -and $null -ne $Pool.remaining_pct -and [string]$Pool.remaining_pct -ne '') {
            $rem = [int]$Pool.remaining_pct
        }
    } catch { }
    $st = ''
    try { $st = ([string]$Pool.state).Trim().ToLowerInvariant() } catch { }
    if ($st -eq 'exhausted' -and $null -eq $rem) { $rem = 0 }
    # FR #6317 / FR #9781: unlimited is not a 0% hold. Trust unlimited=true even
    # when remaining=0 and overage_permitted=false (digest publishes state=ok).
    $unlimited = $false
    try { if ($Pool.unlimited) { $unlimited = [bool]$Pool.unlimited } } catch { }
    if ($unlimited) { $rem = $null }
    $reset = $null
    try { if ($Pool.reset_at) { $reset = [string]$Pool.reset_at } } catch { }
    try { if (-not $reset -and $Pool.period_end) { $reset = [string]$Pool.period_end } } catch { }
    # Missing fetched_at stays 'stale' (FR #6148), not 'none' — unless FR #7522 holds.
    if (-not $fa -or [string]::IsNullOrWhiteSpace($fa)) {
        if (Test-BobPoolExhaustedUntilReset -RemainingPct $rem -PeriodEnd $reset -Now $Now) {
            return [pscustomobject]@{ state = 'fresh'; age_s = $null; fresh_until = 0; exhausted_held = $true }
        }
        return [pscustomobject]@{ state = 'stale'; age_s = $null; fresh_until = 0 }
    }
    return Get-BobPoolReadingFreshness -FetchedAt $fa -Now $Now -StaleAfterSec (Get-BobPoolStaleAfterSec) `
        -RemainingPct $rem -PeriodEnd $reset
}

function Format-BobOpencodeWindowLine {
    <#
    .SYNOPSIS
      One Go window line (rolling/weekly/monthly). FR #6301: go window - x% left - reset.
      FR #7250: no updated stamp; stale readings omit a live-looking remaining %.
      No rem est. Missing windows use the digest error field when present.
      'reset unavailable' is not painted as a countdown when rem% is known.
    #>
    param(
        [Parameter(Mandatory)][ValidateSet('rolling','week','month')][string]$WindowId,
        $Record = $null,
        $Now = $null
    )
    $label = switch ($WindowId) {
        'rolling' { 'rolling' }
        'week' { 'weekly' }
        'month' { 'monthly' }
        default { $WindowId }
    }
    $status = 'unknown'
    try { if ($Record -and $Record.status) { $status = ([string]$Record.status).Trim().ToLowerInvariant() } } catch { }
    $err = $null
    try { if ($Record -and $Record.error) { $err = ([string]$Record.error).Trim() } } catch { }
    if ($status -eq 'unstarted') {
        return ('go {0} - not measured' -f $label)
    }
    $used = ConvertTo-BobTrayIntOrNull $(try { $Record.used_pct } catch { $null })
    $rem = ConvertTo-BobTrayIntOrNull $(try { $Record.remaining_pct } catch { $null })
    if ($status -eq 'exhausted') {
        if ($null -eq $used) { $used = 100 }
        if ($null -eq $rem) { $rem = 0 }
    }
    if ($null -eq $rem -and $null -ne $used -and ($status -eq 'known' -or $status -eq 'exhausted' -or $status -eq 'stale')) {
        $rem = [math]::Max(0, 100 - [int]$used)
    }
    if ($status -eq 'unknown' -or -not $Record -or $null -eq $rem) {
        if ($err) { return ('go {0} - {1}' -f $label, $err) }
        return ('go {0} - n/a' -f $label)
    }
    $mid = ('{0}% left' -f [int]$rem)
    $reset = $null
    try { if ($Record.reset_label) { $reset = ([string]$Record.reset_label).Trim() } } catch { }
    if ($reset) {
        $mid = ('{0} - {1}' -f $mid, $reset)
    } elseif ($err -and $err -ne 'reset unavailable') {
        $mid = ('{0} - {1}' -f $mid, $err)
    }
    $fetchedAt = $null
    try { if ($Record.fetched_at) { $fetchedAt = ([string]$Record.fetched_at).Trim() } } catch { }
    $periodEnd = $null
    try { if ($Record.period_end) { $periodEnd = ([string]$Record.period_end).Trim() } } catch { }
    try { if (-not $periodEnd -and $Record.reset_at) { $periodEnd = ([string]$Record.reset_at).Trim() } } catch { }
    # FR #7595: [stale] comes from the digest fresh/stale field when published.
    # Local fetched_at age is used only when the digest did not say fresh or stale.
    $publishedFresh = $null
    try {
        if ($null -ne $Record.PSObject.Properties['fresh']) { $publishedFresh = [bool]$Record.fresh }
    } catch { $publishedFresh = $null }
    $publishedStale = $false
    try {
        if ($null -ne $Record.PSObject.Properties['stale']) { $publishedStale = [bool]$Record.stale }
    } catch { $publishedStale = $false }
    if ($null -ne $publishedFresh) {
        $isStale = (-not $publishedFresh) -or $publishedStale -or ($status -eq 'stale')
    } elseif ($publishedStale -or ($status -eq 'stale')) {
        $isStale = $true
    } else {
        $freshness = Get-BobPoolReadingFreshness -FetchedAt $fetchedAt -Now $Now -RemainingPct $rem -PeriodEnd $periodEnd
        $isStale = ($freshness.state -eq 'stale')
    }
    # FR #7522 / #7595: 0% with a known future reset is never stale.
    if ($isStale -and (Test-BobPoolExhaustedUntilReset -RemainingPct $rem -PeriodEnd $periodEnd -Now $Now)) {
        $isStale = $false
    }
    # FR #7595: keep last % and the reset. [stale] goes immediately after the %.
    if ($isStale) {
        $mid = ('{0}% left {1}' -f [int]$rem, (Format-BobTrayStaleToken))
        if ($reset) { $mid = ('{0} - {1}' -f $mid, $reset) }
        elseif ($err -and $err -ne 'reset unavailable' -and $err -ne 'stale') {
            $mid = ('{0} - {1}' -f $mid, $err)
        }
    }
    return ('go {0} - {1}' -f $label, $mid)
}


function Test-BobOpencodeWindowsHaveKnown {
    param($Windows)
    if (-not $Windows) { return $false }
    foreach ($id in @('rolling', 'week', 'month')) {
        $rec = $null
        try { $rec = $Windows.$id } catch { $rec = $null }
        if (-not $rec) {
            try {
                foreach ($p in @($Windows.PSObject.Properties)) {
                    if ([string]$p.Name -eq $id) { $rec = $p.Value; break }
                }
            } catch { }
        }
        if (-not $rec) { continue }
        $st = ''
        try { $st = ([string]$rec.status).ToLowerInvariant() } catch { }
        if ($st -in @('known', 'exhausted')) { return $true }
    }
    return $false
}

function Merge-BobOpencodePaintPreferDigest {
    <#
    .SYNOPSIS
      FR #6301 Part C: digest known windows win over a fresh local cache that is
      still unstarted/unknown (class of MarchHare n/a flicker).
    #>
    param($DigestPaint, $LocalWindows, $LocalFree = $null, $LocalGo = $null)
    if (-not $DigestPaint) { $DigestPaint = [pscustomobject]@{ free = $null; go = $null; windows = $null } }
    $digestKnown = Test-BobOpencodeWindowsHaveKnown -Windows $DigestPaint.windows
    $localKnown = Test-BobOpencodeWindowsHaveKnown -Windows $LocalWindows
    if ($digestKnown -and -not $localKnown) {
        return [pscustomobject]@{
            free = $DigestPaint.free
            go = $DigestPaint.go
            windows = $DigestPaint.windows
            prefer = 'digest'
        }
    }
    if ($LocalWindows) {
        $free = $DigestPaint.free
        $go = $DigestPaint.go
        if ($null -ne $LocalFree -and [string]$LocalFree -ne '') { $free = $LocalFree }
        if ($null -ne $LocalGo -and [string]$LocalGo -ne '') { $go = $LocalGo }
        return [pscustomobject]@{ free = $free; go = $go; windows = $LocalWindows; prefer = 'local' }
    }
    return [pscustomobject]@{
        free = $DigestPaint.free
        go = $DigestPaint.go
        windows = $DigestPaint.windows
        prefer = 'digest'
    }
}

function Format-BobOpencodeWindowLines {
    <#
    .SYNOPSIS
      Go rolling/weekly/monthly lines for TipForm/Status (FR #6147 / FR #7017: never free).
    #>
    param(
        $FreePct = $null,
        $Windows = $null,
        [switch]$Stale
    )
    $FreePct = ConvertTo-BobTrayIntOrNull $FreePct
    # FR #7017: free models have no measurable quota — never paint a free row/bar/summary bit
    # (100, null, 0, or stale). Keep Go rolling/weekly/monthly windows only.
    $ids = @('rolling', 'week', 'month')
    $winMap = @{}
    if ($Windows) {
        foreach ($id in $ids) {
            $rec = $null
            try { $rec = $Windows.$id } catch { $rec = $null }
            if (-not $rec) {
                try {
                    foreach ($p in @($Windows.PSObject.Properties)) {
                        if ([string]$p.Name -eq $id) { $rec = $p.Value; break }
                    }
                } catch { }
            }
            if ($Stale -and $rec) {
                $st = ''
                try { $st = [string]$rec.status } catch { }
                $pubFresh = $null
                try {
                    if ($null -ne $rec.PSObject.Properties['fresh']) { $pubFresh = [bool]$rec.fresh }
                } catch { $pubFresh = $null }
                # FR #7595: a window the digest marks fresh stays fresh. A stale
                # window keeps remaining_pct and reset_label (never a bare [stale]).
                if ($st -and $st -ne 'unstarted' -and $pubFresh -ne $true) {
                    $keepRem = $null
                    $keepUsed = $null
                    $keepReset = $null
                    $keepEnd = $null
                    $keepErr = $null
                    try { $keepRem = $rec.remaining_pct } catch { }
                    try { $keepUsed = $rec.used_pct } catch { }
                    try { $keepReset = $rec.reset_label } catch { }
                    try { $keepEnd = $rec.period_end } catch { }
                    try { if (-not $keepEnd) { $keepEnd = $rec.reset_at } } catch { }
                    try { $keepErr = $rec.error } catch { }
                    $rec = [pscustomobject]@{
                        status = 'stale'
                        fresh = $false
                        used_pct = $keepUsed
                        remaining_pct = $keepRem
                        reset_label = $keepReset
                        period_end = $keepEnd
                        error = $keepErr
                    }
                }
            }
            $winMap[$id] = $rec
        }
    }
    $windowLines = @()
    foreach ($id in $ids) {
        $windowLines += ,(Format-BobOpencodeWindowLine -WindowId $id -Record $winMap[$id])
    }
    $limId = $null
    $limRem = $null
    foreach ($id in $ids) {
        $rec = $winMap[$id]
        if (-not $rec) { continue }
        $st = ''
        try { $st = ([string]$rec.status).ToLowerInvariant() } catch { }
        if ($st -notin @('known', 'exhausted', 'stale')) { continue }
        $rem = ConvertTo-BobTrayIntOrNull $(try { $rec.remaining_pct } catch { $null })
        if ($st -eq 'exhausted' -and $null -eq $rem) { $rem = 0 }
        if ($null -eq $rem) { continue }
        if ($null -eq $limRem -or [int]$rem -lt [int]$limRem) {
            $limRem = [int]$rem
            $limId = $id
        }
    }
    # Missing windows still name Free and each Go window. A single "OpenCode n/a"
    # with an empty line list is what the MarchHare card painted.
    # FR #6301: when every window says "no key set", prefer that over n/a.
    # FR #6996: "not installed" is distinct (SYSTEM missed WinGet Links).
    $noKey = $false
    $notInstalled = $false
    if ($null -eq $limRem) {
        $errs = @()
        foreach ($id in $ids) {
            $rec = $winMap[$id]
            $e = $null
            try { if ($rec -and $rec.error) { $e = ([string]$rec.error).Trim() } } catch { }
            if ($e) { $errs += ,$e }
        }
        if ($errs.Count -gt 0 -and ($errs | Where-Object { $_ -eq 'no key set' }).Count -eq $errs.Count) {
            $noKey = $true
        }
        if ($errs.Count -gt 0 -and ($errs | Where-Object { $_ -eq 'not installed' }).Count -eq $errs.Count) {
            $notInstalled = $true
        }
    }
    $goBit = if ($null -ne $limRem) { ('est {0}%' -f [int]$limRem) } elseif ($noKey) { 'no key set' } elseif ($notInstalled) { 'not installed' } else { 'n/a' }
    if ($limId) {
        $limLabel = switch ($limId) { 'rolling' { 'rolling' } 'week' { 'weekly' } 'month' { 'monthly' } default { $limId } }
        $goBit = ('{0} {1}' -f $limLabel, $goBit)
    }
    # FR #7017: never include free in the summary or bars (MarchHare already hid at 100%).
    $summary = ('OpenCode  go {0}' -f $goBit)
    $freeHeading = $null
    if ($Stale) { $summary = ('{0} [stale]' -f $summary) }
    $windowsOut = [ordered]@{}
    $bars = New-Object System.Collections.Generic.List[object]
    foreach ($id in $ids) {
        $rec = $winMap[$id]
        if (-not $rec) {
            $windowsOut[$id] = [pscustomobject]@{ status = 'unknown'; used_pct = $null; remaining_pct = $null; reset_label = $null }
        } else {
            $windowsOut[$id] = $rec
        }
        $line = Format-BobOpencodeWindowLine -WindowId $id -Record $windowsOut[$id]
        $st = ''
        try { $st = ([string]$windowsOut[$id].status).ToLowerInvariant() } catch { }
        $rem = ConvertTo-BobTrayIntOrNull $(try { $windowsOut[$id].remaining_pct } catch { $null })
        $usedBar = ConvertTo-BobTrayIntOrNull $(try { $windowsOut[$id].used_pct } catch { $null })
        $srcBar = ''
        try { if ($windowsOut[$id].source) { $srcBar = ([string]$windowsOut[$id].source).ToLowerInvariant() } } catch { }
        $barKnown = $false
        $barPct = 0
        if ($st -eq 'exhausted' -and $null -eq $rem) { $rem = 0 }
        if ($null -eq $rem -and $null -ne $usedBar -and ($st -eq 'known' -or $st -eq 'exhausted')) {
            $rem = [math]::Max(0, 100 - [int]$usedBar)
        }
        # FR #6301: bar fill is remaining % (green to red), never used %.
        if (($st -eq 'known' -or $st -eq 'exhausted' -or $st -eq 'stale') -and $null -ne $rem) {
            $barKnown = $true
            $barPct = [int]$rem
        }
        $rgb = @{ r = 88; g = 166; b = 255 }
        if ($barKnown) {
            try { $rgb = Get-BobTrayBarFillRgb -Pct $barPct } catch { }
        }
        $bars.Add([pscustomobject]@{
            id = $id
            heading = [string]$line
            known = [bool]$barKnown
            pct = $barPct
            r = [int]$rgb.r
            g = [int]$rgb.g
            b = [int]$rgb.b
        })
    }
    return [pscustomobject]@{
        summary = $summary
        free_line = ''
        free_heading = $freeHeading
        window_lines = @($windowLines)
        windows = [pscustomobject]$windowsOut
        bars = @($bars.ToArray())
        limiting = $limId
        go_remaining = $limRem
        free = $(if ($Stale) { $null } else { $FreePct })
    }
}

function Format-BobOpencodePoolLine {
    <#
    .SYNOPSIS
      TipForm/Status OpenCode free/go line (FR #6147 / FR-007). Unknown = n/a.
      When -Windows is supplied, summary prefers limiting Go window (clarification).
    #>
    param(
        $FreePct = $null,
        $GoPct = $null,
        $Pool = $null,
        $Windows = $null,
        [switch]$Stale
    )
    if ($Windows) {
        $pack = Format-BobOpencodeWindowLines -FreePct $FreePct -Windows $Windows -Stale:$Stale
        return [string]$pack.summary
    }
    if ($Pool) {
        if ($null -eq $FreePct) {
            try {
                if ($null -ne $Pool.free) { $FreePct = $Pool.free }
                elseif ($null -ne $Pool.'opencode-free') { $FreePct = $Pool.'opencode-free' }
                elseif ($null -ne $Pool.opencode_free) { $FreePct = $Pool.opencode_free }
            } catch { }
        }
        if ($null -eq $GoPct) {
            try {
                if ($null -ne $Pool.go) { $GoPct = $Pool.go }
                elseif ($null -ne $Pool.'opencode-go') { $GoPct = $Pool.'opencode-go' }
                elseif ($null -ne $Pool.opencode_go) { $GoPct = $Pool.opencode_go }
            } catch { }
        }
        if (-not $Windows) {
            try {
                if ($Pool.windows) { $Windows = $Pool.windows }
                elseif ($Pool.opencode_windows) { $Windows = $Pool.opencode_windows }
            } catch { }
        }
        if ($Windows) {
            $pack = Format-BobOpencodeWindowLines -FreePct $FreePct -Windows $Windows -Stale:$Stale
            return [string]$pack.summary
        }
    }
    # MRB #6175 / CodeRabbit: non-numeric (unknown/n/a) must not throw on [int] cast.
    # FR #7017: never paint free on the pool line — Go only.
    $GoPct = ConvertTo-BobTrayIntOrNull $GoPct
    $goKnown = Test-BobTrayRemainingKnown $GoPct
    $goBit = if ($goKnown) { ('est {0}%' -f [int]$GoPct) } else { 'n/a' }
    return ('OpenCode  go {0}' -f $goBit)
}

function Read-BobOpencodeLocalFuel {
    <#
      Last completed Get-BobOpencodeFuel.ps1 document (<root>\run\opencode-fuel.json).
      FR #6301 Part C / FR #6285: kept for tools/tests; Get-BobTrayHover paint path must not call this.
    #>
    $candidates = New-Object System.Collections.Generic.List[string]
    if ($env:BOB_OPENCODE_FUEL_CACHE_FILE) { [void]$candidates.Add([string]$env:BOB_OPENCODE_FUEL_CACHE_FILE) }
    if ($env:BOB_INSTALL_ROOT) { [void]$candidates.Add((Join-Path $env:BOB_INSTALL_ROOT 'run\opencode-fuel.json')) }
    $dir = $PSScriptRoot
    $guard = 0
    while ($dir -and $guard -lt 8) {
        [void]$candidates.Add((Join-Path $dir 'run\opencode-fuel.json'))
        $parent = Split-Path -Parent $dir
        if (-not $parent -or $parent -eq $dir) { break }
        $dir = $parent
        $guard++
    }
    foreach ($p in $candidates) {
        if (-not $p) { continue }
        if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { continue }
        try {
            $raw = [System.IO.File]::ReadAllText($p)
            if ($raw) { return ($raw | ConvertFrom-Json) }
        } catch { }
    }
    return $null
}

function Get-BobOpencodePaintFromDigest {
    <#
    .SYNOPSIS
      Read fleet OpenCode Go from digest.fleet_pools (FR #7255 / FR #7366). Never machines.*.
    #>
    param(
        $Digest,
        [string]$MachineId = ''
    )
    $free = $null
    $go = $null
    $windows = $null
    # FR #7366: fleet OpenCode lives only on the digest fleet section.
    if ($Digest) {
        $fp = $null
        try { $fp = $Digest.fleet_pools } catch { $fp = $null }
        if (-not $fp) { try { $fp = $Digest.fleet } catch { $fp = $null } }
        if (-not $fp) { try { $fp = $Digest.opencode } catch { $fp = $null } }
        if ($fp) {
            try {
                if ($fp.'opencode-go' -and $null -ne $fp.'opencode-go'.remaining) { $go = $fp.'opencode-go'.remaining }
                elseif ($null -ne $fp.go) { $go = $fp.go }
            } catch { }
            try {
                if ($fp.windows) { $windows = $fp.windows }
                elseif ($fp.'opencode-go' -and $fp.'opencode-go'.windows) { $windows = $fp.'opencode-go'.windows }
            } catch { }
        }
    }
    return [pscustomobject]@{ free = $free; go = $go; windows = $windows }
}

function Get-BobDigestPcentValue {
    <#
    .SYNOPSIS
      Read a hyphenated pcent key from a digest machine.pcent object (FR #7243).
    #>
    param($Pcent, [string[]]$Keys)
    if (-not $Pcent -or -not $Keys) { return $null }
    foreach ($k in @($Keys)) {
        if (-not $k) { continue }
        try {
            $v = $Pcent.$k
            if ($null -ne $v -and [string]$v -ne '') { return $v }
        } catch { }
        try {
            foreach ($p in @($Pcent.PSObject.Properties)) {
                if ([string]$p.Name -eq $k -and $null -ne $p.Value -and [string]$p.Value -ne '') { return $p.Value }
            }
        } catch { }
    }
    return $null
}

function Format-BobTrayDigestPoolHeading {
    <#
    .SYNOPSIS
      FR #7243 / FR #7242 / FR #7299: known remaining is '<label> N%'; missing is
      '<label> unknown (reason)'; stale known keeps last % with [stale] only.
    #>
    param(
        [string]$Label,
        $RemainingPct = $null,
        [string]$Reason = '',
        [switch]$Stale
    )
    $lab = if ($Label) { [string]$Label } else { 'pool' }
    $pct = ConvertTo-BobTrayIntOrNull $RemainingPct
    $mark = Format-BobTrayStaleToken
    if ($Stale) {
        if ($null -ne $pct) { return ('{0} {1}% {2}' -f $lab, [int]$pct, $mark) }
        if ($Reason) { return ('{0} unknown ({1}) {2}' -f $lab, [string]$Reason, $mark) }
        return ('{0} {1}' -f $lab, $mark)
    }
    if ($null -ne $pct) { return ('{0} {1}%' -f $lab, [int]$pct) }
    $why = if ($Reason) { [string]$Reason } else { 'digest pcent missing' }
    return ('{0} unknown ({1})' -f $lab, $why)
}

function New-BobTrayDigestPoolRow {
    param(
        [string]$Id,
        [string]$Family,
        [string]$Label,
        $RemainingPct = $null,
        [string]$Reason = '',
        [switch]$NeverStale,
        [switch]$Stale
    )
    $pct = ConvertTo-BobTrayIntOrNull $RemainingPct
    # FR #7299: null remaining is never a known number (even if caller passed 0-ish junk via empty).
    $known = $null -ne $pct
    $isStale = [bool]$Stale -and -not [bool]$NeverStale
    if ($isStale -and -not $known) {
        $why = if ($Reason) { $Reason } else { 'missing fetched_at' }
    } elseif ($known) {
        $why = ''
    } else {
        $why = $(if ($Reason) { $Reason } else { 'digest pcent missing' })
    }
    return [pscustomobject]@{
        id            = $Id
        family        = $Family
        label         = $Label
        heading       = (Format-BobTrayDigestPoolHeading -Label $Label -RemainingPct $pct -Reason $why -Stale:$isStale)
        remaining_pct = $pct
        known         = [bool]$known
        reason        = $why
        never_stale   = [bool]$NeverStale
        stale         = [bool]$isStale
    }
}

function Get-BobTrayDigestPoolCatalog {
    <#
    .SYNOPSIS
      FR #7326 / FR #11403: fleet catalog is OpenCode go only (Copilot stays in digest,
      not tray hover/catalog). No Cursor, Grok chat, or OpenCode free meter.
      Per-machine xAI weekly is a separate block.
    #>
    param(
        $Digest,
        [string]$MachineId = ''
    )
    $ent = $null
    $pc = $null
    if ($Digest -and $Digest.machines) {
        $want = ''
        if ($MachineId) { $want = [string]$MachineId.Trim().ToLowerInvariant() }
        try {
            foreach ($p in @($Digest.machines.PSObject.Properties)) {
                $n = ([string]$p.Name).Trim().ToLowerInvariant()
                if ($want -and $n -ne $want) { continue }
                $ent = $p.Value
                if ($ent) { break }
            }
        } catch { }
        if (-not $ent -and $want) {
            try { $ent = $Digest.machines.$want } catch { }
        }
        if ($ent) {
            try { $pc = $ent.pcent } catch { $pc = $null }
        }
    }
    $noDigest = -not $Digest
    $gb = $null
    $gbWhy = 'digest xai_weekly / pcent grok-build missing'
    if ($noDigest) { $gbWhy = 'no digest' }
    try {
        if ($ent -and $ent.xai_weekly -and $null -ne $ent.xai_weekly.remaining_pct -and [string]$ent.xai_weekly.remaining_pct -ne '') {
            $gb = $ent.xai_weekly.remaining_pct
            $gbWhy = ''
        }
    } catch { }
    if ($null -eq $gb) {
        $gb = Get-BobDigestPcentValue -Pcent $pc -Keys @('grok-build', 'grok_build')
        if ($null -ne $gb) { $gbWhy = '' }
    }
    $ogo = Get-BobDigestPcentValue -Pcent $pc -Keys @('opencode-go', 'opencode_go')
    if ($null -eq $ogo -and $Digest) {
        try {
            $goFleet = $Digest.fleet_pools.'opencode-go'
            if ($goFleet) { $ogo = ConvertTo-BobTrayIntOrNull $(try { $goFleet.remaining } catch { $null }) }
        } catch { }
    }
    if ($null -eq $ogo -and $ent) {
        try {
            $wins = $ent.opencode_windows
            if ($wins) {
                foreach ($wid in @('rolling', 'week', 'month')) {
                    $rec = $null
                    try { $rec = $wins.$wid } catch { }
                    $rem = ConvertTo-BobTrayIntOrNull $(try { $rec.remaining_pct } catch { $null })
                    if ($null -ne $rem -and ($null -eq $ogo -or [int]$rem -lt [int]$ogo)) { $ogo = $rem }
                }
            }
        } catch { }
    }
    $ogWhy = if ($noDigest) { 'no digest' } elseif ($null -eq $ogo) { 'digest pcent opencode-go missing' } else { '' }

    $ogoStale = $false
    if ($null -ne $ogo) {
        $ogoFa = $null
        try { if ($Digest.fleet_pools.'opencode-go'.fetched_at) { $ogoFa = [string]$Digest.fleet_pools.'opencode-go'.fetched_at } } catch { }
        if (-not $ogoFa) { try { if ($Digest.opencode.fetched_at) { $ogoFa = [string]$Digest.opencode.fetched_at } } catch { } }
        $ogoFr = Get-BobPoolReadingFreshness -FetchedAt $ogoFa
        if ($ogoFr.state -ne 'fresh') { $ogoStale = $true }
    }
    $rows = @(
        (New-BobTrayDigestPoolRow -Id 'opencode-go' -Family 'opencode' -Label 'OpenCode go' -RemainingPct $ogo -Reason $ogWhy -Stale:$ogoStale)
    )
    $seen = @{
        'grok-build' = $true; 'grok-chat' = $true; 'opencode-free' = $true
        'opencode-go' = $true; 'cursor' = $true; 'copilot' = $true
        'grok_build' = $true; 'grok_chat' = $true; 'opencode_free' = $true
        'opencode_go' = $true; 'cursor-models' = $true; 'cursor_models' = $true
        'xai' = $true; 'xai_weekly' = $true
    }
    if ($pc) {
        try {
            foreach ($p in @($pc.PSObject.Properties)) {
                $n = [string]$p.Name
                if (-not $n -or $seen.ContainsKey($n.ToLowerInvariant())) { continue }
                $seen[$n.ToLowerInvariant()] = $true
                $rows += ,(New-BobTrayDigestPoolRow -Id $n -Family 'xai' -Label $n -RemainingPct $p.Value -Reason 'digest pcent extra')
            }
        } catch { }
    }
    return @($rows)
}

function Format-BobTrayPoolLayoutSnapshot {
    <#
    .SYNOPSIS
      FR #7326: xAI weekly block (channel lines + workers) then fleet Go/Copilot.
    #>
    param($Digest)
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add('xAI weekly')
    if ($Digest -and $Digest.machines) {
        try {
            foreach ($p in @($Digest.machines.PSObject.Properties)) {
                $node = $p.Value
                $xw = $null
                try { $xw = $node.xai } catch { }
                if (-not $xw) { try { $xw = $node.xai_weekly } catch { } }
                $cursorArgs = Get-BobTrayCursorHeadingArgs -Node $node
                $row = Format-BobTrayXaiWeeklyRow -MachineId ([string]$p.Name) -XaiWeekly $xw @cursorArgs
                $lines.Add([string]$row.heading)
                $wlist = @()
                try { $wlist = @($node.workers) } catch { }
                if (-not $wlist -or $wlist.Count -eq 0) {
                    try { $wlist = @($node.worker_lines) } catch { }
                }
                foreach ($w in @($wlist)) {
                    if ($w) { $lines.Add(('  {0}' -f [string]$w)) }
                }
            }
        } catch { }
    }
    foreach ($r in @(Get-BobTrayDigestPoolCatalog -Digest $Digest)) {
        if (-not $r) { continue }
        $did = ''
        try { $did = [string]$r.id } catch { }
        if ($did -in @('cursor', 'grok-chat', 'opencode-free')) { continue }
        $lines.Add([string]$r.heading)
    }
    return ($lines -join [Environment]::NewLine)
}

function Get-BobTrayDigestReportUrl {
    # FR #6142 / #7604: standalone URL for Update-BobTrayDigestPools (not Watch-BobTray-only).
    # Trim before blank check so whitespace-only env falls back to canonical.
    $u = ([string]$env:BOB_DIGEST_REPORT_URL).Trim()
    if ($u) { return $u }
    return 'https://bob.ntsa.uk/bob/v1/report'
}

function Test-BobTrayDiskFullText {
    # FR #8338: a full volume is not a tray defect. Do not intake it.
    param([string]$Text)
    return ([string]$Text) -match '(?i)not enough space on the disk|no space left on device|\bENOSPC\b'
}

function Write-BobTrayDigestFetchFailFile {
    <#
      FR #7604: always leave tray-digest-fetch-fail.json with reason + timestamp (no secrets).
      Also report once via Report-BobDeterministicException when available.
    #>
    param(
        [Parameter(Mandatory)][string]$Root,
        [string]$Reason = 'digest fetch failed',
        [string]$ErrorText = '',
        [switch]$Report
    )
    $run = Join-Path $Root 'run'
    try {
        if (-not (Test-Path -LiteralPath $run)) { New-Item -ItemType Directory -Force -Path $run | Out-Null }
    } catch { }
    $reason = ([string]$Reason).Trim()
    if (-not $reason) { $reason = 'digest fetch failed' }
    $err = ([string]$ErrorText).Trim()
    $err = ($err -replace '(?i)(bearer\s+)\S+', '$1***' -replace '(?i)(token[=:]\s*)\S+', '$1***' -replace '(?i)(password[=:]\s*)\S+', '$1***')
    if ($err.Length -gt 240) { $err = $err.Substring(0, 240) }
    if ($reason.Length -gt 240) { $reason = $reason.Substring(0, 240) }
    $failFlag = Join-Path $run 'tray-digest-fetch-fail.json'
    $failDoc = [ordered]@{
        v      = 1
        ts     = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        reason = $reason
        note   = $reason
        error  = $(if ($err) { $err } else { $reason })
    }
    try {
        $failTmp = $failFlag + '.tmp'
        [IO.File]::WriteAllText($failTmp, (ConvertTo-Json -InputObject $failDoc -Compress), (New-Object System.Text.UTF8Encoding $false))
        if (Test-Path -LiteralPath $failFlag) {
            [IO.File]::Replace($failTmp, $failFlag, [NullString]::Value)
        } else {
            [IO.File]::Move($failTmp, $failFlag)
        }
    } catch { }
    # FR #8338: disk-full stays local. Reporting it opens a crash whose hook then fails the same way.
    if ($Report -and (Test-BobTrayDiskFullText ($reason + ' ' + $err))) { $Report = $false }
    if ($Report) {
        try {
            if (Get-Command Report-BobDeterministicException -ErrorAction SilentlyContinue) {
                $ex = New-Object System.InvalidOperationException ($reason + $(if ($err) { ': ' + $err } else { '' }))
                Report-BobDeterministicException -Site 'Update-BobTrayDigestPools' -Exception $ex -ScriptPath $PSCommandPath -Repo 'SimonBarnett/bobiverse' | Out-Null
            }
        } catch { }
    }
    return $failFlag
}

function Update-BobTrayDigestPools {
    <#
    .SYNOPSIS
      FR #7510 / #7580 / #7604: GET digest and write run\tray-digest-pools.json for TipForm/Status pool paint.
    .NOTES
      Pool numbers for Status/TipForm come only from this file (never tray-status.json pool
      fields, local weekly, Cursor CLI, or opencode-fuel.json). UTF-8 no BOM; atomic replace.
      FR #7580: paint values and [stale] exactly as the digest publishes (Format -AsPublished);
      no local age override. On fetch failure keep last rows, set digest_ok=false + note;
      bob-tray.exe CrashHook.Reports once (FR #7505).
      FR #7604: resolve URL via Get-BobTrayDigestReportUrl in this module (standalone); every
      run writes pools and/or tray-digest-fetch-fail.json; empty URL / exceptions report.
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)][string]$Root,
        [string]$Url = '',
        [string]$DigestPath = '',
        $Digest = $null
    )
    $run = Join-Path $Root 'run'
    if (-not (Test-Path -LiteralPath $run)) {
        try { New-Item -ItemType Directory -Force -Path $run | Out-Null } catch { }
    }
    $outPath = Join-Path $run 'tray-digest-pools.json'
    $digestOk = $false
    $digestErr = ''
    $note = ''
    $doc = $null
    $wroteFail = $false
    try {
        if ($null -ne $Digest) {
            $doc = $Digest
        }
        elseif ($DigestPath) {
            if (-not (Test-Path -LiteralPath $DigestPath -PathType Leaf)) {
                throw ("digest fixture missing: {0}" -f $DigestPath)
            }
            $rawFix = [IO.File]::ReadAllText($DigestPath, (New-Object System.Text.UTF8Encoding $false))
            $doc = $rawFix | ConvertFrom-Json
        }
        else {
            $u = ([string]$Url).Trim()
            if (-not $u) {
                if (Get-Command Get-BobTrayDigestReportUrl -ErrorAction SilentlyContinue) {
                    try { $u = ([string](Get-BobTrayDigestReportUrl)).Trim() } catch { $u = '' }
                }
            }
            # FR #7604: empty URL after standalone resolve -> fail file + report (no quiet exit).
            if (-not $u) {
                $digestOk = $false
                $digestErr = 'empty digest URL'
                $note = 'digest unreachable: empty digest URL'
                [void](Write-BobTrayDigestFetchFailFile -Root $Root -Reason $note -ErrorText $digestErr -Report)
                $wroteFail = $true
            }
            else {
                # FR #7602: HttpWebRequest Timeout + ReadWriteTimeout (PS 5.1 IWR hang).
                if (-not (Get-Command Invoke-BobDigestHttpGet -ErrorAction SilentlyContinue)) {
                    $helperCands = @(
                        (Join-Path $PSScriptRoot '..\Private\Invoke-BobDigestHttpGet.ps1'),
                        (Join-Path (Split-Path $PSScriptRoot -Parent) 'Private\Invoke-BobDigestHttpGet.ps1')
                    )
                    foreach ($hc in $helperCands) {
                        if (Test-Path -LiteralPath $hc -PathType Leaf) { . $hc; break }
                    }
                }
                if (-not (Get-Command Invoke-BobDigestHttpGet -ErrorAction SilentlyContinue)) {
                    throw 'Invoke-BobDigestHttpGet missing'
                }
                # FR #8988: 12s budget plus one retry on GetResponse/503 (not only 503).
                if (Get-Command Invoke-BobDigestHttpGetWithRetry -ErrorAction SilentlyContinue) {
                    $got = Invoke-BobDigestHttpGetWithRetry -Uri $u -TimeoutSec 12
                }
                else {
                    $got = Invoke-BobDigestHttpGet -Uri $u -TimeoutSec 12
                }
                if (-not $got -or [int]$got.StatusCode -lt 200 -or [int]$got.StatusCode -ge 300) {
                    $code = $(if ($got) { $got.StatusCode } else { 'null' })
                    throw ('digest HTTP status {0} source={1}' -f $code, $u)
                }
                $doc = [string]$got.Text | ConvertFrom-Json
            }
        }
        if (-not $wroteFail) {
            if (-not $doc) { throw 'digest empty' }
            $digestOk = $true
            # FR #9144: successful HTTP still paint ear-offline when digest says so.
            try {
                $off = @()
                if ($doc.machines) {
                    foreach ($prop in @($doc.machines.PSObject.Properties)) {
                        if (Test-BobTrayDigestEarOffline -Node $prop.Value) {
                            $off += [string]$prop.Name
                        }
                    }
                }
                if ($off.Count -gt 0 -and -not $note) {
                    $note = ('digest ear-offline: {0}' -f ($off -join ','))
                }
            } catch { }
        }
    }
    catch {
        $digestOk = $false
        $digestErr = ([string]$_.Exception.Message)
        if ($digestErr.Length -gt 240) { $digestErr = $digestErr.Substring(0, 240) }
        # Strip anything that looks like a bearer/token fragment from the note.
        $digestErr = ($digestErr -replace '(?i)(bearer\s+)\S+', '$1***' -replace '(?i)(token[=:]\s*)\S+', '$1***')
        # FR #9144: distinguish ear-offline (ircBob Stopped / digest online=false) from GetResponse timeout.
        $earDoc = $null
        try {
            if (Get-Command Read-BobTrayDigestPoolsFallback -ErrorAction SilentlyContinue) {
                $fb = Read-BobTrayDigestPoolsFallback
                if ($fb -and $fb.machines) { $earDoc = $fb }
            }
        } catch { }
        $localMid = ''
        try {
            if (Get-Command Get-ThisMachineId -ErrorAction SilentlyContinue) {
                $localMid = [string](Get-ThisMachineId)
            }
        } catch { }
        $ircStatus = ''
        try { $ircStatus = [string](Get-BobTrayIrcBobServiceStatus) } catch { $ircStatus = '' }
        $note = Resolve-BobTrayDigestFailNote -DigestErr $digestErr -Doc $earDoc -LocalMachineId $localMid -IrcBobStatus $ircStatus
        [void](Write-BobTrayDigestFetchFailFile -Root $Root -Reason $note -ErrorText $digestErr -Report)
        $wroteFail = $true
    }

    $grok = New-Object System.Collections.Generic.List[object]
    $digestPools = @()
    $copilotPool = $null
    $copilotLine = 'Copilot - unknown'
    $copilotStaleLine = 'Copilot - [stale] unknown'
    $copilotFreshUntil = [int64]0
    $copilotBar = [pscustomobject]@{ known = $false; pct = 0; r = 88; g = 166; b = 255 }
    $opencodeLine = 'OpenCode  go n/a'
    $opencodeFree = $null
    $opencodeGo = $null
    $opencodeWindows = $null
    $opencodeWindowLines = @()
    $opencodeBars = @()

    if ($digestOk -and $doc) {
        if ($doc.machines) {
            try {
                foreach ($p in @($doc.machines.PSObject.Properties)) {
                    $mid = [string]$p.Name
                    if (-not $mid) { continue }
                    $node = $p.Value
                    $xw = Select-BobTrayXaiWeeklyFromDigestNode -Node $node
                    if (-not $xw) {
                        try { if ($node.xai) { $xw = $node.xai } } catch { }
                    }
                    # FR #7580: pass digest meter as published (no local age force).
                    $cursorArgs = Get-BobTrayCursorHeadingArgs -Node $node
                    $xaiRow = Format-BobTrayXaiWeeklyRow -MachineId $mid -XaiWeekly $xw -AsPublished -NoReadingReason $(if ($null -eq $xw) { 'digest xai_weekly null' } else { '' }) @cursorArgs
                    $barPct = $xaiRow.bar_pct
                    $bar = $null
                    if (Get-Command ConvertTo-BobTrayStatusBar -ErrorAction SilentlyContinue) {
                        try { $bar = ConvertTo-BobTrayStatusBar -RemainingPct $barPct } catch { $bar = $null }
                    }
                    if (-not $bar) {
                        $bar = [ordered]@{ known = $false; pct = 0; r = 88; g = 166; b = 255 }
                        if ($null -ne $barPct -and [string]$barPct -ne '') {
                            $bar.known = $true
                            $bar.pct = [Math]::Max(0, [Math]::Min(100, [int]$barPct))
                        }
                    }
                    $workers = @()
                    if (Get-Command Get-BobTrayDigestWorkers -ErrorAction SilentlyContinue) {
                        try {
                            $workers = @(
                                Get-BobTrayDigestWorkers -Digest $doc -MachineId $mid |
                                    ForEach-Object { Format-BobTrayWorkerLine -Worker $_ } |
                                    Where-Object { $_ }
                            )
                        } catch { $workers = @() }
                    }
                    if ($workers.Count -eq 0) {
                        try {
                            foreach ($w in @($node.workers)) {
                                if (-not $w) { continue }
                                if ($w -is [string]) { $workers += ,([string]$w); continue }
                                $nick = ''
                                try { $nick = [string]$w.nick } catch { }
                                if (-not $nick) { try { $nick = [string]$w.name } catch { } }
                                $st = 'idle'
                                try { if ($w.state) { $st = [string]$w.state } } catch { }
                                if ($nick) { $workers += ,('{0}: {1}' -f $nick, $st) }
                            }
                        } catch { }
                    }
                    $row = [ordered]@{}
                    foreach ($k in @($bar.Keys)) { $row[$k] = $bar[$k] }
                    $row['heading'] = [string]$xaiRow.heading
                    $row['red'] = [bool]$xaiRow.fuel_stale
                    $row['help'] = ''
                    $row['workers'] = @($workers)
                    $row['fuel_stale'] = [bool]$xaiRow.fuel_stale
                    $row['remaining_pct'] = $xaiRow.remaining_pct
                    $grok.Add([pscustomobject]$row)
                }
            } catch { }
        }

        try { $digestPools = @(Get-BobTrayDigestPoolCatalog -Digest $doc) } catch { $digestPools = @() }

        $copilotPool = $null
        try { $copilotPool = $doc.copilot } catch { }
        if (Get-Command Format-BobCopilotPoolLine -ErrorAction SilentlyContinue) {
            # FR #7580: Copilot line trusts digest fresh as published (no local age).
            try { $copilotLine = Format-BobCopilotPoolLine -Pool $copilotPool -AsPublished } catch { }
            try { $copilotStaleLine = Format-BobCopilotPoolLine -Pool $copilotPool -ForceStale -AsPublished } catch { }
        }
        if (-not $copilotLine) { $copilotLine = 'Copilot - unknown' }
        if (-not $copilotStaleLine) { $copilotStaleLine = 'Copilot - [stale] unknown' }
        if (Get-Command Get-BobCopilotFreshness -ErrorAction SilentlyContinue) {
            try {
                $cfr = Get-BobCopilotFreshness -Pool $copilotPool
                if ($cfr -and $null -ne $cfr.fresh_until) { $copilotFreshUntil = [int64]$cfr.fresh_until }
            } catch { }
        }
        $cPct = $null
        if (Get-Command Get-BobCopilotMeterBarPct -ErrorAction SilentlyContinue) {
            try { $cPct = Get-BobCopilotMeterBarPct -Pool $copilotPool } catch { $cPct = $null }
        }
        if ($null -ne $cPct) {
            $rgb = $null
            try {
                if (Get-Command Get-BobTrayBarFillRgb -ErrorAction SilentlyContinue) {
                    $rgb = Get-BobTrayBarFillRgb -Pct ([int]$cPct)
                }
            } catch { }
            $copilotBar = [pscustomobject]@{
                known = $true
                pct   = [int]$cPct
                r     = $(if ($rgb) { [int]$rgb.r } else { 88 })
                g     = $(if ($rgb) { [int]$rgb.g } else { 166 })
                b     = $(if ($rgb) { [int]$rgb.b } else { 255 })
            }
        }

        $ocPaint = Get-BobOpencodePaintFromDigest -Digest $doc
        $ocStale = $false
        try { if ($doc.stale) { $ocStale = $true } } catch { }
        $ocPack = $null
        if (Get-Command Format-BobOpencodeWindowLines -ErrorAction SilentlyContinue) {
            try {
                $ocPack = Format-BobOpencodeWindowLines -FreePct $ocPaint.free -Windows $ocPaint.windows -Stale:$ocStale
            } catch { $ocPack = $null }
        }
        if ($ocPack) {
            $opencodeLine = [string]$ocPack.summary
            if ($ocPack.free_heading) { $opencodeWindowLines += [string]$ocPack.free_heading }
            if ($ocPack.window_lines) { $opencodeWindowLines += @($ocPack.window_lines) }
            if ($ocPack.bars) { $opencodeBars = @($ocPack.bars) }
            $opencodeFree = $ocPack.free
            if ($null -ne $ocPack.go_remaining) { $opencodeGo = $ocPack.go_remaining } else { $opencodeGo = $ocPaint.go }
            if ($ocPack.windows) { $opencodeWindows = $ocPack.windows } elseif ($ocPaint.windows) { $opencodeWindows = $ocPaint.windows }
        } else {
            $opencodeGo = $ocPaint.go
            $opencodeFree = $ocPaint.free
            $opencodeWindows = $ocPaint.windows
            if ($null -ne $opencodeGo) { $opencodeLine = ('OpenCode  go {0}%' -f [int]$opencodeGo) }
        }
        if (-not $opencodeLine) { $opencodeLine = 'OpenCode  go n/a' }
        # FR #7580: clear prior fetch-fail marker after a successful digest paint.
        try {
            $okFlag = Join-Path $run 'tray-digest-fetch-fail.json'
            if (Test-Path -LiteralPath $okFlag) { Remove-Item -LiteralPath $okFlag -Force -ErrorAction SilentlyContinue }
        } catch { }
    }
    elseif (-not $digestOk) {
        # FR #7580: keep last successful paint; only flip digest_ok + note/error.
        $prev = $null
        if (Test-Path -LiteralPath $outPath -PathType Leaf) {
            try {
                $prevRaw = [IO.File]::ReadAllText($outPath, (New-Object System.Text.UTF8Encoding $false))
                $prev = $prevRaw | ConvertFrom-Json
            } catch { $prev = $null }
        }
        if ($prev) {
            try {
                foreach ($row in @($prev.grok)) { if ($row) { [void]$grok.Add($row) } }
            } catch { }
            try { $digestPools = @($prev.digest_pools) } catch { $digestPools = @() }
            try { if ($prev.copilot_pool) { $copilotPool = $prev.copilot_pool } } catch { }
            try { if ($prev.copilot_line) { $copilotLine = [string]$prev.copilot_line } } catch { }
            try { if ($prev.copilot_stale_line) { $copilotStaleLine = [string]$prev.copilot_stale_line } } catch { }
            try { if ($null -ne $prev.copilot_fresh_until) { $copilotFreshUntil = [int64]$prev.copilot_fresh_until } } catch { }
            try { if ($prev.copilot_bar) { $copilotBar = $prev.copilot_bar } } catch { }
            try { $copilotTaskLines = @($prev.copilot_task_lines) } catch { $copilotTaskLines = @() }
            try { if ($prev.opencode_line) { $opencodeLine = [string]$prev.opencode_line } } catch { }
            try { $opencodeFree = $prev.opencode_free } catch { }
            try { $opencodeGo = $prev.opencode_go } catch { }
            try { $opencodeWindows = $prev.opencode_windows } catch { }
            try { $opencodeWindowLines = @($prev.opencode_window_lines) } catch { $opencodeWindowLines = @() }
            try { $opencodeBars = @($prev.opencode_bars) } catch { $opencodeBars = @() }
            try {
                if ($null -ne $prev.ts -and [string]$prev.ts -ne '') {
                    $age = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - [int64]$prev.ts
                    if ($age -lt 0) { $age = 0 }
                    $note = (($note + ' last-good age=' + $age + 's').Trim())
                }
            } catch { }
        }
        # Marker for bob-tray.exe CrashHook (one report per failure window). FR #7604 helper.
        if (-not $wroteFail) {
            [void](Write-BobTrayDigestFetchFailFile -Root $Root -Reason $(if ($note) { $note } else { 'digest unreachable' }) -ErrorText $digestErr -Report)
            $wroteFail = $true
        }
    }

    $digestTs = $null
    if ($digestOk -and $doc) {
        try {
            if ($null -ne $doc.ts -and [string]$doc.ts -ne '') {
                $dto = ConvertTo-BobUtcDateTime $doc.ts
                if ($dto) { $digestTs = [int64]([DateTimeOffset]::new($dto)).ToUnixTimeSeconds() }
            }
        } catch { $digestTs = $null }
    }
    $model = [ordered]@{
        v                   = 1
        ts                  = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        digest_ts           = $digestTs
        digest_ok           = [bool]$digestOk
        digest_error        = $(if ($digestErr) { $digestErr } else { $null })
        note                = $(if ($note) { $note } else { '' })
        grok                = @($grok.ToArray())
        opencode_free       = $opencodeFree
        opencode_go         = $opencodeGo
        opencode_line       = $opencodeLine
        opencode_windows    = $opencodeWindows
        opencode_window_lines = @($opencodeWindowLines)
        opencode_bars       = @($opencodeBars)
        copilot_pool        = $copilotPool
        copilot_line        = $copilotLine
        copilot_stale_line  = $copilotStaleLine
        copilot_fresh_until = $copilotFreshUntil
        copilot_bar         = $copilotBar
        copilot_task_lines  = $(try { @($copilotTaskLines) } catch { @() })
        digest_pools        = @($digestPools)
    }

    try {
        $tmp = $outPath + '.tmp'
        $json = ConvertTo-Json -InputObject $model -Depth 10 -Compress
        [IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding $false))
        if (Test-Path -LiteralPath $outPath) {
            try { [IO.File]::Replace($tmp, $outPath, [NullString]::Value) }
            catch {
                Remove-Item -LiteralPath $outPath -Force
                [IO.File]::Move($tmp, $outPath)
            }
        } else {
            [IO.File]::Move($tmp, $outPath)
        }
        return $outPath
    }
    catch {
        # FR #7604: pools write failed --- still leave a fail file (reason + ts) and report.
        if (-not $wroteFail) {
            $werr = ([string]$_.Exception.Message)
            [void](Write-BobTrayDigestFetchFailFile -Root $Root -Reason ('digest pools write failed: {0}' -f $werr) -ErrorText $werr -Report)
        }
        return $null
    }
}

function Get-BobCopilotHistoricalMaxPct {
    <#
    .SYNOPSIS
      FR #6215: usage / max_recorded_usage * 100 as a two-decimal string.
      Denominator is a historical high-water mark, never a contractual quota.
      Missing/zero denominator => $null (caller paints no fabricated %).
    #>
    param($Used, $MaxRecorded)
    $u = $null
    $m = $null
    try {
        if ($null -ne $Used -and [string]$Used -ne '') { $u = [double]$Used }
    } catch { return $null }
    try {
        if ($null -ne $MaxRecorded -and [string]$MaxRecorded -ne '') { $m = [double]$MaxRecorded }
    } catch { return $null }
    if ($null -eq $u -or $null -eq $m -or $m -le 0) { return $null }
    return [string]::Format(
        [System.Globalization.CultureInfo]::InvariantCulture,
        '{0:0.00}',
        (100.0 * $u / $m)
    )
}

function Format-BobCopilotPoolLine {
    <#
    .SYNOPSIS
      FR #6301 / FR #6317: 'Copilot - <x>% left - <reset>' (OpenCode-style hyphen).
      Unlimited => 'unlimited' (never 0%). Stale keeps last % with [stale] only (FR #7299).
      FR #7580 -AsPublished: trust Pool.fresh (or omit age) for TipForm digest paint.
    #>
    param($Pool, $Now = $null, [switch]$ForceStale, [switch]$AsPublished)
    if (-not $Pool) { return 'Copilot - unknown' }
    $state = [string]$Pool.state
    $used = $Pool.used
    $reset = [string]$Pool.reset_at
    $isStale = $false
    if ($AsPublished) {
        if ($ForceStale) {
            $isStale = $true
        }
        else {
            $pubFresh = $null
            try {
                if ($null -ne $Pool.PSObject.Properties['fresh']) { $pubFresh = [bool]$Pool.fresh }
            } catch { $pubFresh = $null }
            if ($null -ne $pubFresh) { $isStale = -not $pubFresh }
            else { $isStale = $false }
        }
    }
    else {
        $freshness = Get-BobCopilotFreshness -Pool $Pool -Now $Now
        $isStale = $ForceStale -or ($freshness.state -eq 'stale')
    }
    $resetCompact = $null
    if ($reset -and -not [string]::IsNullOrWhiteSpace($reset)) {
        try {
            $lab = Format-BobResetLabel -PeriodEnd $reset -Now $Now
            if ($lab) {
                $resetCompact = ($lab -replace ' days?', 'd' -replace ' hours?', 'h' -replace ' minutes?', 'm' -replace ',', '' -replace '  ', ' ').Trim()
            }
        } catch { }
    }
    $staleMark = Format-BobTrayStaleToken
    $copilotErr = ''
    try { if ($Pool.last_error) { $copilotErr = [string]$Pool.last_error } } catch { }
    # FR #7242 before FR #7250 stale: skip-class states/errors are unknown(+reason), not stale %.
    # Unlimited pools often have null remaining - do not treat that as skip-class.
    $stLow = ([string]$state).Trim().ToLowerInvariant()
    $errLow = ([string]$copilotErr).Trim().ToLowerInvariant()
    $skipStates = @('no_token', 'no-token')
    $skipErrs = @(
        'system-profile-skipped', 'auth-unresolved', 'auth-file-missing',
        'no_token', 'no-token', 'missing_key', 'not installed', 'not-installed'
    )
    if (($stLow -in $skipStates) -or ($errLow -and ($skipErrs -contains $errLow))) {
        $unk = 'Copilot - unknown'
        if ($copilotErr) { $unk = ('Copilot - unknown ({0})' -f $copilotErr) }
        elseif ($state -and $state -notin @('ok', 'exhausted', '')) {
            $unk = ('Copilot - unknown ({0})' -f $state)
        }
        return $unk
    }
    $left = $null
    $unlimited = $false
    try { if ($Pool.unlimited) { $unlimited = [bool]$Pool.unlimited } } catch { }
    # FR #9781: trust digest/API unlimited=true even when remaining=0 and
    # overage_permitted=false (CCA create still works). Do not remap to exhausted.
    $remProbe = $null
    try { if ($null -ne $Pool.remaining -and [string]$Pool.remaining -ne '') { $remProbe = [int]$Pool.remaining } } catch { }
    $overageOk = $true
    try {
        if ($null -ne $Pool.overage_permitted -and [string]$Pool.overage_permitted -ne '') {
            $overageOk = [bool]$Pool.overage_permitted
        }
    } catch { }
    # FR #7299: unlimited never paints as 0%; prefer the word unlimited (or 100%).
    if ($unlimited) {
        if ($isStale) { return ('Copilot - unlimited {0}' -f $staleMark) }
        return 'Copilot - unlimited'
    }
    if ($state -eq 'exhausted') {
        $left = 0
    } else {
        try { if ($null -ne $Pool.remaining -and [string]$Pool.remaining -ne '') { $left = [int]$Pool.remaining } } catch { }
    }
    if ($state -ne 'exhausted' -and -not (Test-BobTrayPoolHasRealRemaining -Remaining $left -Error $copilotErr -State $state)) {
        $left = $null
    }
    # FR #7595: 0% with a known future reset is never stale.
    if ($isStale -and $null -ne $left -and (Test-BobPoolExhaustedUntilReset -RemainingPct $left -PeriodEnd $reset -Now $Now)) {
        $isStale = $false
    }
    if ($isStale) {
        # FR #7299 / #7595: last % stays. [stale] is immediately after the %, then the timer.
        if ($null -ne $left) {
            $mid = ('{0}% left {1}' -f [int]$left, $staleMark)
            if ($resetCompact) { $mid = ('{0} - {1}' -f $mid, $resetCompact) }
            return ('Copilot - {0}' -f $mid)
        }
        return ('Copilot - {0}' -f $staleMark)
    }
    if ($null -eq $left) {
        # FR #7242: unknown + reason. FR #7250: no updated HH:mm stamp.
        $unk = 'Copilot - unknown'
        if ($copilotErr) { $unk = ('Copilot - unknown ({0})' -f $copilotErr) }
        elseif ($state -and $state -notin @('ok', 'exhausted', '')) {
            $unk = ('Copilot - unknown ({0})' -f $state)
        }
        return $unk
    }
    $mid = ('{0}% left' -f [int]$left)
    if ($resetCompact) { $mid = ('{0} - {1}' -f $mid, $resetCompact) }
    return ('Copilot - {0}' -f $mid)
}


function Format-BobCopilotTaskLines {
    <#
    .SYNOPSIS
      FR #9750: one TipForm/hover line per digest.copilot.tasks row (model + working_on).
      Soft-allow after #9748: empty/missing tasks => no lines. Never invent machines.copilot.
    #>
    param($Tasks)
    $out = New-Object System.Collections.Generic.List[string]
    foreach ($t in @($Tasks)) {
        if (-not $t) { continue }
        $model = ''
        try {
            $model = [string]$t.model
            if (-not $model) { $model = [string]$t.start_model }
        } catch { $model = '' }
        $model = ([string]$model).Trim()
        $work = ''
        try { $work = [string]$t.working_on } catch { $work = '' }
        $work = ([string]$work).Trim()
        if (-not $work) {
            $task = ''
            $id = ''
            try { $task = ([string]$t.task).Trim() } catch { }
            try { $id = ([string]$t.id).Trim() } catch { }
            $work = ('{0} {1}' -f $task, $id).Trim()
        }
        if (-not $work -and -not $model) { continue }
        if ($model -and $work) { [void]$out.Add(('{0}: {1}' -f $model, $work)) }
        elseif ($work) { [void]$out.Add($work) }
        else { [void]$out.Add($model) }
    }
    return @($out)
}

function Get-BobCopilotMeterBarPct {
    <#
      FR #6301 / FR #6317: bar is % left. Unlimited uses 100 - historical-max used pct.
      Stale still returns the remaining % so TipForm/Status draw an empty/partial bar
      (0% left => empty fill). Unknown / unparseable => null (neutral empty track).
    #>
    param($Pool, $Now = $null)
    if (-not $Pool) { return $null }
    $unlimited = $false
    try { if ($Pool.unlimited) { $unlimited = [bool]$Pool.unlimited } } catch { }
    $remProbe = $null
    try { if ($null -ne $Pool.remaining -and [string]$Pool.remaining -ne '') { $remProbe = [int]$Pool.remaining } } catch { }
    $overageOk = $true
    try {
        if ($null -ne $Pool.overage_permitted -and [string]$Pool.overage_permitted -ne '') {
            $overageOk = [bool]$Pool.overage_permitted
        }
    } catch { }
    # FR #9781: trust unlimited=true (do not clear for rem=0 + !overage).
    if ($unlimited) {
        # FR #7299: unlimited bar is 100% left (never 0% from historical-max math).
        return 100
    }
    $state = ''
    try { $state = [string]$Pool.state } catch { }
    if ($state -eq 'exhausted' -or ($null -ne $remProbe -and $remProbe -le 0 -and -not $overageOk)) { return 0 }
    $err = ''
    try { if ($Pool.last_error) { $err = [string]$Pool.last_error } } catch { }
    if (-not (Test-BobTrayPoolHasRealRemaining -Remaining $Pool.remaining -Error $err -State $state)) {
        return $null
    }
    if ($null -eq $Pool.remaining -or [string]$Pool.remaining -eq '') { return $null }
    try { return [int]$Pool.remaining } catch { return $null }
}

function Test-BobPeriodExpired {
    # True when period_end is known and already past: the usage figure that goes with it is stale.
    param($PeriodEnd, $Now = $null)
    $dt = ConvertTo-BobUtcDateTime $PeriodEnd
    if (-not $dt) { return $false }
    $nowUtc = ConvertTo-BobUtcDateTime $Now
    if (-not $nowUtc) { $nowUtc = [DateTime]::UtcNow }
    return ($dt -le $nowUtc)
}

function Resolve-BobTrayLivePeriod {
    # Weekly pct + period_end for a Grok account row. A past period_end => both unknown (null), so
    # the tray hides them instead of showing n/a / a stale reset date.
    param($Pct, $PeriodEnd, $FetchedAt = $null, $Now = $null)
    $pctOut = $Pct
    $endOut = $null
    if ($PeriodEnd -and -not [string]::IsNullOrWhiteSpace([string]$PeriodEnd)) { $endOut = [string]$PeriodEnd }
    if ($endOut -and (Test-BobPeriodExpired -PeriodEnd $endOut -Now $Now)) {
        $pctOut = $null
        $endOut = $null
    }
    $label = $null
    if ($endOut) { $label = Format-BobResetLabel -PeriodEnd $endOut -FetchedAt $FetchedAt -Now $Now }
    return [pscustomobject]@{ pct = $pctOut; period_end = $endOut; reset_label = $label }
}

function Format-BobTrayWorkerLine {
    # "{irc nick}: {[kind/start_model[!]] }{work|offered:<work>|idle}[ Nm]" from work_since.
    param($Worker)
    if (-not $Worker) { return $null }
    $nick = ([string]$Worker.nick).Trim()
    if (-not $nick) { return $null }
    if ($nick -match '^(?i)w-[a-z0-9]+-\d+$') { return $null }
    $state = ([string]$Worker.state).Trim().ToLowerInvariant()
    $sinceMins = $null
    if ($Worker.PSObject.Properties.Name -contains 'work_since' -and $Worker.work_since) {
        try {
            $rawSince = $Worker.work_since
            if ($rawSince -is [datetime]) { $t = [datetime]$rawSince }
            else {
                $t = [datetime]::Parse([string]$rawSince, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind)
            }
            if ($t.Kind -eq [DateTimeKind]::Unspecified) { $t = [datetime]::SpecifyKind($t, [DateTimeKind]::Utc) }
            $delta = [datetime]::UtcNow - $t.ToUniversalTime()
            $mins = [int][Math]::Floor($delta.TotalMinutes)
            if ($mins -lt 0) { $mins = 0 }
            $sinceMins = $mins
        } catch { $sinceMins = $null }
    }
    $text = 'idle'
    $job = ''
    if ($Worker.work) { $job = [string]$Worker.work }
    elseif ($Worker.working_on) { $job = [string]$Worker.working_on }
    $task = ''
    $taskMatch = [regex]::Match($job, '(?i)\b(PR|MRB|FIX|UAT|FR)\b')
    if ($taskMatch.Success) {
        $task = $taskMatch.Groups[1].Value.ToUpperInvariant()
        if ($task -eq 'FR') { $task = 'PR' }
    }
    $jobRef = ''
    $md = [regex]::Match($job, 'https://github\.com/([^/\s]+)/([^/\s]+)/(?:issues|pull)/(\d+)')
    if ($md.Success) { $jobRef = '{0}/{1}#{2}' -f $md.Groups[1].Value, $md.Groups[2].Value, $md.Groups[3].Value }
    else {
        $short = [regex]::Match($job, '(?i)^([A-Za-z0-9_.-]+)\s+(?:MRB|FR|FIX|UAT)\s+#(\d+)')
        if ($short.Success) { $jobRef = 'SimonBarnett/{0}#{1}' -f $short.Groups[1].Value, $short.Groups[2].Value }
        else {
            $bare = [regex]::Match($job, '([A-Za-z0-9_.-]{2,}/[A-Za-z0-9_.-]{2,})#(\d+)')
            if ($bare.Success) { $jobRef = '{0}#{1}' -f $bare.Groups[1].Value, $bare.Groups[2].Value }
        }
    }
    if ($state -eq 'doing' -or $state -eq 'offered' -or $state -eq 'running' -or $state -eq 'waiting') {
        if ($jobRef) { $text = $(if ($task) { '{0} {1}' -f $task, $jobRef } else { $jobRef }) }
        elseif ($job) {
            $text = ($job -replace '[\r\n\t]+', ' ').Trim()
            if (-not $text) { $text = 'working' }
        }
        else { $text = 'working' }
    }
    if ($null -ne $sinceMins) {
        $h = [int][Math]::Floor($sinceMins / 60)
        $m = $sinceMins % 60
        $age = $(if ($h -gt 0) { '{0} h {1} mn' -f $h, $m } else { '{0} mn' -f $m })
        if ($state -eq 'idle') { $text = ('idle {0}' -f $age) }
        else { $text = ('{0} {1}' -f $text, $age) }
    }
    return ('{0}: {1}' -f $nick, $text)
}
function Get-BobTrayDigestWorkers {
    # Digest machines.<id>.workers -> tile worker rows (FR #7147 carries start_model).
    param($Digest, [string]$MachineId)
    if (-not $Digest -or -not $Digest.machines -or -not $MachineId) { return @() }
    $ent = $null
    foreach ($p in @($Digest.machines.PSObject.Properties)) {
        if ([string]$p.Name -ieq $MachineId) { $ent = $p.Value; break }
    }
    if (-not $ent -or -not ($ent.PSObject.Properties.Name -contains 'workers')) { return @() }
    $node = $ent.workers
    $isNickMap = $false
    if ($node -is [pscustomobject] -or $node -is [System.Collections.IDictionary]) {
        foreach ($prop in @($node.PSObject.Properties)) {
            if ([string]$prop.Name -match '^[A-Za-z0-9_]+\-\d+$') { $isNickMap = $true; break }
        }
    }
    $rows = @()
    if ($isNickMap) {
        foreach ($prop in @($node.PSObject.Properties)) {
            $nick = [string]$prop.Name
            if ($nick -notmatch '^[A-Za-z0-9_]+\-\d+$') { continue }
            $val = $prop.Value
            $row = [ordered]@{ nick = $nick; state = 'idle'; work = ''; updated = '' }
            if ($val -is [pscustomobject] -or $val -is [System.Collections.IDictionary]) {
                if ($val.state) { $row.state = [string]$val.state }
                if ($val.work) { $row.work = [string]$val.work }
                elseif ($val.job) { $row.work = [string]$val.job }
                elseif ($val.working_on) { $row.work = [string]$val.working_on }
                if ($val.updated) { $row.updated = [string]$val.updated }
                if ($val.work_since) { $row.work_since = [string]$val.work_since }
                elseif ($val.updated) { $row.work_since = [string]$val.updated }
                # FR #8155: activity heartbeat fields for tray progress age.
                if ($val.PSObject.Properties.Name -contains 'last_progress' -and $val.last_progress) {
                    $row.last_progress = [string]$val.last_progress
                }
                if ($val.PSObject.Properties.Name -contains 'progress_phase' -and $val.progress_phase) {
                    $row.progress_phase = [string]$val.progress_phase
                }
                if ($val.kind) { $row.kind = [string]$val.kind }
                elseif ($val.agent) { $row.kind = [string]$val.agent }
                if ($val.start_model) { $row.start_model = [string]$val.start_model }
                elseif ($val.model) { $row.start_model = [string]$val.model }
                if ($val.PSObject.Properties.Name -contains 'model_mismatch') { $row.model_mismatch = [bool]$val.model_mismatch }
                if ($val.configured_model) { $row.configured_model = [string]$val.configured_model }
                if ($val.start_effort) { $row.start_effort = [string]$val.start_effort }
                if ($val.cursor_account -eq 'si@ntsa.uk') { $row.cursor_account = 'si@ntsa.uk' }
            }
            $st = ([string]$row.state).Trim().ToLowerInvariant()
            if ($st -ne 'doing' -and $st -ne 'idle' -and $st -ne 'offered') { continue }
            $rows += ,[pscustomobject]$row
        }
    }
    else {
        foreach ($w in @($node)) {
            if (-not $w -or -not ($w.PSObject.Properties.Name -contains 'nick')) { continue }
            $st = ([string]$w.state).Trim().ToLowerInvariant()
            if ($st -ne 'doing' -and $st -ne 'idle' -and $st -ne 'offered') { continue }
            $since = ''
            if ($w.work_since) { $since = [string]$w.work_since }
            elseif ($w.updated) { $since = [string]$w.updated }
            $row = [ordered]@{ nick = [string]$w.nick; state = $st; work = [string]$w.work; updated = [string]$w.updated; work_since = $since }
            if ($w.kind) { $row.kind = [string]$w.kind }
            elseif ($w.agent) { $row.kind = [string]$w.agent }
            if ($w.start_model) { $row.start_model = [string]$w.start_model }
            elseif ($w.model) { $row.start_model = [string]$w.model }
            if ($w.PSObject.Properties.Name -contains 'model_mismatch') { $row.model_mismatch = [bool]$w.model_mismatch }
            if ($w.configured_model) { $row.configured_model = [string]$w.configured_model }
            if ($w.start_effort) { $row.start_effort = [string]$w.start_effort }
            if ($w.cursor_account -eq 'si@ntsa.uk') { $row.cursor_account = 'si@ntsa.uk' }
            # FR #8155: activity heartbeat fields for tray progress age.
            if ($w.PSObject.Properties.Name -contains 'last_progress' -and $w.last_progress) {
                $row.last_progress = [string]$w.last_progress
            }
            if ($w.PSObject.Properties.Name -contains 'progress_phase' -and $w.progress_phase) {
                $row.progress_phase = [string]$w.progress_phase
            }
            $rows += ,[pscustomobject]$row
        }
    }
    # The stored digest keeps seat rows on worker_list while machines.*.workers is {}.
    if (@($rows).Count -eq 0 -and $ent) {
        foreach ($altName in @('worker_list', 'workers_last_good')) {
            if (@($ent.PSObject.Properties.Name) -notcontains $altName) { continue }
            foreach ($w in @($ent.$altName)) {
                if (-not $w) { continue }
                $nick = ''
                try { $nick = [string]$w.nick } catch { }
                if (-not $nick) { continue }
                $st = 'idle'
                try { if ($w.state) { $st = ([string]$w.state).Trim().ToLowerInvariant() } } catch { }
                if ($st -ne 'doing' -and $st -ne 'idle' -and $st -ne 'offered') { continue }
                $work = ''
                try {
                    if ($w.work) { $work = [string]$w.work }
                    elseif ($w.working_on) { $work = [string]$w.working_on }
                } catch { }
                $since = ''
                try {
                    if ($w.work_since) { $since = [string]$w.work_since }
                    elseif ($w.last_progress) { $since = [string]$w.last_progress }
                } catch { }
                $row = [ordered]@{ nick = $nick; state = $st; work = $work; updated = ''; work_since = $since }
                try { if ($w.kind) { $row.kind = [string]$w.kind } } catch { }
                $rows += ,[pscustomobject]$row
            }
            if (@($rows).Count -gt 0) { break }
        }
    }
    return @($rows | Sort-Object -Property nick)
}
function Get-BobTrayTitle {
    param($MachineId)
    $mid = [string]$MachineId
    if (-not $mid) {
        try { $mid = Get-ThisMachineId } catch { }
    }
    if (-not $mid -and $env:BOB_MACHINE_ID) { $mid = [string]$env:BOB_MACHINE_ID }
    if (-not $mid) { $mid = 'this-machine' }
    # Systray heading is #Bobiverse - {MACHINE}. The icon tip stays the weekly short.
    return ('#Bobiverse - {0}' -f $mid.ToUpperInvariant())
}

function Test-BobLiveGrokIsFleetSeat {
    <#
    .SYNOPSIS
      FR #5688: true when a live grok.exe belongs to a Bob seat (bob-worker parent chain).
      User-hosted sessions (PriorityAgent.exe, bare explorer, etc.) are false.
    #>
    param(
        [string]$ParentName,
        [string]$ParentPath,
        [string]$CommandLine,
        [string[]]$AncestorNames
    )
    $names = @()
    if ($ParentName) { $names += [string]$ParentName }
    foreach ($a in @($AncestorNames)) {
        if ($a) { $names += [string]$a }
    }
    foreach ($n in $names) {
        $leaf = [IO.Path]::GetFileNameWithoutExtension($n)
        if ($leaf -match '(?i)^bob-worker') { return $true }
    }
    if ($ParentPath -and ($ParentPath -match '(?i)[\\/]bob-worker')) { return $true }
    if ($CommandLine -and ($CommandLine -match '(?i)(?:^|[\\/\s])bob-worker')) { return $true }
    return $false
}

function Get-BobWin32ProcessTimed {
    <#
      FR #8891 / #8888: Get-CimInstance Win32_Process can hang past the 45s
      update-hover-engine step even with a Name= filter. EnumerationOptions.Timeout
      returns what it has (or nothing) instead of blocking the warm runspace.
    #>
    param(
        [Parameter(Mandatory)][string]$WqlWhere,
        [int]$TimeoutSec = 8,
        [string]$Select = 'ProcessId, ParentProcessId, Name, CommandLine, ExecutablePath, CreationDate'
    )
    $rows = New-Object System.Collections.Generic.List[object]
    try {
        $scope = New-Object System.Management.ManagementScope
        $query = New-Object System.Management.ObjectQuery ("SELECT {0} FROM Win32_Process WHERE {1}" -f $Select, $WqlWhere)
        $opt = New-Object System.Management.EnumerationOptions
        $opt.Timeout = [TimeSpan]::FromSeconds([Math]::Max(1, $TimeoutSec))
        $opt.ReturnImmediately = $false
        $searcher = New-Object System.Management.ManagementObjectSearcher($scope, $query, $opt)
        foreach ($mo in @($searcher.Get())) {
            $ppid = 0
            try { $ppid = [int]$mo['ParentProcessId'] } catch { $ppid = 0 }
            $rows.Add([pscustomobject]@{
                ProcessId       = [int]$mo['ProcessId']
                ParentProcessId = $ppid
                Name            = [string]$mo['Name']
                CommandLine     = [string]$mo['CommandLine']
                ExecutablePath  = [string]$mo['ExecutablePath']
                CreationDate    = $mo['CreationDate']
            })
        }
    } catch { }
    return @($rows.ToArray())
}

function Get-BobLiveGrokAgents {
    # grok.exe on this box, including sessions Bob did not start. Not Grok Bot.exe.
    # FR #5688: each row carries fleetSeat (bob-worker parent chain). Digest uses only fleet seats.
    if ($env:BOB_SKIP_LIVE_GROK -eq '1') { return @() }
    $byPid = @{}
    $sessPath = Join-Path $env:USERPROFILE '.grok\active_sessions.json'
    if (Test-Path $sessPath) {
        try {
            foreach ($s in @(Get-Content $sessPath -Raw -Encoding UTF8 | ConvertFrom-Json)) {
                if (-not $s.pid) { continue }
                $byPid[[int]$s.pid] = $s
            }
        }
        catch { }
    }
    $out = @()
    $procs = @()
    $wmiTimeoutSec = 8
    try {
        $rawTo = [string]$env:BOB_LIVE_GROK_WMI_TIMEOUT_SEC
        if ($rawTo -and $rawTo.Trim()) { $wmiTimeoutSec = [Math]::Max(1, [Math]::Min(30, [int]$rawTo.Trim())) }
    } catch { $wmiTimeoutSec = 8 }
    try {
        # FR #8404: grok.exe only. FR #8891: EnumerationOptions.Timeout so a hung WMI
        # host cannot burn the whole update-hover-engine 45s budget.
        $procs = @(Get-BobWin32ProcessTimed -WqlWhere "Name='grok.exe'" -TimeoutSec $wmiTimeoutSec)
    }
    catch { return @() }
    $parentByPid = @{}
    foreach ($p in $procs) {
        $cmd = [string]$p.CommandLine
        if ($cmd -match '--type=') { continue }
        if ([string]$p.Name -match 'Grok Bot') { continue }
        $procId = [int]$p.ProcessId
        $meta = $null
        if ($byPid.ContainsKey($procId)) { $meta = $byPid[$procId] }
        $cwd = $null
        $sid = ('grok-' + $procId)
        $opened = $null
        if ($meta) {
            if ($meta.cwd) { $cwd = [string]$meta.cwd }
            if ($meta.session_id) { $sid = [string]$meta.session_id }
            if ($meta.opened_at) { $opened = [string]$meta.opened_at }
        }
        if (-not $opened -and $p.CreationDate) {
            try { $opened = [Management.ManagementDateTimeConverter]::ToDateTime($p.CreationDate).ToUniversalTime().ToString('o') } catch { }
        }
        $parentName = $null
        $parentPath = $null
        $ancestors = @()
        $walk = 0
        try { $walk = [int]$p.ParentProcessId } catch { $walk = 0 }
        for ($i = 0; $i -lt 6 -and $walk -gt 0; $i++) {
            $par = $null
            if ($parentByPid.ContainsKey($walk)) { $par = $parentByPid[$walk] }
            else {
                try {
                    $parRows = @(Get-BobWin32ProcessTimed -WqlWhere ("ProcessId={0}" -f $walk) -TimeoutSec $wmiTimeoutSec)
                    if ($parRows.Count -gt 0) { $par = $parRows[0] }
                } catch { $par = $null }
                $parentByPid[$walk] = $par
            }
            if (-not $par) { break }
            $nm = [string]$par.Name
            if ($i -eq 0) {
                $parentName = $nm
                $parentPath = [string]$par.ExecutablePath
            }
            if ($nm) { $ancestors += $nm }
            try { $walk = [int]$par.ParentProcessId } catch { break }
        }
        $fleet = [bool](Test-BobLiveGrokIsFleetSeat -ParentName $parentName -ParentPath $parentPath -AncestorNames $ancestors -CommandLine $cmd)
        $out += ,[pscustomobject]@{
            id         = $sid
            sessionId  = $sid
            pid        = $procId
            cwd        = $cwd
            claimedAt  = $opened
            machine    = $null
            state      = 'running'
            source     = 'live-grok'
            parentName = $parentName
            fleetSeat  = $fleet
        }
    }
    return $out
}

function Get-BobTrayRepoLabel {
    param($Job, [switch]$SkipGit)
    if ($Job -and $Job.repo) {
        $r = [string]$Job.repo
        if ($r -and $r.Trim() -and $r.Trim() -ne '?' -and -not (Test-BobTrayLooksLikeSha $r)) {
            return $r.Trim()
        }
    }
    $cwd = $null
    if ($Job) { $cwd = [string]$Job.cwd }
    if (-not $SkipGit -and $cwd) {
        $slug = Get-GitHubSlugFromCwd $cwd
        if ($slug -and $slug -ne '?' -and -not (Test-BobTrayLooksLikeSha $slug)) { return $slug }
    }
    if ($cwd) {
        try {
            $leaf = Split-Path $cwd -Leaf
            if ($leaf -and -not (Test-BobTrayLooksLikeSha $leaf)) { return $leaf }
        }
        catch { }
    }
    return '?'
}

function Get-BobJobTrayFields {
    param($Job, [switch]$SkipGit)
    if (-not $Job) { return $null }
    $repo = Get-BobTrayRepoLabel -Job $Job -SkipGit:$SkipGit
    if ($repo -eq '?' -or (Test-BobTrayLooksLikeSha $repo)) { $repo = $null }
    $sha = $null
    if ($Job.sha) { $sha = [string]$Job.sha.Trim() }
    elseif (-not $SkipGit -and $Job.cwd) {
        try { $sha = Get-BobGitShortSha ([string]$Job.cwd) } catch { }
    }
    $model = $null
    if ($Job.model) { $model = [string]$Job.model }
    else {
        try { $model = Get-BobIrcModelFromJob $Job } catch { }
    }
    $desc = $null
    if ($Job.description) { $desc = [string]$Job.description }
    elseif ($Job.task) { $desc = [string]$Job.task }
    elseif ($Job.goal) {
        $g = [string]$Job.goal
        if ($g.Length -gt 48) { $g = $g.Substring(0, 45) + '...' }
        $desc = $g
    }
    $runTime = $null
    if ($Job.run_time) { $runTime = [string]$Job.run_time }
    else {
        $when = $Job.claimedAt
        if (-not $when) { $when = $Job.createdAt }
        $age = Get-BobJobAge $when
        if ($age -and $age -ne '?') { $runTime = $age }
    }
    return [pscustomobject]@{
        repo        = $repo
        sha         = $sha
        model       = $model
        description = $desc
        run_time    = $runTime
    }
}

function Format-BobTrayJobLine {
    param($Job, [switch]$SkipGit)
    if (-not $Job) { return $null }
    $f = Get-BobJobTrayFields -Job $Job -SkipGit:$SkipGit
    if (-not $f) { return $null }
    if (-not $f.repo -and -not $f.sha) { return $null }
    $st = [string]$Job.state
    if (-not $st) { $st = 'running' }
    if ($st -eq 'running') { $st = 'START' }
    elseif ($st -eq 'queued') { $st = 'QUEUED' }
    elseif ($st -eq 'stopped' -or $st -eq 'done' -or $st -eq 'complete') { $st = 'STOP' }
    else { $st = $st.ToUpperInvariant() }
    $parts = @($st)
    if ($f.repo) { $parts += $f.repo }
    if ($f.sha) { $parts += $f.sha }
    if ($f.model) { $parts += $f.model }
    if ($f.description) { $parts += $f.description }
    if ($f.run_time) { $parts += $f.run_time }
    return ($parts -join '  ')
}

function ConvertTo-BobTrayIntOrNull {
    param($Value)
    if ($null -eq $Value) { return $null }
    if (($Value -is [string]) -and [string]::IsNullOrWhiteSpace([string]$Value)) { return $null }
    try { return [int]$Value } catch { return $null }
}

function Test-BobTrayPoolHasRealRemaining {
    <#
    .SYNOPSIS
      FR #7242: 0% is a real reading only when the provider reported remaining.
      Skip-class errors (system-profile-skipped, no_token, ...) are unknown even if remaining_pct is 0.
    #>
    param(
        $Remaining = $null,
        $Error = '',
        $WeeklyKnown = $null,
        $State = ''
    )
    $st = ([string]$State).Trim().ToLowerInvariant()
    if ($st -in @('no_token', 'no-token')) { return $false }
    if ($null -ne $WeeklyKnown -and [string]$WeeklyKnown -ne '') {
        try {
            if ([bool]$WeeklyKnown -eq $false -or [string]$WeeklyKnown -eq 'false') { return $false }
        } catch { }
    }
    $err = ([string]$Error).Trim().ToLowerInvariant()
    $skip = @(
        'system-profile-skipped', 'auth-unresolved', 'auth-file-missing',
        'no_token', 'no-token', 'missing_key', 'not installed', 'not-installed'
    )
    if ($err -and ($skip -contains $err)) { return $false }
    return ($null -ne (ConvertTo-BobTrayIntOrNull $Remaining))
}

function Get-BobCursorSpendingGroupCatalog {
    return @(
        [pscustomobject]@{ id = 'grok-chat'; label = 'grok chat'; pcent_source = 'grok-chat' }
        [pscustomobject]@{ id = 'high-cost-models'; label = 'high cost models'; pcent_source = 'high-cost-models' }
        # Auto model picker → planUsage.autoPercentUsed (Cursor Models / autoBucketModels).
        # TipForm label FR #448: "Low cost models" (id stays auto for wire/cache compat).
        # Not on-demand. Legacy id low-cost-models still accepted in remain lookups.
        [pscustomobject]@{ id = 'auto'; label = 'Low cost models'; pcent_source = 'cursor-models' }
    )
}

function Get-BobTrayCursorGroupHelpTooltip {
    param([string]$GroupId)
    switch -Regex ($GroupId) {
        '^(grok-chat|grok.chat|sand)$' {
            return @'
grok chat (Cursor Sand / Grok Bot pool)
Included: Grok Bot desktop turns (Temporal sand). Fuel for grok-bot only — not MRB/PR builds.
Source: GetSandUsageStatus.usagePercent (remaining = 100 − used). 0% means exhausted, not unknown.
'@.Trim()
        }
        '^(high-cost-models|high.cost|other-models)$' {
            return @'
high cost models (named / Other Models / API tier)
Included: specific third-party / premium API models on planUsage.apiPercentUsed.
Not the Auto meter. 0% means this bar is empty, not n/a.
'@.Trim()
        }
        '^(auto|low-cost-models|low.cost|cursor-models)$' {
            return @'
Low cost models (Auto model / Cursor Models pool)
When the model picker is Auto, requests draw from this meter (planUsage.autoPercentUsed).
autoBucketModels includes default (Auto), Composer, Grok, Vega, etc. Docs: Auto bills at the
routed model's list price and uses the Cursor Models pool (Other Models only if the router
picks third-party). This is the cursor-models MRB/PR fuel gate. Not on-demand.
'@.Trim()
        }
        default {
            return @'
Cursor spending group. Hover a named bar (grok chat / high cost / Low cost models) for that quota.
0% is a real remaining value - never shown as n/a.
'@.Trim()
        }
    }
}

function Get-BobCursorGroupRemainFromLocalDoc {
    param($LocalCursorDoc, [string]$GroupId)
    if (-not $LocalCursorDoc) { return $null }
    $want = [string]$GroupId
    if ($want -eq 'low-cost-models' -or $want -eq 'cursor-models') { $want = 'auto' }
    # FR #445: grok-chat = Sand only — never Cursor remaining_pct / auto / high-cost.
    if ($want -eq 'grok-chat') {
        foreach ($g in @($LocalCursorDoc.cursor_spending_groups)) {
            if (-not $g) { continue }
            if ([string]$g.id -ne 'grok-chat') { continue }
            if ($null -ne $g.remaining_pct -and [string]$g.remaining_pct -ne '') {
                return [int]$g.remaining_pct
            }
        }
        if ($null -ne $LocalCursorDoc.sand_remaining_pct -and [string]$LocalCursorDoc.sand_remaining_pct -ne '') {
            return [int]$LocalCursorDoc.sand_remaining_pct
        }
        return $null
    }
    foreach ($g in @($LocalCursorDoc.cursor_spending_groups)) {
        if (-not $g) { continue }
        $gid = [string]$g.id
        if ($gid -eq 'low-cost-models' -or $gid -eq 'cursor-models') { $gid = 'auto' }
        if ($gid -eq 'grok-chat') { continue }
        if ($gid -ne $want) { continue }
        if ($null -ne $g.remaining_pct -and [string]$g.remaining_pct -ne '') {
            return [int]$g.remaining_pct
        }
    }
    # FR #6144: empty remaining_pct must not cast to 0.
    if ($want -eq 'auto' -and (Test-BobTrayRemainingKnown $LocalCursorDoc.remaining_pct)) {
        try { return [int]$LocalCursorDoc.remaining_pct } catch { return $null }
    }
    return $null
}

function Get-BobCursorGroupRemainFromSeatCache {
    param($SeatCacheEntry, [string]$GroupId)
    if (-not $SeatCacheEntry) { return $null }
    if ($SeatCacheEntry.groups) {
        $g = $SeatCacheEntry.groups.$GroupId
        if ($g -and $null -ne $g.remaining_pct -and [string]$g.remaining_pct -ne '') {
            try { return [int]$g.remaining_pct } catch { }
        }
    }
    if (($GroupId -eq 'low-cost-models' -or $GroupId -eq 'auto') -and $null -ne $SeatCacheEntry.remaining_pct -and [string]$SeatCacheEntry.remaining_pct -ne '') {
        try { return [int]$SeatCacheEntry.remaining_pct } catch { }
    }
    if ($SeatCacheEntry.groups -and $GroupId -eq 'auto' -and -not $SeatCacheEntry.groups.auto) {
        $g = $SeatCacheEntry.groups.'low-cost-models'
        if ($g -and $null -ne $g.remaining_pct -and [string]$g.remaining_pct -ne '') {
            try { return [int]$g.remaining_pct } catch { }
        }
    }
    return $null
}

function Test-BobTrayWorkerNickKey {
    # Shop seat nick grammar: {machine}-{pid} (FR #357 / gh-Jeeves workers map).
    param([string]$Key)
    return ([string]$Key -match '^[A-Za-z0-9_]+-\d+$')
}

function Get-BobTrayWorkersFromNickMap {
    # Jeeves digest: workers is an object keyed by nick → {state,job|work,ts} (not an array).
    # FR #1547: Jeeves exports activity as `.work`; also accept `.job` / `.working_on`.
    param($WorkersNode, [string]$MachineIdFilter = '')
    $out = @()
    if (-not $WorkersNode) { return $out }

    $isNickMap = $false
    if ($WorkersNode -is [pscustomobject] -or $WorkersNode -is [System.Collections.IDictionary]) {
        foreach ($prop in @($WorkersNode.PSObject.Properties)) {
            if (Test-BobTrayWorkerNickKey ([string]$prop.Name)) { $isNickMap = $true; break }
        }
    }
    function Resolve-BobTraySeatMachineId {
        param([string]$Nick, [string]$Filter)
        $nickMachine = $null
        if ($Nick -match '^([A-Za-z0-9_]+)-\d+$') {
            $nickMachine = [string]$Matches[1]
        }
        if ($Filter) {
            if ($nickMachine -and ($nickMachine.ToLowerInvariant() -ne $Filter.ToLowerInvariant())) {
                return $null
            }
            return $Filter
        }
        if ($nickMachine) { return $nickMachine }
        $mac = Resolve-BobiverseMachineFromIrcNick $Nick
        # Ignore bogus ids equal to the full nick (empty nicks{} Resolve-BobiverseMachineId passthrough).
        if ($mac -and $mac -ne $Nick) { return $mac }
        return $null
    }

    if ($isNickMap) {
        foreach ($prop in @($WorkersNode.PSObject.Properties)) {
            $nick = [string]$prop.Name
            if (-not (Test-BobTrayWorkerNickKey $nick)) { continue }
            $mac = Resolve-BobTraySeatMachineId -Nick $nick -Filter $MachineIdFilter
            if (-not $mac) { continue }
            $val = $prop.Value
            $state = 'idle'
            $job = ''
            if ($val -is [pscustomobject] -or $val -is [System.Collections.IDictionary]) {
                if ($val.state) { $state = [string]$val.state }
                if ($val.job) { $job = [string]$val.job }
                elseif ($val.work) { $job = [string]$val.work }
                elseif ($val.working_on) { $job = [string]$val.working_on }
            }
            elseif ($null -ne $val -and [string]$val -ne '') {
                $job = [string]$val
            }
            $out += ,[pscustomobject]@{
                nick    = $nick
                machine = $mac
                state   = $state
                job     = $job
            }
        }
        return $out
    }

    # Legacy: array of nick strings or objects with .nick
    foreach ($wn in @($WorkersNode)) {
        if (-not $wn) { continue }
        $nick = [string]$wn
        $state = 'idle'
        $job = ''
        if ($wn -is [pscustomobject] -or $wn -is [System.Collections.IDictionary]) {
            if ($wn.nick) { $nick = [string]$wn.nick }
            elseif ($wn.id) { $nick = [string]$wn.id }
            if ($wn.state) { $state = [string]$wn.state }
            if ($wn.job) { $job = [string]$wn.job }
            elseif ($wn.work) { $job = [string]$wn.work }
            elseif ($wn.working_on) { $job = [string]$wn.working_on }
        }
        if (-not (Test-BobTrayWorkerNickKey $nick)) { continue }
        $mac = Resolve-BobTraySeatMachineId -Nick $nick -Filter $MachineIdFilter
        if (-not $mac) { continue }
        $out += ,[pscustomobject]@{
            nick    = $nick
            machine = $mac
            state   = $state
            job     = $job
        }
    }
    return $out
}

function Add-BobTrayWorkersToMachineMap {
    param([hashtable]$WorkersByMachine, [object[]]$Seats)
    foreach ($seat in @($Seats)) {
        if (-not $seat) { continue }
        $mid = [string]$seat.machine
        if (-not $mid) { continue }
        if (-not $WorkersByMachine.ContainsKey($mid)) {
            $WorkersByMachine[$mid] = [pscustomobject]@{ seats = @() }
        }
        $cur = $WorkersByMachine[$mid]
        $list = @()
        if ($cur.seats) { $list = @($cur.seats) }
        # Dedupe by nick (machine-level wins if already present).
        $nick = [string]$seat.nick
        $already = $false
        foreach ($s in $list) {
            if ([string]$s.nick -eq $nick) { $already = $true; break }
        }
        if ($already) { continue }
        $list += ,$seat
        $WorkersByMachine[$mid] = [pscustomobject]@{ seats = $list }
    }
}

function New-BobTrayIrcWorkerJobRow {
    # FR #357: seat rows show "<STATE> <job>"; moot ear fallback is "ear online" (not START).
    param(
        [string]$MachineId,
        [string]$Description,
        [string]$Nick,
        [string]$State = 'ear online'
    )
    $stRaw = ([string]$State).Trim()
    if (-not $stRaw) { $stRaw = 'ear online' }
    $desc = ([string]$Description).Trim()
    if ($stRaw -eq 'ear online') {
        $line = 'ear online'
        $desc = 'ear online'
    }
    else {
        $stShow = $stRaw.ToUpperInvariant()
        if (-not $desc) { $desc = if ($Nick) { [string]$Nick } else { 'irc agent' } }
        $line = ('{0} {1}' -f $stShow, $desc).Trim()
    }
    $model = 'irc'
    if ($Nick) { $model = [string]$Nick }
    return [pscustomobject]@{
        id                    = ('irc-worker-' + $MachineId + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
        id8                   = 'irc'
        machine               = $MachineId
        repo                  = 'irc'
        sha                   = $null
        model                 = $model
        description           = $desc
        run_time              = $null
        duration              = $null
        state                 = $stRaw
        line                  = $line
        cwd                   = $null
        context_remaining_pct = $null
    }
}

function Expand-BobReportDigestView {
    param($Digest)
    $tasksByMachine = @{}
    $uptimeByMachine = @{}
    $pcentRows = @()
    $weeklyRows = @()
    $workersByMachine = @{}
    if (-not $Digest) {
        return [pscustomobject]@{
            tasksByMachine   = $tasksByMachine
            uptimeByMachine  = $uptimeByMachine
            pcentRows        = $pcentRows
            weeklyRows       = $weeklyRows
            workersByMachine = $workersByMachine
        }
    }

    $machineNodes = @()
    if ($Digest.machines) {
        foreach ($prop in @($Digest.machines.PSObject.Properties)) {
            $machineNodes += ,@{
                id   = [string]$prop.Name
                node = $prop.Value
            }
        }
    }

    if ($machineNodes.Count -gt 0) {
        foreach ($mn in $machineNodes) {
            $mid = Resolve-BobiverseMachineId ([string]$mn.id)
            if (-not $mid) { continue }
            $node = $mn.node
            if (-not $node) { continue }
            if ($node.task -and -not (Test-BobIrcDigestMachineReportsIdle $node)) {
                $task = $node.task
                if (-not $task.machine) {
                    $task = [pscustomobject]@{
                        machine     = $mid
                        repo        = $(if ($task.repo) { [string]$task.repo } else { $null })
                        sha         = $(if ($task.sha) { [string]$task.sha } else { $null })
                        model       = $(if ($task.model) { [string]$task.model } else { $null })
                        description = $(if ($task.description) { [string]$task.description } else { $null })
                        run_time    = $(if ($task.run_time) { [string]$task.run_time } else { $null })
                        state       = $(if ($task.state) { [string]$task.state } else { 'START' })
                    }
                }
                if (-not $tasksByMachine.ContainsKey($mid)) { $tasksByMachine[$mid] = @() }
                $tasksByMachine[$mid] += ,(ConvertFrom-BobReportDigestTask -Task $task -DefaultMachine $mid)
            }
            if ($node.uptime_since) {
                $uptimeByMachine[$mid] = [string]$node.uptime_since
            }
            # FR #6285: xAI weekly display rows come only from machines.<m>.xai_weekly
            # (never node.weekly alone, never local unified.jsonl). Null meter => no-reading row.
            $nodeNamesW = @($node.PSObject.Properties.Name)
            $outTok = $false
            if ($nodeNamesW -contains 'out_of_tokens' -and $node.out_of_tokens) { $outTok = [bool]$node.out_of_tokens }
            $st = [string]$node.status
            if ($st -match '(?i)out[_-]?of[_-]?fuel|out[_-]?of[_-]?tokens') { $outTok = $true }
            $xai = Select-BobTrayXaiWeeklyFromDigestNode -Node $node
            $weekPct = $null
            if ($null -ne $xai) {
                $weekPct = ConvertTo-BobTrayIntOrNull $(try { $xai.remaining_pct } catch { $null })
            }
            if ($null -eq $weekPct -and $outTok) { $weekPct = 0 }
            # Always emit a digest xAI row for every machine on the roster (null => no reading).
            $weeklyRows += ,[pscustomobject]@{
                machine = $mid
                weekly  = $weekPct
                xai_weekly = $xai
                period_end = $(if ($xai -and $xai.period_end) { [string]$xai.period_end } elseif ($node.period_end) { [string]$node.period_end } elseif ($node.reset) { [string]$node.reset } else { $null })
                lastSeen = $(if ($node.lastSeen) { [string]$node.lastSeen } else { $null })
                out_of_tokens = $outTok
                status = $(if ($st) { $st } else { $null })
                window = $(if ($xai -and $xai.window) { [string]$xai.window } else { $null })
                provider = $(if ($xai -and $xai.provider) { [string]$xai.provider } else { 'xai' })
                direction = $(if ($xai -and $xai.direction) { [string]$xai.direction } else { 'remaining' })
                account = $(if ($xai -and $xai.account) { [string]$xai.account } else { $null })
                source = $(if ($xai -and $xai.source) { [string]$xai.source } else { $null })
                fetched_at = $(if ($xai -and $xai.fetched_at) { [string]$xai.fetched_at } else { $null })
                used_pct = $(if ($xai -and $null -ne $xai.used_pct -and [string]$xai.used_pct -ne '') { $xai.used_pct } else { $null })
                fresh = $(if ($null -eq $xai) { $false } elseif ($null -ne $xai.PSObject.Properties['fresh']) { [bool]$xai.fresh } else { $true })
                error = $(if ($xai -and $xai.error) { [string]$xai.error } elseif ($null -eq $xai) { 'digest xai_weekly null' } else { $null })
                age_s = $(if ($xai -and $null -ne $xai.age_s -and [string]$xai.age_s -ne '') { $xai.age_s } else { $null })
            }
            if ($node.pcent) {
                foreach ($pcProp in @($node.pcent.PSObject.Properties)) {
                    $src = [string]$pcProp.Name
                    if (-not $src) { continue }
                    $pct = ConvertTo-BobTrayIntOrNull $pcProp.Value
                    if ($null -eq $pct) { continue }
                    $pcentRows += ,[pscustomobject]@{
                        machine = $mid
                        source  = $src
                        pct     = $pct
                    }
                }
            }
            # FR #357 / #1547: machines.<id>.workers is nick-keyed {state,job|work,ts}, not a count/array.
            $nodeNames = @($node.PSObject.Properties.Name)
            if ($nodeNames -contains 'workers' -and $null -ne $node.workers) {
                $seats = @(Get-BobTrayWorkersFromNickMap -WorkersNode $node.workers -MachineIdFilter $mid)
                if ($seats.Count -eq 0 -and $nodeNames -contains 'working_on' -and $node.working_on) {
                    # Legacy single working_on string with no nick map.
                    $seats = @(
                        [pscustomobject]@{
                            nick    = ''
                            machine = $mid
                            state   = 'busy'
                            job     = [string]$node.working_on
                        }
                    )
                }
                if ($seats.Count -gt 0) {
                    Add-BobTrayWorkersToMachineMap -WorkersByMachine $workersByMachine -Seats $seats
                }
            }
            elseif ($nodeNames -contains 'working_on' -and $node.working_on) {
                Add-BobTrayWorkersToMachineMap -WorkersByMachine $workersByMachine -Seats @(
                    [pscustomobject]@{
                        nick    = ''
                        machine = $mid
                        state   = 'busy'
                        job     = [string]$node.working_on
                    }
                )
            }
        }
    }
    else {
        foreach ($t in @($Digest.tasks)) {
            if (-not $t) { continue }
            $tm = [string]$t.machine
            if (-not $tm) { continue }
            $tm = Resolve-BobiverseMachineId $tm
            if (-not $tm) { continue }
            if (-not $tasksByMachine.ContainsKey($tm)) { $tasksByMachine[$tm] = @() }
            $tasksByMachine[$tm] += ,(ConvertFrom-BobReportDigestTask -Task $t -DefaultMachine $tm)
        }
        foreach ($u in @($Digest.uptime)) {
            if (-not $u) { continue }
            $um = [string]$u.machine
            if (-not $um) { continue }
            $um = Resolve-BobiverseMachineId $um
            if (-not $um) { continue }
            if ($u.since) { $uptimeByMachine[$um] = [string]$u.since }
        }
        foreach ($pc in @($Digest.pcent)) {
            if (-not $pc) { continue }
            $src = [string]$pc.source
            if (-not $src) { continue }
            $pct = ConvertTo-BobTrayIntOrNull $pc.pct
            if ($null -eq $pct) { continue }
            $pcentRows += ,[pscustomobject]@{
                machine = $(if ($pc.machine) { [string]$pc.machine } else { $null })
                source  = $src
                pct     = $pct
            }
        }
    }

    # Top-level workers{nick:{state,job}} — fill machines that lack seat rows (FR #357).
    if ($Digest.workers) {
        $topSeats = @(Get-BobTrayWorkersFromNickMap -WorkersNode $Digest.workers)
        Add-BobTrayWorkersToMachineMap -WorkersByMachine $workersByMachine -Seats $topSeats
    }

    return [pscustomobject]@{
        tasksByMachine   = $tasksByMachine
        uptimeByMachine  = $uptimeByMachine
        pcentRows        = $pcentRows
        weeklyRows       = $weeklyRows
        workersByMachine = $workersByMachine
    }
}

function Test-BobTrayDigestCodingTask {
    param($Task)
    if (-not $Task) { return $false }
    if ($Task.sha) { return $true }
    $repo = $null
    if ($Task.repo) { $repo = [string]$Task.repo }
    return (Test-BobIrcRepoOk $repo)
}

function ConvertFrom-BobReportDigestTask {
    param($Task, [string]$DefaultMachine)
    if (-not $Task) { return $null }
    if (-not (Test-BobTrayDigestCodingTask $Task)) { return $null }
    $mac = [string]$Task.machine
    if (-not $mac) { $mac = $DefaultMachine }
    $repo = $null
    if ($Task.repo) { $repo = [string]$Task.repo }
    $sha = $null
    if ($Task.sha) { $sha = [string]$Task.sha }
    $st = 'running'
    if ($Task.state) { $st = [string]$Task.state }
    return [pscustomobject]@{
        id          = $(if ($Task.id) { [string]$Task.id } else { ('digest-' + [guid]::NewGuid().ToString()) })
        machine     = $mac
        repo        = $repo
        sha         = $sha
        model       = $(if ($Task.model) { [string]$Task.model } else { $null })
        description = $(if ($Task.description) { [string]$Task.description } else { $null })
        run_time    = $(if ($Task.run_time) { [string]$Task.run_time } else { $null })
        state       = $st
        source      = 'report-digest'
    }
}

function Format-BobCursorControlPoolPctLabel {
    param($RemainingPct)
    # FR #6144: empty / unknown -> n/a; genuine 0 stays 0%.
    if (-not (Test-BobTrayRemainingKnown $RemainingPct)) { return 'n/a' }
    return ('{0}%' -f [int]$RemainingPct)
}


function Test-BobCursorAccountCacheAcceptable {
    param($Cache, [string]$LocalMachineId, [string]$LocalPeriodEnd)
    # FR #6144 / MRB #6169: accept cached account label only if local-origin,
    # unexpired period_end, and (when local period known) matching billing period.
    if (-not $Cache -or -not $Cache.label -or $Cache.label -eq 'empty') { return $false }
    $mid = ''
    if ($Cache.machine) { $mid = [string]$Cache.machine.Trim().ToLowerInvariant() }
    if (-not $mid) { return $false }  # legacy entries without machine = foreign
    if ($LocalMachineId -and $mid -ne [string]$LocalMachineId.Trim().ToLowerInvariant()) { return $false }
    if (-not $Cache.period_end) { return $false }
    if (-not (Test-BobCursorPoolPeriodEndCurrent -PeriodEnd ([string]$Cache.period_end))) { return $false }
    if ($LocalPeriodEnd -and [string]$LocalPeriodEnd.Trim()) {
        if ([string]$Cache.period_end.Trim() -ne [string]$LocalPeriodEnd.Trim()) { return $false }
    }
    return $true
}

function Format-BobCursorControlPoolHeading {
    param(
        [string]$GroupLabel,
        [string]$PctLabel,
        [string]$ResetLabel
    )
    # TipForm: "Cursor Models  0% [middle dot] 15 days, 2 hours" (FR #445). Missing reset -> n/a.
    $reset = if ($ResetLabel -and -not [string]::IsNullOrWhiteSpace([string]$ResetLabel)) {
        [string]$ResetLabel
    } else {
        'n/a'
    }
    # U+00B7 by char code: a literal here is mis-decoded (A-circumflex + dot) by Windows PowerShell 5.1.
    return ('{0}  {1} {3} {2}' -f $GroupLabel, $PctLabel, $reset, [char]0x00B7)
}

function Select-BobCursorGroupRemainMinimum {
    param([AllowNull()]$Values)
    $known = @()
    foreach ($v in @($Values)) {
        if ($null -eq $v) { continue }
        try { $known += ,[int]$v } catch { }
    }
    if ($known.Count -eq 0) { return $null }
    return ($known | Measure-Object -Minimum).Minimum
}

function Get-BobCursorGroupPeriodEndForTray {
    param(
        $LocalCursorDoc,
        $SeatCacheEntry,
        [string]$GroupId,
        [switch]$OnSeat
    )
    $gid = [string]$GroupId
    if ($OnSeat -and $LocalCursorDoc) {
        if ($gid -eq 'grok-chat') {
            # FR #448: Sand weekly reset only — never Cursor billingCycleEnd.
            if ($LocalCursorDoc.sand_period_end) { return [string]$LocalCursorDoc.sand_period_end }
            return $null
        }
        elseif ($LocalCursorDoc.period_end) {
            return [string]$LocalCursorDoc.period_end
        }
    }
    if ($SeatCacheEntry -and $SeatCacheEntry.groups) {
        $g = $SeatCacheEntry.groups.$gid
        if ($g -and $g.period_end) { return [string]$g.period_end }
    }
    if ($SeatCacheEntry -and $SeatCacheEntry.period_end -and $gid -ne 'grok-chat') {
        return [string]$SeatCacheEntry.period_end
    }
    return $null
}

function Resolve-BobCursorPcentRowMapping {
    param($Pc, [string]$MachineId)
    if (-not $Pc) { return $null }
    $src = [string]$Pc.source
    if (-not $src) { return $null }
    $pct = ConvertTo-BobTrayIntOrNull $Pc.pct
    if ($null -eq $pct) { return $null }
    $reportMac = [string]$Pc.machine
    if ($reportMac) { $reportMac = Resolve-BobiverseMachineId $reportMac }
    $seatId = $src
    $groupId = $null
    if ($src -eq 'cursor-models' -or $src -eq 'low-cost-models') {
        $groupId = 'low-cost-models'
        $macForSeat = $MachineId
        if ($reportMac) { $macForSeat = $reportMac }
        $seat = Get-BobSeatForMachine -MachineId $macForSeat
        if ($seat) { $seatId = [string]$seat.id }
    }
    elseif ($src -eq 'grok-chat' -or $src -eq 'high-cost-models') {
        $groupId = $src
        $macForSeat = $MachineId
        if ($reportMac) { $macForSeat = $reportMac }
        $seat = Get-BobSeatForMachine -MachineId $macForSeat
        if ($seat) { $seatId = [string]$seat.id }
    }
    elseif ($src -match '^(smart-catalogue|club-madeira|ntsa)$') {
        $seatId = $src
        $groupId = 'low-cost-models'
    }
    if (-not $groupId) { return $null }
    return [pscustomobject]@{ seat_id = $seatId; group_id = $groupId; pct = $pct }
}

function Set-BobCursorControlPoolRow {
    param($Pool, $RemainingPct, [string]$PeriodEnd, $FetchedAt = $null)
    # Null pool is a no-op: an unbound $row here crashed every tray hover with
    # "The property 'remaining_pct' cannot be found on this object" (empty TipForm).
    if ($null -eq $Pool) { return }
    $resetLabel = Format-BobResetLabel -PeriodEnd $PeriodEnd -FetchedAt $FetchedAt
    $pctLabel = Format-BobCursorControlPoolPctLabel $RemainingPct
    $heading = Format-BobCursorControlPoolHeading -GroupLabel ([string]$Pool.group_label) -PctLabel $pctLabel -ResetLabel $resetLabel
    # Digest pools expose `remaining` (not remaining_pct); tray rows expose remaining_pct.
    # Assign tolerantly so either shape (hashtable or PSCustomObject) works.
    $values = [ordered]@{
        remaining_pct = $RemainingPct
        period_end    = $PeriodEnd
        reset_label   = $resetLabel
        pct_label     = $pctLabel
        heading       = $heading
        fetched_at    = $FetchedAt
    }
    if ($Pool -is [System.Collections.IDictionary]) {
        foreach ($k in $values.Keys) { $Pool[$k] = $values[$k] }
        if ($Pool.Contains('remaining')) { $Pool['remaining'] = $RemainingPct }
        return
    }
    foreach ($k in $values.Keys) {
        $Pool | Add-Member -NotePropertyName $k -NotePropertyValue $values[$k] -Force
    }
    if ($null -ne $Pool.PSObject.Properties['remaining']) {
        $Pool | Add-Member -NotePropertyName remaining -NotePropertyValue $RemainingPct -Force
    }
}

function Get-BobDigestPoolPeriodEnd {
    param(
        $DigestPools,
        [string]$GroupId
    )
    $gid = [string]$GroupId
    $aliases = @($gid)
    switch ($gid) {
        'auto' { $aliases = @('auto', 'low-cost-models', 'cursor-models') }
        'low-cost-models' { $aliases = @('low-cost-models', 'auto', 'cursor-models') }
        'high-cost-models' { $aliases = @('high-cost-models', 'other-models') }
        'grok-chat' { $aliases = @('grok-chat', 'grok-weekly', 'sand') }
    }
    foreach ($p in @($DigestPools)) {
        if (-not $p) { continue }
        $poolId = [string]$(if ($p.group_id) { $p.group_id } elseif ($p.group) { $p.group } elseif ($p.id) { $p.id } else { '' })
        if (-not $poolId) { continue }
        $hit = $false
        foreach ($a in $aliases) {
            if ($poolId -eq $a) { $hit = $true; break }
        }
        if (-not $hit) { continue }
        if ($p.period_end) { return [string]$p.period_end }
        if ($p.reset) { return [string]$p.reset }
    }
    return $null
}

function Get-BobCursorPoolsForTray {
    param(
        [string]$MachineId,
        $LocalCursorDoc,
        $PcentRows,
        $DigestPools,
        # FR #445: Write-BobIrcStatus / digest publish must not republish peer pool values.
        [switch]$LocalOnly
    )
    # Cursor Spending groups are per Cursor account on this host — not xAI seat labels
    # (Smart Catalogue / Club Madeira / ntsa are Grok Build seats; see issue #151 UAT).
    $cache = Read-BobCursorPoolsCache
    $catalog = @(Get-BobCursorSpendingGroupCatalog)
    $localSeat = Get-BobSeatForMachine -MachineId $MachineId
    $localSeatId = $null
    $localSeatLabel = $null
    if ($localSeat) {
        $localSeatId = [string]$localSeat.id
        $localSeatLabel = [string]$localSeat.label
        if (-not $localSeatLabel) { $localSeatLabel = $localSeatId }
    }
    $ce = $null
    if ($localSeatId -and $cache.by_seat.ContainsKey($localSeatId)) {
        $ce = $cache.by_seat[$localSeatId]
    }
    $periodEnd = $null
    if ($LocalCursorDoc -and $LocalCursorDoc.period_end) {
        $periodEnd = [string]$LocalCursorDoc.period_end
    }
    if ($ce -and $ce.period_end -and -not $periodEnd) { $periodEnd = [string]$ce.period_end }
    $sandPeriodEnd = $null
    if ($LocalCursorDoc -and $LocalCursorDoc.sand_period_end) {
        $sandPeriodEnd = [string]$LocalCursorDoc.sand_period_end
    }
    $pools = @()
    foreach ($grp in $catalog) {
        $gid = [string]$grp.id
        $glabel = [string]$grp.label
        # FR #445: grok-chat is Sand only — never fall back to Cursor auto / high-cost.
        $remain = Get-BobCursorGroupRemainFromLocalDoc -LocalCursorDoc $LocalCursorDoc -GroupId $gid
        if ($null -eq $remain) {
            if ($gid -eq 'grok-chat') {
                # FR #6144: -LocalOnly publish uses local meters only (no seat-cache Sand).
                if (-not $LocalOnly -and $ce -and $ce.groups -and $ce.groups.'grok-chat' -and
                    $null -ne $ce.groups.'grok-chat'.remaining_pct -and
                    [string]$ce.groups.'grok-chat'.remaining_pct -ne '') {
                    try { $remain = [int]$ce.groups.'grok-chat'.remaining_pct } catch { }
                }
            }
            elseif (-not $LocalOnly) {
                $remain = Get-BobCursorGroupRemainFromSeatCache -SeatCacheEntry $ce -GroupId $gid
                if ($null -eq $remain) {
                    # Fleet-shared Cursor auto/high-cost: peer seats may publish; MarchHare TipForm consumes.
                    foreach ($seatEnt in @($cache.by_seat.GetEnumerator())) {
                        $cand = Get-BobCursorGroupRemainFromSeatCache -SeatCacheEntry $seatEnt.Value -GroupId $gid
                        if ($null -eq $cand) { continue }
                        if ($null -eq $remain -or [int]$cand -lt [int]$remain) { $remain = [int]$cand }
                    }
                }
            }
        }
        # 0% is a real value (#179) — only missing/null is n/a.
        $pctLabel = 'n/a'
        if ($null -ne $remain -and [string]$remain -ne '') { $pctLabel = ('{0}%' -f [int]$remain) }
        # Per-group reset: grok chat = Sand nextReset ONLY (FR #448 weekly). Never Cursor billingCycleEnd.
        $pe = $null
        if ($gid -eq 'grok-chat') {
            if ($sandPeriodEnd) { $pe = $sandPeriodEnd }
            elseif (-not $LocalOnly -and $ce -and $ce.groups -and $ce.groups.'grok-chat' -and $ce.groups.'grok-chat'.period_end) {
                $pe = [string]$ce.groups.'grok-chat'.period_end
            }
        }
        else {
            # FR #5689: prefer LocalCursorDoc.period_end; never let a stale cached
            # group period_end overwrite a fresh billing end (digest then nulls remaining).
            $cachedPe = $null
            if ($ce -and $ce.groups) {
                $ge = $ce.groups.$gid
                if (-not $ge -and $gid -eq 'auto') { $ge = $ce.groups.'low-cost-models' }
                if ($ge -and $ge.period_end) { $cachedPe = [string]$ge.period_end }
            }
            if ((-not $cachedPe -or $cachedPe -eq '') -and -not $LocalOnly) {
                foreach ($seatEnt in @($cache.by_seat.GetEnumerator())) {
                    if (-not $seatEnt.Value.groups) { continue }
                    $ge = $seatEnt.Value.groups.$gid
                    if (-not $ge -and $gid -eq 'auto') { $ge = $seatEnt.Value.groups.'low-cost-models' }
                    if ($ge -and $ge.period_end) { $cachedPe = [string]$ge.period_end; break }
                }
            }
            $pe = Select-BobCursorPoolBillingPeriodEnd -LocalPeriodEnd $periodEnd -CachedPeriodEnd $cachedPe
        }
        # Digest may fill still-null period_end (reset countdown) without clobbering local %.
        if ((-not $pe -or $pe -eq '') -and -not $LocalOnly -and $DigestPools) {
            $pe = Get-BobDigestPoolPeriodEnd -DigestPools $DigestPools -GroupId $gid
        }
        $fetchedAt = $null
        if ($LocalCursorDoc -and $LocalCursorDoc.fetched_at) { $fetchedAt = [string]$LocalCursorDoc.fetched_at }
        $resetLabel = Format-BobResetLabel -PeriodEnd $pe -FetchedAt $fetchedAt
        $heading = Format-BobCursorControlPoolHeading -GroupLabel $glabel -PctLabel $pctLabel -ResetLabel $resetLabel
        $pools += ,[pscustomobject]@{
            seat_id         = $localSeatId
            seat_label      = $localSeatLabel
            group_id        = $gid
            group_label     = $glabel
            remaining_pct   = $remain
            period_end      = $pe
            reset_label     = $resetLabel
            pct_label       = $pctLabel
            overage_label   = $null
            heading         = $heading
            account_name    = $glabel
            fetched_at      = $fetchedAt
        }
    }
    # CAST IRON (Simon 2026-09-27): Cursor pool remaining is a LOCAL Spending check
    # (Get-BobCursorAgentWeeklyRemaining / GetCurrentPeriodUsage). Never use digest to
    # decide whether a pool exists or to overwrite a known local/cache value. Digest
    # pcent may only FILL a still-null bar (hosts with no Cursor login, e.g. MarchHare).
    # FR #11703: -LocalOnly engine paint must not fill or republish peer digest pcent.
    if (-not $LocalOnly) {
    foreach ($pc in @($PcentRows)) {
        if (-not $pc) { continue }
        $src = [string]$pc.source
        if (-not $src) { continue }
        $pct = ConvertTo-BobTrayIntOrNull $pc.pct
        if ($null -eq $pct) { continue }
        $reportMac = [string]$pc.machine
        if ($reportMac) { $reportMac = Resolve-BobiverseMachineId $reportMac }
        $seatId = $localSeatId
        $groupId = $null
        if ($src -eq 'cursor-models' -or $src -eq 'low-cost-models' -or $src -eq 'auto') {
            $groupId = 'auto'
        }
        elseif ($src -eq 'grok-chat' -or $src -eq 'grok-weekly' -or $src -eq 'sand') {
            $groupId = 'grok-chat'
        }
        elseif ($src -eq 'high-cost-models' -or $src -eq 'other-models') {
            $groupId = 'high-cost-models'
        }
        elseif ($src -match '^(smart-catalogue|club-madeira|ntsa)$') {
            $seatId = $src
            $groupId = 'auto'
            if ($seatId -and $localSeatId -and [string]$seatId -ne [string]$localSeatId) { continue }
        }
        else { continue }
        if (-not $groupId) { continue }
        if ($reportMac) {
            $macSeat = Get-BobSeatForMachine -MachineId $reportMac
            if ($macSeat) { $seatId = [string]$macSeat.id }
        }
        foreach ($pool in $pools) {
            if ([string]$pool.group_id -ne $groupId) { continue }
            # Local/cache already set this bar — digest must not clobber (incl. with n/a path).
            if ($null -ne $pool.remaining_pct -and [string]$pool.remaining_pct -ne '') { break }
            $pool.remaining_pct = $pct
            $pool.pct_label = ('{0}%' -f $pct)
            if ((-not $pool.period_end -or [string]$pool.period_end -eq '') -and $DigestPools) {
                $fillPe = Get-BobDigestPoolPeriodEnd -DigestPools $DigestPools -GroupId $groupId
                if ($fillPe) {
                    $pool.period_end = $fillPe
                    $pool.reset_label = Format-BobResetLabel -PeriodEnd $fillPe -FetchedAt $pool.fetched_at
                }
            }
            $pool.heading = Format-BobCursorControlPoolHeading -GroupLabel ([string]$pool.group_label) -PctLabel $pool.pct_label -ResetLabel $pool.reset_label
            break
        }
        foreach ($seat in @(Get-BobSeatConfig)) {
            if (-not $seat -or -not $seat.id) { continue }
            $sid = [string]$seat.id
            Save-BobCursorPoolGroupForSeat -SeatId $sid -GroupId $groupId -RemainingPct $pct
            if ($groupId -eq 'low-cost-models' -or $groupId -eq 'auto') {
                Save-BobCursorPoolForSeat -SeatId $sid -RemainingPct $pct
            }
        }
    }
    }
    return $pools
}

function ConvertTo-BobTrayJobRow {
    param($Job, [string]$DefaultMachine, [string]$State, [switch]$SkipGit)
    $id = [string]$Job.id
    $sid = $id
    if ($Job.sessionId) { $sid = [string]$Job.sessionId }
    $ctx = $null
    if (-not $SkipGit) {
        $ctx = Get-SessionContextRemaining -Cwd $Job.cwd -SessionId $sid
    }
    $mac = [string]$Job.machine
    if (-not $mac) { $mac = $DefaultMachine }
    $when = $Job.claimedAt
    if (-not $when) { $when = $Job.createdAt }
    $st = $State
    if (-not $st) {
        if ($Job.state) { $st = [string]$Job.state } else { $st = 'running' }
    }
    $fields = Get-BobJobTrayFields -Job $Job -SkipGit:$SkipGit
    $repo = '?'
    if ($fields -and $fields.repo) { $repo = $fields.repo }
    $line = Format-BobTrayJobLine -Job $Job -SkipGit:$SkipGit
    return [pscustomobject]@{
        id                     = $id
        id8                    = $(if ($id.Length -ge 8) { $id.Substring(0, 8) } else { $id })
        machine                = $mac
        repo                   = $repo
        sha                    = $(if ($fields) { $fields.sha } else { $null })
        model                  = $(if ($fields) { $fields.model } else { $null })
        description            = $(if ($fields) { $fields.description } else { $null })
        run_time               = $(if ($fields) { $fields.run_time } else { $null })
        duration               = Get-BobJobAge $when
        state                  = $st
        line                   = $line
        cwd                    = [string]$Job.cwd
        context_remaining_pct  = $(if ($ctx) { [int]$ctx.remaining_pct } else { $null })
    }
}

function Get-BobTrayHover {
    <#
      FR #8884: -LocalOnly skips Win32_Process (live grok) and peer peeks.
      FR #10435: -LocalOnly also skips per-job git (rev-parse / remote) so many fleet
      rows cannot burn the 45s update-hover-engine step.
      FR #10807: -LocalOnly also skips Get-BobWeeklyRemaining (unified.jsonl tail +
      SERVICE WMI home resolve); engine paint is digest-only (FR #6285).
       FR #11703: -LocalOnly also skips Get-BobGhPostingReadiness (gh auth/repo view
       subprocess every poll) and Get-BobMootRoster; passes -LocalOnly into cursor pools
       and withholds peer digest pcent rows from engine LocalOnly paint.
      Startup hover must finish inside the 45s engine step.
    #>
    param([switch]$LocalOnly)
    $skipGitJobs = [bool]$LocalOnly
    # FR #8987 / BOB-HOVER-XAI: hover weekly pool label is xAI (never SG / SuperGrok abbrev).
    $tier = 'xAI'
    try {
        $path = Join-Path $env:USERPROFILE '.grok\settings_cache.json'
        if (Test-Path $path) {
            $wrap = Get-Content $path -Raw -Encoding UTF8 | ConvertFrom-Json
            $payload = $wrap.payload
            if ($payload -is [string]) { $payload = $payload | ConvertFrom-Json }
            $t = [string]$payload.settings.subscription_tier_display
            $tier = Get-BobTrayHoverXaiPoolLabel -SubscriptionTierDisplay $t
        }
    }
    catch { }

    $machineId = $null
    try { $machineId = Get-ThisMachineId } catch { }
    if (-not $machineId) { $machineId = 'this-machine' }
    $title = Get-BobTrayTitle -MachineId $machineId

    $reportDigest = $null
    try { $reportDigest = Read-BobReportDigest } catch { $reportDigest = $null }
    # #42: the digest's ChanServ roster (roster_machine_ids, bobiverse#33) is the ONLY source
    # of Grok-account rows when present - no hardcoded config nicks (e.g. legacy 'ionos').
    # Set before Expand-BobReportDigestView so Resolve-BobiverseMachineId accepts roster ids.
    $script:BobRosterIds = @()
    if ($reportDigest -and $reportDigest.roster_machine_ids) {
        # v0.1.19 (#79): fold legacy aliases (ionos -> win-mpre8vi4u6u) and de-dupe BEFORE any set is built from the roster.
        $script:BobRosterIds = @(Select-BobUniqueCanonicalIds @($reportDigest.roster_machine_ids))
    }
    # #42: digest has no roster (older chair / offline) => ONLY the local machine plus whatever
    # the digest's `machines` keys contain. Never the bobiverse.json nick list.
    if ($script:BobRosterIds.Count -eq 0) {
        $fallbackIds = @()
        if ($machineId -and $machineId -ne 'this-machine') { $fallbackIds += ([string]$machineId).ToLowerInvariant() }
        if ($reportDigest -and $reportDigest.machines) {
            foreach ($mp in @($reportDigest.machines.PSObject.Properties)) {
                if ($mp.Name) { $fallbackIds += ([string]$mp.Name).Trim().ToLowerInvariant() }
            }
        }
        $script:BobRosterIds = @(Select-BobUniqueCanonicalIds @($fallbackIds | Where-Object { $_ }))
    }
    $digestView = Expand-BobReportDigestView -Digest $reportDigest
    $digestTasksByMachine = $digestView.tasksByMachine
    $uptimeByMachine = $digestView.uptimeByMachine
    $digestPcentRows = @($digestView.pcentRows)
    $digestWeeklyRows = @($digestView.weeklyRows)
    $digestWorkersByMachine = @{}
    if ($digestView.workersByMachine) { $digestWorkersByMachine = $digestView.workersByMachine }

    $running = @()
    $queuedJobs = @()
    try { $running = @(Get-BobBuilds -Lane running -ErrorAction SilentlyContinue) } catch { }
    try { $queuedJobs = @(Get-BobBuilds -Lane inbox -ErrorAction SilentlyContinue) } catch { }
    $queued = @($queuedJobs).Count

    $jobs = @()
    $localIds = @{}
    foreach ($b in $running) {
        $row = ConvertTo-BobTrayJobRow -Job $b -DefaultMachine $machineId -State $(if ($b.state) { [string]$b.state } else { 'running' }) -SkipGit:$skipGitJobs
        $jobs += ,$row
        if ($row.id) { $localIds[$row.id] = $true }
    }
    foreach ($b in $queuedJobs) {
        $row = ConvertTo-BobTrayJobRow -Job $b -DefaultMachine $machineId -State 'queued' -SkipGit:$skipGitJobs
        $jobs += ,$row
        if ($row.id) { $localIds[$row.id] = $true }
    }
    $fleetSessions = @{}
    foreach ($b in @($running)) {
        if ($b.sessionId) { $fleetSessions[[string]$b.sessionId] = $true }
        if ($b.id) { $fleetSessions[[string]$b.id] = $true }
    }
    if (-not $LocalOnly) {
    foreach ($g in @(Get-BobLiveGrokAgents)) {
        if ($g.id -and ($localIds.ContainsKey([string]$g.id) -or $fleetSessions.ContainsKey([string]$g.id))) { continue }
        if ($g.sessionId -and $fleetSessions.ContainsKey([string]$g.sessionId)) { continue }
        $row = ConvertTo-BobTrayJobRow -Job $g -DefaultMachine $machineId -State 'running'
        if (-not $row.line) { continue }
        $jobs += ,$row
        if ($row.id) { $localIds[$row.id] = $true }
    }
    }

    $reg = $null
    try { $reg = Get-BobFleetRegistry } catch { }
    $staleAfter = 900
    $peekMs = 1500
    $shareRoot = $null
    if ($reg) {
        if ($reg.staleAfterSec) { $staleAfter = [int]$reg.staleAfterSec }
        if ($reg.peekTimeoutMs) { $peekMs = [int]$reg.peekTimeoutMs }
        if ($reg.shareRoot) { $shareRoot = [string]$reg.shareRoot }
    }

    $byMachine = @{}
    $reachBy = @{}
    $seenBy = @{}
    $specBy = @{}
    $seatIds = @()
    # #42: ChanServ roster from the digest, else local + digest machine keys (see above).
    # bobiverse.json nicks are NOT consulted for the Grok accounts rows.
    $seatIds = @(Select-BobUniqueCanonicalIds @($script:BobRosterIds))
    $knownTile = @{}
    if ($machineId) { $knownTile[$machineId] = $true }
    foreach ($sid in $seatIds) { if ($sid) { $knownTile[$sid] = $true } }
    $restrictTiles = $knownTile.Count -gt 1 -or ($seatIds.Count -gt 0)
    if ($reg) {
        foreach ($m in @($reg.machines)) {
            $mid = Get-BobCanonicalMachineId ([string]$m.id)
            if (-not $mid) { continue }
            if ($restrictTiles -and -not $knownTile.ContainsKey($mid)) { continue }
            if (-not $byMachine.ContainsKey($mid)) { $byMachine[$mid] = @() }
            $specBy[$mid] = $m
        }
    }
    foreach ($sid in $seatIds) {
        if (-not $byMachine.ContainsKey($sid)) { $byMachine[$sid] = @() }
    }
    if (-not $byMachine.ContainsKey($machineId)) {
        $byMachine[$machineId] = @()
    }
    $reachBy[$machineId] = 'local'
    $weeklyBy = @{}
    $periodEndBy = @{}
    $weekFetchedBy = @{}
    # FR #6267: machines whose live weekly came from the digest stay digest-only;
    # peer peek / peCache / seat-min must not paint a non-digest % over them.
    $digestWeeklyLocked = @{}
    $digestPresent = [bool]$reportDigest
    # Local unified.jsonl still feeds worker fuel selection / seat period cache elsewhere.
    # FR #6285 CAST IRON: never seed TipForm/Status weeklyBy / remainPct / paint from it
    # (digest present or absent). Missing digest => clear 'no reading', never a local %.
    $week = $null
    if (-not $LocalOnly) {
        $week = Get-BobWeeklyRemaining
    }
    $remainPct = $null
    $weekFetched = $null
    $localWeeklyLocked = $false
    if ($week) {
        Save-BobSeatPeriodEnd -MachineId $machineId -PeriodEnd $(if ($week.period_end) { [string]$week.period_end } else { $null }) -Weekly $(if ($null -ne $week.remaining_pct -and (Test-BobTrayRemainingKnown $week.remaining_pct)) { [int]$week.remaining_pct } else { $null }) -ClearWeekly:([bool]$week.stale)
    }
    foreach ($pc in @($digestPcentRows)) {
        if (-not $pc) { continue }
        $src = [string]$pc.source
        $mac = [string]$pc.machine
        if ($mac) { $mac = Resolve-BobiverseMachineId $mac }
        $pct = ConvertTo-BobTrayIntOrNull $pc.pct
        if ($null -eq $pct) { continue }
        if ($src -eq 'grok-build' -and $mac) {
            # FR #6285 / #5047: digespcent grok-build is not digest xai_weekly --- never paint
            # TipForm xAI rows from pcent (digest present or absent).
            continue
        }
    }
    # HTTP digest machine.weekly -> Grok tiles (#179). 0% is valid for peers.
    # FR #5032: peer weekly older than the fuel-stale window is NOT painted as live %;
    # out_of_tokens / status=out_of_fuel forces 0% immediately.
    $fuelStaleAfter = 90
    try {
        $hb = 30
        if (Get-Command Get-BobDigestWebhookHeartbeatSec -ErrorAction SilentlyContinue) {
            $hb = [int](Get-BobDigestWebhookHeartbeatSec)
        }
        if ($hb -gt 0) { $fuelStaleAfter = [Math]::Max(90, $hb * 3) }
    } catch { }
    $fuelStaleBy = @{}
    $fuelAgeBy = @{}
    foreach ($wr in @($digestWeeklyRows)) {
        if (-not $wr) { continue }
        $mac = [string]$wr.machine
        if ($mac) { $mac = Resolve-BobiverseMachineId $mac }
        if (-not $mac) { continue }
        if ($wr.lastSeen) { $seenBy[$mac] = [string]$wr.lastSeen }
        $outTok = $false
        try { if ($wr.out_of_tokens) { $outTok = [bool]$wr.out_of_tokens } } catch { }
        $st = [string]$wr.status
        if ($st -match '(?i)out[_-]?of[_-]?fuel|out[_-]?of[_-]?tokens') { $outTok = $true }
        # FR #6285: remaining_pct / fresh / error come from digest xai_weekly only.
        $pct = ConvertTo-BobTrayIntOrNull $wr.weekly
        if ($outTok) { $pct = 0 }
        $meterFresh = $true
        try {
            if ($null -ne $wr.PSObject.Properties['fresh']) { $meterFresh = [bool]$wr.fresh }
        } catch { $meterFresh = $true }
        if ($null -eq $wr.xai_weekly) { $meterFresh = $false }
        $measureAt = $null
        try { if ($wr.fetched_at) { $measureAt = [string]$wr.fetched_at } } catch { }
        $measureAge = $null
        try {
            if ($null -ne $wr.age_s -and [string]$wr.age_s -ne '') { $measureAge = [int]$wr.age_s }
        } catch { $measureAge = $null }
        if ($null -eq $measureAge -and $measureAt) {
            $measureAge = Get-BobLastSeenAgeSec -Record ([pscustomobject]@{ lastSeen = $measureAt })
        }
        if ($null -ne $measureAge) { $fuelAgeBy[$mac] = [int]$measureAge }
        # FR #6289: carry digest fetched_at into weekFetchedBy for hover weekly_fetched_at / tile FetchedAt.
        if ($measureAt) { $weekFetchedBy[$mac] = $measureAt }
        $sampleStale = (-not $meterFresh)
        if (-not $sampleStale -and -not $outTok) {
            $isPeer = ($mac -ne $machineId)
            if ($isPeer) {
                if (-not $measureAt -or $null -eq $measureAge -or [int]$measureAge -gt $fuelStaleAfter) {
                    $sampleStale = $true
                }
            }
        }
        # Always lock digest ownership (incl. null meter / no-reading rows).
        $digestWeeklyLocked[$mac] = $true
        if ($sampleStale) { $fuelStaleBy[$mac] = $true }
        if ($null -ne $pct) { $weeklyBy[$mac] = $pct }
        elseif ($weeklyBy.ContainsKey($mac)) { $weeklyBy.Remove($mac) }
        if ($wr.period_end) {
            $periodEndBy[$mac] = [string]$wr.period_end
        }
        try {
            if ($null -ne $pct) {
                Save-BobSeatPeriodEnd -MachineId $mac -PeriodEnd $(if ($wr.period_end) { [string]$wr.period_end } else { $null }) -Weekly $pct
            }
        } catch { }
    }
    # FR #6285 / #8987: hover remainPct from digest xai_weekly for this host.
    # Same remaining_pct Status Format-BobTrayXaiWeeklyRow uses (incl. stale last %).
    if ($digestPresent -and $weeklyBy.ContainsKey($machineId) -and $null -ne $weeklyBy[$machineId]) {
        $remainPct = [int]$weeklyBy[$machineId]
        if ($weekFetchedBy.ContainsKey($machineId)) { $weekFetched = [string]$weekFetchedBy[$machineId] }
    }
    # FR #6997: hover/engine poll is digest-only for Cursor fuel — never start
    # Get-CursorAgentUsage.py (unbounded provider I/O stalled engine.alive >120s).
    $cursorWeek = $null
    $cursorRemain = $null
    try { $cursorWeek = Get-BobCursorAgentWeeklyRemaining } catch { $cursorWeek = $null }
    if ($cursorWeek -and (Test-BobTrayRemainingKnown $cursorWeek.remaining_pct)) {
        $cursorRemain = [int]$cursorWeek.remaining_pct
    }

    $moot = $null
    if (-not $LocalOnly) {
        try { $moot = Get-BobMootRoster } catch { $moot = $null }
    }

    foreach ($j in $jobs) {
        $mid = [string]$j.machine
        if (-not $mid) { $mid = $machineId }
        if ($restrictTiles -and -not $knownTile.ContainsKey($mid)) {
            $mid = $machineId
        }
        if (-not $byMachine.ContainsKey($mid)) {
            $byMachine[$mid] = @()
        }
        $byMachine[$mid] += ,$j
        if ($mid -ne $machineId -and -not $reachBy.ContainsKey($mid)) {
            $reachBy[$mid] = 'ok'
        }
    }

    if (-not $LocalOnly) {
    foreach ($mid in @($byMachine.Keys)) {
        if ($mid -eq $machineId) { continue }
        if (@($byMachine[$mid]).Count -gt 0) { continue }
        # FR #6997: with a digest present, skip UNC/DNS peer peeks on the UI poll
        # (fleet fuel/jobs already come from the report; peeks only stall the engine).
        if ($digestPresent) {
            $reachBy[$mid] = 'digest'
            continue
        }
        $spec = $null
        if ($specBy.ContainsKey($mid)) { $spec = $specBy[$mid] }
        else { $spec = [pscustomobject]@{ id = $mid } }
        $peek = $null
        try {
            $peek = Read-BobPeerPeek -Id $mid -Spec $spec -ShareRoot $shareRoot -TimeoutMs $peekMs
        }
        catch { $peek = $null }
        $inMoot = $false
        try { $inMoot = [bool](Test-BobMachineInMoot -MachineId $mid -Roster $moot) } catch { $inMoot = $false }
        if (-not $peek -or -not $peek.ok) {
            if ($inMoot) { $reachBy[$mid] = 'irc-fallback' }
            else { $reachBy[$mid] = 'not-in-moot' }
            continue
        }
        if ($peek.lastSeen) { $seenBy[$mid] = [string]$peek.lastSeen }
        # Never overwrite this host's local unified.jsonl reading (incl. n/a) via peer peek.
        if ($mid -eq $machineId -and $localWeeklyLocked) {
            # keep period_end from peek only when local lacked one
            if ($peek.period_end -and -not ($periodEndBy.ContainsKey($mid) -and $periodEndBy[$mid])) {
                $periodEndBy[$mid] = [string]$peek.period_end
            }
        }
        elseif ($digestPresent -or ($digestWeeklyLocked.ContainsKey($mid) -and $digestWeeklyLocked[$mid])) {
            # FR #6267: digest-only fleet weekly --- peer peek must not paint 43% over digest 74%.
            if ($peek.period_end -and -not ($periodEndBy.ContainsKey($mid) -and $periodEndBy[$mid])) {
                $periodEndBy[$mid] = [string]$peek.period_end
            }
        }
        elseif ($null -ne $peek.weekly -and (Test-BobTrayRemainingKnown $peek.weekly)) {
            $selPeek = Select-BobTrayFleetWeeklyPct -DigestWeeklyPct $null -NonDigestPct $peek.weekly -DigestPresent:$false
            if ($null -ne $selPeek.remaining_pct) {
                $weeklyBy[$mid] = [int]$selPeek.remaining_pct
                if ($peek.period_end) { $periodEndBy[$mid] = [string]$peek.period_end }
                try {
                    Save-BobSeatPeriodEnd -MachineId $mid -PeriodEnd $(if ($peek.period_end) { [string]$peek.period_end } else { $null }) -Weekly ([int]$selPeek.remaining_pct)
                } catch { }
            }
        }
        elseif ($peek.period_end) {
            $periodEndBy[$mid] = [string]$peek.period_end
            try {
                Save-BobSeatPeriodEnd -MachineId $mid -PeriodEnd ([string]$peek.period_end) -Weekly $null
            } catch { }
        }
        if ($peek.cursor_label -and [string]$peek.cursor_label -ne 'empty') {
            # MRB #6169: never stamp a peer label into the local account cache.
            # Only persist peer seat pool for the peer machine; local cache needs a fresh local reading.
            if ($mid -eq $machineId) {
                try { Save-BobCursorAccountCache -Label ([string]$peek.cursor_label) -PeriodEnd $(if ($peek.cursor_period_end) { [string]$peek.cursor_period_end } else { $null }) -MachineId $machineId } catch { }
            }
            try {
                $peekSeat = Get-BobSeatForMachine -MachineId $mid
                if ($peekSeat) {
                    Save-BobCursorPoolForSeat -SeatId ([string]$peekSeat.id) -Label ([string]$peek.cursor_label) -PeriodEnd $(if ($peek.cursor_period_end) { [string]$peek.cursor_period_end } else { $null })
                }
            }
            catch { }
        }
        $peerJobs = @()
        if ($peek.jobs) { foreach ($one in $peek.jobs) { $peerJobs += $one } }
        foreach ($pj in $peerJobs) {
            if ($pj.id -and $localIds.ContainsKey([string]$pj.id)) { continue }
            $st = [string]$pj.state
            if (-not $st) { $st = 'running' }
            $byMachine[$mid] += ,(ConvertTo-BobTrayJobRow -Job $pj -DefaultMachine $mid -State $st -SkipGit)
        }
        $age = Get-BobLastSeenAgeSec -Record ([pscustomobject]@{ lastSeen = $peek.lastSeen })
        $empty = (@($byMachine[$mid]).Count -eq 0)
        $fromIrc = @('irc', 'irc-tray', 'irc-digest') -contains ([string]$peek.source)
        # In-moot / IRC peer beats lastSeen-age 'stale' (good card = everyone in the moot).
        if ($inMoot -or $fromIrc) {
            $reachBy[$mid] = 'irc-fallback'
        }
        elseif ($empty -and ($null -eq $age -or $age -gt $staleAfter)) {
            $reachBy[$mid] = 'stale'
        }
        elseif (-not $empty -and $null -ne $age -and $age -gt $staleAfter) {
            $reachBy[$mid] = 'stale'
        }
        else {
            $reachBy[$mid] = 'ok'
        }
    }
    }

    if ($restrictTiles) {
        foreach ($k in @($byMachine.Keys)) {
            if (-not $knownTile.ContainsKey($k)) { $byMachine.Remove($k) }
        }
    }

    # v0.1.19 (#79): fold any alias-keyed bucket into its canonical machine (jobs kept, once) so the same
    # machine can never get two rows.
    foreach ($k in @($byMachine.Keys)) {
        $ck = Get-BobCanonicalMachineId $k
        if ($ck -and $ck -ne $k) {
            if (-not $byMachine.ContainsKey($ck)) { $byMachine[$ck] = @() }
            $byMachine[$ck] = @($byMachine[$ck]) + @($byMachine[$k])
            $byMachine.Remove($k)
        }
    }
    $order = @()
    if ($byMachine.ContainsKey($machineId)) { $order += $machineId }
    foreach ($k in ($byMachine.Keys | Sort-Object)) {
        if ($k -ne $machineId) { $order += $k }
    }

    # Same xAI seat => one shared remaining % (account-level).
    # FR #5032: never copy a fuel-stale peer % onto another machine.
    # FR #6267: never seat-min a non-digest % over a digest-locked machine (ntsa 43 over marchhare 74).
    foreach ($seat in @(Get-BobSeatConfig)) {
        $vals = @()
        foreach ($sm in @($seat.machines)) {
            $smid = [string]$sm
            if ($fuelStaleBy.ContainsKey($smid) -and $fuelStaleBy[$smid]) { continue }
            if ($digestPresent -and -not ($digestWeeklyLocked.ContainsKey($smid) -and $digestWeeklyLocked[$smid])) { continue }
            if ($smid -and $weeklyBy.ContainsKey($smid) -and $null -ne $weeklyBy[$smid]) {
                $vals += ,([int]$weeklyBy[$smid])
            }
        }
        if ($vals.Count -gt 0) {
            $shared = ($vals | Measure-Object -Minimum).Minimum
            foreach ($sm in @($seat.machines)) {
                $smid = [string]$sm
                if (-not $smid) { continue }
                if ($fuelStaleBy.ContainsKey($smid) -and $fuelStaleBy[$smid]) { continue }
                if ($smid -eq $machineId -and $localWeeklyLocked -and -not $weeklyBy.ContainsKey($smid)) { continue }
                # FR #6267 / AgentMonitor#150: never seat-min a peer digest % onto a known local weekly.
                if ($smid -eq $machineId -and $localWeeklyLocked) { continue }
                # FR #6267: digest-locked peers keep their own digest % (no seat-min clobber).
                if ($digestWeeklyLocked.ContainsKey($smid) -and $digestWeeklyLocked[$smid]) { continue }
                if ($digestPresent -and $smid -ne $machineId) { continue }
                $weeklyBy[$smid] = [int]$shared
            }
        }
        $ends = @()
        foreach ($sm in @($seat.machines)) {
            $smid = [string]$sm
            if ($smid -and $periodEndBy.ContainsKey($smid) -and $periodEndBy[$smid]) {
                $ends += ,[string]$periodEndBy[$smid]
            }
        }
        if ($ends.Count -gt 0) {
            $sharedEnd = ($ends | Sort-Object | Select-Object -First 1)
            foreach ($sm in @($seat.machines)) {
                $smid = [string]$sm
                if ($smid) { $periodEndBy[$smid] = $sharedEnd }
            }
        }
    }

    # Durable fallback: seat-period-end.json survives IRC import wipes.
    try {
        $peCache = Read-BobSeatPeriodEndCache
        foreach ($mid2 in @($order)) {
            if ($periodEndBy.ContainsKey($mid2) -and $periodEndBy[$mid2]) { continue }
            if ($peCache.by_machine.ContainsKey($mid2) -and $peCache.by_machine[$mid2]) {
                $periodEndBy[$mid2] = [string]$peCache.by_machine[$mid2]
            }
        }
        foreach ($mid2 in @($order)) {
            if ($mid2 -eq $machineId -and $localWeeklyLocked) { continue }
            if ($fuelStaleBy.ContainsKey($mid2) -and $fuelStaleBy[$mid2]) { continue }
            if ($weeklyBy.ContainsKey($mid2) -and $null -ne $weeklyBy[$mid2]) { continue }
            # FR #6267: with a digest present, peer weekly is digest-only (never peCache 43%).
            if ($digestPresent -and $mid2 -ne $machineId) { continue }
            if ($digestWeeklyLocked.ContainsKey($mid2) -and $digestWeeklyLocked[$mid2]) { continue }
            if ($peCache.weekly_by_machine.ContainsKey($mid2) -and $null -ne $peCache.weekly_by_machine[$mid2]) {
                # FR #5032: durable cache must not resurrect a stale peer % as live.
                # FR #5047: peer peCache without a known fresh lastSeen is fuel_stale (no confident live %).
                $isPeerCache = ($mid2 -ne $machineId)
                $cacheAge = $null
                if ($seenBy.ContainsKey($mid2)) {
                    $cacheAge = Get-BobLastSeenAgeSec -Record ([pscustomobject]@{ lastSeen = $seenBy[$mid2] })
                }
                if ($isPeerCache -and -not $seenBy.ContainsKey($mid2)) {
                    # Peer peCache fill with no lastSeen must not paint a confident live %.
                    $fuelStaleBy[$mid2] = $true
                    continue
                }
                if ($isPeerCache -and ($null -eq $cacheAge -or $cacheAge -gt $fuelStaleAfter)) {
                    $fuelStaleBy[$mid2] = $true
                    if ($null -ne $cacheAge) { $fuelAgeBy[$mid2] = [int]$cacheAge }
                    continue
                }
                if (-not $isPeerCache -and $null -ne $cacheAge -and $cacheAge -gt $fuelStaleAfter) {
                    $fuelStaleBy[$mid2] = $true
                    $fuelAgeBy[$mid2] = [int]$cacheAge
                    continue
                }
                $weeklyBy[$mid2] = [int]$peCache.weekly_by_machine[$mid2]
            }
        }
        foreach ($seat in @(Get-BobSeatConfig)) {
            $sid = [string]$seat.id
            $seatEnd = $null
            $seatWeek = $null
            if ($sid -and $peCache.by_seat.ContainsKey($sid) -and $peCache.by_seat[$sid]) {
                $seatEnd = [string]$peCache.by_seat[$sid]
            }
            if ($sid -and $peCache.weekly_by_seat.ContainsKey($sid) -and $null -ne $peCache.weekly_by_seat[$sid]) {
                $seatWeek = [int]$peCache.weekly_by_seat[$sid]
            }
            foreach ($sm in @($seat.machines)) {
                $smid = [string]$sm
                if (-not $smid) { continue }
                if ($periodEndBy.ContainsKey($smid) -and $periodEndBy[$smid]) {
                    if (-not $seatEnd) { $seatEnd = [string]$periodEndBy[$smid] }
                }
                elseif ($seatEnd) { $periodEndBy[$smid] = $seatEnd }
                if ($weeklyBy.ContainsKey($smid) -and $null -ne $weeklyBy[$smid]) {
                    if ($null -eq $seatWeek) { $seatWeek = [int]$weeklyBy[$smid] }
                }
                elseif ($null -ne $seatWeek) {
                    if ($smid -eq $machineId -and $localWeeklyLocked) { continue }
                    # FR #6267: digest-only peers never take seat peCache weekly.
                    if ($digestPresent -and $smid -ne $machineId) { continue }
                    if ($digestWeeklyLocked.ContainsKey($smid) -and $digestWeeklyLocked[$smid]) { continue }
                    # FR #5047: seat peCache weekly must not paint peers without fresh lastSeen.
                    if ($smid -ne $machineId) {
                        if ($fuelStaleBy.ContainsKey($smid) -and $fuelStaleBy[$smid]) { continue }
                        if (-not $seenBy.ContainsKey($smid)) { $fuelStaleBy[$smid] = $true; continue }
                        $seatAge = Get-BobLastSeenAgeSec -Record ([pscustomobject]@{ lastSeen = $seenBy[$smid] })
                        if ($null -eq $seatAge -or $seatAge -gt $fuelStaleAfter) {
                            $fuelStaleBy[$smid] = $true
                            if ($null -ne $seatAge) { $fuelAgeBy[$smid] = [int]$seatAge }
                            continue
                        }
                    }
                    $weeklyBy[$smid] = [int]$seatWeek
                }
            }
            if ($seatEnd) {
                foreach ($sm in @($seat.machines)) {
                    $smid = [string]$sm
                    if ($smid -and (-not $periodEndBy.ContainsKey($smid) -or -not $periodEndBy[$smid])) {
                        $periodEndBy[$smid] = $seatEnd
                    }
                }
            }
            if ($null -ne $seatWeek) {
                foreach ($sm in @($seat.machines)) {
                    $smid = [string]$sm
                    if ($smid -eq $machineId -and $localWeeklyLocked) { continue }
                    if ($smid -and (-not $weeklyBy.ContainsKey($smid) -or $null -eq $weeklyBy[$smid])) {
                        # FR #6267: digest-only peers never take seat peCache weekly.
                        if ($digestPresent -and $smid -ne $machineId) { continue }
                        if ($digestWeeklyLocked.ContainsKey($smid) -and $digestWeeklyLocked[$smid]) { continue }
                        # FR #5047: seat peCache weekly must not paint peers without fresh lastSeen.
                        if ($smid -ne $machineId) {
                            if ($fuelStaleBy.ContainsKey($smid) -and $fuelStaleBy[$smid]) { continue }
                            if (-not $seenBy.ContainsKey($smid)) { $fuelStaleBy[$smid] = $true; continue }
                            $seatAge2 = Get-BobLastSeenAgeSec -Record ([pscustomobject]@{ lastSeen = $seenBy[$smid] })
                            if ($null -eq $seatAge2 -or $seatAge2 -gt $fuelStaleAfter) {
                                $fuelStaleBy[$smid] = $true
                                if ($null -ne $seatAge2) { $fuelAgeBy[$smid] = [int]$seatAge2 }
                                continue
                            }
                        }
                        $weeklyBy[$smid] = [int]$seatWeek
                    }
                }
            }
        }
        # t785u: this host's own reading is stale (the Grok CLI has not refetched billing since the period rolled):
        # show the same account's figure from a seat-mate that reported for the same period.
        if ($week -and $week.stale -and ($null -eq $weeklyBy[$machineId])) {
            $mateWk = Resolve-BobSeatMateWeekly -MachineId $machineId -LocalWeek $week -Seats @(Get-BobSeatConfig) -WeeklyBy $weeklyBy -PeriodEndBy $periodEndBy -FuelStaleBy $fuelStaleBy
            if ($null -ne $mateWk) { $weeklyBy[$machineId] = $mateWk }
        }
        foreach ($k in @($periodEndBy.Keys)) {
            $wk = $null
            if ($weeklyBy.ContainsKey($k)) { $wk = $weeklyBy[$k] }
            if ($periodEndBy[$k] -or $null -ne $wk) {
                Save-BobSeatPeriodEnd -MachineId $k -PeriodEnd $(if ($periodEndBy[$k]) { [string]$periodEndBy[$k] } else { $null }) -Weekly $wk
            }
        }
    } catch { }

    $tiles = @()
    $jobLines = @()
    foreach ($mid in $order) {
        $rows = @($byMachine[$mid])
        if ($digestTasksByMachine.ContainsKey($mid)) {
            $digestRows = @()
            foreach ($dt in @($digestTasksByMachine[$mid])) {
                if (-not $dt) { continue }
                if (-not (Test-BobTrayDigestCodingTask $dt)) { continue }
                $dr = ConvertTo-BobTrayJobRow -Job $dt -DefaultMachine $mid -State ([string]$dt.state) -SkipGit
                if ($dr.line) { $digestRows += ,$dr }
            }
            if ($digestRows.Count -gt 0) { $rows = $digestRows }
        }
        if ($rows.Count -eq 0 -and $digestWorkersByMachine.ContainsKey($mid)) {
            $wi = $digestWorkersByMachine[$mid]
            $seats = @()
            if ($wi.seats) { $seats = @($wi.seats) }
            elseif ($wi.working_on -or $wi.nick) {
                # Legacy single-slot shape
                $seats = @(
                    [pscustomobject]@{
                        nick  = $(if ($wi.nick) { [string]$wi.nick } else { '' })
                        state = 'busy'
                        job   = $(if ($wi.working_on) { [string]$wi.working_on } else { '' })
                    }
                )
            }
            foreach ($seat in $seats) {
                $rows += ,(New-BobTrayIrcWorkerJobRow `
                        -MachineId $mid `
                        -Description ([string]$seat.job) `
                        -Nick ([string]$seat.nick) `
                        -State ([string]$seat.state))
            }
        }
        # Moot ear fallback only when no seat workers (FR #357) — label "ear online", not START.
        if ($rows.Count -eq 0 -and $moot) {
            foreach ($nk in @($moot.nicks)) {
                $mac = Resolve-BobiverseMachineFromIrcNick $nk
                if ($mac -eq $mid) {
                    $rows += ,(New-BobTrayIrcWorkerJobRow -MachineId $mid -Description 'ear online' -Nick $nk -State 'ear online')
                    break
                }
            }
        }
        if ($rows.Count -gt 1) {
            $rows = @(
                $rows | Sort-Object -Property @{
                    Expression = {
                        switch ([string]$_.state) {
                            'running' { 0 }
                            'queued' { 1 }
                            'START' { 0 }
                            default { 2 }
                        }
                    }
                }
            )
        }
        $reach = 'ok'
        if ($reachBy.ContainsKey($mid)) { $reach = [string]$reachBy[$mid] }
        $wPct = $null
        if ($weeklyBy.ContainsKey($mid)) { $wPct = $weeklyBy[$mid] }
        $fuelStale = $false
        if ($fuelStaleBy.ContainsKey($mid) -and $fuelStaleBy[$mid]) { $fuelStale = $true }
        # FR #6100: whole digest ts frozen — treat every tile as stale, not live fuel.
        try { if ($reportDigest -and $reportDigest.stale) { $fuelStale = $true } } catch { }
        $seatInfo = Get-BobSeatForMachine -MachineId $mid
        $tileEnd = $null
        if ($periodEndBy.ContainsKey($mid)) { $tileEnd = [string]$periodEndBy[$mid] }
        $tileFetched = $null
        if ($weekFetchedBy.ContainsKey($mid)) { $tileFetched = [string]$weekFetchedBy[$mid] }
        if (-not $fuelStale) {
            $livePeriod = Resolve-BobTrayLivePeriod -Pct $wPct -PeriodEnd $tileEnd -FetchedAt $tileFetched
            $wPct = $livePeriod.pct
            $tileEnd = $livePeriod.period_end
            $tileReset = $livePeriod.reset_label
        } else {
            # Last-known percent stays for the heading. The bar is not a live fill.
            # Age is the measurement fetched_at, not the heartbeat lastSeen.
            $ageSec = $null
            if ($fuelAgeBy.ContainsKey($mid)) { $ageSec = [int]$fuelAgeBy[$mid] }
            if ($null -ne $ageSec -and $ageSec -ge 0) {
                $tileReset = Format-BobTrayFuelStaleAge -AgeSec $ageSec
            } else {
                $tileReset = 'stale'
            }
            $tileAvail = 'stale'
            $tileAvailReason = 'meter-fetched-at-stale'
        }
        $upSince = $null
        if ($uptimeByMachine.ContainsKey($mid)) { $upSince = [string]$uptimeByMachine[$mid] }
        if (-not $fuelStale) {
            $tileAvail = $null
            $tileAvailReason = $null
            if ($mid -eq $machineId -and (Get-Command Get-BobGrokAvailability -ErrorAction SilentlyContinue)) {
                try {
                    $wObj = $null
                    if ($week -and $week.period_end) { $wObj = $week }
                    elseif ($null -ne $wPct -or $tileEnd) {
                        $wObj = [pscustomobject]@{ remaining_pct = $wPct; period_end = $tileEnd; format = $(if ($week) { $week.format } else { $null }) }
                    }
                    $av = Get-BobGrokAvailability -Weekly $wObj
                    if ($av) {
                        $tileAvail = [string]$av.state
                        $tileAvailReason = [string]$av.reason
                    }
                }
                catch { }
            }
        }
        # #60: this machine's pools + overspend from the digest machines.<id> (what its Bob POSTed).
        $dm = Get-BobTrayDigestMachineSummary -Digest $reportDigest -MachineId $mid
        $digestEnt = $null
        if ($reportDigest -and $reportDigest.machines) {
            foreach ($dp in @($reportDigest.machines.PSObject.Properties)) {
                if ([string]$dp.Name -ieq $mid) { $digestEnt = $dp.Value; break }
            }
        }
        # FR #6267: prefer digest account (bob-marchhare) over bob-seats.json 'ntsa'.
        $digestSeatLabel = Resolve-BobTrayDigestAccountLabel -DigestEnt $digestEnt -SeatInfo $seatInfo
        $weeklySource = 'none'
        if ($digestWeeklyLocked.ContainsKey($mid) -and $digestWeeklyLocked[$mid]) { $weeklySource = 'digest-xai_weekly' }
        elseif (-not $digestPresent -and $mid -eq $machineId -and $localWeeklyLocked -and $null -ne $wPct) { $weeklySource = 'local' }
        elseif (-not $digestPresent -and $null -ne $wPct) { $weeklySource = 'fallback' }
        $tileWorkers = @(Get-BobTrayDigestWorkers -Digest $reportDigest -MachineId $mid)
        $tileWorkerLines = @($tileWorkers | ForEach-Object { Format-BobTrayWorkerLine -Worker $_ } | Where-Object { $_ })
        $tile = New-Object psobject -Property @{
            id                   = $mid
            workers              = $tileWorkers
            worker_lines         = $tileWorkerLines
            grok_pools           = @($dm.grok_pools)
            cursor_pools         = @($dm.cursor_pools)
            overspend_gbp        = $dm.overspend_gbp
            overspend_state      = $dm.overspend_state
            job_count            = $rows.Count
            jobs                 = $rows
            reach                = $reach
            last_seen            = $(if ($seenBy.ContainsKey($mid)) { $seenBy[$mid] } else { $null })
            remaining_pct        = $wPct
            period_end           = $tileEnd
            reset_label          = $tileReset
            availability         = $tileAvail
            availability_reason  = $tileAvailReason
            fuel_stale           = $fuelStale
            up_since             = $upSince
            seat_id              = $(if ($seatInfo) { [string]$seatInfo.id } else { $null })
            seat_label           = $(if ($digestSeatLabel) { [string]$digestSeatLabel } else { $null })
            seat_email           = $(if ($seatInfo) { [string]$seatInfo.email } else { $null })
            seat_target          = $(
                if ($digestEnt -and $null -ne $digestEnt.seat_target -and [string]$digestEnt.seat_target -ne '') {
                    try { [int]$digestEnt.seat_target } catch { $null }
                } else { $null }
            )
            weekly_source        = $weeklySource
        }
        $tiles += ,$tile
        $meter = $null
        foreach ($wr in @($digestWeeklyRows)) {
            if ($wr -and [string]$wr.machine -eq $mid) { $meter = $wr; break }
        }
        $prov = ''
        $win = ''
        $dir = ''
        $usedP = $null
        $acct = ''
        $srcMeter = ''
        $absReset = ''
        # FR #6285: always paint via Format-BobTrayXaiWeeklyRow (digest xai_weekly or null).
        # Never Format-BobPeerPoolHeading / local Get-BobWeeklyRemaining for this section.
        $xaiMeter = $null
        $noReadWhy = 'no digest'
        if ($digestPresent) {
            $noReadWhy = 'digest xai_weekly null'
            if ($meter) { try { $xaiMeter = $meter.xai_weekly } catch { $xaiMeter = $null } }
            if ($null -eq $xaiMeter -and $digestEnt) {
                $xaiMeter = Select-BobTrayXaiWeeklyFromDigestNode -Node $digestEnt
            }
            # Peer age / missing fetched_at can force stale even when xai_weekly.fresh is true.
            if ($xaiMeter -and $fuelStaleBy.ContainsKey($mid) -and $fuelStaleBy[$mid]) {
                try {
                    $forceStale = [ordered]@{}
                    foreach ($p in @($xaiMeter.PSObject.Properties)) { $forceStale[$p.Name] = $p.Value }
                    $forceStale['fresh'] = $false
                    if (-not $forceStale.Contains('age_s') -or $null -eq $forceStale['age_s']) {
                        if ($fuelAgeBy.ContainsKey($mid)) { $forceStale['age_s'] = [int]$fuelAgeBy[$mid] }
                    }
                    $xaiMeter = [pscustomobject]$forceStale
                } catch { }
            }
        }
        $cursorArgs = Get-BobTrayCursorHeadingArgs -Node $digestEnt
        $xaiRow = Format-BobTrayXaiWeeklyRow -MachineId $mid -XaiWeekly $xaiMeter -NoReadingReason $noReadWhy @cursorArgs
        $wPct = $xaiRow.remaining_pct
        $fuelStale = [bool]$xaiRow.fuel_stale
        if ($fuelStaleBy.ContainsKey($mid) -and $fuelStaleBy[$mid]) { $fuelStale = $true }
        $tileReset = $xaiRow.reset_label
        $acct = $(if ($xaiRow.account) { [string]$xaiRow.account } else { '' })
        $absReset = $(if ($xaiRow.period_end) { [string]$xaiRow.period_end } else { '' })
        $srcMeter = $(if ($digestPresent) { 'digest-xai_weekly' } else { 'none' })
        $prov = 'xai'
        $win = 'weekly'
        $dir = 'remaining'
        # FR #6621: prefer published meter window/provider/direction (Watch-BobTray parity).
        try { if ($meter -and $meter.provider) { $prov = [string]$meter.provider } } catch { }
        try { if ($meter -and $meter.window) { $win = [string]$meter.window } } catch { }
        try { if ($meter -and $meter.direction) { $dir = [string]$meter.direction } } catch { }
        if ($xaiMeter -and $null -ne $xaiMeter.used_pct -and [string]$xaiMeter.used_pct -ne '') {
            $usedP = $xaiMeter.used_pct
        }
        $tile.remaining_pct = $wPct
        $tile.fuel_stale = $fuelStale
        $tile.reset_label = $tileReset
        $tile.weekly_source = $srcMeter
        $tile | Add-Member -NotePropertyName provider -NotePropertyValue $prov -Force
        $tile | Add-Member -NotePropertyName window -NotePropertyValue $win -Force
        $tile | Add-Member -NotePropertyName direction -NotePropertyValue $dir -Force
        $tile | Add-Member -NotePropertyName used_pct -NotePropertyValue $usedP -Force
        $tile | Add-Member -NotePropertyName meter_account -NotePropertyValue $(if ($acct) { $acct } else { $null }) -Force
        $tile | Add-Member -NotePropertyName meter_source -NotePropertyValue $srcMeter -Force
        $tile | Add-Member -NotePropertyName period_end_absolute -NotePropertyValue $(if ($absReset) { $absReset } else { $null }) -Force
        $machHeading = [string]$xaiRow.heading
        $barPct = $xaiRow.bar_pct
        if ($fuelStale) { $barPct = $null }
        $tile | Add-Member -NotePropertyName pool_heading -NotePropertyValue $machHeading -Force
        $tile | Add-Member -NotePropertyName bar_pct -NotePropertyValue $barPct -Force
        $jobLines += ('  {0}' -f $machHeading)
        # FR #352: TipForm/tooltip --- out of tokens, open with key.
        # Grok Build exhaustion only (explicit remaining_pct=0, availability=exhausted,
        # or digest out_of_tokens / status=out_of_fuel). Null meter still keeps the hint.
        # Never Cursor Sand / pcent.grok-chat (those are Spending bars, not xAI weekly).
        $outOfTokens = $false
        if ($tileAvail -eq 'exhausted') { $outOfTokens = $true }
        elseif ($null -ne $wPct -and [int]$wPct -le 0) { $outOfTokens = $true }
        elseif ($meter -and $meter.out_of_tokens) { $outOfTokens = $true }
        else {
            try {
                $mst = [string]$meter.status
                if ($mst -match '(?i)out[_-]?of[_-]?fuel|out[_-]?of[_-]?tokens') { $outOfTokens = $true }
            } catch { }
        }
        if ($outOfTokens) {
            $jobLines += '    out of tokens, open with key'
            $tile | Add-Member -NotePropertyName out_of_tokens -NotePropertyValue $true -Force
            $tile | Add-Member -NotePropertyName token_hint -NotePropertyValue 'out of tokens, open with key' -Force
        }
        # v0.1.18: one line per worker process "{nick}: {doing|idle}" (Jeeves-maintained digest list).
        foreach ($wl in $tileWorkerLines) { $jobLines += ('    {0}' -f $wl) }
    }
    $peerPeek = $order.Count -gt 1
    if (-not $peerPeek) {
        $jobLines += 'other hosts not in this store'
    }
    $cursorUsed = $null
    $cursorOver = $null
    if ($cursorWeek) {
        if ($null -ne $cursorWeek.used_pct) { $cursorUsed = $cursorWeek.used_pct }
        if ($null -ne $cursorWeek.overspend_pct) { $cursorOver = $cursorWeek.overspend_pct }
    }
    $acctPctLabel = Format-BobCursorAccountLabel -RemainingPct $cursorRemain -UsedPct $cursorUsed
    if ($acctPctLabel -eq 'empty') {
        $gbp = Get-BobCursorOverageGbp
        if ($null -ne $gbp) { $acctPctLabel = ('-{0}{1:N2}' -f [char]0x00A3, [math]::Abs([double]$gbp)) }
    }
    # Fleet-shared Cursor Sand (Grok Bot) — MarchHare etc. often have no local token.
    if (-not $acctPctLabel -or $acctPctLabel -eq 'empty') {
        try {
            $cc = Read-BobCursorAccountCache
            # FR #6144: refuse foreign/expired cache (machine stamp + period_end).
            $localPe = $null
            if ($cursorWeek -and $cursorWeek.period_end) { $localPe = [string]$cursorWeek.period_end }
            if (Test-BobCursorAccountCacheAcceptable -Cache $cc -LocalMachineId $machineId -LocalPeriodEnd $localPe) {
                $acctPctLabel = [string]$cc.label
                if (-not $cursorWeek) { $cursorWeek = [pscustomobject]@{} }
                if ($cc.period_end -and -not $cursorWeek.period_end) {
                    $cursorWeek | Add-Member -NotePropertyName period_end -NotePropertyValue ([string]$cc.period_end) -Force
                }
            }
        } catch { }
    }
    if ($acctPctLabel -and $acctPctLabel -ne 'empty') {
        $cend = $null
        if ($cursorWeek -and $cursorWeek.period_end) { $cend = [string]$cursorWeek.period_end }
        Save-BobCursorAccountCache -Label $acctPctLabel -PeriodEnd $cend -MachineId $machineId
    }
    try {
        $localSeat = Get-BobSeatForMachine -MachineId $machineId
        if ($localSeat) {
            Save-BobCursorPoolForSeat -SeatId ([string]$localSeat.id) -RemainingPct $cursorRemain -PeriodEnd $(if ($cursorWeek -and $cursorWeek.period_end) { [string]$cursorWeek.period_end } else { $null }) -Label $acctPctLabel
        }
    }
    catch { }
    $digestPools = @()
    if ($reportDigest -and $reportDigest.cursor_pools) { $digestPools = @($reportDigest.cursor_pools) }
    $hoverPcentRows = @($digestPcentRows)
    $hoverDigestPools = @($digestPools)
    if ($LocalOnly) {
        $hoverPcentRows = @()
        $hoverDigestPools = @()
    }
    $cursorPools = @(Get-BobCursorPoolsForTray -MachineId $machineId -LocalCursorDoc $cursorWeek -PcentRows $hoverPcentRows -DigestPools $hoverDigestPools -LocalOnly:$LocalOnly)
    $cursorGroups = @()
    foreach ($pool in $cursorPools) {
        if (-not $pool) { continue }
        $cursorGroups += ,[pscustomobject]@{
            seat_id        = $pool.seat_id
            seat_label     = $pool.seat_label
            group_id       = $pool.group_id
            group_label    = $pool.group_label
            remaining_pct  = $pool.remaining_pct
            pct_label      = $pool.pct_label
            heading        = $pool.heading
            source         = $(
                if ($pool.group_id -eq 'grok-chat') { 'GetSandUsageStatus.usagePercent' }
                elseif ($pool.group_id -eq 'high-cost-models') { 'GetCurrentPeriodUsage.planUsage.apiPercentUsed' }
                else { 'GetCurrentPeriodUsage.planUsage.autoPercentUsed' }
            )
        }
    }
    $poolLines = @()
    foreach ($pool in $cursorPools) {
        if ($pool.heading) { $poolLines += ('  {0}' -f $pool.heading) }
    }
    $ghPosting = $null
    $ghLine = $null
    if (-not $LocalOnly) {
        try { $ghPosting = Get-BobGhPostingReadiness } catch { $ghPosting = $null }
        if ($ghPosting) {
            if ($ghPosting.issue_posting_ready) { $ghLine = 'GitHub issue post: ready' }
            else { $ghLine = 'GitHub issue post: not ready' }
        }
    }
    # FR #6301 Part C / FR #6285: tray paints OpenCode from the digest only.
    # Do not read or overlay run\opencode-fuel.json (prefer-digest helpers remain unused here).
    $ocPaint = Get-BobOpencodePaintFromDigest -Digest $reportDigest -MachineId $machineId
    $ocStale = $false
    try { if ($reportDigest -and $reportDigest.stale) { $ocStale = $true } } catch { }
    $ocPack = Format-BobOpencodeWindowLines -FreePct $ocPaint.free -Windows $ocPaint.windows -Stale:$ocStale
    $opencodeLine = [string]$ocPack.summary
    $opencodeWindowLines = @()
    if ($ocPack.free_heading) { $opencodeWindowLines += [string]$ocPack.free_heading }
    if ($ocPack.window_lines) { $opencodeWindowLines += @($ocPack.window_lines) }
    $opencodeBars = @()
    if ($ocPack.bars) { $opencodeBars = @($ocPack.bars) }
    # MRB #6232: prepend summary + pool lines as one block (summary, free,
    # rolling, weekly, monthly). Per-line prepend reversed the window order.
    $ocBlock = @()
    if ($opencodeLine) { $ocBlock += (('  {0}' -f $opencodeLine)) }
    foreach ($wl in @($opencodeWindowLines)) { if ($wl) { $ocBlock += (('  {0}' -f $wl)) } }
    if ($ocBlock.Count -gt 0) { $jobLines = $ocBlock + $jobLines }
    $copilotPoolObj = $(if ($reportDigest -and $reportDigest.copilot) { $reportDigest.copilot } else { $null })
    $copilotFresh = Get-BobCopilotFreshness -Pool $copilotPoolObj
    $copilotLine = Format-BobCopilotPoolLine -Pool $copilotPoolObj
    if (-not $copilotLine) { $copilotLine = 'Copilot - unknown' }
    $copilotStaleLine = Format-BobCopilotPoolLine -Pool $copilotPoolObj -ForceStale
    if (-not $copilotStaleLine) { $copilotStaleLine = 'Copilot - [stale] unknown' }
    # FR #6317: remaining-% bar for Status/TipForm (null => neutral empty track).
    $copilotBarPct = $null
    try { $copilotBarPct = Get-BobCopilotMeterBarPct -Pool $copilotPoolObj } catch { $copilotBarPct = $null }
    $copilotBar = $null
    if ($null -ne $copilotBarPct) {
        $rgb = $null
        try { $rgb = Get-BobTrayBarFillRgb -Pct ([int]$copilotBarPct) } catch { }
        $copilotBar = [pscustomobject]@{
            known = $true
            pct   = [int]$copilotBarPct
            r     = $(if ($rgb) { [int]$rgb.r } else { 88 })
            g     = $(if ($rgb) { [int]$rgb.g } else { 166 })
            b     = $(if ($rgb) { [int]$rgb.b } else { 255 })
        }
    } else {
        $copilotBar = [pscustomobject]@{ known = $false; pct = 0; r = 88; g = 166; b = 255 }
    }
    # FR #9750: keep digest.copilot.tasks on the hover object.
    # FR #11403: do not paint Copilot pool or task lines in hover body/jobs.
    $copilotTaskLines = @()
    try {
        $rawTasks = $null
        if ($copilotPoolObj -and $null -ne $copilotPoolObj.PSObject.Properties['tasks']) {
            $rawTasks = $copilotPoolObj.tasks
        }
        $copilotTaskLines = @(Format-BobCopilotTaskLines -Tasks $rawTasks)
    } catch { $copilotTaskLines = @() }
    # FR #7243: hover lists every digest pool (six canonical + extra pcent keys).
    $digestPoolCatalog = @()
    try { $digestPoolCatalog = @(Get-BobTrayDigestPoolCatalog -Digest $reportDigest -MachineId $machineId) } catch { $digestPoolCatalog = @() }
    $catBlock = @()
    foreach ($row in @($digestPoolCatalog)) {
        if ($row -and $row.heading) { $catBlock += (('  {0}' -f [string]$row.heading)) }
    }
    if ($catBlock.Count -gt 0) { $jobLines = $catBlock + $jobLines }
    $jobsText = (($poolLines + $jobLines) -join "`n")
    if ($ghLine) { $jobsText = $jobsText + "`n" + $ghLine }

    $lines = New-Object System.Collections.Generic.List[string]
    if ($null -eq $remainPct) {
        $lines.Add(('{0}  weekly remaining  n/a' -f $tier))
    }
    else {
        $lines.Add(('{0}  weekly remaining  {1}%' -f $tier, $remainPct))
    }
    foreach ($pl in $poolLines) { $lines.Add($pl) }
    foreach ($jl in $jobLines) { $lines.Add($jl) }
    # FR #8536: when TipForm shows idle, caption healthy empty-offerable queue.
    $queueIdleCaption = $null
    try {
        if (@($running).Count -eq 0 -and $reportDigest -and $reportDigest.queue) {
            $queueIdleCaption = Format-BobTrayQueueIdleCaption -DigestQueue $reportDigest.queue
        }
    } catch { $queueIdleCaption = $null }
    if ($queueIdleCaption) {
        $lines.Add(('  {0}' -f $queueIdleCaption))
        if ($jobsText) { $jobsText = $jobsText + "`n  " + $queueIdleCaption }
        else { $jobsText = '  ' + $queueIdleCaption }
    }
    # FR #9462: durable caption when online machine(s) have zero workers + offerable work.
    $onlineZeroCaption = $null
    $onlineZeroAlerts = @()
    $fleetOfferable = 0
    try {
        if ($reportDigest -and $reportDigest.queue -and $null -ne $reportDigest.queue.offerable_count) {
            $fleetOfferable = [int]$reportDigest.queue.offerable_count
        }
    } catch { $fleetOfferable = 0 }
    try {
        $ozMachines = $null
        if ($reportDigest -and $reportDigest.machines) { $ozMachines = $reportDigest.machines }
        elseif ($tiles) { $ozMachines = $tiles }
        $onlineZeroAlerts = @(Get-BobTrayOnlineZeroWorkerAlerts -Machines $ozMachines -OfferableCount $fleetOfferable)
        $onlineZeroCaption = Format-BobTrayOnlineZeroCaption -Machines $ozMachines -OfferableCount $fleetOfferable
    } catch {
        $onlineZeroAlerts = @()
        $onlineZeroCaption = $null
    }
    if ($onlineZeroCaption) {
        $lines.Add(('  {0}' -f $onlineZeroCaption))
        if ($jobsText) { $jobsText = $jobsText + "`n  " + $onlineZeroCaption }
        else { $jobsText = '  ' + $onlineZeroCaption }
    }
    # FR #8987: short uses xAI label helper + same remainPct as Status xAI weekly.
    $idleForShort = $(if ($onlineZeroCaption) { [string]$onlineZeroCaption } elseif ($queueIdleCaption) { [string]$queueIdleCaption } else { '' })
    $short = Format-BobTrayHoverXaiShort -TierLabel $tier -RemainingPct $remainPct -RunningCount @($running).Count -IdleCaption $idleForShort

    return [pscustomobject]@{
        title          = $title
        machine        = $machineId
        scope          = $(if ($peerPeek) { 'fleet-peek' } else { 'local-store' })
        short          = $short
        body           = ($lines -join "`n")
        jobs_text      = $jobsText
        remaining_pct  = $remainPct
        remaining_kind = 'weekly'
        weekly_fetched_at = $weekFetched
        job_count      = @($running).Count
        queued         = $queued
        queue_idle_caption = $queueIdleCaption
        online_zero_caption = $onlineZeroCaption
        online_zero_alerts = @($onlineZeroAlerts)
        jobs           = @($jobs)
        machines       = $tiles
        peer_peek      = $peerPeek
        tier           = $tier
        cursor_pools   = @($cursorPools)
        cursor_groups  = @($cursorGroups)
        account_name   = 'auto'
        account_label  = $acctPctLabel
        account_remaining_pct = $cursorRemain
        account_overage_gbp = $(if ($null -ne (Get-BobCursorOverageGbp)) { [double](Get-BobCursorOverageGbp) } else { $null })
        account_used_pct = $cursorUsed
        account_period_end = $(if ($cursorWeek -and $cursorWeek.period_end) { [string]$cursorWeek.period_end } else { $null })
        account_reset_label = $(if ($cursorWeek -and $cursorWeek.period_end) { Format-BobResetLabel -PeriodEnd $cursorWeek.period_end -FetchedAt $cursorWeek.fetched_at } else { $null })
        gh_posting          = $ghPosting
        opencode_free       = $(if ($ocPack) { $ocPack.free } else { $ocPaint.free })
        opencode_go         = $(if ($ocPack -and $null -ne $ocPack.go_remaining) { $ocPack.go_remaining } else { $ocPaint.go })
        opencode_line       = $opencodeLine
        opencode_windows    = $(if ($ocPack -and $ocPack.windows) { $ocPack.windows } elseif ($ocPaint.windows) { $ocPaint.windows } else { $null })
        opencode_window_lines = @($opencodeWindowLines)
        opencode_bars       = @($opencodeBars)
        copilot_pool        = $copilotPoolObj
        copilot_line        = $copilotLine
        copilot_stale_line  = $copilotStaleLine
        copilot_freshness   = $copilotFresh
        copilot_fresh_until = $(if ($copilotFresh -and $null -ne $copilotFresh.fresh_until) { [int64]$copilotFresh.fresh_until } else { [int64]0 })
        copilot_bar         = $copilotBar
        copilot_task_lines  = @($copilotTaskLines)
        digest_pools        = @($digestPoolCatalog)
        chair_channels      = $(
            if ($reportDigest -and $reportDigest.chair_channels) {
                @($reportDigest.chair_channels | ForEach-Object { [string]$_ })
            } elseif ($reportDigest -and $reportDigest.machines) {
                @(
                    $reportDigest.machines.PSObject.Properties.Name | ForEach-Object {
                        $m = [string]$_
                        if ($m) { '#' + $m.TrimStart('#') }
                    }
                )
            } else { @() }
        )
    }
}

function Get-BobPointCoord {
    param($Value, [string[]]$Names, $Default = 0)
    if ($null -eq $Value) { return $Default }
    foreach ($n in $Names) {
        $v = $null
        $found = $false
        if ($Value -is [System.Collections.IDictionary]) {
            foreach ($k in @($Value.Keys)) {
                if ([string]$k -ceq $n -or [string]$k -eq $n) {
                    $v = $Value[$k]
                    $found = $true
                    break
                }
            }
        }
        if (-not $found) {
            $p = $Value.PSObject.Properties[$n]
            if ($p) {
                $v = $p.Value
                $found = $true
            }
        }
        if (-not $found) {
            try {
                $v = $Value.$n
                if ($null -ne $v) { $found = $true }
            }
            catch { }
        }
        if ($found -and $null -ne $v -and "$v" -ne '') {
            try { return [int]$v } catch { }
        }
    }
    return $Default
}

function Test-BobTrayIconRectUsable {
    <#
      FR #9186: true when IconRect has complete numeric Left/X and Top/Y plus positive size.
      Empty Left with Width set (UiDiag iconRect=,-, w=32 h=48) is irBad and must not park tip.
    #>
    param($Value)
    if ($null -eq $Value) { return $false }
    $r = ConvertTo-BobTrayRect $Value
    return [bool]$r
}

function ConvertTo-BobTrayRect {
    param($Value)
    if ($null -eq $Value) { return $null }
    # FR #9186: treat blank Left/X (or Top/Y) as missing even when Width/Height are set.
    $x = Get-BobPointCoord $Value @('X', 'x', 'Left', 'left') -Default $null
    $y = Get-BobPointCoord $Value @('Y', 'y', 'Top', 'top') -Default $null
    $w = Get-BobPointCoord $Value @('Width', 'width') -Default $null
    $h = Get-BobPointCoord $Value @('Height', 'height') -Default $null
    if ($null -eq $w) {
        $right = Get-BobPointCoord $Value @('Right', 'right') -Default $null
        if ($null -ne $right -and $null -ne $x) { $w = $right - $x }
    }
    if ($null -eq $h) {
        $bottom = Get-BobPointCoord $Value @('Bottom', 'bottom') -Default $null
        if ($null -ne $bottom -and $null -ne $y) { $h = $bottom - $y }
    }
    # irBad: any missing axis or non-positive size (empty Left + Width was still src=icon).
    if ($null -eq $x -or $null -eq $y -or $null -eq $w -or $null -eq $h) { return $null }
    if ($w -le 0 -or $h -le 0) { return $null }
    return [pscustomobject]@{
        X      = [int]$x
        Y      = [int]$y
        Width  = [int]$w
        Height = [int]$h
        Right  = [int]($x + $w)
        Bottom = [int]($y + $h)
    }
}

function Test-BobTrayRectIntersectsAny {
    <#
      FR #9178: true when $Rect overlaps any area in $Areas (WorkingArea rects).
      Pure geometry for tip/menu on-screen checks (stale iconRect after explorer recycle).
    #>
    param(
        $Rect,
        $Areas
    )
    $r = ConvertTo-BobTrayRect $Rect
    if (-not $r) { return $false }
    foreach ($a in @($Areas)) {
        $area = ConvertTo-BobTrayRect $a
        if (-not $area) { continue }
        if ($r.Right -le $area.X) { continue }
        if ($r.X -ge $area.Right) { continue }
        if ($r.Bottom -le $area.Y) { continue }
        if ($r.Y -ge $area.Bottom) { continue }
        return $true
    }
    return $false
}

function Get-BobTrayCursorTipPlacement {
    <#
      FR #9178: place tip near cursor then clamp to WorkArea (TipRelocateCursor).
    #>
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][int]$TipWidth,
        [Parameter(Mandatory = $true)][int]$TipHeight,
        $Cursor,
        $WorkArea,
        [int]$Gap = 12,
        [int]$Margin = 8
    )
    return Get-BobTrayTipPlacement -TipWidth $TipWidth -TipHeight $TipHeight `
        -IconRect $null -Cursor $Cursor -WorkArea $WorkArea -AlreadyVisible $false `
        -Gap $Gap -Margin $Margin
}

function Get-BobTrayTipPlacement {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][int]$TipWidth,
        [Parameter(Mandatory = $true)][int]$TipHeight,
        $IconRect,
        $Cursor,
        $WorkArea,
        [bool]$AlreadyVisible = $false,
        [int]$CurrentX = 0,
        [int]$CurrentY = 0,
        [int]$Gap = 12,
        [int]$Margin = 8,
        # Optional extra WorkingArea rects (all screens). Stale iconRect outside these is ignored.
        $ScreenAreas = $null
    )
    if ($AlreadyVisible) {
        return [pscustomobject]@{
            x      = [int]$CurrentX
            y      = [int]$CurrentY
            source = 'sticky'
            moved  = $false
        }
    }

    # FR #9186: incomplete Left/X (irBad) must not become src=icon.
    $icon = $null
    if ($null -ne $IconRect) {
        if (Test-BobTrayIconRectUsable $IconRect) {
            $icon = ConvertTo-BobTrayRect $IconRect
        }
        else {
            Write-Verbose 'FR #9186 TipPlace: irBad=True incomplete iconRect; using cursor'
        }
    }
    $work = ConvertTo-BobTrayRect $WorkArea
    $cx = Get-BobPointCoord $Cursor @('X', 'x')
    $cy = Get-BobPointCoord $Cursor @('Y', 'y')
    $source = 'cursor'
    $x = $cx - $TipWidth
    $y = $cy - $TipHeight - $Gap

    # FR #9178: after explorer recycle, Shell may return a stale iconRect off every
    # WorkingArea. Prefer cursor placement so tip/menu are not parked off-screen.
    if ($icon) {
        $areas = @()
        if ($work) { $areas += $work }
        foreach ($a in @($ScreenAreas)) {
            $ar = ConvertTo-BobTrayRect $a
            if ($ar) { $areas += $ar }
        }
        if ($areas.Count -gt 0 -and -not (Test-BobTrayRectIntersectsAny -Rect $icon -Areas $areas)) {
            Write-Verbose 'FR #9178 TipPlace: stale iconRect outside WorkingArea; using cursor'
            $icon = $null
            $source = 'cursor-stale-icon'
        }
    }

    if ($icon) {
        $source = 'icon'
        $workLeft = 0
        $workTop = 0
        $workRight = 0
        $workBottom = 0
        if ($work) {
            $workLeft = $work.X
            $workTop = $work.Y
            $workRight = $work.Right
            $workBottom = $work.Bottom
        }
        $fromBottom = $false
        $fromTop = $false
        $fromLeft = $false
        $fromRight = $false
        if ($work) {
            $fromBottom = ($icon.Bottom -ge ($workBottom - 2))
            $fromTop = ($icon.Y -le ($workTop + 2))
            $fromLeft = ($icon.Right -le ($workLeft + 2))
            $fromRight = ($icon.X -ge ($workRight - 2))
        }
        if ($fromTop -and -not $fromBottom) {
            $x = $icon.Right - $TipWidth
            $y = $icon.Bottom + $Gap
        }
        elseif ($fromLeft -and -not $fromRight -and -not $fromBottom) {
            $x = $icon.Right + $Gap
            $y = $icon.Bottom - $TipHeight
        }
        elseif ($fromRight -and -not $fromBottom) {
            $x = $icon.X - $TipWidth - $Gap
            $y = $icon.Bottom - $TipHeight
        }
        else {
            $x = $icon.Right - $TipWidth
            $y = $icon.Y - $TipHeight - $Gap
        }
    }

    if ($work) {
        $maxX = $work.Right - $TipWidth - $Margin
        $maxY = $work.Bottom - $TipHeight - $Margin
        $minX = $work.X + $Margin
        $minY = $work.Y + $Margin
        if ($maxX -lt $minX) { $maxX = $minX }
        if ($maxY -lt $minY) { $maxY = $minY }
        if ($x -gt $maxX) { $x = $maxX }
        if ($y -gt $maxY) { $y = $maxY }
        if ($x -lt $minX) { $x = $minX }
        if ($y -lt $minY) { $y = $minY }
    }
    else {
        if ($x -lt $Margin) { $x = $Margin }
        if ($y -lt $Margin) { $y = $Margin }
    }

    return [pscustomobject]@{
        x      = [int]$x
        y      = [int]$y
        source = $source
        moved  = $true
    }
}

