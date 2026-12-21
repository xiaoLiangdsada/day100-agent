# Read-only Day100 diagnostics for an authorized local Docker operator.
# Example: .\Read-Day100Trace.ps1 -Instance phone -RunId 107 -Minutes 90
[CmdletBinding()]
param(
    [ValidateSet('phone','agent')][string]$Instance='phone',
    [ValidateRange(1,2147483647)][int]$RunId,
    [ValidatePattern('^[0-9a-fA-F]{32}$')][string]$RequestId,
    [ValidateRange(1,10080)][int]$Minutes=60
)
$ErrorActionPreference = 'Stop'
$prefix = "day100-$Instance"
if ($RunId -and $RequestId) { throw 'Choose RunId or RequestId.' }
$port = if ($Instance -eq 'phone') { 8103 } else { 8100 }
Write-Host "Admin: http://127.0.0.1:$port/runs"
$services = @(docker ps -a --filter "label=com.docker.compose.project=$prefix" --format '{{.Names}}  {{.Status}}')
if ($LASTEXITCODE -ne 0 -or $services.Count -eq 0) { throw 'Check Docker Desktop and the Compose project.' }
$services | ForEach-Object { Write-Host $_ }
foreach ($p in @($port,18761,18762,18763)) {
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:$p/health" -TimeoutSec 4 -Method Get
        Write-Host "Health $p HTTP OK  $($health.status)"
    } catch { Write-Warning "Health $p unavailable. Check the selected model and instance." }
}
if (-not ($RunId -or $RequestId)) {
    Write-Host 'For structured logs add -RunId 123 or -RequestId <32 hex digits>. No business data is read.'
    return
}
if ($RunId) { Write-Host "Trace: http://127.0.0.1:$port/ai/trace/$RunId" }
$rows = foreach ($name in @('backend','celery-worker','celery-beat')) {
    $containers = @(docker ps -a --filter "label=com.docker.compose.project=$prefix" --filter "label=com.docker.compose.service=$name" --format '{{.Names}}')
    if ($LASTEXITCODE -ne 0 -or $containers.Count -eq 0) { Write-Warning "No container for $name"; continue }
    foreach ($container in $containers) {
        # Docker writes regular logs to stderr as well. Redirection is local to this call.
        $before = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $lines = @(docker logs --timestamps --tail 20000 --since "$($Minutes)m" $container 2>&1)
            $resultCode = $LASTEXITCODE
        } finally { $ErrorActionPreference = $before }
        if ($resultCode -ne 0) { Write-Warning "Cannot read $name"; continue }
        foreach ($line in $lines) {
            $clean = [string]$line
            if ($clean -notmatch '^(\d{4}-\d{2}-\d{2}T[0-9:.]+Z)\s+.*?(\{"request_id".*\})\s*$') { continue }
            $stamp = $Matches[1]
            try { $item = $Matches[2] | ConvertFrom-Json -ErrorAction Stop } catch { continue }
            if ($RunId -and [string]$item.agent_run_id -ne [string]$RunId) { continue }
            if ($RequestId -and $item.request_id -ne $RequestId) { continue }
            $safe = @{}
            foreach ($key in @('event','status','node_name','error_code')) {
                $s = [string]$item.$key
                $safe[$key] = if ($s -match '^[a-zA-Z0-9_.-]{0,80}$') { $s } else { '[filtered]' }
            }
            [pscustomobject]@{
                UTC=$stamp.Substring(0,19); Service=$name; Run=if ([string]$item.agent_run_id -match '^\d+$') { $item.agent_run_id }
                Event=$safe.event; Node=$safe.node_name; Status=$safe.status
                Ms=if ([string]$item.duration_ms -match '^\d+$') { $item.duration_ms }
                Error=$safe.error_code
            }
        }
    }
}
if (-not $rows) {
    Write-Host "No matching structured lines in the last $Minutes minutes. Check instance, filters, retention and the admin Trace."
} else {
    $rows | Sort-Object UTC | Format-Table -AutoSize -Wrap
}
