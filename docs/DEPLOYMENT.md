# Deploying GeoGuard for a property

A production GeoGuard installation has two parts:

1. **The server**: dashboard, API, WebSockets, bystander alert page. It runs once,
   either on a small cloud server/VPS (recommended: reachable from phones anywhere,
   HTTPS, push notifications) or on a PC at the property.
2. **Beacon agents** (optional): one Windows PC or laptop near each restricted
   zone that should broadcast Wi-Fi/BLE warnings. Agents connect *out* to the
   server, so they work behind any router.

Everything is configured through environment variables or a `.env` file. See
[`.env.example`](../.env.example) for every setting.

---

## Option A: Docker on a Linux server (recommended)

Requirements: a server with Docker Compose, a domain name pointing to it, and
ports 80 and 443 open.

```bash
git clone <your repository> geoguard && cd geoguard
cp .env.example .env
# edit .env: DJANGO_SECRET_KEY, GEOGUARD_DOMAIN, DJANGO_ALLOWED_HOSTS,
#            DJANGO_CSRF_TRUSTED_ORIGINS, GEOGUARD_PUBLIC_BASE_URL,
#            GEOGUARD_ADMIN_USERNAME / GEOGUARD_ADMIN_PASSWORD, SMS provider
docker compose up -d --build
docker compose logs -f geoguard
```

On the first start, the container:

- applies database migrations (SQLite on the `geoguard-data` volume);
- generates Web Push (VAPID) keys and stores them on the volume;
- creates the first administrator from `GEOGUARD_ADMIN_*` if no admin exists.

Caddy obtains and renews the HTTPS certificate. Open `https://<domain>/` and sign in.
After the first start, remove `GEOGUARD_ADMIN_PASSWORD` from `.env`.

Update to a new version:

```bash
git pull && docker compose up -d --build
```

### Backups

All state is in the `geoguard-data` volume (`db.sqlite3`, `vapid_keys.json`).

```bash
docker compose exec geoguard python -c "import sqlite3; s=sqlite3.connect('/data/db.sqlite3'); d=sqlite3.connect('/data/backup.sqlite3'); s.backup(d); d.close()"
docker compose cp geoguard:/data/backup.sqlite3 ./geoguard-backup-$(date +%F).sqlite3
```

Keep `vapid_keys.json` with the backup. New keys invalidate every phone's push
subscription.

---

## Option B: a Windows PC at the property

Use this when there is no cloud server. The PC must stay on.

1. Install **Python 3.12+** and **Node.js 20+**.
2. Run `setup_windows.bat` (creates `venv`, installs the packages).
3. `copy .env.example .env` and edit it. For a LAN-only installation:

   ```ini
   GEOGUARD_ENV=production
   DJANGO_SECRET_KEY=<long random string>
   DJANGO_ALLOWED_HOSTS=192.168.1.20,geoguard.local
   GEOGUARD_HTTPS=false
   GEOGUARD_BEHIND_HTTPS_PROXY=false
   GEOGUARD_HSTS_SECONDS=0
   GEOGUARD_PUBLIC_BASE_URL=http://192.168.1.20:8000
   ```

   Then `set GEOGUARD_BIND=0.0.0.0` before starting, or put it in a wrapper script.
4. Run `run_production.bat`. It builds the dashboard, migrates, collects static
   files, creates VAPID keys and asks for the first admin account if none exists.
5. Start it automatically: Task Scheduler → *Create Task* → trigger *At startup*,
   action `run_production.bat`, option *Run whether user is logged on or not*.
6. Allow inbound TCP 8000 in Windows Firewall (administrator Command Prompt):

   ```bat
   netsh advfirewall firewall add rule name="GeoGuard 8000" dir=in action=allow protocol=TCP localport=8000
   ```

**HTTPS on Windows** (needed for push notifications and phone GPS): install
[Caddy](https://caddyserver.com/), keep `GEOGUARD_BIND=127.0.0.1` and run
`caddy reverse-proxy --from alerts.example.com --to 127.0.0.1:8000`. Then use
the HTTPS settings from Option A in `.env`.

Back up `backend\db.sqlite3` and `backend\vapid_keys.json` while the server is
stopped, or with the Python snippet from Option A.

---

## Beacon agents

For each restricted zone that should get Wi-Fi/BLE warnings:

1. Dashboard → **Bystander Alerts → Beacon agents → Add beacon agent**.
2. Copy the `beacon_agent` folder to a Windows PC near the zone, save the shown
   config as `beacon_agent\agent_config.json` (set `server_url` to your public URL).
3. `run_agent.bat --self-test`, then `run_agent.bat`. Use Task Scheduler (*At log on*)
   to start it automatically.

Agents need Python 3.8+ (no packages) and Windows 10/11. The PC must have some
network connection, because Windows only starts Mobile Hotspot when there is a
connection to share. A phone tethered by USB is enough.

---

## Production checklist

- [ ] `GEOGUARD_ENV=production`, a unique `DJANGO_SECRET_KEY`, correct
      `DJANGO_ALLOWED_HOSTS` / `DJANGO_CSRF_TRUSTED_ORIGINS`.
- [ ] HTTPS in front (Caddy). `GEOGUARD_HSTS_SECONDS` set once HTTPS works.
- [ ] `GEOGUARD_ENABLE_DEMO_SEED=false` (default in production). The accounts in
      `cred.txt` must not exist on a real server.
- [ ] A personal admin account; security staff added under **Admin Panel → Users**
      (self sign-ups for security/admin wait for approval).
- [ ] SMS provider configured and tested with a small alert to your own number.
- [ ] Your own OSRM server (`GEOGUARD_OSRM_BASE_URL`); the public demo server has
      no service guarantee. GeoGuard falls back to a distance estimate if OSRM is down.
- [ ] Backups scheduled; restore tested once.
- [ ] Zone outlines checked on the map; warning distances tested with the route simulator.
- [ ] Alert page link or QR code posted at the zone entrances.

## Operations

- Health check: `GET /api/health/` → `{"status": "ok"}` (used by Docker).
- Data retention runs automatically every 6 hours (telemetry older than 30 days,
  login audit older than 180 days, expired sessions). Run it manually with
  `python manage.py purge_old_data --telemetry-days 30`.
- Django's admin site is at `/django-admin/` (administrators only).
- Login protection: 5 failed attempts lock an account for 15 minutes; sign-in and
  sign-up are rate limited per IP.
- Sessions are bearer tokens valid for `GEOGUARD_TOKEN_TTL_HOURS` (default 12).
  Deactivating a user or resetting the password signs them out everywhere.

## Scaling notes

One Daphne process with SQLite handles a property with dozens of vehicles and
hundreds of alert-page listeners. For more:

- Use PostgreSQL (`GEOGUARD_DB_ENGINE=postgres`, `pip install "psycopg[binary]"`).
- Run several Daphne processes behind the proxy with Redis for WebSockets
  (`GEOGUARD_REDIS_URL`, `pip install channels-redis`).
