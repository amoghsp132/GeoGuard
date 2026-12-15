import json
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import (
    AuthToken,
    RestrictedZone,
    Vehicle,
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
        self.perimeter = RestrictedZone.objects.get(name='Main Facility Perimeter')


class PerimeterDemoTests(SeededTestCase):
    def test_duplicate_vehicle_id_returns_validation_error(self):
        response = self.admin.post('/api/vehicles/', {
            'vehicle_number': ' emp-1021 ',
            'driver_name': 'Duplicate Subject',
            'vehicle_type': 'CAR',
            'subject_type': 'PERSON',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('vehicle_number', response.json())
        self.assertEqual(Vehicle.objects.filter(vehicle_number='EMP-1021').count(), 1)

    def test_location_ping_route_reaches_input_validation(self):
        response = self.security.post('/api/vehicles/location/', {}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('vehicle_number', response.json()['error'])

    def test_location_ping_requires_authentication(self):
        response = self.anon.post('/api/vehicles/location/', {}, format='json')
        self.assertEqual(response.status_code, 401)

    def test_location_ping_rejects_out_of_range_coordinates(self):
        response = self.security.post('/api/vehicles/location/', {
            'vehicle_number': 'EMP-1021', 'latitude': 95, 'longitude': 75}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_driver_can_only_report_assigned_vehicle(self):
        with patch('tracking.services.query_osrm_road_distance', return_value=(900.0, 90.0, [], False)):
            own = self.driver.post('/api/vehicles/location/', {
                'vehicle_number': 'EMP-1021', 'latitude': 15.46, 'longitude': 74.99}, format='json')
            other = self.driver.post('/api/vehicles/location/', {
                'vehicle_number': 'KA-25-MB-4412', 'latitude': 15.46, 'longitude': 74.99}, format='json')
        self.assertEqual(own.status_code, 200)
        self.assertEqual(other.status_code, 403)

    def test_seeded_perimeter_geofence_uses_mapped_outline(self):
        self.perimeter.coordinates = [
            [15.4525, 75.0135], [15.4525, 75.0190], [15.4475, 75.0190], [15.4475, 75.0135], [15.4525, 75.0135]
        ]
        self.perimeter.save(update_fields=['coordinates'])
        self.assertEqual(self.anon.post('/api/seed-demo-data/', {}, format='json').status_code, 200)
        self.perimeter.refresh_from_db()
        route = next(r for r in self.security.get('/api/simulation/routes/').json()
                     if r['id'] == 'restricted_perimeter_breach')
        self.assertGreaterEqual(len(self.perimeter.coordinates), 20)
        self.assertEqual(self.perimeter.coordinates[0], self.perimeter.coordinates[-1])
        inside = [is_point_inside_polygon(w['lat'], w['lng'], self.perimeter.coordinates) for w in route['waypoints']]
        first_in = inside.index(True)
        self.assertGreaterEqual(first_in, 5)                 # approaches along the road first
        self.assertFalse(any(inside[:first_in]))
        self.assertTrue(all(inside[first_in:]))

    def test_perimeter_demo_warns_then_notifies_on_breach(self):
        route = next(r for r in self.security.get('/api/simulation/routes/').json()
                     if r['id'] == 'restricted_perimeter_breach')
        statuses, notifications = [], []

        def capture_group_send(_send):
            return lambda group, event: notifications.append((group, event))

        def fake_road(lat1, lng1, lat2, lng2):
            # Roads are longer than the straight line: 1.2 x the great-circle distance.
            from .services import haversine_distance
            d = haversine_distance(lat1, lng1, lat2, lng2) * 1.2
            return d, d / 10.0, [], False

        with patch('tracking.services.query_osrm_road_distance', side_effect=fake_road), \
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
        first_warning = statuses.index('APPROACHING_WARNING')
        # Far away: normal; then warned on the approach; then a breach that lasts.
        self.assertEqual(statuses[0], 'NORMAL')
        self.assertLess(first_warning, first_violation)
        self.assertEqual(set(statuses[:first_warning]), {'NORMAL'})
        self.assertEqual(set(statuses[first_warning:first_violation]), {'APPROACHING_WARNING'})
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
        self.assertEqual(numbers, ['EMP-1021'])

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

    def test_driver_registration_saves_phone_and_location(self):
        response = self.client.post('/api/auth/register/', {
            'username': 'registered_driver', 'password': STRONG_PASSWORD, 'full_name': 'Registered Driver',
            'email': 'registered.driver@example.com', 'phone': '+91 98765 43210',
            'role': 'DRIVER', 'vehicle_number': 'KA-25-AB-1234',
            'latitude': 15.45, 'longitude': 75.01,
        }, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()['token'].startswith('ggt_'))
        profile = User.objects.get(username='registered_driver').profile
        self.assertEqual(profile.phone, '+91 98765 43210')
        self.assertEqual(profile.last_known_latitude, 15.45)

    def test_driver_registration_requires_an_unassigned_tracking_id(self):
        from .models import Vehicle

        payload = {
            'password': STRONG_PASSWORD,
            'full_name': 'Registered Driver',
            'email': 'new.driver@example.com',
            'phone': '+91 98765 43210',
            'role': 'DRIVER',
        }
        missing = self.client.post('/api/auth/register/', {
            **payload, 'username': 'driver_without_id',
        }, format='json')
        self.assertEqual(missing.status_code, 400)

        Vehicle.objects.create(vehicle_number='KA-25-AB-1234', driver_name='Existing Driver')
        duplicate = self.client.post('/api/auth/register/', {
            **payload, 'username': 'driver_with_duplicate_id', 'vehicle_number': 'KA-25-AB-1234',
        }, format='json')
        self.assertEqual(duplicate.status_code, 400)
        self.assertFalse(User.objects.filter(username='driver_with_duplicate_id').exists())

    def test_staff_registration_requires_admin_approval(self):
        response = self.client.post('/api/auth/register/', {
            'username': 'wannabe_admin', 'password': STRONG_PASSWORD, 'email': 'admin.candidate@example.com',
            'phone': '+1 202 555 0100', 'role': 'ADMIN',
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
            'username': 'weak', 'password': 'password123', 'email': 'weak@example.com',
            'phone': '+1 202 555 0100'}, format='json')
        self.assertEqual(weak.status_code, 400)
        missing_phone = self.client.post('/api/auth/register/', {
            'username': 'no_phone', 'password': STRONG_PASSWORD, 'email': 'no.phone@example.com'}, format='json')
        self.assertEqual(missing_phone.status_code, 400)
        self.assertIn('phone', missing_phone.json()['error'].lower())
        bad_location = self.client.post('/api/auth/register/', {
            'username': 'bad_location', 'password': STRONG_PASSWORD, 'email': 'bad.location@example.com',
            'phone': '+1 202 555 0100',
            'latitude': 91, 'longitude': 75}, format='json')
        self.assertEqual(bad_location.status_code, 400)

    def test_registration_requires_email(self):
        response = self.client.post('/api/auth/register/', {
            'username': 'no_email', 'password': STRONG_PASSWORD, 'phone': '+1 202 555 0100',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('email', response.json()['error'].lower())


class PublicEndpointTests(SeededTestCase):
    def test_bystander_alert_endpoints_are_gone(self):
        for path in ('/alert/', '/api/broadcasts/', '/api/beacon-nodes/', '/api/public/zones/',
                     '/api/public/broadcasts/active/', '/api/user/push-subscribe/'):
            self.assertEqual(self.client.get(path).status_code, 404, path)

    def test_health(self):
        self.assertEqual(self.anon.get('/api/health/').json()['status'], 'ok')

    def test_demo_seed_can_be_disabled(self):
        from django.conf import settings
        with self.settings(GEOGUARD={**settings.GEOGUARD, 'ENABLE_DEMO_SEED': False}):
            self.assertEqual(self.anon.post('/api/seed-demo-data/').status_code, 404)

    def test_demo_seed_rejected_from_remote_addresses(self):
        remote = APIClient(REMOTE_ADDR='203.0.113.9')
        self.assertEqual(remote.post('/api/seed-demo-data/').status_code, 403)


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
