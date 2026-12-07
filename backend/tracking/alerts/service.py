"""Bystander broadcast lifecycle: start, supersede, end, expire, auto-trigger."""

import logging
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from . import text
from .sms import queue_sms
from .webpush import queue_push

logger = logging.getLogger(__name__)

PUBLIC_GROUP = 'public_alerts'
SECURITY_GROUP = 'security_room'
LEVEL_RANK = {'INFO': 0, 'WARNING': 1, 'CRITICAL': 2}


class BroadcastError(ValueError):
    """Invalid broadcast request (shown to the operator)."""


def _alerts():
    return settings.GEOGUARD['ALERTS']


# ---------------------------------------------------------------------------
# Queries
# ---------------------------------------------------------------------------

def live_broadcasts():
    from ..models import BystanderBroadcast

    now = timezone.now()
    return BystanderBroadcast.objects.filter(status='ACTIVE').filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    )


def expire_due_broadcasts():
    """Mark broadcasts past their end time as EXPIRED and notify listeners."""
    from ..models import BystanderBroadcast

    now = timezone.now()
    due = list(BystanderBroadcast.objects.filter(status='ACTIVE', expires_at__isnull=False, expires_at__lte=now))
    for broadcast in due:
        updated = BystanderBroadcast.objects.filter(pk=broadcast.pk, status='ACTIVE').update(
            status='EXPIRED', ended_at=broadcast.expires_at
        )
        if updated:
            broadcast.status = 'EXPIRED'
            broadcast.ended_at = broadcast.expires_at
            _notify_ended(broadcast)
    return len(due)


# ---------------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------------

def serialize_broadcast(broadcast, public=False):
    data = {
        'id': broadcast.id,
        'zone_id': broadcast.zone_id,
        'zone_name': broadcast.zone_name,
        'level': broadcast.level,
        'title': broadcast.title,
        'message': broadcast.message,
        'status': broadcast.status,
        'is_live': broadcast.is_live,
        'started_at': broadcast.started_at.isoformat(),
        'expires_at': broadcast.expires_at.isoformat() if broadcast.expires_at else None,
        'ended_at': broadcast.ended_at.isoformat() if broadcast.ended_at else None,
    }
    if public:
        return data
    data.update({
        'channels': broadcast.channels,
        'trigger': broadcast.trigger,
        'ssid': broadcast.ssid,
        'sms_text': broadcast.sms_text,
        'sms_audience': broadcast.sms_audience,
        'sms_radius_meters': broadcast.sms_radius_meters,
        'ble_payload_hex': broadcast.ble_payload_hex,
        'violation_id': broadcast.violation_id,
        'created_by': broadcast.created_by.username if broadcast.created_by else None,
        'ended_by': broadcast.ended_by.username if broadcast.ended_by else None,
        'results': broadcast.results or {},
    })
    return data


# ---------------------------------------------------------------------------
# Realtime fan-out
# ---------------------------------------------------------------------------

def _group_send(group, message):
    layer = get_channel_layer()
    if layer is None:
        return
    try:
        async_to_sync(layer.group_send)(group, message)
    except Exception:  # realtime is best effort; the database is the source of truth
        logger.exception('Could not publish to %s', group)


def _notify_started(broadcast):
    _group_send(PUBLIC_GROUP, {'type': 'broadcast_event', 'event': 'BROADCAST',
                               'payload': serialize_broadcast(broadcast, public=True)})
    _group_send(SECURITY_GROUP, {'type': 'broadcast_update', 'payload': serialize_broadcast(broadcast)})


def _notify_ended(broadcast):
    _group_send(PUBLIC_GROUP, {'type': 'broadcast_event', 'event': 'BROADCAST_ENDED',
                               'payload': serialize_broadcast(broadcast, public=True)})
    _group_send(SECURITY_GROUP, {'type': 'broadcast_update', 'payload': serialize_broadcast(broadcast)})


def update_results(broadcast_id, channel, values):
    """Merge delivery counters for one channel (safe from worker threads)."""
    from ..models import BystanderBroadcast

    with transaction.atomic():
        broadcast = BystanderBroadcast.objects.select_for_update().filter(pk=broadcast_id).first()
        if broadcast is None:
            return
        results = dict(broadcast.results or {})
        merged = dict(results.get(channel) or {})
        merged.update(values)
        results[channel] = merged
        broadcast.results = results
        broadcast.save(update_fields=['results'])
    _group_send(SECURITY_GROUP, {'type': 'broadcast_update', 'payload': serialize_broadcast(broadcast)})


# ---------------------------------------------------------------------------
# Start / end
# ---------------------------------------------------------------------------

def _validate_channels(channels):
    from ..models import BystanderBroadcast

    if not isinstance(channels, (list, tuple)):
        raise BroadcastError('channels must be a list.')
    cleaned = []
    for channel in channels:
        channel = str(channel).strip().lower()
        if channel not in BystanderBroadcast.ALL_CHANNELS:
            raise BroadcastError(f'Unknown channel "{channel}". Use: {", ".join(BystanderBroadcast.ALL_CHANNELS)}.')
        if channel not in cleaned:
            cleaned.append(channel)
    # The live page always shows active broadcasts, so "web" is implicit.
    if BystanderBroadcast.CHANNEL_WEB not in cleaned:
        cleaned.insert(0, BystanderBroadcast.CHANNEL_WEB)
    return cleaned


def _radio_summary(broadcast):
    from .agents import nodes_for_zone, node_is_online

    nodes = list(nodes_for_zone(broadcast.zone_id))
    summary = {}
    for channel, flag in (('wifi', 'wifi_enabled'), ('ble', 'ble_enabled')):
        if channel not in broadcast.channels:
            continue
        eligible = [n for n in nodes if getattr(n, flag)]
        online = [n for n in eligible if node_is_online(n)]
        summary[channel] = {
            'nodes_targeted': len(eligible),
            'nodes_online': len(online),
            'state': 'waiting_for_agents' if online else 'no_online_agents',
        }
    return summary


def start_broadcast(*, zone=None, title='', message='', level='', channels=('web',), created_by=None,
                    trigger='MANUAL', duration_minutes=None, ssid='', sms_audience='NEARBY',
                    sms_radius_meters=2000, violation=None):
    from ..models import BystanderBroadcast

    channels = _validate_channels(list(channels))
    level = (level or text.level_for_zone(zone)).upper()
    if level not in text.LEVEL_CODES:
        raise BroadcastError('level must be INFO, WARNING or CRITICAL.')
    title = text.clean_line(title, text.TITLE_MAX) or text.default_title(zone, trigger)
    message = text.clean_line(message, text.MESSAGE_MAX) or text.default_message(zone, trigger)
    if len(title) < 3 or len(message) < 10:
        raise BroadcastError('Title must be at least 3 characters and message at least 10 characters.')

    ssid_clean = text.sanitize_ssid(ssid) if ssid else text.default_ssid(zone, level, trigger)
    if ssid and not ssid_clean:
        raise BroadcastError('Wi-Fi name must contain letters or numbers (ASCII, max 32 bytes).')

    sms_audience = (sms_audience or 'NEARBY').upper()
    if sms_audience not in ('NEARBY', 'ALL'):
        raise BroadcastError('sms_audience must be NEARBY or ALL.')
    try:
        sms_radius_meters = int(sms_radius_meters)
    except (TypeError, ValueError) as exc:
        raise BroadcastError('sms_radius_meters must be a whole number.') from exc
    if not 50 <= sms_radius_meters <= 50000:
        raise BroadcastError('sms_radius_meters must be between 50 and 50000.')

    expires_at = None
    if duration_minutes not in (None, '', 0, '0'):
        try:
            duration_minutes = int(duration_minutes)
        except (TypeError, ValueError) as exc:
            raise BroadcastError('duration_minutes must be a whole number.') from exc
        max_minutes = int(_alerts()['MAX_DURATION_MINUTES'])
        if not 1 <= duration_minutes <= max_minutes:
            raise BroadcastError(f'duration_minutes must be between 1 and {max_minutes}.')
        expires_at = timezone.now() + timedelta(minutes=duration_minutes)

    site = settings.GEOGUARD['SITE_NAME']
    superseded = []
    with transaction.atomic():
        # One live broadcast per zone: a new one replaces the previous one.
        previous = BystanderBroadcast.objects.select_for_update().filter(
            status='ACTIVE', zone=zone
        ) if zone is not None else BystanderBroadcast.objects.select_for_update().filter(
            status='ACTIVE', zone__isnull=True
        )
        now = timezone.now()
        for old in previous:
            old.status = 'SUPERSEDED'
            old.ended_at = now
            old.ended_by = created_by
            old.save(update_fields=['status', 'ended_at', 'ended_by'])
            superseded.append(old)

        broadcast = BystanderBroadcast.objects.create(
            zone=zone,
            zone_name=zone.name if zone is not None else '',
            level=level,
            title=title,
            message=message,
            sms_text=text.build_sms_text(site, title, message, settings.GEOGUARD['PUBLIC_BASE_URL']),
            ssid=ssid_clean,
            channels=channels,
            sms_audience=sms_audience,
            sms_radius_meters=sms_radius_meters,
            trigger=trigger,
            violation=violation,
            created_by=created_by,
            expires_at=expires_at,
        )
        short = 'KEEP OUT' if trigger != 'AUTO_VIOLATION' else 'VEHICLE ALERT'
        broadcast.ble_payload_hex = text.build_ble_payload(broadcast.id, broadcast.zone_id, level, short)

        results = {'web': {'state': 'published'}}
        if BystanderBroadcast.CHANNEL_PUSH in channels:
            results['push'] = queue_push(broadcast)
        if BystanderBroadcast.CHANNEL_SMS in channels:
            results['sms'] = queue_sms(broadcast)
        results.update(_radio_summary(broadcast))
        broadcast.results = results
        broadcast.save(update_fields=['ble_payload_hex', 'results'])

    for old in superseded:
        _notify_ended(old)
    _notify_started(broadcast)
    logger.info('Broadcast %s started (%s) on %s by %s', broadcast.id, broadcast.trigger,
                ','.join(channels), created_by.username if created_by else 'system')
    return broadcast


def end_broadcast(broadcast, user=None, status='ENDED'):
    from ..models import BystanderBroadcast

    updated = BystanderBroadcast.objects.filter(pk=broadcast.pk, status='ACTIVE').update(
        status=status, ended_at=timezone.now(), ended_by=user
    )
    broadcast.refresh_from_db()
    if updated:
        _notify_ended(broadcast)
        logger.info('Broadcast %s ended (%s) by %s', broadcast.id, status, user.username if user else 'system')
    return bool(updated)


# ---------------------------------------------------------------------------
# Automatic broadcast on a zone breach
# ---------------------------------------------------------------------------

def auto_broadcast_for_violation(violation):
    from ..models import BystanderBroadcast

    cfg = _alerts()
    channels = [c for c in cfg['AUTO_ON_VIOLATION_CHANNELS'] if c]
    if not channels:
        return None
    zone = violation.zone
    now = timezone.now()
    duration = max(1, int(cfg['AUTO_DURATION_MINUTES']))

    live = live_broadcasts().filter(zone=zone).first()
    if live is not None:
        if live.trigger == 'AUTO_VIOLATION' and live.expires_at:
            # Keep an automatic alert running while breaches continue.
            BystanderBroadcast.objects.filter(pk=live.pk).update(
                expires_at=max(live.expires_at, now + timedelta(minutes=duration))
            )
        return None

    cooldown = timedelta(seconds=max(0, int(cfg['AUTO_COOLDOWN_SECONDS'])))
    if BystanderBroadcast.objects.filter(zone=zone, started_at__gte=now - cooldown).exists():
        return None

    try:
        return start_broadcast(
            zone=zone,
            channels=channels,
            trigger='AUTO_VIOLATION',
            level='CRITICAL' if zone.severity in ('CRITICAL', 'HIGH') else 'WARNING',
            duration_minutes=duration,
            violation=violation,
        )
    except BroadcastError as exc:
        logger.error('Automatic broadcast misconfigured: %s', exc)
        return None


def rank_for_agent(broadcast):
    return (LEVEL_RANK.get(broadcast.level, 1), broadcast.started_at)
