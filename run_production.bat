@echo off
setlocal
rem Runs GeoGuard as a production server on this Windows PC.
rem Needs: setup_windows.bat done, and a .env file (copy .env.example).
rem Put an HTTPS reverse proxy (e.g. Caddy) in front for internet access.
cd /d "%~dp0"
if not exist ".env" (
  echo ERROR: Create .env from .env.example first ^(GEOGUARD_ENV=production, secret key, domain^).
  exit /b 1
)
if not exist "venv\Scripts\python.exe" (
  echo ERROR: Run setup_windows.bat first.
  exit /b 1
)

rem Production needs whitenoise (serves the dashboard) and pywebpush (Web Push).
"venv\Scripts\python.exe" -c "import whitenoise, pywebpush" >nul 2>nul
if errorlevel 1 (
  echo Installing missing backend requirements...
  "venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"
  if errorlevel 1 goto :fail
)

echo Building the dashboard...
pushd frontend
call npm run build
if errorlevel 1 (
  popd
  goto :fail
)
popd

set "PORT=%GEOGUARD_PORT%"
if "%PORT%"=="" set "PORT=8000"
set "BIND=%GEOGUARD_BIND%"
if "%BIND%"=="" set "BIND=127.0.0.1"

pushd backend
"..\venv\Scripts\python.exe" manage.py migrate --noinput || goto :failpop
"..\venv\Scripts\python.exe" manage.py collectstatic --noinput || goto :failpop
if not exist "vapid_keys.json" "..\venv\Scripts\python.exe" manage.py generate_vapid_keys
"..\venv\Scripts\python.exe" manage.py bootstrap_admin --if-missing || goto :failpop
"..\venv\Scripts\python.exe" manage.py seed_access_demo --if-empty
"..\venv\Scripts\python.exe" manage.py check --deploy
echo.
echo GeoGuard is running on http://%BIND%:%PORT%/  (Ctrl+C to stop)
"..\venv\Scripts\daphne.exe" -b %BIND% -p %PORT% --proxy-headers core_backend.asgi:application
popd
exit /b 0

:failpop
popd
:fail
echo ERROR: GeoGuard could not start. See the messages above.
exit /b 1
