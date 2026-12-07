@echo off
setlocal
rem One-time setup on a Windows PC: Python packages + dashboard packages.
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"

if not exist "venv\Scripts\python.exe" (
  echo Creating Python virtual environment...
  %PY% -m venv venv
  if errorlevel 1 goto :fail
)
echo Installing backend requirements...
"venv\Scripts\python.exe" -m pip install --upgrade pip
"venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
if errorlevel 1 goto :fail

echo Installing dashboard packages...
pushd frontend
call npm ci
if errorlevel 1 (
  popd
  goto :fail
)
popd
echo.
echo Setup complete. Development: start_system.bat    Production: see docs\DEPLOYMENT.md
exit /b 0

:fail
echo.
echo Setup failed. Python 3.12+ and Node.js 20+ must be installed.
exit /b 1
