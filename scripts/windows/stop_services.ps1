$ErrorActionPreference = "Continue"

$repoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$pidFile = Join-Path $repoRoot "backend\storage\backend.pid"

$cf = Get-Process -Name "cloudflared" -ErrorAction SilentlyContinue
if ($cf) {
    Write-Host "Stopping Cloudflare Tunnel processes..."
    $cf | Stop-Process -Force -ErrorAction SilentlyContinue
}

$pidsToStop = @()
if (Test-Path $pidFile) {
    $savedPid = (Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($savedPid -match '^\d+$') { $pidsToStop += [int]$savedPid }
}
$listeners = Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue
foreach ($l in $listeners) {
    if ($l.OwningProcess -and ($pidsToStop -notcontains $l.OwningProcess)) {
        $pidsToStop += $l.OwningProcess
    }
}

foreach ($procId in $pidsToStop) {
    try {
        Stop-Process -Id $procId -Force -ErrorAction Stop
        Write-Host "Stopped backend process PID $procId"
    } catch {
        Write-Host "Process PID $procId already exited."
    }
}

if (Test-Path $pidFile) {
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

Write-Host "Services stopped."
