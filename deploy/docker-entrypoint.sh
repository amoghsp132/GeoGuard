#!/bin/sh
# Prepares the database and secrets, then starts the server.
set -e

python manage.py migrate --noinput

# Web Push keys are generated once and kept on the data volume.
if [ -z "$GEOGUARD_VAPID_PRIVATE_KEY" ] && [ ! -f "${GEOGUARD_VAPID_FILE:-/data/vapid_keys.json}" ]; then
  python manage.py generate_vapid_keys --subject "${GEOGUARD_VAPID_SUBJECT:-mailto:admin@example.com}"
fi

# First administrator (only when none exists and credentials are provided).
if [ -n "$GEOGUARD_ADMIN_USERNAME" ] && [ -n "$GEOGUARD_ADMIN_PASSWORD" ]; then
  python manage.py bootstrap_admin --if-missing --username "$GEOGUARD_ADMIN_USERNAME"
fi

# Optional: load the college demo (hosted demo servers such as Render free tier,
# whose disk is reset on every restart).
if [ "${GEOGUARD_LOAD_DEMO:-0}" = "1" ]; then
  python manage.py load_demo --if-empty
fi

# Bind to the port the platform gives us (Render sets PORT).
if [ -n "$PORT" ] && [ "$1" = "daphne" ]; then
  exec daphne -b 0.0.0.0 -p "$PORT" --proxy-headers core_backend.asgi:application
fi

exec "$@"
