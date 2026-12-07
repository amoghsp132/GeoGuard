# GeoGuard

GPS-based restricted-area warning, violation detection and **bystander alerting**
for properties: campuses, plants, depots, defence-adjacent sites and event venues.

- Vehicles get road-aware warnings before they reach a restricted zone. Entering
  the zone raises a live incident for security.
- Security can warn **everyone nearby at once**: a live alert page, push
  notifications, SMS to opted-in users, and on-site **Wi-Fi-name and Bluetooth LE
  beacons** broadcast from an ordinary Windows laptop. People receiving them need
  no GPS.
- Deployable: token authentication, role-based access, production settings,
  Docker + HTTPS, Windows service scripts, tests.

---

## 1. Architecture

```
  Driver phone / telematics ──GPS ping──┐            ┌── Security dashboard (React)
                                        ▼            │     live map, incidents, alerts
                          ┌──────────────────────────┴──┐
                          │  Django + Channels (Daphne)  │── OSRM (road distance / ETA)
                          │  geofence engine, auth, API  │── SQLite / PostgreSQL
                          │  bystander-alert service     │── SMS provider (Android SIM gateway / Twilio)
                          └───┬──────────────┬──────────┬┘── Web Push services
             /ws/public/ ─────┘              │          └── /api/agent/heartbeat/
                   ▼                         ▼                      ▼
     Bystander alert page (/alert/)   Push to subscribed     Beacon agent (Windows PC near a zone)
     any phone, no account            phones                 Wi-Fi SSID beacon + BLE advertisement
```

- **Backend**: Python 3.12+, Django 6, Django REST Framework, Channels/Daphne, Shapely.
- **Frontend**: React 19, Vite, Tailwind CSS, Leaflet/OpenStreetMap.
- **Beacon agent**: Python standard library + Windows PowerShell 5.1 (Windows Runtime APIs).

## 2. Features

| Area | What it does |
|---|---|
| Live Map | Map-centred operations view: dark satellite map, geofences, vehicle markers, risk queue, live feed, 24 h activity chart, KPIs (open incidents, compliance, mean time to resolve), search and fly-to |
| Driver & Live GPS | Driver HUD with speed, heading, road distance/ETA; route simulator; device GPS |
| Geofence Studio | Draw polygons on the map; validated (closed, no self-intersection, valid ranges) |
| Bystander Alerts | One-to-many alerts over web, push, SMS, Wi-Fi and BLE; automatic alerts on breaches; beacon agent management; delivery status |
| Incidents & Audit | Searchable violation log with CSV export |
| Admin Panel | Users (create, approve, roles, password reset, deactivate), login audit, metrics |
| Public pages | Landing page with live alert banner and on-phone GPS warning; `/alert/` page with push sign-up |

Roles: **Admin** (everything), **Security** (operations and alerts), **Driver**
(own vehicle only). Drivers can sign up themselves. Security/admin sign-ups wait
for an administrator's approval.

## 3. Run it locally (Windows)

First time: install Python 3.12+ and Node.js 20+, then run `setup_windows.bat`.

```bat
start_system.bat          :: backend + dashboard + local beacon agent
start_system.bat lan      :: also let phones on this Wi-Fi/hotspot open the alert page
start_system.bat noagent  :: without the Wi-Fi/BLE beacon agent
```

The launcher seeds the demo zones and **test accounts listed in
[cred.txt](./cred.txt)**. Nothing on the login page reveals them. Log in with the
admin or security account, and the campus-boundary simulation runs automatically.

| URL | What |
|---|---|
| http://localhost:5173/ | Dashboard (development server) |
| http://localhost:8000/alert/ | Bystander alert page |
| http://localhost:8000/api/health/ | Health check |
| http://localhost:8000/django-admin/ | Django admin (administrators) |

Manual start: `run_backend.bat [lan]` and `run_frontend.bat`. The Vite dev server
proxies `/api`, `/ws` and `/alert` to Django, so the dashboard also works when
opened from another device.

## 4. Bystander alerts in one minute

1. **Bystander Alerts** tab → choose a zone, level, message and channels → **Broadcast alert**.
2. Everyone with the alert page open is warned instantly (sound and vibration after
   one tap). Subscribed phones get a push notification. Opted-in users get an SMS.
   Beacon agents rename their Wi-Fi hotspot to the warning (e.g.
   `KEEP OUT: Campus Restricted Area`) and start a BLE beacon.
3. **End alert** clears it everywhere. Timed alerts expire on their own.
4. A breach starts an automatic alert (default channels: web + push).

What each channel can and cannot do, how to configure SMS and push, and the BLE
payload format: **[docs/BYSTANDER_ALERTS.md](docs/BYSTANDER_ALERTS.md)**.
Beacon agent setup: **[beacon_agent/README.md](beacon_agent/README.md)**.

## 5. Deploy for a property

- **Docker + automatic HTTPS (Caddy)**: `cp .env.example .env`, edit, then
  `docker compose up -d --build`.
- **Windows PC**: `setup_windows.bat`, create `.env`, run `run_production.bat`.

Full guide, backups and production checklist: **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

## 6. Tests

```powershell
cd backend
..\venv\Scripts\python.exe manage.py test tracking
cd ..\frontend
npm run lint
npm run build
```

### Results and performance analysis

```powershell
cd backend
..\venv\Scripts\python.exe manage.py run_benchmarks
```

Runs on a temporary in-memory copy (your data is untouched) and writes
`benchmark_results/results.md` (tables ready for the report), `results.json` and
`latency_samples_ms.csv`: geofence accuracy against an independent ray-casting
check, a confusion matrix for breach detection on the scripted routes, warning
lead distance/time, per-ping processing latency (p50/p95/p99) and throughput,
ping-to-alert latency, and bystander-broadcast fan-out time.

The backend suite (43 tests) covers authentication, lockout, permissions, zone
validation, the approach-to-breach tracking flow, broadcasts (supersede, expiry,
validation), SMS targeting/consent/deduplication/failures, beacon agent protocol
and key rotation, Web Push delivery and cleanup, and the public endpoints.
Device-level checks (phones, radios) are in [outline+test.md](outline+test.md).

## 7. API overview

All endpoints except login, sign-up, health and `/api/public/*` need
`Authorization: Bearer <token>` (from `/api/auth/login/`).

| Endpoint | Method | Role | Description |
|---|---|---|---|
| `/api/auth/login/`, `/api/auth/register/` | POST | public | Sign in (returns token) / sign up |
| `/api/auth/logout/`, `/api/auth/me/` | POST / GET, PATCH | any | Sign out; own profile, SMS consent, password |
| `/api/zones/` | GET, POST, PATCH, DELETE | read: any; write: staff | Restricted zone polygons |
| `/api/vehicles/` | GET | any (drivers: own) | Vehicles and live status |
| `/api/vehicles/location/` | POST | any (drivers: own vehicle) | GPS ping → warning/violation logic |
| `/api/violations/` | GET, PATCH | staff | Incident log, acknowledge/resolve |
| `/api/dashboard/stats/` | GET | staff | Command-center metrics |
| `/api/simulation/routes/` | GET | any | Demo trajectories |
| `/api/broadcasts/` … `/api/beacon-nodes/` … | | staff/admin | Bystander alerts (see docs) |
| `/api/public/broadcasts/active/`, `/api/public/zones/` | GET | public | Alert page data |
| `/api/admin/users/`, `/api/admin/audit-logs/`, `/api/admin/metrics/` | | admin | Administration |
| `/api/seed-demo-data/` | POST | dev only, from this PC | Demo zones + test accounts |
| `ws://…/ws/security/?token=` | WS | staff | Live vehicle + alert updates |
| `ws://…/ws/driver/<vehicle>/?token=` | WS | driver (own) / staff | Driver HUD alerts |
| `ws://…/ws/public/` | WS | public | Bystander alert stream |

## 8. Safety note

GeoGuard is an advisory system. Keep physical signage, barriers and staff
procedures in place. No software-only channel can force a warning onto every phone
in an area; see the limits in docs/BYSTANDER_ALERTS.md.
