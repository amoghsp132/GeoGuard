@echo off
setlocal
rem Runs the 23 end-to-end test cases on a separate test server (port 8765) with a throwaway database.
rem Your normal GeoGuard data is not touched.
set "ROOT=%~dp0.."
set "PY=%ROOT%\venv\Scripts\python.exe"
if not exist "%PY%" (echo Run setup_windows.bat first. & pause & exit /b 1)
"%PY%" -c "import websockets" >nul 2>nul || "%PY%" -m pip install websockets
set "GEOGUARD_SQLITE_PATH=%TEMP%\geoguard_e2e_test.sqlite3"
set "GEOGUARD_SMS_PROVIDER=console"
set "GEOGUARD_OSRM_TIMEOUT_SECONDS=2"
if exist "%GEOGUARD_SQLITE_PATH%" del /q "%GEOGUARD_SQLITE_PATH%"
pushd "%ROOT%\backend"
"%PY%" manage.py migrate --noinput >nul
start "GeoGuard E2E test server (close when done)" cmd /c ""%ROOT%\venv\Scripts\daphne.exe" -b 127.0.0.1 -p 8765 core_backend.asgi:application"
popd
echo Waiting for the test server...
timeout /t 6 /nobreak >nul
set "GEOGUARD_URL=http://127.0.0.1:8765"
"%PY%" "%~dp0e2e_test.py"
echo.
echo Results saved to testing\results\e2e_results.json
echo Close the "GeoGuard E2E test server" window to stop the test server.
pause
