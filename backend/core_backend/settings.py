"""
Django settings for GeoGuard.

GPS-based restricted-area warning, violation detection and bystander alerting.

Every deployment-specific value comes from environment variables (or a `.env`
file in the project root or the backend folder). With no configuration the
project runs in *development* mode, which is what the Windows launchers use.
Set GEOGUARD_ENV=production for a real deployment; see `.env.example`.
"""

import json
import logging
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent          # backend/
PROJECT_ROOT = BASE_DIR.parent                              # repository root


# ---------------------------------------------------------------------------
# Environment helpers
# ---------------------------------------------------------------------------

def _load_env_file(path):
    """Minimal .env loader: KEY=VALUE lines, # comments, optional quotes.

    Values already present in the real environment always win, so a `.env`
    file can never override what the process manager / container sets.
    """
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding='utf-8-sig').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        if key.startswith('export '):
            key = key[len('export '):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        os.environ.setdefault(key, value)


for _candidate in (PROJECT_ROOT / '.env', BASE_DIR / '.env'):
    _load_env_file(_candidate)


def env(name, default=''):
    value = os.environ.get(name)
    return default if value is None or value == '' else value


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None or value.strip() == '':
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')


def env_int(name, default):
    value = os.environ.get(name)
    if value is None or value.strip() == '':
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ImproperlyConfigured(f'{name} must be an integer, got {value!r}') from exc


def env_float(name, default):
    value = os.environ.get(name)
    if value is None or value.strip() == '':
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ImproperlyConfigured(f'{name} must be a number, got {value!r}') from exc


def env_list(name, default):
    value = os.environ.get(name)
    if value is None or value.strip() == '':
        return list(default)
    return [item.strip() for item in value.split(',') if item.strip()]


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

GEOGUARD_ENV = env('GEOGUARD_ENV', 'development').strip().lower()
IS_PRODUCTION = GEOGUARD_ENV == 'production'

DEBUG = env_bool('DJANGO_DEBUG', not IS_PRODUCTION)

_DEVELOPMENT_SECRET_KEY = 'django-insecure-3q_4-7*fyrme6w3gtir91+7d1ru*jssjadr!^au3$ije-wnvpm'
SECRET_KEY = env('DJANGO_SECRET_KEY')
if not SECRET_KEY:
    if IS_PRODUCTION:
        raise ImproperlyConfigured(
            'DJANGO_SECRET_KEY must be set in production. Generate one with: '
            'python -c "import secrets; print(secrets.token_urlsafe(50))"'
        )
    SECRET_KEY = _DEVELOPMENT_SECRET_KEY

ALLOWED_HOSTS = env_list(
    'DJANGO_ALLOWED_HOSTS',
    ['localhost', '127.0.0.1', '[::1]'] if IS_PRODUCTION else ['*'],
)
if '*' not in ALLOWED_HOSTS:
    # Local health checks (Docker HEALTHCHECK, launchers) always use these.
    ALLOWED_HOSTS += [h for h in ('localhost', '127.0.0.1') if h not in ALLOWED_HOSTS]
CSRF_TRUSTED_ORIGINS = env_list('DJANGO_CSRF_TRUSTED_ORIGINS', [])

DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

INSTALLED_APPS = [
    'daphne',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',
    'rest_framework',
    'channels',
    'tracking',
]

try:  # WhiteNoise serves the built React app + admin static files in production.
    import whitenoise  # noqa: F401
    _HAS_WHITENOISE = True
except ImportError:  # pragma: no cover - optional in development
    _HAS_WHITENOISE = False

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
]
if _HAS_WHITENOISE:
    MIDDLEWARE.append('whitenoise.middleware.WhiteNoiseMiddleware')
MIDDLEWARE += [
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core_backend.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'core_backend.wsgi.application'
ASGI_APPLICATION = 'core_backend.asgi.application'


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

_DATABASE_URL = env('DATABASE_URL', '')
_DB_ENGINE = env('GEOGUARD_DB_ENGINE', 'postgres' if _DATABASE_URL else 'sqlite').lower()


def _postgres_from_url(url):
    """Parse postgres://user:pass@host:port/dbname?sslmode=require (Neon, Supabase, Render)."""
    from urllib.parse import urlsplit, parse_qs, unquote
    parts = urlsplit(url)
    if parts.scheme not in ('postgres', 'postgresql'):
        raise ImproperlyConfigured('DATABASE_URL must start with postgres:// or postgresql://')
    query = {k: v[-1] for k, v in parse_qs(parts.query).items()}
    options = {'sslmode': query.get('sslmode', env('GEOGUARD_DB_SSLMODE', 'require'))}
    if query.get('channel_binding'):
        options['channel_binding'] = query['channel_binding']
    return {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': unquote(parts.path.lstrip('/')) or 'postgres',
        'USER': unquote(parts.username or ''),
        'PASSWORD': unquote(parts.password or ''),
        'HOST': parts.hostname or 'localhost',
        'PORT': str(parts.port or 5432),
        'CONN_MAX_AGE': env_int('GEOGUARD_DB_CONN_MAX_AGE', 60),
        'CONN_HEALTH_CHECKS': True,   # hosted Postgres may close idle connections
        # Safe with connection poolers (PgBouncer in transaction mode).
        'DISABLE_SERVER_SIDE_CURSORS': True,
        'OPTIONS': options,
    }


if _DB_ENGINE in ('postgres', 'postgresql') and _DATABASE_URL:
    DATABASES = {'default': _postgres_from_url(_DATABASE_URL)}
elif _DB_ENGINE in ('postgres', 'postgresql'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': env('GEOGUARD_DB_NAME', 'geoguard'),
            'USER': env('GEOGUARD_DB_USER', 'geoguard'),
            'PASSWORD': env('GEOGUARD_DB_PASSWORD'),
            'HOST': env('GEOGUARD_DB_HOST', 'localhost'),
            'PORT': env('GEOGUARD_DB_PORT', '5432'),
            'CONN_MAX_AGE': env_int('GEOGUARD_DB_CONN_MAX_AGE', 60),
        }
    }
elif _DB_ENGINE == 'sqlite':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': Path(env('GEOGUARD_SQLITE_PATH', str(BASE_DIR / 'db.sqlite3'))),
            'OPTIONS': {
                # Concurrent writers (tracking pings, SMS worker, agents) wait
                # instead of failing with "database is locked".
                'timeout': 20,
                'transaction_mode': 'IMMEDIATE',
                # synchronous=FULL: a save that returned OK survives a crash or power cut.
                'init_command': 'PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;',
            },
        }
    }
else:
    raise ImproperlyConfigured("GEOGUARD_DB_ENGINE must be 'sqlite' or 'postgres'.")


# ---------------------------------------------------------------------------
# Channels (WebSockets)
# ---------------------------------------------------------------------------

REDIS_URL = env('GEOGUARD_REDIS_URL')
if REDIS_URL:
    CHANNEL_LAYERS = {
        'default': {
            'BACKEND': 'channels_redis.core.RedisChannelLayer',
            'CONFIG': {'hosts': [REDIS_URL]},
        }
    }
else:
    # Single-process deployments (one Daphne process) do not need Redis.
    CHANNEL_LAYERS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}


# ---------------------------------------------------------------------------
# Auth, i18n
# ---------------------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': env_int('GEOGUARD_MIN_PASSWORD_LENGTH', 8)}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = env('GEOGUARD_TIME_ZONE', 'Asia/Kolkata')
USE_I18N = True
USE_TZ = True


# ---------------------------------------------------------------------------
# Static files and the built frontend
# ---------------------------------------------------------------------------

STATIC_URL = '/static/'
STATIC_ROOT = Path(env('GEOGUARD_STATIC_ROOT', str(BASE_DIR / 'staticfiles')))
FRONTEND_DIST_DIR = Path(env('GEOGUARD_FRONTEND_DIST', str(PROJECT_ROOT / 'frontend' / 'dist')))

if _HAS_WHITENOISE:
    STORAGES = {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
        'staticfiles': {
            'BACKEND': (
                'whitenoise.storage.CompressedManifestStaticFilesStorage'
                if not DEBUG else 'django.contrib.staticfiles.storage.StaticFilesStorage'
            ),
        },
    }
    if FRONTEND_DIST_DIR.is_dir():
        # Serves /assets/*, /sw.js, /favicon.svg and index.html at "/".
        WHITENOISE_ROOT = FRONTEND_DIST_DIR
        WHITENOISE_INDEX_FILE = True


# ---------------------------------------------------------------------------
# CORS / API
# ---------------------------------------------------------------------------

# In development the Vite dev server (port 5173) talks to Django (port 8000).
# In production the built frontend is served from the same origin, so no
# cross-origin access is needed unless you list origins explicitly.
CORS_ALLOW_ALL_ORIGINS = env_bool('GEOGUARD_CORS_ALLOW_ALL', not IS_PRODUCTION)
CORS_ALLOWED_ORIGINS = env_list('GEOGUARD_CORS_ALLOWED_ORIGINS', [])
CORS_ALLOW_CREDENTIALS = False
CORS_ALLOW_HEADERS = [
    'accept',
    'accept-encoding',
    'authorization',
    'content-type',
    'dnt',
    'origin',
    'user-agent',
    'x-csrftoken',
    'x-requested-with',
    'x-geoguard-agent-key',
]

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'tracking.auth.GeoGuardTokenAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ] + (['rest_framework.renderers.BrowsableAPIRenderer'] if DEBUG else []),
    'DEFAULT_THROTTLE_RATES': {
        'login': env('GEOGUARD_THROTTLE_LOGIN', '20/min'),
        'register': env('GEOGUARD_THROTTLE_REGISTER', '10/hour'),
        'public': env('GEOGUARD_THROTTLE_PUBLIC', '120/min'),
        'push_subscribe': env('GEOGUARD_THROTTLE_PUSH_SUBSCRIBE', '20/hour'),
        'agent': env('GEOGUARD_THROTTLE_AGENT', '240/min'),
    },
    'EXCEPTION_HANDLER': 'tracking.api_errors.api_exception_handler',
}

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'geoguard',
    }
}


# ---------------------------------------------------------------------------
# Security headers (production)
# ---------------------------------------------------------------------------

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'

if env_bool('GEOGUARD_BEHIND_HTTPS_PROXY', IS_PRODUCTION):
    # Caddy / nginx terminate TLS and forward X-Forwarded-Proto.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

_HTTPS = env_bool('GEOGUARD_HTTPS', IS_PRODUCTION)
SESSION_COOKIE_SECURE = _HTTPS
CSRF_COOKIE_SECURE = _HTTPS
SECURE_SSL_REDIRECT = env_bool('GEOGUARD_SSL_REDIRECT', False)
SECURE_HSTS_SECONDS = env_int('GEOGUARD_HSTS_SECONDS', 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('GEOGUARD_HSTS_INCLUDE_SUBDOMAINS', False)
SECURE_HSTS_PRELOAD = False
# Behind a reverse proxy the redirect is handled by the proxy; /api/health/
# must stay reachable over plain HTTP for container health checks.
SECURE_REDIRECT_EXEMPT = [r'^api/health/$']


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOG_LEVEL = env('GEOGUARD_LOG_LEVEL', 'INFO').upper()
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'plain': {'format': '%(asctime)s %(levelname)s %(name)s: %(message)s'},
    },
    'handlers': {
        'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'},
    },
    'root': {'handlers': ['console'], 'level': LOG_LEVEL},
    'loggers': {
        'django.request': {'handlers': ['console'], 'level': 'WARNING', 'propagate': False},
        'daphne': {'handlers': ['console'], 'level': 'WARNING', 'propagate': False},
        # Bots probing random Host headers: log one line, not a traceback.
        'django.security.DisallowedHost': {'handlers': ['console'], 'level': 'CRITICAL', 'propagate': False},
    },
}


# ---------------------------------------------------------------------------
# Routing engine
# ---------------------------------------------------------------------------

# Public OSRM demo server by default; point this at your own OSRM instance
# (e.g. http://localhost:5000) for production use.
OSRM_BASE_URL = env('GEOGUARD_OSRM_BASE_URL', 'https://router.project-osrm.org')
OSRM_TIMEOUT_SECONDS = env_float('GEOGUARD_OSRM_TIMEOUT_SECONDS', 3.0)


# ---------------------------------------------------------------------------
# GeoGuard application settings
# ---------------------------------------------------------------------------

def _load_vapid_file():
    """`manage.py generate_vapid_keys` writes this file (kept out of git)."""
    path = Path(env('GEOGUARD_VAPID_FILE', str(BASE_DIR / 'vapid_keys.json')))
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        logging.getLogger(__name__).warning('Could not read VAPID key file %s', path)
        return {}


_vapid = _load_vapid_file()

GEOGUARD = {
    'SITE_NAME': env('GEOGUARD_SITE_NAME', 'GeoGuard'),
    # Port Daphne listens on, and whether it accepts LAN connections
    # (run_backend.bat lan / start_system.bat lan). Used for the phone URLs
    # shown in the Bystander Alerts console.
    'LAN_PORT': env_int('GEOGUARD_LAN_PORT', 8000),
    'LAN_MODE': env_bool('GEOGUARD_LAN_MODE', False),
    # Public URL of this deployment, e.g. https://alerts.example.com.
    # Used in SMS texts ("details: <url>/alert/") and shown to operators.
    'PUBLIC_BASE_URL': env('GEOGUARD_PUBLIC_BASE_URL', '').rstrip('/'),

    # Accounts
    'PUBLIC_SIGNUP': env_bool('GEOGUARD_PUBLIC_SIGNUP', True),
    'TOKEN_TTL_HOURS': env_int('GEOGUARD_TOKEN_TTL_HOURS', 12),
    'LOGIN_MAX_FAILURES': env_int('GEOGUARD_LOGIN_MAX_FAILURES', 5),
    'LOGIN_LOCKOUT_MINUTES': env_int('GEOGUARD_LOGIN_LOCKOUT_MINUTES', 15),

    # Development helpers. The demo seed endpoint creates the accounts listed
    # in cred.txt, so it must stay off in production.
    'ENABLE_DEMO_SEED': env_bool('GEOGUARD_ENABLE_DEMO_SEED', not IS_PRODUCTION),

    # Whether anonymous visitors may download zone polygons (needed by the
    # on-phone GPS warning on the landing page).
    'PUBLIC_ZONE_GEOMETRY': env_bool('GEOGUARD_PUBLIC_ZONE_GEOMETRY', True),

    'ALERTS': {
        # Channels used automatically when a vehicle breaches a zone.
        # Allowed: web, push, sms, wifi, ble. Empty string disables auto alerts.
        'AUTO_ON_VIOLATION_CHANNELS': env_list('GEOGUARD_AUTO_BROADCAST_CHANNELS', ['web', 'push']),
        'AUTO_COOLDOWN_SECONDS': env_int('GEOGUARD_AUTO_BROADCAST_COOLDOWN_SECONDS', 300),
        'AUTO_DURATION_MINUTES': env_int('GEOGUARD_AUTO_BROADCAST_MINUTES', 15),
        'MAX_DURATION_MINUTES': env_int('GEOGUARD_MAX_BROADCAST_MINUTES', 24 * 60),

        # SMS
        'SMS_PROVIDER': env('GEOGUARD_SMS_PROVIDER', 'console').lower(),
        'SMS_MAX_RECIPIENTS': env_int('GEOGUARD_SMS_MAX_RECIPIENTS', 200),
        'SMS_DEFAULT_COUNTRY_CODE': env('GEOGUARD_SMS_DEFAULT_COUNTRY_CODE', '+91'),
        'SMS_SEND_INTERVAL_SECONDS': env_float('GEOGUARD_SMS_SEND_INTERVAL_SECONDS', 1.0),
        'SMS_TIMEOUT_SECONDS': env_float('GEOGUARD_SMS_TIMEOUT_SECONDS', 15.0),
        # android_gateway: "SMS Gateway for Android" app in Local Server mode
        'SMS_GATEWAY_URL': env('GEOGUARD_SMS_GATEWAY_URL', '').rstrip('/'),
        'SMS_GATEWAY_PATH': env('GEOGUARD_SMS_GATEWAY_PATH', '/message'),
        'SMS_GATEWAY_USERNAME': env('GEOGUARD_SMS_GATEWAY_USERNAME'),
        'SMS_GATEWAY_PASSWORD': env('GEOGUARD_SMS_GATEWAY_PASSWORD'),
        # twilio
        'TWILIO_ACCOUNT_SID': env('GEOGUARD_TWILIO_ACCOUNT_SID'),
        'TWILIO_AUTH_TOKEN': env('GEOGUARD_TWILIO_AUTH_TOKEN'),
        'TWILIO_FROM_NUMBER': env('GEOGUARD_TWILIO_FROM_NUMBER'),

        # Web Push (VAPID). Generate with: python manage.py generate_vapid_keys
        'VAPID_PUBLIC_KEY': env('GEOGUARD_VAPID_PUBLIC_KEY', _vapid.get('public_key', '')),
        'VAPID_PRIVATE_KEY': env('GEOGUARD_VAPID_PRIVATE_KEY', _vapid.get('private_key', '')),
        'VAPID_SUBJECT': env('GEOGUARD_VAPID_SUBJECT', _vapid.get('subject', 'mailto:admin@example.com')),
        'PUSH_TTL_SECONDS': env_int('GEOGUARD_PUSH_TTL_SECONDS', 3600),

        # On-site beacon agents (Wi-Fi SSID + BLE radios)
        'AGENT_OFFLINE_AFTER_SECONDS': env_int('GEOGUARD_AGENT_OFFLINE_AFTER_SECONDS', 45),
        # 0xFFFF is the Bluetooth SIG "reserved for testing" company ID.
        # Replace with your own assigned company ID for a commercial product.
        'BLE_COMPANY_ID': env_int('GEOGUARD_BLE_COMPANY_ID', 0xFFFF),
    },
}


# ---------------------------------------------------------------------------
# SQLite off-site backup (keeps data on hosts whose disk is wiped, e.g. Render free)
# ---------------------------------------------------------------------------
# Either a private GitHub repository (latest copies kept as release assets) or a
# folder (a mounted disk, OneDrive/Google Drive folder, USB drive...).
GEOGUARD_BACKUP = {
    'GITHUB_REPO': env('GEOGUARD_BACKUP_GITHUB_REPO'),        # owner/name, must be PRIVATE
    'GITHUB_TOKEN': env('GEOGUARD_BACKUP_GITHUB_TOKEN'),
    'GITHUB_TAG': env('GEOGUARD_BACKUP_GITHUB_TAG', 'geoguard-db-backup'),
    'DIR': env('GEOGUARD_BACKUP_DIR'),
    'INTERVAL_SECONDS': env_int('GEOGUARD_BACKUP_INTERVAL_SECONDS', 60),
    'KEEP': env_int('GEOGUARD_BACKUP_KEEP', 3),
}
