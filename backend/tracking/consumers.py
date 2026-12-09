import json
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

# Close codes (4000-4999 are application defined)
CLOSE_UNAUTHENTICATED = 4401
CLOSE_FORBIDDEN = 4403


def driver_group_name(vehicle_number):
    safe = ''.join(ch if ch.isalnum() else '_' for ch in str(vehicle_number or '').strip().upper())[:80]
    return f"driver_{safe}"


def _token_from_scope(scope):
    query = parse_qs(scope.get('query_string', b'').decode('latin-1'))
    values = query.get('token') or []
    return values[0] if values else ''


@database_sync_to_async
def _resolve(token):
    from .auth import get_role, resolve_token, ensure_profile

    resolved = resolve_token(token)
    if resolved is None:
        return None, None, ''
    user, _ = resolved
    profile = ensure_profile(user)
    return user, get_role(user), (profile.assigned_vehicle_number or '').strip().upper()


class SecurityConsumer(AsyncWebsocketConsumer):
    """
    Security Monitoring Dashboard stream: vehicle positions, warnings,
    and violations. Requires a security/admin token
    passed as ?token=...
    """
    room_group_name = 'security_room'

    async def connect(self):
        user, role, _ = await _resolve(_token_from_scope(self.scope))
        # Accept first so the browser receives the application close code.
        await self.accept()
        if user is None:
            await self.close(code=CLOSE_UNAUTHENTICATED)
            return
        if role not in ('ADMIN', 'SECURITY'):
            await self.close(code=CLOSE_FORBIDDEN)
            return
        self.joined = True
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.send(text_data=json.dumps({
            'type': 'CONNECTION_ESTABLISHED',
            'message': 'Connected to Real-Time Security Monitoring Broadcast'
        }))

    async def disconnect(self, close_code):
        if getattr(self, 'joined', False):
            await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not getattr(self, 'joined', False):
            return
        try:
            data = json.loads(text_data or '{}')
        except ValueError:
            return
        if isinstance(data, dict) and data.get('action') == 'PING':
            await self.send(text_data=json.dumps({'type': 'PONG'}))

    async def vehicle_update(self, event):
        await self.send(text_data=json.dumps({'type': 'VEHICLE_UPDATE', 'data': event['payload']}))



class DriverConsumer(AsyncWebsocketConsumer):
    """
    In-vehicle Driver Companion stream. Drivers may only subscribe to their
    assigned vehicle; security/admin may watch any vehicle.
    """

    async def connect(self):
        self.room_group_name = None
        self.vehicle_number = self.scope['url_route']['kwargs'].get('vehicle_number', '').strip().upper()
        user, role, assigned = await _resolve(_token_from_scope(self.scope))
        await self.accept()
        if user is None:
            await self.close(code=CLOSE_UNAUTHENTICATED)
            return
        if role == 'DRIVER' and self.vehicle_number != assigned:
            await self.close(code=CLOSE_FORBIDDEN)
            return
        self.room_group_name = driver_group_name(self.vehicle_number)
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.send(text_data=json.dumps({
            'type': 'DRIVER_CONNECTED',
            'vehicle_number': self.vehicle_number,
            'message': f'Active geofencing tracking enabled for {self.vehicle_number}'
        }))

    async def disconnect(self, close_code):
        if self.room_group_name:
            await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def driver_alert(self, event):
        await self.send(text_data=json.dumps({'type': 'HUD_ALERT', 'data': event['payload']}))
