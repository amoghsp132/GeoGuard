@echo off
pushd "%~dp0frontend" || exit /b 1
echo Starting React Vite Frontend (Port 5173)...
npm run dev -- --host 127.0.0.1
popd
