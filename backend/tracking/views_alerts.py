"""API for bystander broadcasts, beacon agents and the public alert page."""

import socket

from django.conf import settings
from django.db import transaction
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .alerts import agents as agent_service
from .alerts import sms as sms_service
from .alerts import webpush as push_service
from .alerts.service import (
    BroadcastError,
    end_broadcast,
    expire_due_broadcasts,
    live_broadcasts,
    serialize_broadcast,
    start_broadcast,
)
from .auth import IsAdminRole, IsStaffRole, error_response
from .consumers import public_listener_count
from .models import (
    BeaconNode,
    BystanderBroadcast,
    PublicPushSubscription,
    RestrictedZone,
    SmsDelivery,
    UserProfile,
)
from .serializers import PublicZoneSerializer


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _lan_addresses():
    """IPv4 addresses of this server, for the 'open on phones' hint."""
    addresses = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addresses.add(info[4][0])
    except OSError:
        pass
    try:  # the address used for outbound traffic (no packets are sent)
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(('10.255.255.255', 1))
        addresses.add(probe.getsockname()[0])
        probe.close()
    except OSError:
        pass
    return sorted(a for a in addresses if not a.startswith('127.'))


# ---------------------------------------------------------------------------
# Operator API
# ---------------------------------------------------------------------------

class AlertCapabilitiesAPIView(APIView):
    """What each channel can do right now (shown in the Bystander Alerts console)."""
    permission_classes = [IsStaffRole]

    def get(self, request):
        nodes = list(BeaconNode.objects.filter(is_enabled=True).prefetch_related('zones'))
        online = [n for n in nodes if agent_service.node_is_online(n)]
        wifi_ready = [n for n in online if n.wifi_enabled and n.capabilities.get('wifi', {}).get('available')]
        ble_ready = [n for n in online if n.ble_enabled and n.capabilities.get('ble', {}).get('available')]
        opted_in = UserProfile.objects.filter(sms_alerts_opt_in=True, user__is_active=True).exclude(phone='')
        port = settings.GEOGUARD.get('LAN_PORT', 8000)
        public_base = settings.GEOGUARD['PUBLIC_BASE_URL']
        return Response({
            'channels': {
                'web': {
                    'available': True,
                    'detail': 'Live alert page and dashboards (WebSocket).',
                    'listeners': public_listener_count(),
                },
                'push': {'available': push_service.is_configured(), **push_service.status()},
                'sms': {
                    'available': sms_service.provider_status()['configured'],
                    **sms_service.provider_status(),
                    'opted_in_users': opted_in.count(),
                    'opted_in_with_location': opted_in.filter(last_known_latitude__isnull=False).count(),
                    'max_recipients': settings.GEOGUARD['ALERTS']['SMS_MAX_RECIPIENTS'],
                },
                'wifi': {
                    'available': bool(wifi_ready),
                    'detail': (f'{len(wifi_ready)} online agent(s) can broadcast a Wi-Fi name.'
                               if wifi_ready else 'No online beacon agent with Wi-Fi hotspot support.'),
                    'agents_ready': len(wifi_ready),
                },
                'ble': {
                    'available': bool(ble_ready),
                    'detail': (f'{len(ble_ready)} online agent(s) can advertise a BLE beacon.'
                               if ble_ready else 'No online beacon agent with Bluetooth LE advertising.'),
                    'agents_ready': len(ble_ready),
                },
            },
            'agents': {'total': len(nodes), 'online': len(online)},
            'alert_page': {
                'public_url': f'{public_base}/alert/' if public_base else '',
                'lan_urls': [f'http://{ip}:{port}/alert/' for ip in _lan_addresses()],
                'local_url': f'http://localhost:{port}/alert/',
                'lan_mode': settings.GEOGUARD.get('LAN_MODE', False),
            },
            'auto_on_violation_channels': settings.GEOGUARD['ALERTS']['AUTO_ON_VIOLATION_CHANNELS'],
        })


class BroadcastListCreateAPIView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request):
        expire_due_broadcasts()
        try:
            limit = min(max(int(request.query_params.get('limit', 30)), 1), 200)
        except ValueError:
            limit = 30
        recent = BystanderBroadcast.objects.select_related('created_by', 'ended_by')[:limit]
        live = live_broadcasts().select_related('created_by', 'ended_by')
        nodes = list(BeaconNode.objects.filter(is_enabled=True).prefetch_related('zones'))
        live_data = []
        for broadcast in live:
            data = serialize_broadcast(broadcast)
            data['agents'] = [
                {
                    'id': node.id,
                    'name': node.name,
                    'online': agent_service.node_is_online(node),
                    'applied': node.applied_broadcast_id == broadcast.id,
                    'radio_state': node.radio_state if node.applied_broadcast_id == broadcast.id else {},
                }
                for node in nodes if node in agent_service.nodes_for_zone(broadcast.zone_id)
            ]
            live_data.append(data)
        return Response({
            'active': live_data,
            'recent': [serialize_broadcast(b) for b in recent],
        })

    def post(self, request):
        data = request.data
        zone = None
        zone_id = data.get('zone_id')
        if zone_id not in (None, '', 'all'):
            zone = RestrictedZone.objects.filter(pk=_int_or_none(zone_id)).first()
            if zone is None:
                return error_response('Zone not found.', status.HTTP_404_NOT_FOUND)
        try:
            broadcast = start_broadcast(
                zone=zone,
                title=data.get('title', ''),
                message=data.get('message', ''),
                level=data.get('level', ''),
                channels=data.get('channels') or ['web'],
                created_by=request.user,
                duration_minutes=data.get('duration_minutes'),
                ssid=data.get('ssid', ''),
                sms_audience=data.get('sms_audience', 'NEARBY'),
                sms_radius_meters=data.get('sms_radius_meters', 2000),
            )
        except BroadcastError as exc:
            return error_response(str(exc))
        return Response({'broadcast': serialize_broadcast(broadcast), 'message': 'Broadcast started.'},
                        status=status.HTTP_201_CREATED)


class BroadcastDetailAPIView(APIView):
    permission_classes = [IsStaffRole]

    def get(self, request, broadcast_id):
        broadcast = BystanderBroadcast.objects.filter(pk=broadcast_id).first()
        if broadcast is None:
            return error_response('Broadcast not found.', status.HTTP_404_NOT_FOUND)
        deliveries = SmsDelivery.objects.filter(broadcast=broadcast).select_related('user')[:500]
        return Response({
            'broadcast': serialize_broadcast(broadcast),
            'sms_deliveries': [{
                'phone': d.masked_phone,
                'username': d.user.username if d.user else None,
                'status': d.status,
                'error': d.error,
                'sent_at': d.sent_at.isoformat() if d.sent_at else None,
            } for d in deliveries],
        })


class BroadcastEndAPIView(APIView):
    permission_classes = [IsStaffRole]

    def post(self, request, broadcast_id):
        broadcast = BystanderBroadcast.objects.filter(pk=broadcast_id).first()
        if broadcast is None:
            return error_response('Broadcast not found.', status.HTTP_404_NOT_FOUND)
        if not end_broadcast(broadcast, request.user):
            return error_response('This broadcast is no longer active.', status.HTTP_409_CONFLICT)
        return Response({'broadcast': serialize_broadcast(broadcast), 'message': 'Broadcast ended.'})


# ---------------------------------------------------------------------------
# Beacon nodes (admin)
# ---------------------------------------------------------------------------

def _apply_node_fields(node, data):
    if 'name' in data:
        name = ' '.join(str(data.get('name') or '').split())[:80]
        if len(name) < 2:
            raise ValueError('Name must be at least 2 characters.')
        node.name = name
    for flag in ('is_enabled', 'wifi_enabled', 'ble_enabled'):
        if flag in data:
            setattr(node, flag, bool(data.get(flag)))
    if 'notes' in data:
        node.notes = str(data.get('notes') or '')[:255]
    if 'hotspot_passphrase' in data:
        passphrase = str(data.get('hotspot_passphrase') or '')
        if passphrase and not (8 <= len(passphrase) <= 63 and passphrase.isascii() and passphrase.isprintable()):
            raise ValueError('Hotspot password must be 8-63 printable ASCII characters (or empty).')
        node.hotspot_passphrase = passphrase


def _zone_ids(data):
    if 'zone_ids' not in data:
        return None
    ids = data.get('zone_ids') or []
    if not isinstance(ids, list):
        raise ValueError('zone_ids must be a list.')
    clean = {_int_or_none(i) for i in ids} - {None}
    found = set(RestrictedZone.objects.filter(pk__in=clean).values_list('id', flat=True))
    if found != clean:
        raise ValueError('One or more zones do not exist.')
    return sorted(found)


class BeaconNodeListCreateAPIView(APIView):
    permission_classes = [IsAdminRole]

    def get(self, request):
        nodes = BeaconNode.objects.prefetch_related('zones')
        return Response({'nodes': [agent_service.serialize_node(n) for n in nodes]})

    def post(self, request):
        raw_key, prefix, key_hash = agent_service.generate_agent_key()
        node = BeaconNode(key_prefix=prefix, key_hash=key_hash, name='')
        try:
            if not request.data.get('name'):
                raise ValueError('Name is required.')
            _apply_node_fields(node, request.data)
            zone_ids = _zone_ids(request.data)
        except ValueError as exc:
            return error_response(str(exc))
        with transaction.atomic():
            node.save()
            if zone_ids:
                node.zones.set(zone_ids)
        return Response({
            'node': agent_service.serialize_node(node),
            'agent_key': raw_key,
            'message': 'Copy the agent key now. It is shown only once.',
        }, status=status.HTTP_201_CREATED)


class BeaconNodeDetailAPIView(APIView):
    permission_classes = [IsAdminRole]

    def _get(self, node_id):
        return BeaconNode.objects.filter(pk=node_id).first()

    def patch(self, request, node_id):
        node = self._get(node_id)
        if node is None:
            return error_response('Beacon node not found.', status.HTTP_404_NOT_FOUND)
        try:
            _apply_node_fields(node, request.data)
            zone_ids = _zone_ids(request.data)
        except ValueError as exc:
            return error_response(str(exc))
        with transaction.atomic():
            node.save()
            if zone_ids is not None:
                node.zones.set(zone_ids)
        return Response({'node': agent_service.serialize_node(node)})

    def delete(self, request, node_id):
        node = self._get(node_id)
        if node is None:
            return error_response('Beacon node not found.', status.HTTP_404_NOT_FOUND)
        node.delete()
        return Response({'message': 'Beacon node deleted. Its agent can no longer connect.'})


class BeaconNodeRotateKeyAPIView(APIView):
    permission_classes = [IsAdminRole]

    def post(self, request, node_id):
        node = BeaconNode.objects.filter(pk=node_id).first()
        if node is None:
            return error_response('Beacon node not found.', status.HTTP_404_NOT_FOUND)
        raw_key, prefix, key_hash = agent_service.generate_agent_key()
        node.key_prefix, node.key_hash = prefix, key_hash
        node.save(update_fields=['key_prefix', 'key_hash', 'updated_at'])
        return Response({'node': agent_service.serialize_node(node), 'agent_key': raw_key,
                         'message': 'New key issued. Update agent_config.json on the beacon computer.'})


# ---------------------------------------------------------------------------
# Agent endpoint
# ---------------------------------------------------------------------------

class AgentHeartbeatAPIView(APIView):
    """Beacon agents report their radios and receive the desired radio state."""
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'agent'

    def post(self, request):
        node = agent_service.authenticate_agent(request)
        if node is None:
            return error_response('Unknown, disabled or missing agent key.', status.HTTP_401_UNAUTHORIZED)
        if not isinstance(request.data, dict):
            return error_response('JSON object expected.')
        expire_due_broadcasts()
        agent_service.record_heartbeat(node, request, request.data)
        return Response({
            'node': {'id': node.id, 'name': node.name},
            'server_time': timezone.now().isoformat(),
            'poll_seconds': 3,
            'desired': agent_service.desired_state(node),
        })


# ---------------------------------------------------------------------------
# Public endpoints (no account)
# ---------------------------------------------------------------------------

class _PublicView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'public'


class PublicActiveBroadcastsAPIView(_PublicView):
    def get(self, request):
        expire_due_broadcasts()
        qs = live_broadcasts()
        zone_id = _int_or_none(request.query_params.get('zone'))
        if zone_id:
            qs = qs.filter(zone_id=zone_id) | live_broadcasts().filter(zone__isnull=True)
        return Response({
            'site_name': settings.GEOGUARD['SITE_NAME'],
            'broadcasts': [serialize_broadcast(b, public=True) for b in qs.order_by('-started_at')],
            'server_time': timezone.now().isoformat(),
        })


class PublicZonesAPIView(_PublicView):
    def get(self, request):
        zones = RestrictedZone.objects.filter(is_active=True)
        if settings.GEOGUARD['PUBLIC_ZONE_GEOMETRY']:
            return Response(PublicZoneSerializer(zones, many=True).data)
        return Response([{'id': z.id, 'name': z.name, 'zone_type': z.zone_type, 'severity': z.severity,
                          'is_active': True} for z in zones])


class PublicPushConfigAPIView(_PublicView):
    def get(self, request):
        cfg = settings.GEOGUARD['ALERTS']
        return Response({
            'enabled': push_service.is_configured(),
            'vapid_public_key': cfg['VAPID_PUBLIC_KEY'] if push_service.is_configured() else '',
        })


class PublicPushSubscribeAPIView(_PublicView):
    throttle_scope = 'push_subscribe'

    def post(self, request):
        if not push_service.is_configured():
            return error_response('Push alerts are not enabled on this server.', status.HTTP_503_SERVICE_UNAVAILABLE)
        sub = request.data.get('subscription')
        if not isinstance(sub, dict):
            return error_response('subscription object required.')
        endpoint = str(sub.get('endpoint') or '')
        keys = sub.get('keys') or {}
        p256dh, auth = str(keys.get('p256dh') or ''), str(keys.get('auth') or '')
        if not endpoint.startswith('https://') or len(endpoint) > 1000 or not p256dh or not auth \
                or len(p256dh) > 200 or len(auth) > 100:
            return error_response('Invalid push subscription.')
        zone = None
        zone_id = _int_or_none(request.data.get('zone_id'))
        if zone_id:
            zone = RestrictedZone.objects.filter(pk=zone_id).first()
        PublicPushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={'p256dh': p256dh, 'auth': auth, 'zone': zone, 'is_active': True, 'failure_count': 0,
                      'user_agent': request.META.get('HTTP_USER_AGENT', '')[:255]},
        )
        return Response({'message': 'This device will receive alerts.'}, status=status.HTTP_201_CREATED)


class PublicPushUnsubscribeAPIView(_PublicView):
    def post(self, request):
        endpoint = str(request.data.get('endpoint') or '')
        PublicPushSubscription.objects.filter(endpoint=endpoint).update(is_active=False)
        return Response({'message': 'Unsubscribed.'})


# ---------------------------------------------------------------------------
# Standalone bystander page (served by Django so it works on a LAN/hotspot)
# ---------------------------------------------------------------------------

@never_cache
def bystander_alert_page(request):
    zone_id = _int_or_none(request.GET.get('zone'))
    zone = RestrictedZone.objects.filter(pk=zone_id).first() if zone_id else None
    return render(request, 'tracking/bystander_alert.html', {
        'site_name': settings.GEOGUARD['SITE_NAME'],
        'zone': zone,
    })


@never_cache
def bystander_service_worker(request):
    response = render(request, 'tracking/alert_sw.js', content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/alert/'
    return response
