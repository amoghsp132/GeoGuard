<#
  GeoGuard BLE beacon: advertises a Bluetooth LE manufacturer-data section
  while this script runs. The agent starts it and stops it by ending the
  process (Windows stops the advertisement with the process).

  Windows PowerShell 5.1 only.
  Actions:
    probe      - report whether a Bluetooth LE adapter is available and on
    advertise  - advertise -CompanyId / -PayloadHex until terminated
  Output: JSON lines on stdout ({"status": "Started", ...}).
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet('probe', 'advertise')][string]$Action,
    [int]$CompanyId = 65535,
    [string]$PayloadHex = ''
)

$ErrorActionPreference = 'Stop'

function Write-Result($obj) {
    [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress -Depth 4))
    [Console]::Out.Flush()
}

try {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $null = [Windows.Devices.Bluetooth.BluetoothAdapter, Windows.Devices.Bluetooth, ContentType = WindowsRuntime]
    $null = [Windows.Devices.Bluetooth.Advertisement.BluetoothLEAdvertisementPublisher, Windows.Devices.Bluetooth.Advertisement, ContentType = WindowsRuntime]
    $null = [Windows.Devices.Bluetooth.Advertisement.BluetoothLEManufacturerData, Windows.Devices.Bluetooth.Advertisement, ContentType = WindowsRuntime]
    $null = [Windows.Devices.Radios.Radio, Windows.Devices.Radios, ContentType = WindowsRuntime]
    $null = [Windows.Storage.Streams.DataWriter, Windows.Storage.Streams, ContentType = WindowsRuntime]
} catch {
    Write-Result @{ ok = $false; available = $false; detail = "Bluetooth APIs are unavailable: $($_.Exception.Message)" }
    exit 0
}

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    })[0]

function Wait-Operation($operation, [Type]$resultType) {
    $task = $asTaskGeneric.MakeGenericMethod($resultType).Invoke($null, @($operation))
    if (-not $task.Wait(15000)) { throw 'Timed out waiting for Windows.' }
    return $task.Result
}

function Test-Adapter {
    $adapter = Wait-Operation ([Windows.Devices.Bluetooth.BluetoothAdapter]::GetDefaultAsync()) ([Windows.Devices.Bluetooth.BluetoothAdapter])
    if ($null -eq $adapter) { return @{ available = $false; detail = 'No Bluetooth adapter found.' } }
    if (-not $adapter.IsLowEnergySupported) { return @{ available = $false; detail = 'The Bluetooth adapter does not support Bluetooth Low Energy.' } }
    $radio = Wait-Operation ($adapter.GetRadioAsync()) ([Windows.Devices.Radios.Radio])
    if ($null -ne $radio -and $radio.State.ToString() -ne 'On') {
        return @{ available = $false; detail = 'Bluetooth is turned off. Turn it on in Windows settings.' }
    }
    return @{ available = $true; detail = 'Bluetooth LE advertising available'; peripheral_supported = [bool]$adapter.IsPeripheralRoleSupported }
}

try {
    $check = Test-Adapter
    if ($Action -eq 'probe') {
        Write-Result (@{ ok = $true } + $check)
        exit 0
    }
    if (-not $check.available) { Write-Result @{ ok = $false; detail = $check.detail }; exit 2 }
    if ($PayloadHex -notmatch '^([0-9a-fA-F]{2}){1,24}$') { Write-Result @{ ok = $false; detail = 'Invalid payload.' }; exit 2 }
    if ($CompanyId -lt 0 -or $CompanyId -gt 65535) { Write-Result @{ ok = $false; detail = 'Invalid company id.' }; exit 2 }

    $bytes = New-Object byte[] ($PayloadHex.Length / 2)
    for ($i = 0; $i -lt $bytes.Length; $i++) { $bytes[$i] = [Convert]::ToByte($PayloadHex.Substring($i * 2, 2), 16) }

    $writer = New-Object Windows.Storage.Streams.DataWriter
    $writer.WriteBytes($bytes)
    $manufacturerData = New-Object Windows.Devices.Bluetooth.Advertisement.BluetoothLEManufacturerData
    $manufacturerData.CompanyId = [uint16]$CompanyId
    $manufacturerData.Data = $writer.DetachBuffer()

    $publisher = New-Object Windows.Devices.Bluetooth.Advertisement.BluetoothLEAdvertisementPublisher
    $publisher.Advertisement.ManufacturerData.Add($manufacturerData)
    $publisher.Start()

    $last = ''
    while ($true) {
        $status = $publisher.Status.ToString()
        if ($status -ne $last) {
            Write-Result @{ ok = ($status -ne 'Aborted'); status = $status; detail = "Publisher $status" }
            $last = $status
        }
        if ($status -eq 'Aborted') { exit 3 }
        Start-Sleep -Seconds 1
    }
} catch {
    Write-Result @{ ok = $false; available = $false; detail = $_.Exception.Message }
    exit 2
} finally {
    if ($null -ne $publisher) { try { $publisher.Stop() } catch { } }
}
