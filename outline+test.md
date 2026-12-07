# GeoGuard Project Outline and Test Plan

## Project outline

GeoGuard is a GPS-based restricted-area warning, vehicle incident-monitoring and bystander-alerting system for properties. It is advisory software, not a physical barrier or a safety-certified alert system.

### Architecture

- **Frontend:** React and Vite application in `frontend/` (served by Django in production).
- **Backend:** Django REST Framework and Django Channels application in `backend/`.
- **Storage:** SQLite (or PostgreSQL) records users, sessions, zones, telemetry, warnings, violations, broadcasts, SMS deliveries, push subscriptions and beacon agents.
- **Routing:** OSRM gives road distance and ETA; a circuit breaker falls back to a distance estimate when OSRM is down.
- **Live updates:** WebSockets for the security dashboard, driver HUD and the public alert stream.
- **Beacon agent:** `beacon_agent/` runs on a Windows PC near a zone and drives its Wi-Fi hotspot name and BLE advertisement.

### Main user-facing areas

1. **Landing page:** live alert banner, account-free on-phone GPS warning (checks zones locally, sends nothing to the server).
2. **Login, sign-up and roles:** token sessions; drivers self-register; security/admin sign-ups need admin approval; lockout after repeated failures. Test credentials are only in `cred.txt`, never in the UI.
3. **Driver HUD and route simulator:** drivers report only their own vehicle; staff can simulate any vehicle.
4. **Geofence Studio:** validated polygons, thresholds, severity, colour, activation.
5. **Security dashboard:** zones, vehicles, statistics, live incidents.
6. **Bystander Alerts:** one-to-many alerts (web, push, SMS, Wi-Fi, BLE), automatic alerts on breaches, beacon agent management, delivery status, history.
7. **Bystander alert page `/alert/`:** no account, no GPS; live updates, sound/vibration, optional push subscription.
8. **Audit trail and Admin Panel:** incidents, CSV export, users, login audit, metrics.

## Automated checks

```powershell
cd backend
..\venv\Scripts\python.exe manage.py test tracking
cd ..\frontend
npm run lint
npm run build
```

Backend tests (42) cover: login/tokens/expiry/logout, lockout, role permissions, admin self-lockout protection, zone validation, the approach-to-breach tracking flow, driver vehicle restriction, sign-up approval and consent, SSID/SMS/BLE text limits, phone normalisation, broadcast start/end/supersede/expiry/validation, SMS targeting (opt-in, nearby, deduplication, failures, masking), automatic breach alerts with cooldown, beacon agent protocol, key rotation and disabling, Web Push delivery and expired-subscription cleanup, public endpoints, demo-seed restrictions and the health check.

## Results and performance analysis

Run `python manage.py run_benchmarks` in `backend`. It uses a temporary in-memory database and writes `benchmark_results/results.md` with: geofence classification accuracy (random points and points 1-50 m from the boundary), the breach-detection confusion matrix on the scripted routes (precision, recall, false-positive rate), warning lead distance and time, processing latency per GPS ping (p50/p95/p99, throughput), server-side ping-to-alert latency and bystander-broadcast fan-out time. Record the laptop model with the results; rerun with `--osrm` to include routing-server latency.

## Real-device and integration test plan

Use an isolated test environment and temporary test zones away from real restricted facilities.

### 1. Local end-to-end

- Run `start_system.bat`; confirm the backend, dashboard, beacon agent window and `http://localhost:8000/alert/` load.
- Sign in with each role from `cred.txt`; check the tabs each role sees and that drivers cannot open staff data.
- Run each preset route; confirm normal, approaching and inside states, live incidents and the automatic bystander alert on the breach.
- Acknowledge and resolve an incident; export the CSV.
- Five wrong passwords lock the account for 15 minutes; the admin can reset it from Admin Panel.

### 2. Bystander alerts

- Open `/alert/` on two devices, tap *Enable sound & vibration*, start an alert from the dashboard: both show it within a second; end it: both show "No active alerts".
- Start a 1-minute alert and confirm it disappears on its own.
- Start a second alert for the same zone: the first is marked superseded.
- Stop the backend while `/alert/` is open, restart it: the page reconnects by itself.

### 3. Wi-Fi beacon (Windows laptop)

- `beacon_agent\run_agent.bat --self-test` reports Wi-Fi available (the laptop needs a network connection to share).
- Start an alert with the Wi-Fi channel: within about 5 s the console shows the agent "on air" and phones list the warning as a Wi-Fi network name.
- End the alert: the hotspot returns to its previous name/password and state.
- Close the agent window during an alert: the hotspot is restored.
- Measure range indoors and outdoors with two or three phone models; record distance and how long until the name appears.

### 4. BLE beacon

- Self-test reports Bluetooth LE available.
- With an alert using BLE, a scanner app (e.g. nRF Connect) shows manufacturer data `0xFFFF` starting with `4747` ("GG"); decode it with the table in `docs/BYSTANDER_ALERTS.md`.

### 5. SMS

- With `GEOGUARD_SMS_PROVIDER=console`, an alert to opted-in users logs one message per number.
- With the Android gateway, send to your own opted-in number; check delivery, the per-recipient status in the console and the masking of numbers.
- Turn SMS consent off from the header icon; the number is no longer targeted.

### 6. Push notifications (HTTPS)

- Serve over HTTPS (or use `localhost`), open `/alert/`, subscribe, close the tab, start an alert: a system notification appears; tapping it opens the alert page.
- Unsubscribe and confirm no further notifications.

### 7. Phone GPS warning on the landing page

- On HTTPS, allow location; test outside, approaching and inside states with a temporary zone; verify no GPS data is sent to the backend.

### 8. Deployment

- Docker: `docker compose up -d --build` with a test domain; check HTTPS, `/api/health/`, first admin creation, VAPID key generation and that `/api/seed-demo-data/` returns 404.
- Windows: `run_production.bat` with a production `.env`; `manage.py check --deploy` shows no errors.
- Back up and restore the database once.

### Not covered

Carrier cell broadcast, FM/AM radio and roadside signs are outside the system (they are operated by authorities or need licensed equipment). A native mobile receiver app for the BLE payload is not included.
