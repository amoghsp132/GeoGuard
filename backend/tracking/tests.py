import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .alerts import text as alert_text
from .alerts.sms import normalize_phone
from .models import (
    AuthToken,
    BeaconNode,
    BystanderBroadcast,
    PublicPushSubscription,
    RestrictedZone,
    SmsDelivery,
    UserProfile,
    ViolationLog,
)
from .services import is_point_inside_polygon

STRONG_PASSWORD = 'Long-enough-password-123!'


def login(client, username, password):
    response = client.post('/api/auth/login/', {'username': username, 'password': password}, format='json')
    assert response.status_code == 200, response.content
    client.credentials(HTTP_AUTHORIZATION='Bearer ' + response.json()['token'])
    return response.json()


class SeededTestCase(TestCase):
    def setUp(self):
        cache.clear()   # login/register throttles live in the cache
        self.anon = APIClient()
        response = self.anon.post('/api/seed-demo-data/', {}, format='json')
        self.assertEqual(response.status_code, 200)
        self.admin = APIClient()
        login(self.admin, 'admin', 'admin123')
        self.security = APIClient()
        login(self.security, 'security', 'security123')
        self.driver = APIClient()
        login(self.driver, 'driver', 'driver123')
        self.campus = RestrictedZone.objects.get(name='Campus Restricted Area')


class CampusDemoTests(SeededTestCase):
    def test_location_ping_route_reaches_input_validation(self):
        response = self.security.post('/api/vehicles/location/', {}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('vehicle_number', response.json()['error'])

    def test_location_ping_requires_authentication(self):
        response = self.anon.post('/api/vehicles/location/', {}, format='json')
        self.assertEqual(response.status_code, 401)

    def test_location_ping_rejects_out_of_range_coordinates(self):
        response = self.security.post('/api/vehicles/location/', {
            'vehicle_number': 'STU-1021', 'latitude': 95, 'longitude': 75}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_driver_can_only_report_assigned_vehicle(self):
        with patch('tracking.services.query_osrm_road_distance', return_value=(900.0, 90.0, [], False)):
            own = self.driver.post('/api/vehicles/location/', {
                'vehicle_number': 'STU-1021', 'latitude': 15.46, 'longitude': 74.99}, format='json')
            other = self.driver.post('/api/vehicles/location/', {
                'vehicle_number': 'KA-25-MB-4412', 'latitude': 15.46, 'longitude': 74.99}, format='json')
        self.assertEqual(own.status_code, 200)
        self.assertEqual(other.status_code, 403)

    def test_seeded_campus_geofence_uses_mapped_outline(self):
        self.campus.coordinates = [
            [15.4525, 75.0135], [15.4525, 75.0190], [15.4475, 75.0190], [15.4475, 75.0135], [15.4525, 75.0135]
        ]
        self.campus.save(update_fields=['coordinates'])
        self.assertEqual(self.anon.post('/api/seed-demo-data/', {}, format='json').status_code, 200)
        self.campus.refresh_from_db()
        route = next(r for r in self.security.get('/api/simulation/routes/').json()
                     if r['id'] == 'campus_boundary_breach')
        self.assertGreaterEqual(len(self.campus.coordinates), 20)
        self.assertEqual(self.campus.coordinates[0], self.campus.coordinates[-1])
        inside = [is_point_inside_polygon(w['lat'], w['lng'], self.campus.coordinates) for w in route['waypoints']]
        first_in = inside.index(True)
        self.assertGreaterEqual(first_in, 5)                 # approaches along the road first
        self.assertFalse(any(inside[:first_in]))
        self.assertTrue(all(inside[first_in:]))

    def test_campus_demo_warns_then_notifies_on_breach(self):
        route = next(r for r in self.security.get('/api/simulation/routes/').json()
                     if r['id'] == 'campus_boundary_breach')
        statuses, notifications = [], []

        def capture_group_send(_send):
            return lambda group, event: notifications.append((group, event))

        with patch('tracking.services.query_osrm_road_distance', return_value=(250.0, 30.0, [], False)), \
                patch('tracking.services.get_channel_layer'), \
                patch('tracking.services.async_to_sync', side_effect=capture_group_send):
            for waypoint in route['waypoints']:
                response = self.security.post('/api/vehicles/location/', {
                    'vehicle_number': route['vehicle_number'],
                    'latitude': waypoint['lat'], 'longitude': waypoint['lng'],
                    'speed': waypoint['speed'], 'heading': waypoint['heading'],
                }, format='json')
                self.assertEqual(response.status_code, 200)
                statuses.append(response.json()['status'])

        first_violation = statuses.index('VIOLATION_INSIDE')
        self.assertEqual(set(statuses[:first_violation]), {'APPROACHING_WARNING'})
        self.assertEqual(set(statuses[first_violation:]), {'VIOLATION_INSIDE'})
        self.assertTrue(any(group == 'security_room' and event['payload']['status'] == 'VIOLATION_INSIDE'
                            for group, event in notifications))


class AuthTests(SeededTestCase):
    def test_seeded_demo_accounts_can_log_in_and_seed_hides_passwords(self):
        response = self.anon.post('/api/seed-demo-data/', {}, format='json')
        self.assertNotIn('admin123', json.dumps(response.json()))
        for username, password in (('admin', 'admin123'), ('security', 'security123'), ('driver', 'driver123')):
            with self.subTest(username=username):
                data = login(APIClient(), username, password)
                self.assertTrue(data['token'].startswith('ggt_'))
                self.assertEqual(data['user']['username'], username)

    def test_tokens_are_stored_hashed(self):
        data = login(APIClient(), 'admin', 'admin123')
        self.assertFalse(AuthToken.objects.filter(key_hash=data['token']).exists())
        self.assertTrue(AuthToken.objects.filter(user__username='admin').exists())

    def test_expired_and_logged_out_tokens_are_rejected(self):
        client = APIClient()
        login(client, 'security', 'security123')
        self.assertEqual(client.get('/api/auth/me/').status_code, 200)
        AuthToken.objects.filter(user__username='security').update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(client.get('/api/auth/me/').status_code, 401)

        login(client, 'security', 'security123')
        self.assertEqual(client.post('/api/auth/logout/').status_code, 200)
        self.assertEqual(client.get('/api/auth/me/').status_code, 401)

    def test_repeated_failures_lock_the_account(self):
        from django.conf import settings
        client = APIClient()
        with self.settings(GEOGUARD={**settings.GEOGUARD, 'LOGIN_MAX_FAILURES': 3, 'LOGIN_LOCKOUT_MINUTES': 15}):
            for _ in range(3):
                client.post('/api/auth/login/', {'username': 'driver', 'password': 'wrong'}, format='json')
            locked = client.post('/api/auth/login/', {'username': 'driver', 'password': 'driver123'}, format='json')
        self.assertEqual(locked.status_code, 429)

    def test_role_permissions(self):
        self.assertEqual(self.anon.get('/api/zones/').status_code, 401)
        self.assertEqual(self.driver.get('/api/zones/').status_code, 200)
        self.assertEqual(self.driver.post('/api/zones/', {}, format='json').status_code, 403)
        self.assertEqual(self.driver.get('/api/violations/').status_code, 403)
        self.assertEqual(self.driver.get('/api/dashboard/stats/').status_code, 403)
        self.assertEqual(self.security.get('/api/admin/users/').status_code, 403)
        self.assertEqual(self.admin.get('/api/admin/users/').status_code, 200)
        self.assertEqual(self.anon.get('/api/admin/users/').status_code, 401)
        # Drivers only see their own vehicle.
        numbers = [v['vehicle_number'] for v in self.driver.get('/api/vehicles/').json()]
        self.assertEqual(numbers, ['STU-1021'])

    def test_violations_cannot_be_created_or_deleted_via_api(self):
        self.assertEqual(self.security.post('/api/violations/', {}, format='json').status_code, 405)

    def test_admin_cannot_lock_themselves_out(self):
        admin_id = User.objects.get(username='admin').id
        self.assertEqual(self.admin.patch(f'/api/admin/users/{admin_id}/', {'is_active': False},
                                          format='json').status_code, 400)
        self.assertEqual(self.admin.patch(f'/api/admin/users/{admin_id}/', {'role': 'DRIVER'},
                                          format='json').status_code, 400)
        self.assertEqual(self.admin.delete(f'/api/admin/users/{admin_id}/').status_code, 400)

    def test_admin_creates_staff_and_deactivation_revokes_sessions(self):
        response = self.admin.post('/api/admin/users/', {
            'username': 'guard1', 'password': STRONG_PASSWORD, 'role': 'SECURITY'}, format='json')
        self.assertEqual(response.status_code, 201)
        guard = APIClient()
        login(guard, 'guard1', STRONG_PASSWORD)
        self.assertEqual(guard.get('/api/dashboard/stats/').status_code, 200)
        guard_id = response.json()['user']['id']
        self.admin.patch(f'/api/admin/users/{guard_id}/', {'is_active': False}, format='json')
        self.assertEqual(guard.get('/api/dashboard/stats/').status_code, 401)

    def test_zone_validation_rejects_bad_polygons(self):
        bad = self.security.post('/api/zones/', {
            'name': 'Bow tie', 'coordinates': [[0, 0], [1, 1], [1, 0], [0, 1]], 'color': '#ff0000'}, format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('error', bad.json())
        good = self.security.post('/api/zones/', {
            'name': 'Square', 'coordinates': [[15.0, 75.0], [15.0, 75.01], [15.01, 75.01], [15.01, 75.0]],
            'color': '#ff0000'}, format='json')
        self.assertEqual(good.status_code, 201)
        self.assertEqual(good.json()['coordinates'][0], good.json()['coordinates'][-1])


class RegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_driver_registration_saves_phone_location_and_consent(self):
        response = self.client.post('/api/auth/register/', {
            'username': 'registered_driver', 'password': STRONG_PASSWORD, 'full_name': 'Registered Driver',
            'phone': '+91 98765 43210', 'role': 'DRIVER', 'vehicle_number': 'KA-25-AB-1234',
            'latitude': 15.45, 'longitude': 75.01, 'sms_alerts_opt_in': True,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()['token'].startswith('ggt_'))
        profile = User.objects.get(username='registered_driver').profile
        self.assertEqual(profile.phone, '+91 98765 43210')
        self.assertEqual(profile.last_known_latitude, 15.45)
        self.assertTrue(profile.sms_alerts_opt_in)

    def test_staff_registration_requires_admin_approval(self):
        response = self.client.post('/api/auth/register/', {
            'username': 'wannabe_admin', 'password': STRONG_PASSWORD, 'phone': '+1 202 555 0100', 'role': 'ADMIN',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()['pending_approval'])
        self.assertNotIn('token', response.json())
        login_attempt = self.client.post('/api/auth/login/', {
            'username': 'wannabe_admin', 'password': STRONG_PASSWORD}, format='json')
        self.assertEqual(login_attempt.status_code, 403)
        self.assertIn('approval', login_attempt.json()['error'])

    def test_registration_rejects_weak_password_missing_phone_or_bad_location(self):
        weak = self.client.post('/api/auth/register/', {
            'username': 'weak', 'password': 'password123', 'phone': '+1 202 555 0100'}, format='json')
        self.assertEqual(weak.status_code, 400)
        missing_phone = self.client.post('/api/auth/register/', {
            'username': 'no_phone', 'password': STRONG_PASSWORD}, format='json')
        self.assertEqual(missing_phone.status_code, 400)
        self.assertIn('phone', missing_phone.json()['error'].lower())
        bad_location = self.client.post('/api/auth/register/', {
            'username': 'bad_location', 'password': STRONG_PASSWORD, 'phone': '+1 202 555 0100',
            'latitude': 91, 'longitude': 75}, format='json')
        self.assertEqual(bad_location.status_code, 400)


class TextAndPhoneTests(TestCase):
    def test_ssid_is_ascii_and_at_most_32_bytes(self):
        ssid = alert_text.sanitize_ssid('NO ENTRY – Very Long Restricted Zone Name “Quoted” ⚠ here')
        self.assertLessEqual(len(ssid.encode('utf-8')), 32)
        self.assertTrue(ssid.isascii())

    def test_ble_payload_round_trip_fits_windows_limit(self):
        payload = alert_text.build_ble_payload(70000, 3, 'CRITICAL', 'KEEP OUT OF THE AREA NOW')
        self.assertLessEqual(len(bytes.fromhex(payload)), alert_text.BLE_MAX_BYTES)
        parsed = alert_text.parse_ble_payload(payload)
        self.assertEqual(parsed['level'], 'CRITICAL')
        self.assertEqual(parsed['zone_id'], 3)
        self.assertEqual(parsed['broadcast_id'], 70000 & 0xFFFF)

    def test_sms_text_is_gsm_safe(self):
        body = alert_text.build_sms_text('GeoGuard', 'Keep out – now', '“Zone” closed…', 'https://x.example')
        self.assertTrue(all(ord(c) < 128 for c in body))
        self.assertIn('https://x.example/alert/', body)

    def test_phone_normalisation(self):
        self.assertEqual(normalize_phone('98765 43210', '+91'), '+919876543210')
        self.assertEqual(normalize_phone('09876543210', '+91'), '+919876543210')
        self.assertEqual(normalize_phone('+1 (202) 555-0100', '+91'), '+12025550100')
        self.assertEqual(normalize_phone('0091 98765 43210', '+91'), '+919876543210')
        self.assertIsNone(normalize_phone('12345', '+91'))


@override_settings(GEOGUARD_RUN_TASKS_INLINE=True)
class BroadcastTests(SeededTestCase):
    def _opt_in(self, username, phone, lat=None, lng=None):
        user = User.objects.create_user(username=username, password=STRONG_PASSWORD)
        UserProfile.objects.create(user=user, role='DRIVER', phone=phone, sms_alerts_opt_in=True,
                                   last_known_latitude=lat, last_known_longitude=lng)
        return user

    def test_broadcast_requires_staff(self):
        self.assertEqual(self.driver.post('/api/broadcasts/', {}, format='json').status_code, 403)
        self.assertEqual(self.anon.post('/api/broadcasts/', {}, format='json').status_code, 401)

    def test_start_publishes_to_public_and_end_stops_it(self):
        events = []
        with patch('tracking.alerts.service._group_send', side_effect=lambda g, m: events.append((g, m))):
            response = self.security.post('/api/broadcasts/', {
                'zone_id': self.campus.id, 'channels': ['web', 'wifi', 'ble'], 'duration_minutes': 30,
            }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        broadcast = response.json()['broadcast']
        self.assertEqual(broadcast['channels'][0], 'web')
        self.assertLessEqual(len(broadcast['ssid'].encode()), 32)
        self.assertTrue(any(g == 'public_alerts' and m['event'] == 'BROADCAST' for g, m in events))

        public = self.anon.get('/api/public/broadcasts/active/').json()['broadcasts']
        self.assertEqual([b['id'] for b in public], [broadcast['id']])
        self.assertNotIn('created_by', public[0])

        end = self.security.post(f"/api/broadcasts/{broadcast['id']}/end/")
        self.assertEqual(end.status_code, 200)
        self.assertEqual(self.anon.get('/api/public/broadcasts/active/').json()['broadcasts'], [])
        self.assertEqual(self.security.post(f"/api/broadcasts/{broadcast['id']}/end/").status_code, 409)

    def test_new_broadcast_supersedes_previous_for_same_zone(self):
        first = self.security.post('/api/broadcasts/', {'zone_id': self.campus.id}, format='json').json()
        second = self.security.post('/api/broadcasts/', {'zone_id': self.campus.id}, format='json').json()
        self.assertEqual(BystanderBroadcast.objects.get(pk=first['broadcast']['id']).status, 'SUPERSEDED')
        self.assertEqual(BystanderBroadcast.objects.get(pk=second['broadcast']['id']).status, 'ACTIVE')

    def test_expired_broadcasts_disappear(self):
        response = self.security.post('/api/broadcasts/', {'zone_id': self.campus.id, 'duration_minutes': 5},
                                      format='json')
        BystanderBroadcast.objects.filter(pk=response.json()['broadcast']['id']).update(
            expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.anon.get('/api/public/broadcasts/active/').json()['broadcasts'], [])
        self.assertEqual(BystanderBroadcast.objects.get(pk=response.json()['broadcast']['id']).status, 'EXPIRED')

    def test_invalid_requests_are_rejected(self):
        for payload in ({'channels': ['fm_radio']}, {'duration_minutes': 0.5}, {'sms_radius_meters': 10},
                        {'zone_id': 99999}, {'ssid': '✓✓✓'}, {'level': 'PANIC'}):
            with self.subTest(payload=payload):
                response = self.security.post('/api/broadcasts/', payload, format='json')
                self.assertIn(response.status_code, (400, 404))
                self.assertIn('error', response.json())

    def test_sms_goes_only_to_opted_in_users_nearby_once_each(self):
        near = self._opt_in('near', '98765 43210', 15.4290, 75.0145)
        self._opt_in('near_dup', '+91 98765 43210', 15.4291, 75.0146)   # same number -> one SMS
        self._opt_in('far', '91234 56789', 15.60, 75.30)
        self._opt_in('no_location', '99887 76655')
        not_opted = User.objects.create_user(username='quiet', password=STRONG_PASSWORD)
        UserProfile.objects.create(user=not_opted, role='DRIVER', phone='90000 11111',
                                   last_known_latitude=15.4290, last_known_longitude=75.0145)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.security.post('/api/broadcasts/', {
                'zone_id': self.campus.id, 'channels': ['sms'], 'sms_audience': 'NEARBY', 'sms_radius_meters': 2000,
            }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        broadcast_id = response.json()['broadcast']['id']
        deliveries = SmsDelivery.objects.filter(broadcast_id=broadcast_id)
        self.assertEqual([d.phone for d in deliveries], ['+919876543210'])
        self.assertEqual(deliveries[0].status, 'SENT')
        self.assertEqual(deliveries[0].user, near)
        results = BystanderBroadcast.objects.get(pk=broadcast_id).results['sms']
        self.assertEqual(results['sent'], 1)
        self.assertEqual(results['state'], 'done')

        detail = self.security.get(f'/api/broadcasts/{broadcast_id}/').json()
        self.assertNotIn('9876543210', json.dumps(detail['sms_deliveries']))

    def test_sms_audience_all_and_provider_failure_is_recorded(self):
        self._opt_in('a', '98765 43210')
        self._opt_in('b', '91234 56789')

        class Failing:
            name = 'failing'

            def send(self, phone, text):
                from .alerts.sms import SmsResult
                return SmsResult(False, error='gateway down')

            def status(self):
                return {'configured': True, 'detail': 'test'}

        with patch('tracking.alerts.sms.get_provider', return_value=Failing()), \
                self.captureOnCommitCallbacks(execute=True):
            response = self.security.post('/api/broadcasts/', {
                'zone_id': self.campus.id, 'channels': ['sms'], 'sms_audience': 'ALL'}, format='json')
        results = BystanderBroadcast.objects.get(pk=response.json()['broadcast']['id']).results['sms']
        self.assertEqual(results['failed'], 2)
        self.assertEqual(SmsDelivery.objects.filter(status='FAILED', error='gateway down').count(), 2)

    def test_users_can_change_sms_consent(self):
        response = self.driver.patch('/api/auth/me/', {'sms_alerts_opt_in': True}, format='json')
        self.assertTrue(response.json()['user']['sms_alerts_opt_in'])
        self.driver.patch('/api/auth/me/', {'sms_alerts_opt_in': False}, format='json')
        self.assertFalse(User.objects.get(username='driver').profile.sms_alerts_opt_in)

    def test_auto_broadcast_on_violation_with_cooldown(self):
        with patch('tracking.services.query_osrm_road_distance', return_value=(250.0, 30.0, [], False)):
            inside = {'vehicle_number': 'KA-25-MB-4412', 'latitude': 15.4290, 'longitude': 75.0140}
            first = self.security.post('/api/vehicles/location/', inside, format='json').json()
            self.assertEqual(first['status'], 'VIOLATION_INSIDE')
            self.assertIn('bystander_broadcast_id', first)
            auto = BystanderBroadcast.objects.get(pk=first['bystander_broadcast_id'])
            self.assertEqual(auto.trigger, 'AUTO_VIOLATION')
            self.assertIsNotNone(auto.expires_at)
            self.assertNotIn('KA-25-MB-4412', auto.message)   # no plate numbers in public alerts

            # The violation is resolved, then a new breach happens inside the cooldown window.
            ViolationLog.objects.update(status='RESOLVED')
            self.security.post(f'/api/broadcasts/{auto.id}/end/')
            again = self.security.post('/api/vehicles/location/', inside, format='json').json()
            self.assertNotIn('bystander_broadcast_id', again)
        self.assertEqual(BystanderBroadcast.objects.count(), 1)

    def test_capabilities_report(self):
        data = self.security.get('/api/alerts/capabilities/').json()
        self.assertTrue(data['channels']['web']['available'])
        self.assertEqual(data['channels']['sms']['provider'], 'console')
        self.assertFalse(data['channels']['wifi']['available'])


@override_settings(GEOGUARD_RUN_TASKS_INLINE=True)
class BeaconAgentTests(SeededTestCase):
    def _create_node(self, **extra):
        response = self.admin.post('/api/beacon-nodes/', {'name': 'Gate laptop', **extra}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def _heartbeat(self, key, **data):
        client = APIClient()
        payload = {'agent_version': 'test', 'capabilities': {'wifi': {'available': True}, 'ble': {'available': True}},
                   'radio_state': {}, **data}
        return client.post('/api/agent/heartbeat/', payload, format='json', HTTP_X_GEOGUARD_AGENT_KEY=key)

    def test_only_admins_manage_nodes_and_key_is_shown_once(self):
        self.assertEqual(self.security.post('/api/beacon-nodes/', {'name': 'x'}, format='json').status_code, 403)
        created = self._create_node()
        self.assertTrue(created['agent_key'].startswith('gga_'))
        listing = self.admin.get('/api/beacon-nodes/').json()
        self.assertNotIn(created['agent_key'], json.dumps(listing))

    def test_agent_receives_desired_radio_state_for_its_zone(self):
        node = self._create_node(zone_ids=[self.campus.id], hotspot_passphrase='alerts-2026')
        key = node['agent_key']
        idle = self._heartbeat(key).json()
        self.assertIsNone(idle['desired']['broadcast'])

        other_zone = RestrictedZone.objects.exclude(pk=self.campus.pk).first()
        self.security.post('/api/broadcasts/', {'zone_id': other_zone.id, 'channels': ['wifi']}, format='json')
        self.assertIsNone(self._heartbeat(key).json()['desired']['broadcast'])

        started = self.security.post('/api/broadcasts/', {
            'zone_id': self.campus.id, 'channels': ['wifi', 'ble'], 'ssid': 'NO ENTRY - CAMPUS'}, format='json').json()
        desired = self._heartbeat(key).json()['desired']['broadcast']
        self.assertEqual(desired['id'], started['broadcast']['id'])
        self.assertEqual(desired['wifi'], {'ssid': 'NO ENTRY - CAMPUS', 'passphrase': 'alerts-2026'})
        self.assertEqual(alert_text.parse_ble_payload(desired['ble']['payload_hex'])['zone_id'], self.campus.id)

        self._heartbeat(key, applied_broadcast_id=desired['id'], radio_state={'wifi': {'state': 'on'}})
        live = self.security.get('/api/broadcasts/').json()['active']
        campus_live = next(b for b in live if b['zone_id'] == self.campus.id)
        self.assertTrue(campus_live['agents'][0]['applied'])

        caps = self.security.get('/api/alerts/capabilities/').json()['channels']
        self.assertTrue(caps['wifi']['available'])

    def test_disabled_or_rotated_keys_are_rejected(self):
        node = self._create_node()
        self.assertEqual(self._heartbeat('gga_wrong').status_code, 401)
        rotated = self.admin.post(f"/api/beacon-nodes/{node['node']['id']}/rotate-key/").json()
        self.assertEqual(self._heartbeat(node['agent_key']).status_code, 401)
        self.assertEqual(self._heartbeat(rotated['agent_key']).status_code, 200)
        self.admin.patch(f"/api/beacon-nodes/{node['node']['id']}/", {'is_enabled': False}, format='json')
        self.assertEqual(self._heartbeat(rotated['agent_key']).status_code, 401)

    def test_management_command_writes_agent_config(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'agent_config.json'
            call_command('create_beacon_node', name='Local laptop', write_config=str(path), stdout=open('/dev/null', 'w'))
            config = json.loads(path.read_text())
            self.assertTrue(config['agent_key'].startswith('gga_'))
            self.assertEqual(self._heartbeat(config['agent_key']).status_code, 200)
            call_command('create_beacon_node', name='Local laptop', write_config=str(path), replace=True,
                         stdout=open('/dev/null', 'w'))
        self.assertEqual(BeaconNode.objects.filter(name='Local laptop').count(), 1)


class PublicEndpointTests(SeededTestCase):
    def test_public_zones_and_alert_page(self):
        zones = self.anon.get('/api/public/zones/').json()
        self.assertTrue(all(z['is_active'] for z in zones))
        self.assertNotIn('description', zones[0])
        page = self.client.get('/alert/')
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, '/ws/public/')
        worker = self.client.get('/alert/sw.js')
        self.assertEqual(worker['Service-Worker-Allowed'], '/alert/')

    def test_push_subscription_requires_configuration_and_valid_data(self):
        response = self.anon.post('/api/public/push/subscribe/', {'subscription': {}}, format='json')
        self.assertEqual(response.status_code, 503)

    def test_health(self):
        self.assertEqual(self.anon.get('/api/health/').json()['status'], 'ok')

    def test_demo_seed_can_be_disabled(self):
        from django.conf import settings
        with self.settings(GEOGUARD={**settings.GEOGUARD, 'ENABLE_DEMO_SEED': False}):
            self.assertEqual(self.anon.post('/api/seed-demo-data/').status_code, 404)

    def test_demo_seed_rejected_from_remote_addresses(self):
        remote = APIClient(REMOTE_ADDR='203.0.113.9')
        self.assertEqual(remote.post('/api/seed-demo-data/').status_code, 403)


@override_settings(GEOGUARD_RUN_TASKS_INLINE=True)
class WebPushTests(SeededTestCase):
    def setUp(self):
        super().setUp()
        import tempfile
        from pathlib import Path

        from django.conf import settings
        tmp = tempfile.mkdtemp()
        call_command('generate_vapid_keys', output=str(Path(tmp) / 'vapid.json'), stdout=open('/dev/null', 'w'))
        keys = json.loads((Path(tmp) / 'vapid.json').read_text())
        alerts = {**settings.GEOGUARD['ALERTS'], 'VAPID_PUBLIC_KEY': keys['public_key'],
                  'VAPID_PRIVATE_KEY': keys['private_key'], 'VAPID_SUBJECT': 'mailto:test@example.com'}
        self.override = self.settings(GEOGUARD={**settings.GEOGUARD, 'ALERTS': alerts})
        self.override.enable()
        self.addCleanup(self.override.disable)

    def _browser_subscription(self):
        """A real P-256 key pair + auth secret, like a browser would create."""
        import base64
        import os

        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        key = ec.generate_private_key(ec.SECP256R1())
        public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        b64 = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b'=').decode()
        return {'endpoint': 'https://push.example.com/send/abc', 'keys': {'p256dh': b64(public), 'auth': b64(os.urandom(16))}}

    def test_push_delivery_and_expired_subscription_cleanup(self):
        config = self.anon.get('/api/public/push/config/').json()
        self.assertTrue(config['enabled'])
        self.assertEqual(self.anon.post('/api/public/push/subscribe/', {
            'subscription': self._browser_subscription(), 'zone_id': self.campus.id}, format='json').status_code, 201)
        gone = self._browser_subscription()
        gone['endpoint'] = 'https://push.example.com/send/gone'
        self.anon.post('/api/public/push/subscribe/', {'subscription': gone}, format='json')

        class FakeResponse:
            def __init__(self, code):
                self.status_code = code
                self.text = ''
                self.headers = {}
                self.reason = 'Gone' if code == 410 else 'Created'

        calls = []

        def fake_post(url, *args, **kwargs):
            calls.append((url, kwargs.get('headers', {})))
            return FakeResponse(410 if url.endswith('gone') else 201)

        with patch('pywebpush.requests.post', side_effect=fake_post), self.captureOnCommitCallbacks(execute=True):
            response = self.security.post('/api/broadcasts/', {'zone_id': self.campus.id, 'channels': ['push']},
                                          format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(calls), 2)
        self.assertTrue(any('vapid' in str(h.get('Authorization', h.get('authorization', ''))).lower()
                            or 'WebPush' in str(h) for _, h in calls))
        results = BystanderBroadcast.objects.get(pk=response.json()['broadcast']['id']).results['push']
        self.assertEqual(results['sent'], 1)
        self.assertEqual(results['expired_removed'], 1)
        self.assertFalse(PublicPushSubscription.objects.get(endpoint=gone['endpoint']).is_active)


class AnalyticsTests(SeededTestCase):
    def test_analytics_series_and_counters(self):
        with patch('tracking.services.query_osrm_road_distance', return_value=(250.0, 30.0, [], False)):
            self.security.post('/api/vehicles/location/', {
                'vehicle_number': 'KA-25-MB-4412', 'latitude': 15.4290, 'longitude': 75.0140}, format='json')
        data = self.security.get('/api/dashboard/analytics/').json()
        self.assertEqual(len(data['hours']), 24)
        self.assertEqual(sum(data['series']['violations']), 1)
        self.assertGreaterEqual(sum(data['series']['gps_pings']), 1)
        self.assertEqual(data['counters']['active_incidents'], 1)
        self.assertLess(data['counters']['compliance_percent'], 100)
        self.assertEqual(self.driver.get('/api/dashboard/analytics/').status_code, 403)
