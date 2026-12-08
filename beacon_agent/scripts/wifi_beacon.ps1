<#
  GeoGuard Wi-Fi beacon: uses Windows Mobile Hotspot so that the alert text
  becomes a Wi-Fi network name (SSID) visible to every phone nearby.

  Windows PowerShell 5.1 only (needs Windows Runtime projection).
  Actions:
    probe  - report whether Mobile Hotspot can be used
    start  - back up the current hotspot settings once, set SSID (+ optional
             password) and (re)start the hotspot
    stop   - stop the hotspot and restore the backed-up settings
  -ConfigB64 is base64(UTF-8 JSON): {"ssid":..., "passphrase":..., "backupPath":...}
  Output: one JSON object on stdout.
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet('probe', 'start', 'stop')][string]$Action,
    [string]$ConfigB64 = ''
)

$ErrorActionPreference = 'Stop'

function Write-Result($obj) {
    [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress -Depth 4))
    [Console]::Out.Flush()
}

try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $null = [Windows.Networking.Connectivity.NetworkInformation, Windows.Networking.Connectivity, ContentType = WindowsRuntime]
    $null = [Windows.Networking.Connectivity.ConnectionProfile, Windows.Networking.Connectivity, ContentType = WindowsRuntime]
    $null = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime]
    $null = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringAccessPointConfiguration, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime]
    $null = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult, Windows.Networking.NetworkOperators, ContentType = WindowsRuntime]
} catch {
    Write-Result @{ ok = $false; available = $false; detail = "Windows Runtime networking APIs are unavailable: $($_.Exception.Message)" }
    exit 0
}

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    })[0]
$asTaskAction = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction'
    })[0]

function Wait-Operation($operation, [Type]$resultType) {
    $task = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($operation))
    if (-not $task.Wait(30000)) { throw 'Timed out waiting for Windows.' }
    return $task.Result
}

function Wait-Action($operation) {
    $task = $asTaskAction.Invoke($null, @($operation))
    if (-not $task.Wait(30000)) { throw 'Timed out waiting for Windows.' }
}

$resultType = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult]

function Get-TetheringManager {
    # Mobile Hotspot must be attached to a network connection it could share.
    $candidates = New-Object System.Collections.ArrayList
    $internet = [Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile()
    if ($null -ne $internet) { [void]$candidates.Add($internet) }
    foreach ($p in [Windows.Networking.Connectivity.NetworkInformation]::GetConnectionProfiles()) {
        if ($null -ne $p) { [void]$candidates.Add($p) }
    }
    $lastReason = 'No network connection found.'
    foreach ($p in $candidates) {
        try {
            $capability = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager]::GetTetheringCapabilityFromConnectionProfile($p)
            if ($capability.ToString() -ne 'Enabled') { $lastReason = "Hotspot capability: $capability"; continue }
            $m = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager]::CreateFromConnectionProfile($p)
            # E_FAIL here usually means Mobile Hotspot was never set up on this PC or the profile cannot host it.
            try { $null = $m.GetCurrentAccessPointConfiguration() } catch {
                $lastReason = "Mobile Hotspot is not set up for '$($p.ProfileName)'. Turn it on once by hand in Settings."
                continue
            }
            return @{ manager = $m; reason = '' }
        } catch {
            $lastReason = $_.Exception.Message
        }
    }
    return @{ manager = $null; reason = $lastReason }
}

function Read-Config {
    if (-not $ConfigB64) { return @{} }
    $json = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($ConfigB64))
    return ($json | ConvertFrom-Json)
}

function Stop-Hotspot($manager) {
    if ($manager.TetheringOperationalState.ToString() -ne 'Off') {
        $null = Wait-Operation ($manager.StopTetheringAsync()) $resultType
        Start-Sleep -Milliseconds 800
    }
}

try {
    $found = Get-TetheringManager
    $manager = $found.manager
    $noHotspot = 'Windows Mobile Hotspot cannot start: ' + $found.reason + ' Connect this computer to a network (Wi-Fi, Ethernet or a phone) and check Settings > Network & internet > Mobile hotspot.'

    switch ($Action) {
        'probe' {
            if ($null -eq $manager) {
                Write-Result @{ ok = $true; available = $false; detail = $noHotspot }
            } else {
                $current = $manager.GetCurrentAccessPointConfiguration()
                Write-Result @{
                    ok = $true; available = $true
                    detail = 'Mobile Hotspot available'
                    state = $manager.TetheringOperationalState.ToString()
                    ssid = $current.Ssid
                    clients = $manager.ClientCount
                }
            }
        }
        'start' {
            if ($null -eq $manager) { Write-Result @{ ok = $false; detail = $noHotspot }; break }
            $cfg = Read-Config
            if (-not $cfg.ssid) { Write-Result @{ ok = $false; detail = 'No SSID given.' }; break }
            $current = $manager.GetCurrentAccessPointConfiguration()
            if ($cfg.backupPath -and -not (Test-Path -LiteralPath $cfg.backupPath)) {
                $backup = @{
                    ssid = $current.Ssid
                    passphrase = $current.Passphrase
                    wasOn = ($manager.TetheringOperationalState.ToString() -eq 'On')
                }
                ($backup | ConvertTo-Json -Compress) | Set-Content -LiteralPath $cfg.backupPath -Encoding UTF8
            }
            Stop-Hotspot $manager
            $current.Ssid = [string]$cfg.ssid
            if ($cfg.passphrase) { $current.Passphrase = [string]$cfg.passphrase }
            Wait-Action ($manager.ConfigureAccessPointAsync($current))
            $result = Wait-Operation ($manager.StartTetheringAsync()) $resultType
            if ($result.Status.ToString() -ne 'Success') {
                Write-Result @{ ok = $false; detail = "Windows could not start the hotspot: $($result.Status) $($result.AdditionalErrorMessage)" }
            } else {
                Write-Result @{ ok = $true; state = 'on'; ssid = $current.Ssid; detail = 'Hotspot is broadcasting the alert name.' }
            }
        }
        'stop' {
            $cfg = Read-Config
            if ($null -eq $manager) { Write-Result @{ ok = $false; detail = $noHotspot }; break }
            Stop-Hotspot $manager
            $restored = $false
            if ($cfg.backupPath -and (Test-Path -LiteralPath $cfg.backupPath)) {
                $backup = Get-Content -LiteralPath $cfg.backupPath -Raw | ConvertFrom-Json
                $current = $manager.GetCurrentAccessPointConfiguration()
                if ($backup.ssid) { $current.Ssid = [string]$backup.ssid }
                if ($backup.passphrase) { $current.Passphrase = [string]$backup.passphrase }
                Wait-Action ($manager.ConfigureAccessPointAsync($current))
                if ($backup.wasOn) { $null = Wait-Operation ($manager.StartTetheringAsync()) $resultType }
                Remove-Item -LiteralPath $cfg.backupPath -Force
                $restored = $true
            }
            Write-Result @{ ok = $true; state = 'off'; restored = $restored; detail = 'Hotspot alert stopped.' }
        }
    }
} catch {
    Write-Result @{ ok = $false; available = $false; detail = $_.Exception.Message }
}
