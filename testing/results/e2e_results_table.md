| ID | Test case | Expected | Actual (7 Dec run) | Result |
| --- | --- | --- | --- | --- |
| TC-00 | Server health check | 200 OK | HTTP 200 | PASS |
| TC-01 | Login with valid credentials | Token issued, role returned | HTTP 200, token prefix ggt_, role SECURITY | PASS |
| TC-02 | Login lockout after repeated wrong passwords | Correct password refused while locked | wrong attempts [401, 401, 401, 401, 429, 429]; then correct password -> HTTP 429: Too many failed attempts. Try again in about 15 minute(s). | PASS |
| TC-03 | Role protection: driver calls admin API | 403 Forbidden | HTTP 403 | PASS |
| TC-04 | Create zone (valid polygon) | 201 Created, stored | HTTP 201, zone id 4 | PASS |
| TC-05 | Reject self-intersecting polygon | 400 with clear message | HTTP 400: {"coordinates": ["The zone outline crosses itself. Redraw it without overlapping edges."], | PASS |
| TC-06 | Normal transit (Route 3, outer bypass) | All fixes NORMAL, no incident | NORMAL > NORMAL > NORMAL > NORMAL | PASS |
| TC-07 | Approach warning before entry (Route 1) | APPROACHING_WARNING before VIOLATION_INSIDE | NORMAL > NORMAL > APPROA > APPROA > VIOLAT > VIOLAT > VIOLAT > VIOLAT | PASS |
| TC-08 | Perimeter breach creates one incident (Route 1) | Exactly 1 ACTIVE incident for the vehicle despite 4 inside fixes | 1 incident(s) for KA-25-EA-1024; 2 total across routes | PASS |
| TC-09 | Live updates over WebSocket | Security, driver and public streams receive events | security ['BROADCAST_UPDATE', 'CONNECTION_ESTABLISHED', 'VEHICLE_UPDATE']; driver ['DRIVER_CONNECTED', 'HUD_ALERT']; public ['BROADCAST', 'SNAPSHOT'] | PASS |
| TC-10 | Acknowledge then resolve incident | ACKNOWLEDGED then RESOLVED with time stamp | HTTP 200, 200; resolved_at=set | PASS |
| TC-11 | Incidents cannot be deleted via API (audit integrity) | 405 / 403 | HTTP 405 | PASS |
| TC-12 | Automatic bystander alert on breach | Public page receives alert without login | public WS BROADCAST event: True; active public alerts: 2 | PASS |
| TC-13 | Manual broadcast on all channels | 201; SSID and BLE payload generated | HTTP 201, ssid='KEEP OUT: Campus Restricted Area', BLE payload 16 bytes | PASS |
| TC-14 | Supersede and end broadcast | Second alert replaces first; ending clears it | first alert status after second: SUPERSEDED; campus alerts live after end: 0 | PASS |
| TC-15 | SMS respects consent | Opted-in user gets SMS; opted-out user does not | SMS recipients: ['optin_user']; statuses ['SENT'] | PASS |
| TC-16 | Wi-Fi SSID length and encoding | ASCII, at most 32 bytes, whole words | 'KEEP OUT: Campus Restricted Area' = 32 bytes | PASS |
| TC-17 | Beacon agent key rotation | Old key rejected, new key accepted | before rotate 200; old key after 401; new key 200 | PASS |
| TC-18 | Reject out-of-range GPS (lat 95) | 400 Bad Request | HTTP 400 | PASS |
| TC-19 | Driver cannot report another vehicle | 403 Forbidden | HTTP 403 | PASS |
| TC-20 | Analytics endpoint | Hourly series returned | HTTP 200, keys ['hours', 'series', 'counters', 'violations_by_zone', 'generated_at'] | PASS |
| TC-21 | Public alert page loads without login | 200, alert page | HTTP 200, 14 KB | PASS |
| TC-22 | Logout revokes token | Token rejected after logout | logout 200; reuse -> 401 | PASS |
