@echo off
setlocal
rem GeoGuard one-click launcher (development / demo).
rem   start_system.bat            backend + dashboard
rem   start_system.bat lan        same, and phones on this network/hotspot can open the dashboard
set "ROOT=%~dp0"
pushd "%ROOT%" || exit /b 1

set "MODE="
for %%A in (%*) do (
  if /I "%%~A"=="lan" set "MODE=lan"
)

if not exist "%ROOT%venv\Scripts\python.exe" (
  echo ERROR: Python virtual environment not found. Run setup_windows.bat first.
  popd
  exit /b 1
)
if not exist "%ROOT%frontend\node_modules" (
  echo ERROR: Frontend dependencies are missing. Run setup_windows.bat first.
  popd
  exit /b 1
)

"%ROOT%venv\Scripts\python.exe" -c "import whitenoise" >nul 2>nul
if errorlevel 1 (
  echo Installing new backend requirements...
  "%ROOT%venv\Scripts\python.exe" -m pip install -r "%ROOT%backend\requirements.txt"
  if errorlevel 1 echo WARNING: Could not install all requirements.
)

echo ==============================================================================
echo GeoGuard - role-based geofence access control
echo ==============================================================================

echo Checking application services...
powershell -NoProfile -ExecutionPolicy Bypass -Command "if (Test-NetConnection 127.0.0.1 -Port 8000 -InformationLevel Quiet) { exit 0 } else { exit 1 }"
if errorlevel 1 (
  echo Starting backend...
  start "GeoGuard Backend" cmd /k ""%ROOT%run_backend.bat" %MODE%"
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
powershell -NoProfile -ExecutionPolicy Bypass -Command "$deadline = (Get-Date).AddSeconds(90); do { try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health/' -TimeoutSec 3; if ($r.status -eq 'ok') { exit 0 } } catch { Start-Sleep -Seconds 2 } } while ((Get-Date) -lt $deadline); exit 1"
if errorlevel 1 (
  echo ERROR: Backend did not become ready, or an outdated backend is running on port 8000.
  echo Close the old GeoGuard Backend window and run this launcher again.
  popd
  exit /b 1
)

echo Creating or updating test accounts and campus geofence...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$result = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/seed-demo-data/' -TimeoutSec 20; Write-Host $result.message; Write-Host ('Test accounts: ' + ($result.accounts -join ', ') + '  (passwords are in cred.txt)')"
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

echo Opening GeoGuard. Log in with an Admin or Security account from cred.txt;
echo the campus-boundary simulation starts automatically after login.
start "" "http://localhost:5173/?demo=1"
echo Press any key to close this launcher. The server windows keep running.
pause > nul
popd
