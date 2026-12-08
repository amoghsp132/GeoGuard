# GeoGuard results and performance analysis

Run 2026-12-08T10:48:02 on Linux-6.18.44-fc-v1362-x86_64-with-glibc2.39 (x86_64), Python 3.13.18. OSRM disabled (road distance = 1.28 x great-circle estimate). Random seed 42.

## 1. Geofence classification accuracy

| Zone | Vertices | Random points | Inside | Agreement with ray casting (%) |
|---|---|---|---|---|
| Canteen | 4 | 20000 | 7874 | 100.0 |
| CSE Laboratory | 4 | 20000 | 7630 | 100.0 |
| Administrative Office | 4 | 20000 | 7836 | 100.0 |
| Central Library | 4 | 20000 | 7876 | 100.0 |
| Hostel Block | 4 | 20000 | 7799 | 100.0 |
| Server Room - IT Block | 4 | 20000 | 7800 | 100.0 |
| Examination Cell | 4 | 20000 | 7804 | 100.0 |
| Campus Restricted Area | 24 | 20000 | 4104 | 100.0 |

Overall agreement: **100.0 %**

| Distance from boundary (m) | Test points | Correct inside/outside (%) |
|---|---|---|
| 1 | 104 | 100.0 |
| 2 | 104 | 100.0 |
| 5 | 104 | 100.0 |
| 10 | 104 | 100.0 |
| 25 | 104 | 100.0 |
| 50 | 100 | 100.0 |

## 2. Breach detection on scripted routes

Ground truth: the fix lies inside a zone the person or vehicle is not allowed in at that time (access rules evaluated at Wednesday 14:30 local time (fixed)).

| | Detected inside | Detected outside |
|---|---|---|
| Actually inside | 5 (TP) | 0 (FN) |
| Actually outside | 0 (FP) | 58 (TN) |

Precision 1.0, recall 1.0, accuracy 1.0, false-positive rate 0.0.

| Route | GPS fixes | States detected | Incidents logged |
|---|---|---|---|
| Route 1: Unregistered truck drives to the campus (no access role - violation) | 18 | normal > normal > normal > normal > normal > normal > normal > normal > normal > approaching warning > approaching warning > approaching warning > approaching warning > approaching warning > approaching warning > approaching warning > violation inside > violation inside | 1 |
| Route 2: College bus arrives (registered, Staff role - permitted) | 14 | normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal | 0 |
| Route 3: Delivery van (Contractor role - allowed 08:00-18:00 Mon-Sat) | 16 | normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal | 0 |
| Route 4: Visitor walks into the Examination Cell (role denied) | 6 | normal > approaching warning > approaching warning > normal > approaching warning > violation inside | 1 |
| Route 5: Student enters the Server Room (role denied) | 5 | normal > normal > approaching warning > violation inside > violation inside | 1 |
| Route 6: Student returns to the Hostel (permitted - no alert) | 4 | normal > normal > normal > normal | 0 |

## 3. Warning lead before the boundary

| Route | Zone entered | First warning at (m; road for vehicles) | Straight line (m) | Threshold (m) | Lead time at current speed (s) |
|---|---|---|---|---|---|
| Route 1: Unregistered truck drives to the campus (no access role - violation) | Campus Restricted Area | 327.6 | 256.0 | 400.0 | 36.9 |
| Route 4: Visitor walks into the Examination Cell (role denied) | Examination Cell | 20.0 | 20.0 | 40.0 | 14.4 |
| Route 5: Student enters the Server Room (role denied) | Server Room - IT Block | 31.1 | 31.1 | 40.0 | 22.4 |

## 4. Processing latency per GPS ping

| Pings | Mean (ms) | p50 | p95 | p99 | Max | Throughput (pings/s) |
|---|---|---|---|---|---|---|
| 1000 | 2.703 | 2.667 | 3.26 | 3.924 | 6.06 | 369.6 |

## 5. Ping-to-alert latency (server side)

| Samples | Mean (ms) | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|
| 200 | 5.929 | 5.637 | 8.239 | 9.599 | 9.88 |

_server side; network transit not included._

## 6. Bystander broadcast fan-out (in-process)

| Live listeners | All delivered (ms) | Per listener (ms) |
|---|---|---|
| 10 | 7.36 | 0.7359 |
| 100 | 48.77 | 0.4877 |
| 500 | 288.34 | 0.5767 |
