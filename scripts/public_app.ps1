# Run from this project's root. Default only checks the current endpoint.
param([ValidateSet('Status','Start','Stop')][string]$Action='Status')
$ErrorActionPreference='Stop'
$before=$env:PUBLIC_HOST
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    $name='day100-public-tunnel'
    $link='day100-public-link'
    $image='cloudflare/cloudflared@sha256:1984c699f48667554b8249e4f4953bf3d217ec20a9f6974a3770fb79712087e4'
    $stack=@('compose','-p','day100-public','--env-file','.local/phone/.env','-f','deploy/public/compose.yml')
    $exists=docker ps -a --filter "name=^/$name$" --format '{{.Names}}'
    if ($LASTEXITCODE) {throw 'Docker is not available'}
    if ($exists) {
        $actual=docker inspect --format '{{.Config.Image}}' $name
        if ($actual -ne $image) {throw 'Unexpected tunnel image. Check container owner.'}
    }
    if ($Action -eq 'Stop') {
        if ($exists) {
            docker stop $name
            if ($LASTEXITCODE) {throw 'Failed to stop the public tunnel'}
        }
        $env:PUBLIC_HOST='unused.invalid'
        docker @stack down
        if ($LASTEXITCODE) {throw 'Check the public gateway stack'}
        Write-Output 'Public endpoint stopped. Phone data and local services are unchanged.'
        return
    }
    $active=docker ps --filter "name=^/$name$" --format '{{.Names}}'
    if ($Action -eq 'Start') {
        if ((docker inspect --format '{{.State.Health.Status}}' day100-phone-backend-1) -ne 'healthy') {
            throw 'Start the day100-phone stack before sharing.'
        }
        if (-not $active) {
            if ($exists) {
                docker start $name
            } else {
                if (-not (docker network ls --filter "name=^$link$" --format '{{.Name}}')) {
                    docker network create $link
                    if ($LASTEXITCODE) {throw 'Cannot create the private tunnel link'}
                }
                docker run -d --name $name --network $link --cap-drop=ALL --security-opt=no-new-privileges --read-only --log-driver local --log-opt max-size=2m --log-opt max-file=2 $image tunnel --no-autoupdate --protocol http2 --url http://day100-public-edge:8080
            }
            if ($LASTEXITCODE) {throw 'Cannot start the public tunnel'}
        }
    } elseif (-not $active) {
        Write-Output 'Public endpoint is stopped.'
        return
    }
    $since=docker inspect --format '{{.State.StartedAt}}' $name
    $endpoint=$null
    for ($i=0; $i -lt 35; $i++) {
        $savedError=$ErrorActionPreference
        try {
            $ErrorActionPreference='Continue'
            $lines=docker logs --since $since $name 2>&1 | Out-String
        } finally { $ErrorActionPreference=$savedError }
        if ($lines -match 'https://([a-z0-9-]+\.trycloudflare\.com)\s') {
            $env:PUBLIC_HOST=$Matches[1]
            $endpoint="https://$env:PUBLIC_HOST"
            break
        }
        if ($Action -eq 'Status') { break }
        Start-Sleep -Seconds 2
    }
    if (-not $endpoint) {throw 'No current Quick Tunnel URL. Check tunnel connectivity.'}
    if ($Action -eq 'Start') {
        docker @stack up -d --wait --wait-timeout 90
        if ($LASTEXITCODE) {throw 'Check the public gateway stack'}
    }
    $entry="$endpoint/?entry=iphone"
    $ok=$false
    for ($i=0; $i -lt 5; $i++) {
        try {
            $page=Invoke-WebRequest -Uri $entry -TimeoutSec 15 -UseBasicParsing
            if ($page.StatusCode -eq 200 -and $page.Content -match '<title>Day100') { $ok=$true; break }
        } catch { Write-Verbose 'Waiting for the HTTPS endpoint' }
        Start-Sleep -Seconds 3
    }
    if (-not $ok) {throw 'The public app is not reachable yet. Try Status again.'}
    Write-Output $entry
    if ($Action -eq 'Start') {
        $dest=New-Item -Type Directory -Force -Path '.local/public-entry'
        $entry | Set-Content -LiteralPath (Join-Path $dest.FullName 'url.txt') -Encoding ascii
        uv run --no-project --python 3.12 --with segno==1.6.6 python -c "import sys,segno;segno.make_qr(sys.argv[1],error='q').save(sys.argv[2],scale=9,border=4,dark='#103C34',light='#FFFFFF')" $entry (Join-Path $dest.FullName 'iphone.png')
        if ($LASTEXITCODE) {throw 'App is running but QR generation failed'}
        Write-Output 'Public QR: .local/public-entry/iphone.png'
    }
} finally {
    $env:PUBLIC_HOST=$before
    Pop-Location
}
