@echo off
pushd "%~dp0backend" || exit /b 1
echo Applying database migrations...
..\venv\Scripts\python.exe manage.py migrate --noinput
if errorlevel 1 (
  echo ERROR: Database migrations failed.
  popd
  exit /b 1
)
echo Starting Django Daphne ASGI Server (Port 8000)...
..\venv\Scripts\daphne.exe -b 127.0.0.1 -p 8000 core_backend.asgi:application
popd
