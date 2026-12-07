# syntax=docker/dockerfile:1
# GeoGuard: Django + Channels (Daphne) serving the API, WebSockets, the
# bystander alert page and the built React dashboard from one container.

FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GEOGUARD_ENV=production \
    GEOGUARD_SQLITE_PATH=/data/db.sqlite3 \
    GEOGUARD_VAPID_FILE=/data/vapid_keys.json \
    GEOGUARD_STATIC_ROOT=/app/staticfiles \
    GEOGUARD_FRONTEND_DIST=/app/frontend/dist
WORKDIR /app/backend

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist
RUN DJANGO_SECRET_KEY=collectstatic-only python manage.py collectstatic --noinput

COPY deploy/docker-entrypoint.sh /usr/local/bin/geoguard-entrypoint
RUN sed -i "s/\r$//" /usr/local/bin/geoguard-entrypoint \
    && chmod 0755 /usr/local/bin/geoguard-entrypoint \
    && useradd --system --uid 10001 --home /data geoguard \
    && mkdir -p /data && chown geoguard /data
USER geoguard
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health/', timeout=4).status == 200 else 1)"

ENTRYPOINT ["geoguard-entrypoint"]
CMD ["daphne", "-b", "0.0.0.0", "-p", "8000", "--proxy-headers", "core_backend.asgi:application"]
