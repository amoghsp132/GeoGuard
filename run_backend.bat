@echo off
setlocal
rem Usage: run_backend.bat        (this computer only)
rem        run_backend.bat lan    (also phones on the same Wi-Fi / hotspot)
pushd "%~dp0backend" || exit /b 1
set "BIND=127.0.0.1"
if /I "%~1"=="lan" set "BIND=0.0.0.0"
if /I "%~1"=="lan" set "GEOGUARD_LAN_MODE=1"
rem Demo/development mode, whatever .env says (.env is for run_production.bat)
set "GEOGUARD_ENV=development"
set "DJANGO_ALLOWED_HOSTS=*"
set "GEOGUARD_BEHIND_HTTPS_PROXY=false"
set "GEOGUARD_ENABLE_DEMO_SEED=true"

echo Applying database migrations...
..\venv\Scripts\python.exe manage.py migrate --noinput
if errorlevel 1 (
  echo ERROR: Database migrations failed.
  popd
  exit /b 1
)

if /I "%~1"=="lan" (
  echo.
  echo LAN mode: phones on this network can open  http://YOUR-PC-IP:8000/alert/
  echo On the Windows Mobile Hotspot the PC is usually  http://192.168.137.1:8000/alert/
  echo If Windows Firewall asks, allow access. To allow hotspot clients as well,
  echo run this once in an administrator Command Prompt:
  echo   netsh advfirewall firewall add rule name="GeoGuard 8000" dir=in action=allow protocol=TCP localport=8000
  echo.
)
echo Starting GeoGuard server on %BIND%:8000 ...
..\venv\Scripts\daphne.exe -b %BIND% -p 8000 core_backend.asgi:application
popd
