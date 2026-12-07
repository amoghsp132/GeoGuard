"""
ASGI entry point (Daphne): HTTP + WebSockets.
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core_backend.settings')
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402
from django.conf import settings  # noqa: E402

import tracking.routing  # noqa: E402
from tracking.alerts.maintenance import start_background_maintenance  # noqa: E402

websocket_app = URLRouter(tracking.routing.websocket_urlpatterns)
if not settings.DEBUG:
    # Reject cross-site WebSocket connections in production.
    websocket_app = AllowedHostsOriginValidator(websocket_app)

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": websocket_app,
})

# Expires timed broadcasts and notifies listeners even when nobody polls.
start_background_maintenance()
