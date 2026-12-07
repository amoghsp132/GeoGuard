# GeoGuard results and performance analysis

Run 2026-12-07T13:27:45 on Linux-6.18.44-fc-v1252-x86_64-with-glibc2.39 (x86_64), Python 3.13.18. OSRM disabled (road distance = 1.28 x great-circle estimate). Random seed 42.

## 1. Geofence classification accuracy

| Zone | Vertices | Random points | Inside | Agreement with ray casting (%) |
|---|---|---|---|---|
| VIP Emergency Corridor | 4 | 20000 | 7874 | 100.0 |
| Campus Restricted Area | 24 | 20000 | 3995 | 100.0 |
| Dharwad Cantonment Security Zone | 4 | 20000 | 7836 | 100.0 |

Overall agreement: **100.0 %**

| Distance from boundary (m) | Test points | Correct inside/outside (%) |
|---|---|---|
| 1 | 64 | 100.0 |
| 2 | 64 | 100.0 |
| 5 | 64 | 100.0 |
| 10 | 64 | 100.0 |
| 25 | 64 | 100.0 |
| 50 | 64 | 100.0 |

## 2. Breach detection on scripted routes

| | Detected inside | Detected outside |
|---|---|---|
| Actually inside | 7 (TP) | 0 (FN) |
| Actually outside | 0 (FP) | 10 (TN) |

Precision 1.0, recall 1.0, accuracy 1.0, false-positive rate 0.0.

| Route | GPS fixes | States detected | Incidents logged |
|---|---|---|---|
| Route 1: Dhavalagiri Road Approach to Cantonment Zone (Violation Test) | 8 | normal > normal > approaching warning > approaching warning > violation inside > violation inside > violation inside > violation inside | 1 |
| Route 2: Campus Boundary Breach Demo | 5 | approaching warning > approaching warning > violation inside > violation inside > violation inside | 1 |
| Route 3: Dharwad Outer Bypass (Safe Route - No Violation) | 4 | normal > normal > normal > normal | 0 |

## 3. Warning lead before the boundary

| Route | Zone | First warning at (road m) | Threshold (m) | Lead time at current speed (s) |
|---|---|---|---|---|
| Route 1: Dhavalagiri Road Approach to Cantonment Zone (Violation Test) | Dharwad Cantonment Security Zone | 395.4 | 500.0 | 37.5 |
| Route 2: Campus Boundary Breach Demo | Dharwad Cantonment Security Zone | 142.3 | 500.0 | 12.8 |

## 4. Processing latency per GPS ping

| Pings | Mean (ms) | p50 | p95 | p99 | Max | Throughput (pings/s) |
|---|---|---|---|---|---|---|
| 1000 | 2.93 | 2.586 | 4.608 | 6.232 | 8.944 | 340.9 |

## 5. Ping-to-alert latency (server side)

| Samples | Mean (ms) | p50 | p95 | p99 | Max |
|---|---|---|---|---|---|
| 200 | 5.212 | 4.743 | 7.001 | 9.818 | 52.553 |

_server side; network transit not included._

## 6. Bystander broadcast fan-out (in-process)

| Live listeners | All delivered (ms) | Per listener (ms) |
|---|---|---|
| 10 | 12.32 | 1.232 |
| 100 | 41.07 | 0.4107 |
| 500 | 441.54 | 0.8831 |
