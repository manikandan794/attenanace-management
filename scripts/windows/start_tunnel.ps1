param(
    [string]$ConfigPath = ""
)

$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$cloudflared = Join-Path $repoRoot "cloudflared.exe"

if (-not (Test-Path $cloudflared)) {
    Write-Error "cloudflared.exe not found at $cloudflared"
}

try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:8001/health" -TimeoutSec 3
    if ($health.status -ne "ok") {
        Write-Error "Local backend health check did not return status=ok."
    }
} catch {
    Write-Error "Local backend is not reachable on http://127.0.0.1:8001. Run start_backend.ps1 first."
}

$running = Get-Process -Name "cloudflared" -ErrorAction SilentlyContinue
if ($running) {
    Write-Warning "cloudflared is already running (PID: $($running.Id -join ', ')). Stop existing tunnel before starting another."
    exit 1
}

if ($ConfigPath) {
    if (-not (Test-Path $ConfigPath)) {
        Write-Error "Tunnel config not found at $ConfigPath"
    }
    Write-Host "Starting named Cloudflare Tunnel using $ConfigPath ..."
    & $cloudflared tunnel --config $ConfigPath run
} else {
    Write-Host "Starting free Cloudflare Quick Tunnel -> http://127.0.0.1:8001"
    Write-Host "Note: Quick Tunnel URLs are temporary and change if restarted."
    & $cloudflared tunnel --url http://127.0.0.1:8001
}
