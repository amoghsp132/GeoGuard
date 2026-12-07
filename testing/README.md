# GeoGuard testing

Last full run: 7 Dec 2026, everything passed.

| Check | How to run | Result on 7 Dec |
| --- | --- | --- |
| Backend unit tests | `cd backend` then `..\venv\Scripts\python.exe manage.py test tracking` | 43 / 43 passed |
| End-to-end test cases | double-click `testing\run_e2e.bat` | 23 / 23 passed |
| Browser check of every screen | start the app, then `..\venv\Scripts\python.exe testing\ui_smoke_test.py` (needs `pip install playwright` and `playwright install chromium`) | 7 / 7 screens, 0 app errors |
| Benchmark | `cd backend` then `..\venv\Scripts\python.exe manage.py run_benchmarks --output benchmark_results` | see `results/benchmark_2026-12-07/results.md` |
| Beacon radios | double-click `beacon_agent\self_test.bat` | run on the Windows laptop |

## Files

- `e2e_test.py` – 23 test cases (TC-00 to TC-22) over real HTTP and WebSocket: login, lockout, roles, zones, the three routes, live updates, incident workflow, automatic and manual bystander alerts, SMS consent, SSID limit, beacon key rotation, input validation, logout.
- `run_e2e.bat` – starts a separate test server on port 8765 with a throwaway database, then runs `e2e_test.py`. It creates test users and locks one account on purpose, so it never uses your real database.
- `ui_smoke_test.py` – logs in as admin and opens Live Map, Driver, Geofences, Bystander Alerts, Incidents, Admin and the public `/alert/` page, reporting any app errors.
- `results/` – the 7 Dec outputs: `e2e_results.json`, `e2e_results_table.md`, `ui_results.json`, `unit_tests_2026-12-07.txt`, and `benchmark_2026-12-07/`.

The 7 Dec run used Linux with OSRM unreachable, so road distances used the 1.28 x straight-line fallback.
