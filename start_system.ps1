# Prefer start_system.bat (it also seeds test data and starts the beacon agent).
Write-Host "Launching GeoGuard..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "$PSScriptRoot\run_backend.ps1"
Start-Sleep -Seconds 3
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "$PSScriptRoot\run_frontend.ps1"
Write-Host "Dashboard:   http://localhost:5173" -ForegroundColor Yellow
Write-Host "Alert page:  http://localhost:8000/alert/" -ForegroundColor Yellow
Write-Host "Backend API: http://localhost:8000/api/" -ForegroundColor Yellow
