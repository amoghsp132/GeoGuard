# Hosting GeoGuard online

Two ways to give someone a link. Both give HTTPS, so phone GPS and push
notifications work.

## A. Permanent link on Render (free) — for the guide / panel

1. Push the latest code to GitHub (`push_to_github.bat`).
2. Sign in at https://render.com with your GitHub account.
3. **New → Blueprint**, choose the GeoGuard repository. Render reads `render.yaml`.
4. Fill in the three passwords it asks for:
   - `GEOGUARD_DEMO_ADMIN_PASSWORD` (login `admin`)
   - `GEOGUARD_DEMO_SECURITY_PASSWORD` (login `security`)
   - `GEOGUARD_DEMO_DRIVER_PASSWORD` (login `driver`, field user STU-1021)
5. **Apply.** The first build takes about 5–10 minutes. The link looks like
   `https://geoguard-xxxx.onrender.com`.

### Keep every change across restarts (SQLite + private GitHub backup)

Render's free disk is wiped whenever the service sleeps or redeploys. GeoGuard
keeps its SQLite database anyway by copying it to a **private** GitHub
repository you own:

- on every start, if the disk is empty, the newest copy is downloaded first;
- while running, a copy is uploaded within a minute of any change (new
  credentials, password resets, zones/fences, access rules, incidents...);
- when Render stops the service, a final copy is uploaded before it exits.
  The last 3 copies are kept, so one damaged copy never loses everything.

Setup (once, about 5 minutes):

1. GitHub → **New repository** → name `geoguard-data`, **Private**, tick
   **Add a README file** → Create.
2. GitHub → Settings → Developer settings → **Fine-grained personal access
   tokens** → Generate new token. Repository access: **Only select
   repositories → geoguard-data**. Permissions → Repository → **Contents:
   Read and write**. Expiration: as long as you need (e.g. 1 year). Copy the token.
3. Render → geoguard service → **Environment**:
   - `GEOGUARD_BACKUP_GITHUB_REPO` = `your-github-username/geoguard-data`
   - `GEOGUARD_BACKUP_GITHUB_TOKEN` = the token
   → **Save, rebuild and deploy**.
4. Check: the repository's **Releases** page shows "GeoGuard database backups"
   with a `geoguard-db-....sqlite3.gz` file a minute after you change something.

The repository must stay private: the file contains password hashes and
location history. The app refuses to upload to a public repository.

What can still be lost: if the server crashes hard (not a normal sleep or
redeploy), changes from the last minute or less. Set
`GEOGUARD_BACKUP_INTERVAL_SECONDS` lower (minimum 5) to shrink that window.

Useful commands (in `backend`): `python manage.py db_backup --list`,
`--now` (upload now), `--restore-force` (replace the local database with the
newest copy; stop the server first).

On the laptop the database file `backend/db.sqlite3` already persists. To also
keep copies elsewhere, set `GEOGUARD_BACKUP_DIR` to a folder (e.g. your
OneDrive folder) and run `python manage.py db_backup --watch` next to the server.

Optional, so phones subscribed to push alerts keep working after a restart:
on your laptop run `python manage.py generate_vapid_keys` in `backend`, then
copy `public_key` and `private_key` from `backend/vapid_keys.json` into the
Render variables `GEOGUARD_VAPID_PUBLIC_KEY` and `GEOGUARD_VAPID_PRIVATE_KEY`.
Never commit that file.

Alternative to the GitHub backup: set `DATABASE_URL` to a hosted Postgres
database (e.g. Neon free plan); then the backup is not needed.

Free-plan behaviour:
- The service sleeps after 15 minutes without visitors; the first visit after
  that takes about a minute. Open the link a minute before you show it.
- Without the GitHub backup (or `DATABASE_URL`) the disk is wiped: the
  college demo is reloaded on every start and earlier changes disappear.
- Beacon agent and Wi-Fi/BLE beacons need the laptop near the zone; they are
  not part of the hosted demo.

## B. Temporary link from your laptop (Cloudflare quick tunnel)

1. `winget install --id Cloudflare.cloudflared` (once).
2. Start GeoGuard (`run_production.bat`).
3. In another window: `cloudflared tunnel --url http://localhost:8000`
4. Share the `https://….trycloudflare.com` link it prints. It works while the
   laptop and both windows stay open; the address changes every time.
