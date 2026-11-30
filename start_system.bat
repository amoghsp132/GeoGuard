@echo off
setlocal
set "ROOT=%~dp0"
pushd "%ROOT%" || exit /b 1

if not exist "%ROOT%venv\Scripts\daphne.exe" (
  echo ERROR: Backend virtual environment not found at "%ROOT%venv".
  echo Create it and install the backend requirements before launching GeoGuard.
  popd
  exit /b 1
)
if not exist "%ROOT%frontend\node_modules" (
  echo ERROR: Frontend dependencies are missing.
  echo Run "npm install" in the frontend folder before launching GeoGuard.
  popd
  exit /b 1
)

echo ==============================================================================
echo GeoGuard - Campus Geofence Demo
echo ==============================================================================

echo Checking application services...
powershell -NoProfile -ExecutionPolicy Bypass -Command "if (Test-NetConnection 127.0.0.1 -Port 8000 -InformationLevel Quiet) { exit 0 } else { exit 1 }"
if errorlevel 1 (
  echo Starting backend...
  start "GeoGuard Backend" cmd /k ""%ROOT%run_backend.bat""
) else (
  echo Backend is already running.
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "if (Test-NetConnection 127.0.0.1 -Port 5173 -InformationLevel Quiet) { exit 0 } else { exit 1 }"
if errorlevel 1 (
  echo Starting frontend...
  start "GeoGuard Frontend" cmd /k ""%ROOT%run_frontend.bat""
) else (
  echo Frontend is already running.
)

echo Waiting for the backend API...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$deadline = (Get-Date).AddSeconds(90); do { try { $response = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/api/simulation/routes/' -TimeoutSec 3; if ($response.StatusCode -eq 200) { exit 0 } } catch { Start-Sleep -Seconds 2 } } while ((Get-Date) -lt $deadline); exit 1"
if errorlevel 1 (
  echo ERROR: Backend did not become ready. Check the GeoGuard Backend window.
  popd
  exit /b 1
)

echo Verifying the GPS location endpoint...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { Invoke-WebRequest -UseBasicParsing -Method Post -Uri 'http://127.0.0.1:8000/api/vehicles/location/' -ContentType 'application/json' -Body '{}' -TimeoutSec 5 | Out-Null; exit 1 } catch { if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 400) { exit 0 } else { exit 1 } }"
if errorlevel 1 (
  echo ERROR: Backend on port 8000 is outdated or is not GeoGuard.
  echo Stop that backend window and run this launcher again.
  popd
  exit /b 1
)

echo Creating or updating demo accounts and campus geofence...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/seed-demo-data/' -TimeoutSec 20; Write-Host $result.message; Write-Host 'Demo accounts:'; $result.accounts | ForEach-Object { Write-Host ('  ' + $_) }"
if errorlevel 1 (
  echo ERROR: Demo data could not be initialized. Check the GeoGuard Backend window.
  popd
  exit /b 1
)

echo Waiting for the frontend...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$deadline = (Get-Date).AddSeconds(90); do { try { $response = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:5173/' -TimeoutSec 3; if ($response.StatusCode -eq 200) { exit 0 } } catch { Start-Sleep -Seconds 2 } } while ((Get-Date) -lt $deadline); exit 1"
if errorlevel 1 (
  echo ERROR: Frontend did not become ready. Check the GeoGuard Frontend window.
  popd
  exit /b 1
)

echo Opening the admin dashboard and starting the campus-boundary demo...
start "" "http://localhost:5173/?demo=1"
echo The security dashboard will receive live warnings and the campus-boundary alert.
echo Press any key to close this launcher. The server windows will keep running.
pause > nul
popd
