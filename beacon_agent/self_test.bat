@echo off
rem Runs the beacon radio self-test and saves the result to beacon_selftest.txt
cd /d "%~dp0"
call run_agent.bat --self-test > "%~dp0beacon_selftest.txt" 2>&1
type "%~dp0beacon_selftest.txt"
echo.
echo Result saved to beacon_agent\beacon_selftest.txt
timeout /t 15
