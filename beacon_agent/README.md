# GeoGuard beacon agent

Small program for a **Windows computer placed near a restricted zone** (gate
laptop, mini PC, security desk PC). While an alert with the **Wi-Fi** or **BLE**
channel is active, it turns that computer's own radios into a one-to-many
warning beacon:

| Radio | What nearby people see | Needs on their phone |
|---|---|---|
| Wi-Fi (Mobile Hotspot) | The alert text as a Wi-Fi network name, e.g. `NO ENTRY - Campus Restricted Area`, in the Wi-Fi list | Nothing: no app, no connection, no GPS |
| Bluetooth LE | A beacon with a compact alert payload | A receiver app or BLE scanner (e.g. nRF Connect) |

The agent only uses the Python standard library. It talks to the server over
HTTPS (or HTTP on a LAN) with its own key; it never needs an admin account.

## Set up

1. In GeoGuard, sign in as an admin, open **Bystander Alerts -> Beacon agents ->
   Add agent**, choose the zones it covers and copy the key (shown once).
   Or on the server: `python manage.py create_beacon_node --name "Gate laptop" --server-url https://your-server --write-config agent_config.json`
2. Copy this `beacon_agent` folder to the beacon computer, then copy
   `agent_config.example.json` to `agent_config.json` and paste the server URL and key.
3. Check the radios: `run_agent.bat --self-test`
4. Start it: `run_agent.bat` (keep the window open, or run it at log-on with Task Scheduler).

## Requirements and limits

- Windows 10 (1607+) or 11 with **Windows PowerShell 5.1** (built in).
- Wi-Fi beacon: Windows Mobile Hotspot must work on this PC. Windows only starts
  a hotspot when the PC has a network connection it could share (Wi-Fi,
  Ethernet or a tethered phone). Most Wi-Fi cards can stay connected and host
  the hotspot at the same time. The previous hotspot name/password are saved in
  `state/hotspot_backup.json` and restored when the alert ends or the agent exits.
- The Wi-Fi name is limited to 32 characters (ASCII). It appears in the list of
  networks; phones do **not** pop up a notification for it.
- Range is that of a laptop radio: typically tens of metres indoors and up to
  roughly 100 m outdoors with line of sight.
- BLE: Bluetooth must be on. Phones do not show arbitrary BLE beacons by
  themselves; use a scanner app to verify, or build a receiver app that parses the
  payload described in `docs/BYSTANDER_ALERTS.md`.
- Both radios operate in licence-exempt bands at normal device power; the agent
  does not change transmit power.

## Testing without hardware

`run_agent.bat --simulate` fakes both radios and logs what it would do, so you
can test the whole flow (dashboard -> server -> agent) on any OS:
`python geoguard_beacon_agent.py --simulate`.
