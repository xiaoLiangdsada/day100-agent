param(
    [ValidateSet('start','stop')][string]$Action = 'start',
    [string]$Address,
    [switch]$BuildApk,
    [switch]$SeedDemo
)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    $project = @('compose','--project-name','day100-phone','--env-file','.local/phone/.env',
        '-f','docker-compose.yml','-f','deploy/mobile/compose.yml')
    if ($Action -eq 'stop') {
        if (Test-Path -LiteralPath '.local/phone/.env') {
            docker @project down
            if ($LASTEXITCODE) {throw 'Cannot stop demo'}
        }
        return
    }
    if (-not $Address) {
        $choices = @(Get-NetIPConfiguration | Where-Object {
            $_.NetAdapter.Status -eq 'Up' -and $_.IPv4DefaultGateway -and $_.IPv4Address
        } | ForEach-Object { $_.IPv4Address.IPAddress })
        if ($choices.Count -ne 1) {throw 'Specify the Wi-Fi IPv4 address with -Address'}
        $Address = $choices[0]
    }
    $options = @($Address)
    if ($SeedDemo) { $options += '--seed-demo' }
    uv run --python 3.12 scripts/phone_config.py @options
    if ($LASTEXITCODE) {throw 'Cannot configure phone demo'}
    if ($BuildApk) {
        uv run --no-project --python 3.12 scripts/build_android.py --demo --server "http://${Address}:8101"
        if ($LASTEXITCODE) {throw 'Cannot build Android demo'}
    }
    docker @project up -d --build --wait --wait-timeout 180 backend celery-worker celery-beat frontend
    if ($LASTEXITCODE) {throw 'Cannot start demo services'}
    if ($SeedDemo) {
        $previousPassword = $env:DEMO_PASSWORD
        try {
            $env:DEMO_PASSWORD = (Get-Content -LiteralPath '.local/phone/login.txt')[1]
            docker @project exec -T -e DEMO_PASSWORD backend python -m app.seed
            if ($LASTEXITCODE) {throw 'Cannot initialize demo data'}
            docker @project exec -T backend python -m app.seed_training
            if ($LASTEXITCODE) {throw 'Cannot initialize training demo'}
        } finally {
            $env:DEMO_PASSWORD = $previousPassword
        }
    }
    uv run --no-project --python 3.12 scripts/init_console.py --phone
    if ($LASTEXITCODE) {throw 'Cannot initialize local staff'}
    docker @project up -d --force-recreate --no-deps --wait nginx
    if ($LASTEXITCODE) {throw 'Cannot open demo on the selected Wi-Fi interface'}
    Write-Output "iPhone web app: http://${Address}:8101/?entry=iphone (no shutdown timer)"
    Write-Output 'iPhone web QR: .local/phone/iphone.png'
    if (Test-Path -LiteralPath '.local/phone/ai/login.txt') {
        Write-Output 'Real-model demo login: .local/phone/ai/login.txt'
    }
    if ($SeedDemo) { Write-Output 'Mock demo login: .local/phone/login.txt' }
    Write-Output 'To stop manually: .\scripts\phone_demo.ps1 -Action stop'
} finally {
    Pop-Location
}
