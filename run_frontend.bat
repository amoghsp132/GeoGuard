@echo off
pushd "%~dp0frontend" || exit /b 1
echo Starting GeoGuard dashboard (Vite dev server, port 5173)...
npm run dev -- --host 127.0.0.1
popd
