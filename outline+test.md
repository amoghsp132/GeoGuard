# GeoGuard Project Outline and Test Plan

## Project outline

GeoGuard is a GPS-based restricted-area warning and vehicle incident-monitoring prototype. It is advisory software, not a physical barrier or safety-certified alert system.

### Architecture

- **Frontend:** React and Vite application in `frontend/`.
- **Backend:** Django REST Framework and Django Channels application in `backend/`.
- **Storage:** SQLite records users, restricted-zone polygons, vehicle telemetry, warnings, and violations.
- **Routing:** OSRM is used by vehicle tracking for road-distance and ETA estimates; behavior when OSRM is unavailable should be checked.
- **Live updates:** WebSockets carry driver/security dashboard alerts.

### Main user-facing areas

1. **Landing page and nearby-warning demo**
   - Visitors can opt in to browser GPS monitoring without signing in.
   - The browser checks active zone polygons and straight-line boundary distance locally; it does not send this demo's GPS fixes to the API.
   - The page can show a warning, play a tone, and request a local browser notification. Preview notification tests the notification path without GPS movement.
   - Requires location permission and a secure context (HTTPS or localhost); background behavior depends on the browser and operating system.
2. **Login, signup, and roles**
   - Account login and registration support admin, security, and driver roles.
   - Demo credentials are stored separately in `testcred.txt`.
3. **Driver HUD and route simulation**
   - Shows vehicle state and warning information.
   - Preset routes can send simulated vehicle coordinates to the backend.
4. **Restricted Zone Studio**
   - Creates and manages active/inactive zone polygons, warning thresholds, severity, type, and color.
5. **Security dashboard**
   - Displays zones, tracked vehicles, system statistics, and live incident updates.
6. **Audit trail**
   - Lists recorded violations and provides acknowledgement, resolution, filtering, and export workflows.

### Current boundaries

- The nearby browser demo is opt-in and page-bound. It cannot alert phones that have not opened the site.
- Local browser notifications are not remote push. Phone numbers are not verified, and SMS delivery is not implemented.
- BLE beacon scanning and a native BLE receiver app are not implemented.
- Carrier broadcast, roadside signs, and official emergency-warning integrations are not implemented.

## Existing automated checks

Run from the repository root unless noted:

```powershell
cd backend
..\venv\Scripts\python.exe manage.py test tracking
```

```powershell
cd frontend
npm run lint
npm run build
```

Current backend tests cover seeded demo login, registration/location validation, the mapped campus polygon, and the simulated approach-to-violation path. Frontend lint/build checks do not replace browser/device testing.

## Real-device and integration test plan

Use an isolated test environment and temporary test zones away from real restricted facilities. Do not use the warnings as a substitute for official safety procedures.

### 1. Local end-to-end demo

- Start the backend and frontend and confirm the dashboard, zones, and API load.
- Sign in with each role from `testcred.txt`; verify the correct dashboard behavior.
- Run each preset route and confirm normal, approaching, and inside-zone states appear as expected.
- Confirm warnings and violations reach the security dashboard over WebSocket and appear in the audit trail.
- Acknowledge and resolve a test incident, then verify the updated status and exported CSV.

### 2. Zone management

- Create a temporary polygon in a safe test location with a known warning threshold.
- Check inside, outside, boundary, and threshold-distance cases using simulated coordinates.
- Edit the threshold, deactivate/reactivate the zone, and delete it; confirm the API and map reflect each change.
- Check malformed polygons and invalid coordinate input are rejected safely.

### 3. Nearby browser notifications and GPS

- On a desktop browser at `http://localhost:5173`, use **Preview notification** and confirm the permission prompt, tone, in-page status, and local notification behavior.
- Deny notifications and verify the on-page warning remains usable; test the browser settings path for re-enabling them.
- For location behavior, serve the frontend and API on HTTPS and use an approved temporary test zone. Grant location permission, test outside/approaching/inside states, then stop monitoring and leave the page.
- Test notification permission denied, GPS permission denied, unavailable GPS, inaccurate fixes, API failure, and browser tab suspension.
- Verify no location updates from the public-warning demo are sent to the backend.

### 4. Phone and network pilot

- Use devices on a controlled Wi-Fi network and an HTTPS origin. A plain HTTP LAN IP generally cannot provide phone geolocation or notifications.
- Ensure `/api` and `/ws` are reverse-proxied to Django, or set `VITE_API_BASE` and `VITE_WS_BASE` before starting/building the frontend.
- Check firewall rules, API reachability, WebSocket upgrade, browser permissions, screen-lock behavior, battery optimization, and mobile background suspension.
- Repeat on the actual target browsers and operating systems; record model, OS/browser versions, permission choices, GPS accuracy, and observed delivery delay.

### 5. Data, security, and reliability checks

- Use non-production accounts and rotate/remove demo credentials before any public deployment.
- Check role authorization, login failure handling, account registration validation, and session/logout behavior.
- Verify sensitive location data is collected only with consent, transmitted over HTTPS, and retained only as long as needed.
- Measure GPS boundary accuracy and OSRM distance/ETA against controlled reference routes; test network loss and routing-service failure.
- Confirm logs, backups, database migrations, and recovery procedures for a deployment environment.

### Not included in this test plan

A BLE pilot requires a compatible beacon, an installed native receiver app, Bluetooth permission, a defined beacon payload, and testing against device-specific background scanning limits. Radio equipment and deployment must comply with applicable local rules. It is not a browser-only feature.
