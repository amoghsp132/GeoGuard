@echo off
setlocal
set "HERE=%~dp0"
echo GeoGuard beacon agent - press Ctrl+C or close this window to stop (beacons turn off).
if exist "%HERE%..\venv\Scripts\python.exe" (
  "%HERE%..\venv\Scripts\python.exe" "%HERE%geoguard_beacon_agent.py" %*
) else (
  py -3 "%HERE%geoguard_beacon_agent.py" %*
)
endlocal
