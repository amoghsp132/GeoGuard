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

Free-plan behaviour:
- The service sleeps after 15 minutes without visitors; the first visit after
  that takes about a minute. Open the link a minute before you show it.
- The disk is wiped on every restart, so the college demo (zones, people,
  vehicles, rules) is loaded fresh each time and earlier incidents disappear.
- Beacon agent and Wi-Fi/BLE beacons need the laptop near the zone; they are
  not part of the hosted demo.

## B. Temporary link from your laptop (Cloudflare quick tunnel)

1. `winget install --id Cloudflare.cloudflared` (once).
2. Start GeoGuard (`run_production.bat`).
3. In another window: `cloudflared tunnel --url http://localhost:8000`
4. Share the `https://….trycloudflare.com` link it prints. It works while the
   laptop and both windows stay open; the address changes every time.
