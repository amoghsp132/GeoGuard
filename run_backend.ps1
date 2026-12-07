# Run the GeoGuard backend (Daphne). Use -Lan to accept phones on the local network.
param([switch]$Lan)
Set-Location -Path "$PSScriptRoot\backend"
& "$PSScriptRoot\venv\Scripts\python.exe" manage.py migrate --noinput
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$bind = '127.0.0.1'
if ($Lan) { $bind = '0.0.0.0'; $env:GEOGUARD_LAN_MODE = '1' }
& "$PSScriptRoot\venv\Scripts\daphne.exe" -b $bind -p 8000 core_backend.asgi:application
