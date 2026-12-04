# FR #10080 live bridge: public POST /mcp until the frozen jeeves.exe includes bob_mcp.py.
# Listens on 127.0.0.1:7711 only. IIS rewrites https://bob.ntsa.uk/mcp here.
$ErrorActionPreference = 'Stop'
# One source: bob/.grok/skills from origin/main (C:\ai\bobiverse).
$roots = @(
    'C:\ai\bobiverse\bob\.grok\skills'
)
$secret = [regex]'(?i)(password\s*=|github_pat_|ghp_[A-Za-z0-9]|BEGIN OPENSSH|AKIA[0-9A-Z]{16})'
$codeSpan = [regex]'(?s)```.*?```|`[^`\r\n]*`'

function Test-SecretText([string]$text) {
    return $secret.IsMatch($codeSpan.Replace($text, ' '))
}

function Read-Skill([string]$path) {
    $text = [IO.File]::ReadAllText($path)
    if (Test-SecretText $text) { return $null }
    $name = Split-Path (Split-Path $path -Parent) -Leaf
    $title = $name
    $desc = ''
    if ($text -match '(?s)^---\s*\r?\n(.*?)\r?\n---\s*\r?\n(.*)$') {
        $fm = $Matches[1]
        $body = $Matches[2]
        $key = ''
        $buf = New-Object System.Collections.Generic.List[string]
        foreach ($line in ($fm -split '\r?\n')) {
            if ($line.StartsWith('  ') -and $key) { $buf.Add($line.Trim()); continue }
            if ($buf.Count -and $key) {
                if ($key -eq 'name') { $name = ($buf -join ' ').Trim() }
                if ($key -eq 'description') { $desc = ($buf -join ' ').Trim() }
                if ($key -eq 'title') { $title = ($buf -join ' ').Trim() }
                $buf.Clear(); $key = ''
            }
            if ($line -notmatch ':') { continue }
            $k, $v = $line.Split(':', 2)
            $key = $k.Trim(); $val = $v.Trim()
            if ($val -and $val -ne '>' -and $val -ne '|') {
                if ($key -eq 'name') { $name = $val.Trim('"') }
                if ($key -eq 'description') { $desc = $val.Trim('"') }
                if ($key -eq 'title') { $title = $val.Trim('"') }
                $key = ''
            }
        }
        foreach ($line in ($body -split '\r?\n')) {
            if ($line.StartsWith('# ') -and $title -eq $name) { $title = $line.Substring(2).Trim(); break }
        }
    }
    if ($desc.Length -gt 240) { $desc = $desc.Substring(0, 237) + '...' }
    return @{ name = $name; title = $title; description = $desc; skillMd = $text }
}

function Get-Catalog {
    $seen = @{}
    $skills = @()
    foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        Get-ChildItem -LiteralPath $root -Directory | Sort-Object Name | ForEach-Object {
            $p = Join-Path $_.FullName 'SKILL.md'
            if (-not (Test-Path -LiteralPath $p)) { return }
            $rec = Read-Skill $p
            if (-not $rec -or $seen.ContainsKey($rec.name)) { return }
            $seen[$rec.name] = $true
            $skills += @{ name = $rec.name; title = $rec.title; description = $rec.description }
        }
    }
    $skills = @($skills | Sort-Object { $_.name })
    return @{ host = 'https://bob.ntsa.uk'; skills = $skills }
}

function Get-SkillArg($arguments) {
    $raw = ''
    foreach ($key in @('name', 'skill', 'path')) {
        $val = [string]$arguments.$key
        if ($val -and $val.Trim()) { $raw = $val.Trim(); break }
    }
    $raw = $raw.Replace('\', '/').TrimEnd('/')
    if ($raw.ToLower().EndsWith('/skill.md')) { $raw = $raw.Substring(0, $raw.Length - 9) }
    if ($raw.Contains('/')) { $raw = $raw.Split('/')[-1] }
    return $raw
}

function Get-One([string]$want) {
    if (-not $want -or $want.Contains('/') -or $want.Contains('\') -or $want.Contains('..')) { return $null }
    foreach ($root in $roots) {
        $p = Join-Path (Join-Path $root $want) 'SKILL.md'
        if (-not (Test-Path -LiteralPath $p)) { continue }
        $rec = Read-Skill $p
        if ($rec -and $rec.name -eq $want) { return $rec }
    }
    return $null
}

$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add('http://127.0.0.1:7711/')
$listener.Start()
while ($listener.IsListening) {
  try {
    $ctx = $listener.GetContext()
    $req = $ctx.Request
    $res = $ctx.Response
    $res.ContentType = 'application/json; charset=utf-8'
    $path = $req.Url.AbsolutePath
    $code = 200
    $payload = ''
    if ($path -ne '/mcp') { $code = 404; $payload = '{"ok":false}' }
    elseif ($req.HttpMethod -eq 'GET' -or $req.HttpMethod -eq 'HEAD') {
        $payload = '{"ok":true,"origin":"https://bob.ntsa.uk","transport":"POST JSON-RPC to /mcp","protocolVersion":"2024-11-05","tools":["list_catalog","get_skill"]}'
        if ($req.HttpMethod -eq 'HEAD') { $payload = '' }
    }
    elseif ($req.HttpMethod -ne 'POST') { $code = 405; $payload = '' }
    else {
        $reader = New-Object IO.StreamReader($req.InputStream, $req.ContentEncoding)
        $raw = $reader.ReadToEnd()
        try { $msg = $raw | ConvertFrom-Json } catch { $msg = $null }
        if (-not $msg) {
            $code = 400
            $payload = '{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"parse error"}}'
        } else {
            $id = $msg.id
            $method = [string]$msg.method
            $result = $null
            $err = $null
            if ($method -eq 'initialize') {
                $result = @{ protocolVersion = '2024-11-05'; capabilities = @{ tools = @{} }; serverInfo = @{ name = 'bob-skill-catalog'; version = '1' } }
            } elseif ($method -eq 'tools/list') {
                $result = @{ tools = @(
                    @{ name = 'list_catalog'; description = 'List public Bob skills'; inputSchema = @{ type = 'object'; properties = @{} } },
                    @{ name = 'get_skill'; description = 'Return one public SKILL.md'; inputSchema = @{ type = 'object'; properties = @{ name = @{ type = 'string' }; skill = @{ type = 'string' }; path = @{ type = 'string' } } } }
                ) }
            } elseif ($method -eq 'tools/call') {
                $tname = [string]$msg.params.name
                $args = $msg.params.arguments
                if ($tname -eq 'list_catalog') {
                    $result = @{ content = @(@{ type = 'text'; text = ((Get-Catalog | ConvertTo-Json -Depth 6 -Compress)) }) }
                } elseif ($tname -eq 'get_skill') {
                    $one = Get-One (Get-SkillArg $args)
                    if (-not $one) { $result = @{ isError = $true; content = @(@{ type = 'text'; text = 'unknown skill' }) } }
                    else {
                        $body = @{ name = $one.name; title = $one.title; description = $one.description; skillMd = $one.skillMd } | ConvertTo-Json -Depth 4 -Compress
                        $result = @{ content = @(@{ type = 'text'; text = $body }) }
                    }
                } else { $err = @{ code = -32602; message = 'unknown tool' } }
            } else { $err = @{ code = -32601; message = 'method not found' } }
            if ($err) { $out = @{ jsonrpc = '2.0'; id = $id; error = $err } }
            else { $out = @{ jsonrpc = '2.0'; id = $id; result = $result } }
            $payload = $out | ConvertTo-Json -Depth 8 -Compress
            if ((Test-SecretText $payload) -and ($codeSpan.Replace($payload, ' ') -match 'github_pat_|ghp_')) {
                $code = 500
                $payload = '{"jsonrpc":"2.0","id":null,"error":{"code":-32000,"message":"refused"}}'
            }
        }
    }
    $bytes = [Text.Encoding]::UTF8.GetBytes($payload)
    $res.StatusCode = $code
    $res.ContentLength64 = $bytes.Length
    $res.OutputStream.Write($bytes, 0, $bytes.Length)
    $res.OutputStream.Close()
  } catch {
    [IO.File]::AppendAllText('C:\ai\jeeves\logs\bob-dag-mcp.log', "$(Get-Date -Format o) $($_.Exception.Message)`r`n")
  }
}

