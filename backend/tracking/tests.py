from unittest.mock import patch

from django.test import TestCase
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from .services import is_point_inside_polygon
from .models import RestrictedZone


class CampusDemoTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        response = self.client.post('/api/seed-demo-data/', {}, format='json')
        self.assertEqual(response.status_code, 200)

    def test_location_ping_route_reaches_input_validation(self):
        response = self.client.post('/api/vehicles/location/', {}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('vehicle_number', response.json()['error'])

    def test_seeded_campus_geofence_uses_mapped_outline(self):
        campus = RestrictedZone.objects.get(name='Campus Restricted Area')
        campus.coordinates = [
            [15.4525, 75.0135],
            [15.4525, 75.0190],
            [15.4475, 75.0190],
            [15.4475, 75.0135],
            [15.4525, 75.0135]
        ]
        campus.save(update_fields=['coordinates'])
        response = self.client.post('/api/seed-demo-data/', {}, format='json')
        self.assertEqual(response.status_code, 200)
        campus.refresh_from_db()

        route = next(
            route for route in self.client.get('/api/simulation/routes/').json()
            if route['id'] == 'campus_boundary_breach'
        )

        self.assertGreaterEqual(len(campus.coordinates), 20)
        self.assertEqual(campus.coordinates[0], campus.coordinates[-1])
        self.assertEqual(
            [
                is_point_inside_polygon(
                    waypoint['lat'],
                    waypoint['lng'],
                    campus.coordinates
                )
                for waypoint in route['waypoints']
            ],
            [False, False, True, True, True]
        )

    def test_campus_demo_warns_then_notifies_on_breach(self):
        route = next(
            route for route in self.client.get('/api/simulation/routes/').json()
            if route['id'] == 'campus_boundary_breach'
        )
        statuses = []
        notifications = []

        def capture_group_send(_send):
            return lambda group, event: notifications.append((group, event))

        with patch(
            'tracking.services.query_osrm_road_distance',
            return_value=(250.0, 30.0, [], False)
        ), patch('tracking.services.get_channel_layer'), patch(
            'tracking.services.async_to_sync',
            side_effect=capture_group_send
        ):
            for waypoint in route['waypoints']:
                response = self.client.post(
                    '/api/vehicles/location/',
                    {
                        'vehicle_number': route['vehicle_number'],
                        'latitude': waypoint['lat'],
                        'longitude': waypoint['lng'],
                        'speed': waypoint['speed'],
                        'heading': waypoint['heading']
                    },
                    format='json'
                )
                self.assertEqual(response.status_code, 200)
                statuses.append(response.json()['status'])

        self.assertEqual(
            statuses,
            [
                'APPROACHING_WARNING',
                'APPROACHING_WARNING',
                'VIOLATION_INSIDE',
                'VIOLATION_INSIDE',
                'VIOLATION_INSIDE'
            ]
        )
        self.assertTrue(any(
            group == 'security_room'
            and event['payload']['status'] == 'VIOLATION_INSIDE'
            for group, event in notifications
        ))

    def test_seeded_demo_accounts_can_log_in(self):
        for username, password in (
            ('admin', 'admin123'),
            ('security', 'security123'),
            ('driver', 'driver123')
        ):
            with self.subTest(username=username):
                response = self.client.post(
                    '/api/auth/login/',
                    {'username': username, 'password': password},
                    format='json'
                )
                self.assertEqual(response.status_code, 200)

    def test_registration_requires_and_saves_phone_and_optional_location(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'registered_driver',
                'password': 'Long-enough-password-123!',
                'full_name': 'Registered Driver',
                'phone': '+91 98765 43210',
                'role': 'DRIVER',
                'vehicle_number': 'KA-25-AB-1234',
                'latitude': 15.45,
                'longitude': 75.01
            },
            format='json'
        )

        self.assertEqual(response.status_code, 201)
        profile = User.objects.get(username='registered_driver').profile
        self.assertEqual(profile.phone, '+91 98765 43210')
        self.assertEqual(profile.last_known_latitude, 15.45)
        self.assertEqual(profile.last_known_longitude, 75.01)
        self.assertIsNotNone(profile.location_updated_at)

        without_location = self.client.post(
            '/api/auth/register/',
            {
                'username': 'registered_without_location',
                'password': 'password123',
                'phone': '+1 202 555 0100'
            },
            format='json'
        )
        self.assertEqual(without_location.status_code, 201)
        profile_without_location = User.objects.get(
            username='registered_without_location'
        ).profile
        self.assertIsNone(profile_without_location.last_known_latitude)
        self.assertIsNone(profile_without_location.last_known_longitude)

    def test_registration_rejects_missing_phone_or_invalid_location(self):
        missing_phone = self.client.post(
            '/api/auth/register/',
            {'username': 'no_phone', 'password': 'password123'},
            format='json'
        )
        self.assertEqual(missing_phone.status_code, 400)
        self.assertIn('phone', missing_phone.json()['error'].lower())

        invalid_location = self.client.post(
            '/api/auth/register/',
            {
                'username': 'invalid_location',
                'password': 'password123',
                'phone': '+1 202 555 0100',
                'latitude': 91,
                'longitude': 75
            },
            format='json'
        )
        self.assertEqual(invalid_location.status_code, 400)
