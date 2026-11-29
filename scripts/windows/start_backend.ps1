$ErrorActionPreference = "Stop"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$backendDir = Join-Path $repoRoot "backend"
$pythonExe = Join-Path $backendDir "venv\Scripts\python.exe"
$envFile = Join-Path $backendDir ".env"
$pidFile = Join-Path $backendDir "storage\backend.pid"

if (-not (Test-Path $pythonExe)) {
    Write-Error "Python virtual environment not found at $pythonExe"
}
if (-not (Test-Path $envFile)) {
    Write-Error "Missing $envFile. Configure backend/.env before starting production server."
}

$existing = Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($existing) {
    Write-Host "Backend is already listening on port 8001 (PID $($existing.OwningProcess))."
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8001/health" -TimeoutSec 3
        Write-Host "Health check:" ($health | ConvertTo-Json -Compress)
    } catch {
        Write-Warning "Port 8001 is occupied but /health did not respond cleanly."
    }
    exit 0
}

Push-Location $backendDir
try {
    Write-Host "Applying pending database migrations cleanly..."
    & $pythonExe -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Database migration check failed."
    }

    Write-Host "Starting single-worker FastAPI backend on http://127.0.0.1:8001 (auto-reload disabled)..."
    $proc = Start-Process -FilePath $pythonExe `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8001", "--workers", "1" `
        -WorkingDirectory $backendDir `
        -WindowStyle Minimized `
        -PassThru

    Set-Content -Path $pidFile -Value $proc.Id -Encoding ASCII

    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $res = Invoke-RestMethod -Uri "http://127.0.0.1:8001/health" -TimeoutSec 2
            if ($res.status -eq "ok") {
                $ready = $true
                break
            }
        } catch {}
    }

    if ($ready) {
        Write-Host "FastAPI backend is healthy on http://127.0.0.1:8001 (PID $($proc.Id))."
    } else {
        Write-Warning "Backend started (PID $($proc.Id)) but /health did not respond within 15s."
    }
} finally {
    Pop-Location
}
