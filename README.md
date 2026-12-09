# GeoGuard

A road-network-aware GPS geofencing system with role-based access control, for
restricted-area vehicle warning and violation detection.

- Admins draw restricted zones (polygons) and decide **who may be where, and
  when**: an access matrix of roles against zones, with day and time windows.
- Every tracked vehicle or person reports GPS from a phone. GeoGuard checks only
  the zones that are barred to that role at that moment.
- Approaching a barred zone gives an **advance warning** based on the distance by
  road (OSRM) for vehicles and walking distance for people.
- Entering one raises a **violation** on the live security dashboard within
  milliseconds and records an incident with the role and the reason.
- Works for campuses (SDMCET demo) and residential layouts (Gandhinagar demo) in
  the same deployment.

## 1. Architecture

```
 Phones / field tracker ──GPS──►  Django REST API  ──►  Access decision (role × zone × time)
                                       │                       │
                                       │               Point-in-polygon (Shapely)
                                       │               Road distance + ETA (OSRM)
                                       ▼                       │
                              SQLite / PostgreSQL  ◄───────────┘
                                       │
                         Channels WebSockets (Daphne)
                           │                    │
                 Security dashboard       Field tracker warnings
```

- **Backend**: Django, Django REST framework, Channels, Daphne, Shapely, OSRM.
- **Frontend**: React, Vite, Tailwind CSS, Leaflet (Esri satellite imagery).
- **Database**: SQLite by default (optionally backed up off-site, see
  docs/HOSTING.md) or PostgreSQL via `DATABASE_URL`.

## 2. Screens

| Screen | What it does |
|---|---|
| Live Map | Zones, live people and vehicles, status badges, incident queue, sound |
| Field Tracker | Phone GPS (on by default), distance and ETA to the nearest barred zone by road and straight line, route simulator |
| Zone Studio | Draw and edit polygons, area type, severity, warning distance |
| Access Control | Site profile, role sets, area types, the role × zone access matrix |
| People & Vehicles | Registry with each record's role, unit and current access |
| Incidents & Audit | Incident log with role and reason, acknowledge/resolve, CSV export |
| Admin Panel | Issue credentials (generated passwords), approve users, login audit |

## 3. Run it on Windows

```bat
setup_windows.bat         :: once
start_system.bat          :: backend + dashboard, demo data, opens the browser
start_system.bat lan      :: also let phones on this Wi-Fi/hotspot open the dashboard
```

Test accounts are in `cred.txt` (never use them on a public deployment).

| URL | Page |
|---|---|
| http://localhost:5173/ | Dashboard (development) |
| http://localhost:8000/ | Dashboard (production build, `run_production.bat`) |
| http://localhost:8000/django-admin/ | Django admin |

## 4. Demo data

- **SDMCET campus, Dharwad**: campus perimeter plus examination cell, server
  room, hostel, library, administrative office, CSE laboratory and canteen.
- **Gandhinagar residential layout, Dharwad**: layout perimeter plus water tank
  and pump house, transformer yard, clubhouse and gym, children's park and the
  society office.
- Project team and guide as people records, residents, staff, visitors and
  vehicles with roles; three vehicle routes, three walking routes on campus and
  one walking route in Gandhinagar.

## 5. Deploy

- **Render (free)**: `render.yaml`; see **docs/HOSTING.md**, including how to keep
  the SQLite data across restarts.
- **Docker + automatic HTTPS (Caddy)**: `cp .env.example .env`, edit, then
  `docker compose up -d --build`.
- **Windows PC**: `setup_windows.bat`, create `.env`, run `run_production.bat`.

## 6. Tests and benchmark

```powershell
cd backend
..\venv\Scripts\python.exe manage.py test tracking
..\venv\Scripts\python.exe manage.py run_benchmarks
cd ..\frontend
npm run build
```

The backend tests cover authentication, lockout, permissions, zone validation,
the approach-to-breach flow, role and time-window access, incident
de-duplication, credentials and the database backup. The benchmark writes
`benchmark_results/` (geofence accuracy, breach-detection confusion matrix,
warning lead, latency, dashboard fan-out).

## 7. API overview

All endpoints except login, sign-up and health need
`Authorization: Bearer <token>` (from `/api/auth/login/`).

| Endpoint | Method | Role | Description |
|---|---|---|---|
| `/api/auth/login/`, `/api/auth/register/` | POST | public | Sign in (returns token) / sign up (Basic user) |
| `/api/auth/logout/`, `/api/auth/me/` | POST / GET, PATCH | any | Sign out; own profile, password |
| `/api/zones/` | GET, POST, PATCH, DELETE | read: any; write: staff | Restricted zone polygons |
| `/api/vehicles/` | GET | any (field users: own) | People and vehicles, live status |
| `/api/vehicles/location/` | POST | any (field users: own) | GPS ping → access decision, warning/violation |
| `/api/violations/` | GET, PATCH | staff | Incident log, acknowledge/resolve |
| `/api/access/matrix/`, `/api/access/check/` | GET, PUT / GET | admin / staff | Access matrix; one record's access now |
| `/api/access/roles/`, `/api/access/area-types/`, `/api/access/site/` | CRUD | admin | Role sets, area types, site profile |
| `/api/dashboard/stats/`, `/api/dashboard/analytics/` | GET | staff | Command-center metrics |
| `/api/simulation/routes/` | GET | any | Demo routes |
| `/api/admin/users/`, `/api/admin/audit-logs/` | | admin | Credentials and audit |
| `ws://…/ws/security/?token=` | WS | staff | Live updates |
| `ws://…/ws/driver/<record>/?token=` | WS | field user (own) / staff | Field tracker warnings |

## 8. Safety note

GeoGuard is an advisory system: it warns and records, it does not physically stop
anyone. Keep signage, barriers and staff procedures in place.
