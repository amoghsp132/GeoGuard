#!/bin/sh
# Prepares the database and secrets, then starts the server.
set -e

# Off-site backup configured (GEOGUARD_BACKUP_GITHUB_REPO or GEOGUARD_BACKUP_DIR)?
BACKUP=0
if [ -n "$GEOGUARD_BACKUP_GITHUB_REPO" ] || [ -n "$GEOGUARD_BACKUP_DIR" ]; then
  BACKUP=1
  # Hosts that wipe the disk (Render free) start empty: bring the newest copy back first.
  python manage.py db_backup --restore-if-empty
fi

python manage.py migrate --noinput

# First administrator (only when none exists and credentials are provided).
if [ -n "$GEOGUARD_ADMIN_USERNAME" ] && [ -n "$GEOGUARD_ADMIN_PASSWORD" ]; then
  python manage.py bootstrap_admin --if-missing --username "$GEOGUARD_ADMIN_USERNAME"
fi

# Optional: load the standard demo once (skipped when the database already has data,
# e.g. after a restore).
if [ "${GEOGUARD_LOAD_DEMO:-0}" = "1" ]; then
  python manage.py load_demo --if-empty
fi

# Optional showcase seed. Existing Render configs with GEOGUARD_LOAD_DEMO enabled
# also get the showcase unless explicitly disabled.
LOAD_SHOWCASE="${GEOGUARD_LOAD_SHOWCASE:-0}"
if [ "$LOAD_SHOWCASE" != "1" ] && [ "${GEOGUARD_LOAD_DEMO:-0}" = "1" ]; then
  LOAD_SHOWCASE=1
fi

# On hosts without shell access, newly created credentials are printed once to
# the service logs and can be retrieved from the host dashboard.
if [ "$LOAD_SHOWCASE" = "1" ]; then
  python manage.py seed_showcase_sites --create-accounts
fi

# Bind to the port the platform gives us (Render sets PORT).
if [ -n "$PORT" ] && [ "$1" = "daphne" ]; then
  set -- daphne -b 0.0.0.0 -p "$PORT" --proxy-headers core_backend.asgi:application
fi

if [ "$BACKUP" != "1" ]; then
  exec "$@"
fi

# With backup: run the server and the backup watcher side by side. On shutdown the
# server stops first (no more writes), then the watcher uploads a final copy.
set +e
"$@" &
SERVER=$!
python manage.py db_backup --watch &
WATCHER=$!

shutdown() {
  kill -TERM "$SERVER" 2>/dev/null
  wait "$SERVER"
  kill -TERM "$WATCHER" 2>/dev/null
  wait "$WATCHER"
  exit 0
}
trap shutdown TERM INT

wait "$SERVER"
CODE=$?
# The server stopped on its own (crash): save what we have, then exit with its code.
kill -TERM "$WATCHER" 2>/dev/null
wait "$WATCHER"
exit "$CODE"
