# GeoGuard results and performance analysis

Run 2026-12-09T07:56:15 on Linux-6.18.44-fc-v1401-x86_64-with-glibc2.39 (x86_64), Python 3.13.18. OSRM disabled (road distance = 1.28 x great-circle estimate). Random seed 42.

## 1. Geofence classification accuracy

| Zone | Vertices | Random points | Inside | Agreement with ray casting (%) |
|---|---|---|---|---|
| Gandhinagar - Society Office | 4 | 20000 | 7874 | 100.0 |
| Gandhinagar - Children's Park | 4 | 20000 | 7630 | 100.0 |
| Gandhinagar - Clubhouse & Gym | 4 | 20000 | 7836 | 100.0 |
| Gandhinagar - Transformer Yard | 4 | 20000 | 7876 | 100.0 |
| Gandhinagar - Water Tank & Pump House | 4 | 20000 | 7799 | 100.0 |
| Gandhinagar Residential Layout | 6 | 20000 | 7546 | 100.0 |
| Canteen | 4 | 20000 | 7804 | 100.0 |
| CSE Laboratory | 4 | 20000 | 7796 | 100.0 |
| Administrative Office | 4 | 20000 | 7769 | 100.0 |
| Central Library | 4 | 20000 | 7839 | 100.0 |
| Hostel Block | 4 | 20000 | 7803 | 100.0 |
| Server Room - IT Block | 4 | 20000 | 7881 | 100.0 |
| Examination Cell | 4 | 20000 | 7830 | 100.0 |
| Campus Restricted Area | 24 | 20000 | 4140 | 100.0 |

Overall agreement: **100.0 %**

| Distance from boundary (m) | Test points | Correct inside/outside (%) |
|---|---|---|
| 1 | 156 | 100.0 |
| 2 | 156 | 100.0 |
| 5 | 156 | 100.0 |
| 10 | 156 | 100.0 |
| 25 | 156 | 100.0 |
| 50 | 152 | 100.0 |

## 2. Breach detection on scripted routes

Ground truth: the fix lies inside a zone the person or vehicle is not allowed in at that time (access rules evaluated at Wednesday 14:30 local time (fixed)).

| | Detected inside | Detected outside |
|---|---|---|
| Actually inside | 7 (TP) | 0 (FN) |
| Actually outside | 0 (FP) | 64 (TN) |

Precision 1.0, recall 1.0, accuracy 1.0, false-positive rate 0.0.

| Route | GPS fixes | States detected | Incidents logged |
|---|---|---|---|
| Route 1: Unregistered truck drives to the campus (no access role - violation) | 18 | normal > normal > normal > normal > normal > normal > normal > normal > normal > approaching warning > approaching warning > approaching warning > approaching warning > approaching warning > approaching warning > approaching warning > violation inside > violation inside | 1 |
| Route 2: College bus arrives (registered, Staff role - permitted) | 14 | normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal | 0 |
| Route 3: Delivery van (Contractor role - allowed 08:00-18:00 Mon-Sat) | 16 | normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal > normal | 0 |
| Route 4: Visitor walks into the Examination Cell (role denied) | 6 | normal > approaching warning > approaching warning > normal > approaching warning > violation inside | 1 |
| Route 5: Student enters the Server Room (role denied) | 5 | normal > normal > approaching warning > violation inside > violation inside | 1 |
| Route 6: Student returns to the Hostel (permitted - no alert) | 4 | normal > normal > normal > normal | 0 |
| Route 7: Visitor heads for the Gandhinagar pump house (role denied) | 8 | normal > normal > normal > normal > normal > approaching warning > violation inside > violation inside | 1 |

## 3. Warning lead before the boundary

| Route | Zone entered | First warning at (m; road for vehicles) | Straight line (m) | Threshold (m) | Lead time at current speed (s) |
|---|---|---|---|---|---|
| Route 1: Unregistered truck drives to the campus (no access role - violation) | Campus Restricted Area | 327.6 | 256.0 | 400.0 | 36.9 |
| Route 4: Visitor walks into the Examination Cell (role denied) | Examination Cell | 20.0 | 20.0 | 40.0 | 14.4 |
| Route 5: Student enters the Server Room (role denied) | Server Room - IT Block | 31.1 | 31.1 | 40.0 | 22.4 |
| Route 7: Visitor heads for the Gandhinagar pump house (role denied) | Gandhinagar - Water Tank & Pump House | 13.9 | 13.9 | 30.0 | 10.0 |

## 4. Processing latency per GPS ping

| Pings | Mean (ms) | p50 | p95 | p99 | Max | Throughput (pings/s) |
|---|---|---|---|---|---|---|
| 1000 | 3.175 | 3.003 | 4.038 | 4.957 | 9.65 | 314.6 |

## 5. Ping-to-alert latency (server side)

| Samples | Mean (ms) | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|
| 200 | 5.969 | 5.721 | 7.644 | 8.704 | 10.321 |

_server side; network transit not included._

## 6. Breach fan-out to open security dashboards (in-process)

| Open dashboards | All delivered (ms) | Per dashboard (ms) |
|---|---|---|
| 10 | 10.02 | 1.0017 |
| 100 | 53.6 | 0.536 |
| 500 | 278.39 | 0.5568 |
