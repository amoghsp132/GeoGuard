# GeoGuard

GPS-based restricted-area warning and violation detection for vehicles.

---

## 1. System Overview

A pure-software, road-aware geofencing system that eliminates the need for expensive physical infrastructure (boom barriers, dedicated RFID tags, surveillance cameras) for restricting vehicle entry into sensitive zones. 

The system leverages existing smartphone GPS or vehicle telematics to:
1. Continuously track vehicle coordinates and heading.
2. Compute **road-network proximity and ETA** to the nearest restricted zone boundary using the **OSRM (Open Source Routing Machine)** engine (not straight-line Euclidean distance).
3. Push advance **in-cabin heads-up warnings** to the driver app when within a configurable threshold (e.g. 500 meters along the road network).
4. Perform real-time **point-in-polygon geofence checks**; if the vehicle crosses the perimeter, an instant **violation alert** is broadcast over WebSockets to the Security Command Center and permanently recorded in an immutable audit log.

---

## 2. Architecture & Component Stack

```
   ┌─────────────────────────────────────────────────────────────┐
   │        Vehicle Client App / Driver HUD Simulator            │
   │      (Reports GPS ping lat/lon, speed, heading)             │
   └───────────────┬─────────────────────────────▲───────────────┘
                   │ GPS ping                     │ HUD Warning
                   ▼                             │ WebSocket
   ┌─────────────────────────────────────────────────────────────┐
   │                       Django Backend                        │
   │       • Point-in-polygon geofence check (Shapely)           │
   │       • Threshold evaluation (<500m road distance)          │
   │       • WebSocket service (Django Channels + Daphne)        │
   └───┬───────────────────────────┬─────────────────────────┬───┘
       │ Boundary Query            │ Query/Write             │ Alert Broadcast
       ▼                           ▼                         ▼
┌──────────────┐          ┌───────────────────┐    ┌────────────────────┐
│ OSRM Routing │          │    SQLite / DB    │    │ Security Dashboard │
│ Engine (Road │          │ Restricted zones, │    │ Live tactical map, │
│ network dist │          │ vehicles, audit   │    │ incident logs, CSV │
│ & ETA)       │          │ violation logs    │    │ audit export       │
└──────────────┘          └───────────────────┘    └────────────────────┘
```

- **Backend:** Python 3, Django, Django REST Framework, Django Channels, Daphne (ASGI), Shapely.
- **Routing Engine:** OSRM (Open Source Routing Machine) integration with graceful fallback.
- **Frontend & Visualizations:** React.js, Vite, Tailwind CSS, Leaflet & React-Leaflet, Lucide Icons, Web Audio API chime.
- **Base Map:** OpenStreetMap vector tiles.

---

## 3. Key Modules & Functional Views

### Security Command Center (`/`)
- Tactical dark-mode Leaflet map showing active restricted zones (Cantonment, Campus High Security, VIP Corridors, Disaster Relief zones).
- Real-time vehicle positions with dynamic heading indicators and status badges:
  - **Normal** (Permitted transit)
  - **Approaching Warning** (Within < 500m road-network proximity)
  - **Perimeter Breach** (Active violation inside restricted polygon)
- Live incident queue with one-click **Acknowledge** and **Resolve** workflows.
- Audio-visual alert banner with synthesis tone.

### Driver Cockpit & Route Simulator
- Driver companion HUD reflecting in-cabin smartphone/telematics behavior.
- Signup collects a phone number and offers an optional, one-time browser location permission request; location is not collected in the background.
- Real-time digital Speedometer, Heading Compass, and Road Distance/ETA Countdown to nearest zone boundary.
- Dynamic warning banners:
  - *Normal:* "Permitted Transit • All Clear"
  - *Warning:* "Approaching Restricted Zone! Distance: 449m by road. ETA: 69s."
  - *Violation:* "Critical Restricted Area Violation! Incident logged & security alerted."
- Demonstration route simulator with pre-mapped routes in Dharwad:
  1. *Route 1:* Dhavalagiri Road Approach to Cantonment (Breach & Violation Test)
  2. *Route 2:* Campus Main Gate to Restricted Area
  3. *Route 3:* Dharwad Safe Outer Bypass (Proves zero false positives)

### Restricted Zone Studio (Admin)
- Interactive polygon drawing tool on OpenStreetMap base tiles.
- The seeded campus geofence follows the mapped campus perimeter rather than a rectangular bounding box.
- Set Zone Name, Category (`CANTONMENT`, `DISASTER_AREA`, `VIP_CORRIDOR`, `CAMPUS_RESTRICTED`, `GENERAL`), Severity (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), Road Warning Threshold (meters), and Custom Color.
- Zone activation toggle and delete capability.
- One-click button to reseed default Dharwad demo zones.

### Security Audit Trail
- Full searchable, filterable log of all boundary breaches and vehicle entries.
- Filter by vehicle number, driver, restricted zone, and status (`ACTIVE`, `ACKNOWLEDGED`, `RESOLVED`).
- One-click **Export CSV Audit Report** for project reviews and reports.

### Nearby public warnings and current limits
- This demo stores signup phone numbers and optional signup coordinates, but it does not deliver remote SMS or Web Push alerts. Phone numbers are not verified.
- The landing page now includes an account-free bystander-alert prototype. On a user-initiated tap, it asks for browser location and (where supported) notification permission, then checks the device's current GPS fix against active zone polygons and warning distances. It shows an on-page warning, plays an alert tone, and may show a local browser notification when the warning state changes. **No account, phone number, BLE, or remote push subscription is needed for this local check.**
- To try it locally, start the backend and frontend, ensure active zones exist (the one-click launcher seeds them), open the landing page on `http://localhost:5173`, and choose **Enable nearby alerts**. Use **Preview notification** to test notification permission without moving into a zone. Stop location alerts to end GPS monitoring.
- To try on phones in a controlled pilot, serve the frontend and API on an HTTPS origin (or behind an HTTPS reverse proxy); browser location is generally unavailable on ordinary HTTP LAN addresses. Proxy `/api` and `/ws` to Django, or configure `VITE_API_BASE` and `VITE_WS_BASE` before building. Keep the test instance private and use test zones away from real restricted facilities.
- This is best-effort while the page is running. Mobile browsers may suspend location and notifications in the background; test on the target devices and do not rely on it for safety-critical warnings.
- Web Push can reach only users who have a compatible app/site subscription and granted notification permission; it cannot alert arbitrary nearby phones.
- BLE beacons are an opt-in/app-dependent supplementary channel, not a universal phone broadcast. Phone operating systems restrict background BLE discovery, and a browser cannot force a notification on devices without a compatible receiver.
- Reaching unregistered bystanders reliably requires an established public-warning channel such as authorized carrier cell broadcast, official emergency-alert systems, roadside variable-message signs, or local traffic radio. Access to carrier broadcast and radio spectrum is regulated and requires operator/authority coordination.
- Nokia Network as Code is worth evaluating for operator-provided network APIs, but it should not be assumed to provide unsolicited area-wide warning broadcasts; confirm the available API, supported carriers/region, consent rules, and commercial access with Nokia and the relevant operator.
- For a practical pilot, use subscribed app alerts for enrolled users and pair them with roadside/official warning channels for everyone else. Keep warnings advisory and do not treat them as physical barriers or as proof of safety.

---

## 4. How to Run the Project

### Option A: One-Click Launch (Recommended on Windows)
Simply double-click:
```bat
start_system.bat
```
The launcher starts both services, creates or refreshes the demo accounts and campus geofence, then opens the admin dashboard and automatically runs the campus-boundary simulation. The dashboard receives the warning and breach alerts over WebSocket.

Local demo account credentials are listed in [testcred.txt](./testcred.txt). The demo launcher seeds or resets these accounts; do not use them in a deployed environment.

This launches both the Daphne ASGI backend server (Port 8000) and the React Vite frontend (Port 5173).

---

### Option B: Manual Execution

#### Terminal 1 — Backend:
```powershell
cd "C:\path\to\GeoGuard"
.\venv\Scripts\Activate.ps1
cd backend
python manage.py migrate --noinput
python -m daphne -b 127.0.0.1 -p 8000 core_backend.asgi:application
```

#### Terminal 2 — Frontend:
```powershell
cd "C:\path\to\GeoGuard\frontend"
npm run dev
```

Then open your browser at:
- **Application Dashboard:** `http://localhost:5173/`
- **Backend REST API:** `http://localhost:8000/api/`
- **Django Admin Console:** `http://localhost:8000/admin/`

---

## 5. API Reference Summary

| Endpoint | Method | Description |
|---|---|---|
| `/api/zones/` | `GET`, `POST` | List and create restricted geofence polygons |
| `/api/vehicles/` | `GET`, `POST` | List registered vehicles and real-time statuses |
| `/api/vehicles/location/` | `POST` | Ingest vehicle GPS ping (`lat, lng, speed, heading`) & trigger logic |
| `/api/violations/` | `GET`, `PATCH` | Audit log of violations and security acknowledgment |
| `/api/dashboard/stats/` | `GET` | Overview metrics for Security Command Center |
| `/api/simulation/routes/` | `GET` | Retrieve pre-mapped Dharwad demonstration trajectories |
| `/api/seed-demo-data/` | `POST` | Initialize sample zones and vehicles in Dharwad |
| `ws://localhost:8000/ws/security/` | `WebSocket` | Real-time broadcast stream for security dashboard |
| `ws://localhost:8000/ws/driver/<vehicle>/` | `WebSocket` | Real-time heads-up warning stream for driver |
