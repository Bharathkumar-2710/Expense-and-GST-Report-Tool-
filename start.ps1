Write-Host "=============================================" -ForegroundColor Cyan
Write-Host " VyaparPulse - Smart Expense & GST Studio" -ForegroundColor Cyan
Write-Host "=============================================" -ForegroundColor Cyan

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $py = "python"
}

$backendReady = $false
try {
    $h = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 2
    if ($h.status -eq "ok") {
        $backendReady = $true
        Write-Host "`n[1/2] Backend already running on http://127.0.0.1:8000" -ForegroundColor Green
    }
} catch {}

if (-not $backendReady) {
    Write-Host "`n[1/2] Starting FastAPI + ML Backend on http://127.0.0.1:8000 ..." -ForegroundColor Green
    Start-Process -FilePath $py -ArgumentList "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $root | Out-Null

    Write-Host "Waiting for Backend API & ML models to finish loading..." -ForegroundColor Yellow
    for ($i = 0; $i -lt 45; $i++) {
        Start-Sleep -Seconds 1
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 2
            if ($health.status -eq "ok") {
                $backendReady = $true
                Write-Host "Backend API is READY!" -ForegroundColor Green
                break
            }
        } catch {}
    }
}

$frontendReady = $false
try {
    $fe = Invoke-WebRequest -Uri "http://localhost:5173" -TimeoutSec 2 -UseBasicParsing
    if ($fe.StatusCode -eq 200) { $frontendReady = $true }
} catch {}

if (-not $frontendReady) {
    Write-Host "[2/2] Starting React Frontend on http://localhost:5173 ..." -ForegroundColor Green
    Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory (Join-Path $root "frontend") | Out-Null
    Start-Sleep -Seconds 3
} else {
    Write-Host "[2/2] Frontend already running on http://localhost:5173" -ForegroundColor Green
}

Write-Host "`nOpen App: http://localhost:5173 (or http://127.0.0.1:8000)" -ForegroundColor Cyan
Write-Host "API Docs: http://127.0.0.1:8000/docs" -ForegroundColor Cyan
Write-Host "Demo Owner Login:      owner@sharmatech.in / Demo@1234" -ForegroundColor White
Write-Host "Demo Accountant Login: ca@sharmatech.in    / Demo@1234`n" -ForegroundColor White

Start-Process "http://localhost:5173"
