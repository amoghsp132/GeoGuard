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

exec "$@"
