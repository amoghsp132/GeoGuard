"""Server side of the on-site beacon agents (Wi-Fi SSID + BLE radios)."""

import json
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from ..auth import AGENT_KEY_PREFIX, client_ip, hash_secret

AGENT_HEADER = 'HTTP_X_GEOGUARD_AGENT_KEY'
MAX_STATE_BYTES = 8000


def _alerts():
    return settings.GEOGUARD['ALERTS']


def generate_agent_key():
    raw = AGENT_KEY_PREFIX + secrets.token_urlsafe(32)
    return raw, raw[:12], hash_secret(raw)


def authenticate_agent(request):
    from ..models import BeaconNode

    raw = request.META.get(AGENT_HEADER, '').strip()
    if not raw.startswith(AGENT_KEY_PREFIX) or len(raw) > 200:
        return None
    return BeaconNode.objects.filter(key_hash=hash_secret(raw), is_enabled=True).first()


def node_is_online(node):
    if not node.last_seen_at:
        return False
    return timezone.now() - node.last_seen_at <= timedelta(seconds=_alerts()['AGENT_OFFLINE_AFTER_SECONDS'])


def nodes_for_zone(zone_id):
    """Enabled nodes covering a zone (nodes with no zones cover everything)."""
    from ..models import BeaconNode

    result = []
    for node in BeaconNode.objects.filter(is_enabled=True).prefetch_related('zones'):
        zone_ids = {zone.id for zone in node.zones.all()}
        if not zone_ids or (zone_id is not None and zone_id in zone_ids):
            result.append(node)
    return result


def _covers(node, broadcast):
    zone_ids = set(node.zones.values_list('id', flat=True))
    return not zone_ids or broadcast.zone_id in zone_ids


def desired_state(node):
    """What the agent's radios should be doing right now."""
    from .service import live_broadcasts, rank_for_agent

    candidates = [
        b for b in live_broadcasts().select_related('zone')
        if ('wifi' in b.channels or 'ble' in b.channels) and _covers(node, b)
    ]
    if not candidates:
        return {'broadcast': None}
    broadcast = max(candidates, key=rank_for_agent)
    state = {
        'broadcast': {
            'id': broadcast.id,
            'level': broadcast.level,
            'title': broadcast.title,
            'zone_name': broadcast.zone_name,
            'expires_at': broadcast.expires_at.isoformat() if broadcast.expires_at else None,
            'wifi': None,
            'ble': None,
        }
    }
    if 'wifi' in broadcast.channels and node.wifi_enabled:
        state['broadcast']['wifi'] = {
            'ssid': broadcast.ssid,
            'passphrase': node.hotspot_passphrase or None,
        }
    if 'ble' in broadcast.channels and node.ble_enabled:
        state['broadcast']['ble'] = {
            'company_id': int(_alerts()['BLE_COMPANY_ID']),
            'payload_hex': broadcast.ble_payload_hex,
        }
    return state


def _bounded_dict(value):
    if not isinstance(value, dict):
        return {}
    try:
        encoded = json.dumps(value)
    except (TypeError, ValueError):
        return {}
    if len(encoded) > MAX_STATE_BYTES:
        return {'error': 'state too large'}
    return value


def record_heartbeat(node, request, data):
    node.last_seen_at = timezone.now()
    node.last_ip = client_ip(request)
    node.agent_version = str(data.get('agent_version', ''))[:40]
    node.hostname = str(data.get('hostname', ''))[:120]
    node.platform = str(data.get('platform', ''))[:120]
    node.capabilities = _bounded_dict(data.get('capabilities'))
    node.radio_state = _bounded_dict(data.get('radio_state'))
    applied = data.get('applied_broadcast_id')
    node.applied_broadcast_id = applied if isinstance(applied, int) else None
    node.save(update_fields=[
        'last_seen_at', 'last_ip', 'agent_version', 'hostname', 'platform',
        'capabilities', 'radio_state', 'applied_broadcast_id', 'updated_at',
    ])


def serialize_node(node, include_secret_hint=True):
    return {
        'id': node.id,
        'name': node.name,
        'zone_ids': list(node.zones.values_list('id', flat=True)),
        'zone_names': list(node.zones.values_list('name', flat=True)),
        'is_enabled': node.is_enabled,
        'wifi_enabled': node.wifi_enabled,
        'ble_enabled': node.ble_enabled,
        'has_hotspot_passphrase': bool(node.hotspot_passphrase),
        'notes': node.notes,
        'key_prefix': node.key_prefix if include_secret_hint else None,
        'online': node_is_online(node),
        'last_seen_at': node.last_seen_at.isoformat() if node.last_seen_at else None,
        'last_ip': node.last_ip,
        'agent_version': node.agent_version,
        'hostname': node.hostname,
        'platform': node.platform,
        'capabilities': node.capabilities,
        'radio_state': node.radio_state,
        'applied_broadcast_id': node.applied_broadcast_id,
        'created_at': node.created_at.isoformat(),
    }
