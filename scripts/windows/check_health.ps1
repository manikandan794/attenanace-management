$ErrorActionPreference = "Continue"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$dbPath = Join-Path $repoRoot "backend\storage\hostel.db"

Write-Host "=== Hostel Backend & Tunnel Status ==="
$listener = Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) {
    Write-Host "Port 8001 listener: ACTIVE (PID $($listener.OwningProcess))"
} else {
    Write-Host "Port 8001 listener: STOPPED"
}

try {
    $h = Invoke-RestMethod -Uri "http://127.0.0.1:8001/health" -TimeoutSec 2
    $r = Invoke-RestMethod -Uri "http://127.0.0.1:8001/ready" -TimeoutSec 2
    Write-Host "Health endpoint:   " ($h | ConvertTo-Json -Compress)
    Write-Host "Readiness endpoint:" ($r | ConvertTo-Json -Compress)
} catch {
    Write-Host "Backend HTTP check: UNREACHABLE"
}

$cf = Get-Process -Name "cloudflared" -ErrorAction SilentlyContinue
if ($cf) {
    Write-Host "Cloudflare Tunnel:  RUNNING (PID: $($cf.Id -join ', '))"
} else {
    Write-Host "Cloudflare Tunnel:  STOPPED"
}

if (Test-Path $dbPath) {
    $dbInfo = Get-Item $dbPath
    Write-Host ("Database file:      {0} ({1:N2} MB)" -f $dbInfo.FullName, ($dbInfo.Length / 1MB))
} else {
    Write-Warning "Database file missing at $dbPath"
}
