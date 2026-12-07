# GeoGuard – How to Start on Windows

Updated 7 Dec 2026

## 1. Quick start (laptop already set up)

Double-click **`start_system.bat`** in the project folder (`Downloads\major project`). If the Python environment (`venv`), the frontend packages (`frontend\node_modules`) and the database already exist, no setup is needed.

1. Open File Explorer → `Downloads` → `major project`.
2. Double-click `start_system.bat`.
3. Wait about 20–30 seconds. Three windows open and stay open: **GeoGuard Backend** (port 8000), **GeoGuard Frontend** (port 5173) and **GeoGuard Beacon Agent**.
4. The browser opens `http://localhost:5173/?demo=1` by itself.
5. Log in with an account from `cred.txt` (admin, security or driver).

| What | Address |
| --- | --- |
| Dashboard | http://localhost:5173 |
| Public alert page | http://localhost:8000/alert/ |
| Health check | http://localhost:8000/api/health/ |
| Django admin | http://localhost:8000/django-admin/ |

What the launcher does, in order: installs any missing backend packages, starts the backend (applies database migrations first), starts the frontend, waits for both, loads the demo accounts and zones, registers this laptop as a beacon agent, starts the agent, then opens the browser.

| Command | Use it when |
| --- | --- |
| `start_system.bat` | Normal demo on this laptop |
| `start_system.bat lan` | Phones must open the alert page (section 3) |
| `start_system.bat noagent` | You don't want the Wi-Fi hotspot or BLE beacon to switch on |

To pass `lan` or `noagent`: open the folder, click the address bar, type `cmd`, press Enter, then type the command.

## 2. One-time setup on a new PC

Only needed on a teammate's or lab computer; it takes about 5 minutes with internet.

1. Install **Python 3.12 or later** from python.org and tick "Add python.exe to PATH".
2. Install **Node.js 20 or later** (LTS) from nodejs.org.
3. Copy or clone the project folder to the PC (`venv` and `frontend\node_modules` are rebuilt, so they need not be copied).
4. Double-click **`setup_windows.bat`**.

What `setup_windows.bat` runs:

```bat
python -m venv venv
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm ci
```

When it prints "Setup complete", use section 1. If it fails, Python or Node is missing from PATH: reinstall with the PATH option ticked and open a new window.

## 3. Demo with phones (LAN mode)

Run `start_system.bat lan` so phones can open the alert page at `http://<laptop-IP>:8000/alert/`. Without `lan`, the backend only accepts connections from the laptop itself.

1. Connect the phone and laptop to the same Wi-Fi.
2. In the project folder, type `cmd` in the address bar, press Enter, then run:

```bat
start_system.bat lan
```

3. Find the laptop's IP: in that window run `ipconfig` and read **IPv4 Address** under your Wi-Fi adapter (for example `192.168.1.5`).
4. On the phone open `http://192.168.1.5:8000/alert/` (your IP) and tap **Enable sound & vibration**.
5. If Windows Firewall asks, click **Allow**.

**Using the laptop's own Mobile Hotspot instead of Wi-Fi:** phones on the hotspot reach the laptop at `http://192.168.137.1:8000/alert/`. Run this once in an **administrator** Command Prompt so hotspot devices are allowed through the firewall:

```bat
netsh advfirewall firewall add rule name="GeoGuard 8000" dir=in action=allow protocol=TCP localport=8000
```

Note: the beacon agent also uses the Mobile Hotspot to show the warning as the network name, so during an alert the hotspot name changes.

**Push notifications** need HTTPS, so over a plain LAN address show the live alert on the open page; push works on the HTTPS (Docker + Caddy) deployment.

## 4. Manual start (if the one-click launcher fails)

Open three Command Prompt windows in the project folder and run one block in each, in this order. This is exactly what `start_system.bat` does.

| Window | Script | Port |
| --- | --- | --- |
| 1 – Backend | `run_backend.bat` (add `lan` for phones) | 8000 |
| 2 – Frontend | `run_frontend.bat` | 5173 |
| 3 – Beacon agent (optional) | `beacon_agent\run_agent.bat` | – |

**Window 1 – backend:**

```bat
cd "%USERPROFILE%\Downloads\major project\backend"
..\venv\Scripts\python.exe manage.py migrate --noinput
..\venv\Scripts\daphne.exe -b 127.0.0.1 -p 8000 core_backend.asgi:application
```

For phones, run `set GEOGUARD_LAN_MODE=1` first and replace `127.0.0.1` with `0.0.0.0` (this is what `run_backend.bat lan` does).

**Window 2 – frontend:**

```bat
cd "%USERPROFILE%\Downloads\major project\frontend"
npm run dev -- --host 127.0.0.1
```

**Load the demo accounts and zones** (any window, once the backend shows it is listening):

```bat
powershell -Command "Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/seed-demo-data/"
```

**Window 3 – beacon agent** (registers this laptop, then runs the agent):

```bat
cd "%USERPROFILE%\Downloads\major project\backend"
..\venv\Scripts\python.exe manage.py create_beacon_node --name "This computer" --server-url http://127.0.0.1:8000 --write-config ..\beacon_agent\agent_config.json --ensure
cd ..\beacon_agent
run_agent.bat
```

Then open http://localhost:5173 and log in with an account from `cred.txt`.

## 5. Self-test, tests and benchmark

Run these the day before the review; each takes under two minutes.

**Beacon radio self-test** – double-click `beacon_agent\self_test.bat`. It checks the Wi-Fi hotspot and BLE without starting an alert and saves the result to `beacon_agent\beacon_selftest.txt`. Both `wifi` and `ble` should report as supported. Same thing from a Command Prompt:

```bat
cd "%USERPROFILE%\Downloads\major project\beacon_agent"
run_agent.bat --self-test
```

**Backend tests** (expect `Ran 43 tests ... OK`):

```bat
cd "%USERPROFILE%\Downloads\major project\backend"
..\venv\Scripts\python.exe manage.py test tracking
```

**Benchmark** (accuracy and speed tables for the report; add `--osrm` to use real road distances when the OSRM server is reachable):

```bat
cd "%USERPROFILE%\Downloads\major project\backend"
..\venv\Scripts\python.exe manage.py run_benchmarks --output benchmark_results
```

**Frontend checks:**

```bat
cd "%USERPROFILE%\Downloads\major project\frontend"
npx oxlint src
npm run build
```

## 6. Stopping, resetting and troubleshooting

**Stop:** close the three windows (Backend, Frontend, Beacon Agent), or press Ctrl+C in each. Closing the Beacon Agent window turns the hotspot and BLE beacon off.

**Reset to fresh demo data:** stop everything, delete or rename `backend\db.sqlite3`, then run `start_system.bat` again – it recreates the database and reloads the demo accounts and zones.

| Problem | Fix |
| --- | --- |
| "Python virtual environment not found" | Run `setup_windows.bat` once (section 2) |
| "Frontend dependencies are missing" | Run `setup_windows.bat`, or `npm ci` inside `frontend` |
| "Backend did not become ready" or port 8000 busy | An old backend is still running: close its window, or run `netstat -ano \| findstr :8000` then `taskkill /PID <number> /F`, and start again |
| Port 5173 busy | Same as above with `:5173` |
| Login fails | Check spelling against `cred.txt`; 5 wrong passwords lock the account for 15 minutes – wait, or reset the database |
| Map is dark or blank | Needs internet for map tiles; it switches basemap automatically if one provider is blocked |
| Phone can't open the alert page | Use `start_system.bat lan`, the laptop's IPv4 address and port 8000, same Wi-Fi, allow it in Windows Firewall |
| Hotspot doesn't change name | Wi-Fi must be on and Mobile Hotspot supported (Settings → Network & Internet → Mobile hotspot); check the Beacon Agent window and the self-test |
| BLE not visible on the phone | Use a BLE scanner app such as nRF Connect; update the laptop's Bluetooth driver if the self-test says unsupported |
| A window closes immediately | Open a Command Prompt in the folder and run the same `.bat` there to read the error |

**Production (HTTPS, for real phones and push):** see `docs\DEPLOYMENT.md`. In short: copy `.env.example` to `.env`, set the domain and secrets, then run `docker compose up -d --build`.
