# Bystander alerts (one-to-many warnings)

GeoGuard can warn **everyone near a restricted zone at once**, including people
who have no account and whose location is unknown. A security officer or admin
starts an alert in **Bystander Alerts**, or the system starts one automatically
when a vehicle breaches a zone.

## Channels

| Channel | Reaches | Needs on the receiving phone | Needs on the property side | Works offline (no internet)? |
|---|---|---|---|---|
| **Live alert page** (`web`) | Every phone/PC with `/alert/` open | A browser tab (no account, no GPS) | Nothing extra | Yes, over the LAN or the beacon hotspot |
| **Push notifications** (`push`) | Phones that tapped *Get alerts* once on `/alert/` | Browser with Web Push; page may be closed | HTTPS + internet (browser push services) | No |
| **SMS** (`sms`) | Registered users who opted in | Any phone | SMS provider (Android phone gateway or Twilio) | Android gateway needs only mobile network |
| **Wi-Fi name beacon** (`wifi`) | Every Wi-Fi phone in radio range | Nothing: the warning appears in the Wi-Fi network list | Beacon agent on a Windows PC with Mobile Hotspot | Yes |
| **BLE beacon** (`ble`) | BLE receiver apps in range | A receiver app (none built in) | Beacon agent on a Windows PC with Bluetooth LE | Yes |

`web` is always included. Pick the others per alert.

### Why these channels (and not others)

The original idea was: *keep transmitting the warning from the laptop's radio so
nearby devices pick it up.* That is what the **Wi-Fi name beacon** does. A Wi-Fi
access point transmits beacon frames about ten times per second, and every phone
scanning for networks lists the network name. GeoGuard turns that name into the
warning, e.g. `NO ENTRY - Dharwad Cantonment`.

- It is one-to-many, needs no app, no pairing, no connection and no GPS.
- It is **not a pop-up notification**. People see it when they look at the Wi-Fi
  list, or when the phone offers nearby networks.
- Range is that of the computer's Wi-Fi radio: tens of metres indoors, up to
  roughly 100 m outdoors with line of sight. Use several agents for a large perimeter.

Channels that were considered and **not** built:

- **FM/AM radio**: laptops have no FM transmitter, and broadcasting on radio
  frequencies needs a licence from the national regulator (in India, the WPC wing
  of the Department of Telecommunications). Wi-Fi and Bluetooth are used because
  they run in licence-exempt bands at normal device power.
- **Cell broadcast / emergency alerts** (the alerts that sound on every phone in an
  area): these are operated by mobile operators and government authorities.
  Software cannot send them. Imitating a cell tower is illegal.
- **Pop-ups from Bluetooth pairing features** (fast-pair style prompts): they
  only appear by impersonating accessories. That is spoofing, so GeoGuard does not use it.
- **Browser-only BLE**: browsers cannot broadcast BLE, and scanning in a web page is
  still experimental. The BLE channel therefore targets receiver apps.

## Automatic alerts on a breach

When the tracking engine records a **new** violation, GeoGuard starts an
automatic alert for that zone:

- Channels: `GEOGUARD_AUTO_BROADCAST_CHANNELS` (default `web,push`; set it to an
  empty value to turn automatic alerts off).
- It lasts `GEOGUARD_AUTO_BROADCAST_MINUTES` (default 15) and is extended while
  breaches continue.
- After an alert for a zone, no new automatic alert for that zone is started for
  `GEOGUARD_AUTO_BROADCAST_COOLDOWN_SECONDS` (default 300).
- The public text never contains vehicle numbers or driver names.

A manual alert for a zone replaces the zone's previous alert ("superseded").

## Setting up each channel

### Live alert page

Nothing to configure. Share `https://<your-domain>/alert/` on signs or as a QR
code at the gate. `/alert/?zone=<id>` shows only one zone's alerts.

- On a local network without internet, start the server in LAN mode
  (`start_system.bat lan` or `run_backend.bat lan`). Phones then open
  `http://<pc-ip>:8000/alert/`. On the Windows Mobile Hotspot the PC is usually
  `192.168.137.1`.
- Windows Firewall must allow inbound TCP 8000 (see `run_backend.bat lan`).
- Sound and vibration need one tap on *Enable sound & vibration* (browser rule).

### Push notifications

1. `pip install -r backend/requirements.txt` (includes `pywebpush`).
2. `python manage.py generate_vapid_keys --subject mailto:security@yourdomain.com`
   (Docker does this automatically and stores the keys on the data volume).
3. Serve the site over **HTTPS**. Browsers only allow push on secure origins
   (`localhost` also counts, for testing).
4. Visitors open `/alert/` and tap *Get alerts even when this page is closed*.

Expired subscriptions are removed automatically. On iPhone, Web Push works only
after the site is added to the home screen (iOS 16.4+).

### SMS

Only users who **opted in** receive SMS (sign-up checkbox, or the message icon
next to their name in the dashboard header). Each number gets at most one SMS per
alert, numbers are normalised to E.164 (`GEOGUARD_SMS_DEFAULT_COUNTRY_CODE`),
and `GEOGUARD_SMS_MAX_RECIPIENTS` caps one alert. Audience: users last seen near
the zone (radius) or all opted-in users.

Providers (`GEOGUARD_SMS_PROVIDER`):

- `console` (default): logs messages and sends nothing. Use it for demos.
- `android_gateway`: install the open-source **SMS Gateway for Android** app
  (github.com/capcom6/android-sms-gateway) on a phone with a SIM. Enable
  *Local Server*, then set `GEOGUARD_SMS_GATEWAY_URL` (e.g. `http://192.168.1.50:8080`),
  `_USERNAME` and `_PASSWORD`. Android limits how many SMS an app can send per
  minute, so keep `GEOGUARD_SMS_SEND_INTERVAL_SECONDS` at 1 or more and expect large
  lists to take time. Your mobile plan's SMS charges and fair-use limits apply.
- `twilio`: set the account SID, auth token and sender number. In India,
  application-to-person SMS through commercial gateways requires DLT registration
  of the sender and templates.

Delivery status per recipient is stored (phone numbers are masked in the UI).

### Wi-Fi and BLE beacons (on-site agent)

See `beacon_agent/README.md`. In short:

1. Admin → **Bystander Alerts → Beacon agents → Add beacon agent**. Choose the
   zones it covers and copy the generated config (the key is shown once).
2. On a Windows PC near the zone: save it as `beacon_agent/agent_config.json` and
   run `beacon_agent/run_agent.bat --self-test`, then `run_agent.bat`.
3. Start an alert with the *Wi-Fi name beacon* and/or *Bluetooth LE beacon*
   channels. The console shows each agent's radio state.

The agent polls every 3 s, restores the previous hotspot name/password when an
alert ends, and turns its radios off when it stops or when the server rejects
its key. If the server becomes unreachable, it keeps the current alert only until
that alert's end time.

`start_system.bat` creates and starts a local agent ("This computer")
automatically, so the laptop running the demo is also a beacon.

## BLE payload format (for receiver apps)

Manufacturer-specific data, company ID `GEOGUARD_BLE_COMPANY_ID` (default
`0xFFFF`, the Bluetooth SIG value reserved for testing; a product should use its
own assigned ID). Little-endian, at most 20 bytes:

| Bytes | Field | Notes |
|---|---|---|
| 0-1 | Magic | ASCII `GG` |
| 2 | Version | `1` |
| 3 | Level | ASCII `I` info, `W` warning, `C` critical |
| 4-5 | Broadcast id | uint16 (wraps) |
| 6-7 | Zone id | uint16, `0` = all zones |
| 8-19 | Text | ASCII, e.g. `KEEP OUT` |

Example: `47470157020002004b454550204f5554` = version 1, warning, broadcast 2,
zone 2, "KEEP OUT". Any BLE scanner app (for example nRF Connect) shows it under
manufacturer data. A receiver app should:

1. Scan for manufacturer data with the company ID.
2. Check the `GG` magic and version.
3. Notify the user once per broadcast id.
4. Optionally fetch details from `/api/public/broadcasts/active/`.

## API summary

| Endpoint | Who | Purpose |
|---|---|---|
| `GET /api/alerts/capabilities/` | security, admin | Channel readiness, reach counts, alert page URLs |
| `GET/POST /api/broadcasts/` | security, admin | List (active + recent) / start an alert |
| `GET /api/broadcasts/<id>/` | security, admin | Details incl. masked SMS deliveries |
| `POST /api/broadcasts/<id>/end/` | security, admin | End an alert |
| `GET/POST /api/beacon-nodes/`, `PATCH/DELETE /api/beacon-nodes/<id>/`, `POST .../rotate-key/` | admin | Manage beacon agents |
| `POST /api/agent/heartbeat/` | agent key (`X-GeoGuard-Agent-Key`) | Agent reports radios, receives desired state |
| `GET /api/public/broadcasts/active/` | anyone | Active alerts (`?zone=<id>`) |
| `GET /api/public/zones/` | anyone | Active zone outlines (if `GEOGUARD_PUBLIC_ZONE_GEOMETRY`) |
| `GET /api/public/push/config/`, `POST /api/public/push/subscribe/`, `POST .../unsubscribe/` | anyone | Web Push |
| `ws(s)://<host>/ws/public/` | anyone | Live alert stream: `SNAPSHOT`, `BROADCAST`, `BROADCAST_ENDED` |

Start an alert:

```json
POST /api/broadcasts/
{
  "zone_id": 2,
  "level": "CRITICAL",
  "title": "Keep out: Campus Restricted Area",
  "message": "The campus restricted area is closed. Do not enter.",
  "channels": ["web", "push", "sms", "wifi", "ble"],
  "ssid": "NO ENTRY - CAMPUS",
  "duration_minutes": 60,
  "sms_audience": "NEARBY",
  "sms_radius_meters": 2000
}
```

## Limits to state honestly

- No channel can force a warning onto every phone in an area. That is reserved
  for operator and government emergency systems.
- Phones only see the Wi-Fi name when they scan. Most do this when the screen is
  on and the Wi-Fi list or a network suggestion is shown.
- Browser pages can be suspended in the background, so a page that is left open
  is best effort. Push notifications are more reliable for phones that subscribed.
- Treat GeoGuard alerts as advisory. Keep physical signage and staff procedures
  in place.
