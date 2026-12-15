"""Role-based zone access: decisions, time windows, API, organisations and walking routes."""
import datetime as dt
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .access import decide, load_rules_for_role
from .models import AccessRole, AreaType, Organisation, RestrictedZone, Vehicle, ViolationLog, ZoneAccessRule
from .tests import SeededTestCase

# Wednesday 9 Dec 2026, 14:30 IST (inside visitor and manager hours)
REVIEW_TIME = timezone.make_aware(dt.datetime(2026, 12, 9, 14, 30))
NIGHT_TIME = timezone.make_aware(dt.datetime(2026, 12, 9, 22, 0))
SUNDAY = timezone.make_aware(dt.datetime(2026, 12, 13, 11, 0))


def walk(client, route):
    statuses = []
    with patch('tracking.services.get_channel_layer'), \
            patch('tracking.services.async_to_sync', side_effect=lambda f: (lambda *a, **k: None)):
        for w in route['waypoints']:
            r = client.post('/api/vehicles/location/', {
                'vehicle_number': route['vehicle_number'], 'latitude': w['lat'], 'longitude': w['lng'],
                'speed': w['speed'], 'heading': w['heading']}, format='json')
            assert r.status_code == 200, r.content
            statuses.append(r.json())
    return statuses


class AccessDecisionTests(SeededTestCase):
    def setUp(self):
        super().setUp()
        self.ops = RestrictedZone.objects.get(name='Operations & Testing Wing')
        self.server = RestrictedZone.objects.get(name='Data Centre & Server Vault')

    def subject(self, ident):
        return Vehicle.objects.select_related('access_role').get(vehicle_number=ident)

    def test_role_without_rule_is_denied(self):
        employee = self.subject('EMP-1021')
        d = decide(employee, self.ops, load_rules_for_role(employee.access_role), REVIEW_TIME)
        self.assertFalse(d.allowed)
        self.assertIn("'Employee / Staff' is not permitted", d.reason)

    def test_time_window_allows_then_denies(self):
        manager = self.subject('MGR-0204')
        rules = load_rules_for_role(manager.access_role)
        self.assertTrue(decide(manager, self.ops, rules, REVIEW_TIME).allowed)
        late = decide(manager, self.ops, rules, NIGHT_TIME)
        self.assertFalse(late.allowed)
        self.assertIn('08:00', late.reason)

    def test_weekday_restriction(self):
        visitor = self.subject('VIS-0457')
        rules = load_rules_for_role(visitor.access_role)
        self.assertTrue(decide(visitor, self.perimeter, rules, REVIEW_TIME).allowed)
        self.assertFalse(decide(visitor, self.perimeter, rules, SUNDAY).allowed)

    def test_overnight_window(self):
        guard = AccessRole.objects.get(code='security')
        rule = ZoneAccessRule.objects.get(zone=self.server, role=guard)
        rule.start_time, rule.end_time, rule.days = dt.time(20, 0), dt.time(6, 0), ''
        rule.save()
        sec = self.subject('SEC-0007')
        rules = load_rules_for_role(sec.access_role)
        self.assertTrue(decide(sec, self.server, rules, NIGHT_TIME).allowed)
        self.assertFalse(decide(sec, self.server, rules, REVIEW_TIME).allowed)

    def test_subject_without_role_is_denied_everywhere(self):
        truck = self.subject('KA-25-MB-4412')
        self.assertIsNone(truck.access_role)
        self.assertFalse(decide(truck, self.perimeter, {}, REVIEW_TIME).allowed)

    def test_admin_role_is_always_allowed(self):
        person = self.subject('EMP-1021')
        person.access_role = AccessRole.objects.get(code='admin')
        self.assertTrue(decide(person, self.ops, {}, NIGHT_TIME).allowed)


class WalkingRouteTests(SeededTestCase):
    def routes(self):
        return {r['id']: r for r in self.security.get('/api/simulation/routes/').json()}

    def test_visitor_warned_then_violation_with_reason(self):
        with patch('tracking.services.access_now', return_value=REVIEW_TIME):
            results = walk(self.security, self.routes()['visitor_operations_wing'])
        statuses = [r['status'] for r in results]
        self.assertIn('APPROACHING_WARNING', statuses)
        self.assertEqual(statuses[-1], 'VIOLATION_INSIDE')
        self.assertEqual(results[-1]['zone_name'], 'Operations & Testing Wing')
        log = ViolationLog.objects.get(vehicle__vehicle_number='VIS-0457')
        self.assertEqual(log.access_role_name, 'Visitor')
        self.assertIn('not permitted', log.access_reason)

    def test_employee_allowed_in_quarters_without_alert(self):
        with patch('tracking.services.access_now', return_value=REVIEW_TIME):
            results = walk(self.security, self.routes()['employee_quarters_ok'])
        self.assertTrue(all(r['status'] == 'NORMAL' for r in results), [r['status'] for r in results])
        self.assertIn('Restricted Staff Quarters', results[-1]['authorized_zones'])
        self.assertFalse(ViolationLog.objects.filter(vehicle__vehicle_number='EMP-1021').exists())

    def test_employee_denied_in_server_vault(self):
        with patch('tracking.services.access_now', return_value=REVIEW_TIME):
            results = walk(self.security, self.routes()['employee_server_vault'])
        self.assertEqual(results[-1]['status'], 'VIOLATION_INSIDE')
        self.assertEqual(results[-1]['zone_name'], 'Data Centre & Server Vault')


class AccessApiTests(SeededTestCase):
    def test_matrix_readable_by_security_not_driver(self):
        self.assertEqual(self.security.get('/api/access/matrix/').status_code, 200)
        self.assertEqual(self.driver.get('/api/access/matrix/').status_code, 403)

    def test_only_admin_changes_rules(self):
        ops = RestrictedZone.objects.get(name='Operations & Testing Wing')
        employee = AccessRole.objects.get(code='employee')
        body = {'zone': ops.id, 'rules': [{'role': employee.id, 'start_time': '10:00', 'end_time': '12:00',
                                            'days': '0123456'}]}
        self.assertEqual(self.security.put('/api/access/matrix/', body, format='json').status_code, 403)
        r = self.admin.put('/api/access/matrix/', body, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(ZoneAccessRule.objects.filter(zone=ops).count(), 1)
        self.assertEqual(ZoneAccessRule.objects.get(zone=ops).days, '')  # all 7 days = every day

    def test_rule_needs_both_times(self):
        ops = RestrictedZone.objects.get(name='Operations & Testing Wing')
        employee = AccessRole.objects.get(code='employee')
        r = self.admin.put('/api/access/matrix/', {'zone': ops.id, 'rules': [
            {'role': employee.id, 'start_time': '10:00'}]}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_custom_role_and_area_type_lifecycle(self):
        r = self.admin.post('/api/access/roles/', {'code': 'Lab Assistant', 'name': 'Lab assistant',
                                                   'role_set': 'CUSTOM', 'color': '#334155'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['code'], 'lab-assistant')
        builtin = AccessRole.objects.get(code='employee')
        self.assertEqual(self.admin.delete(f'/api/access/roles/{builtin.id}/').status_code, 409)
        self.assertEqual(self.admin.delete(f"/api/access/roles/{r.json()['id']}/").status_code, 204)

        a = self.admin.post('/api/access/area-types/', {'code': 'loading dock', 'name': 'Loading dock',
                                                        'category': 'CUSTOM'}, format='json')
        self.assertEqual(a.status_code, 201, a.content)
        self.assertTrue(AreaType.objects.filter(code='LOADING_DOCK').exists())

    def test_zone_rejects_unknown_area_type(self):
        r = self.admin.post('/api/zones/', {'name': 'Test zone', 'zone_type': 'NOPE',
                                            'coordinates': [[15.43, 75.01], [15.43, 75.02], [15.42, 75.02]]},
                            format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('zone_type', r.json().get('details', r.json()))

    def test_site_type_filters_active_roles(self):
        self.admin.put('/api/access/site/', {'site_type': 'RESIDENTIAL'}, format='json')
        codes = {r['code'] for r in self.security.get('/api/access/roles/?active=1').json()}
        self.assertIn('resident', codes)
        self.assertNotIn('employee', codes)
        self.assertIn('security', codes)

    def test_access_check_lists_every_zone(self):
        r = self.security.get('/api/access/check/?subject=EMP-1021')
        self.assertEqual(r.status_code, 200)
        names = {z['zone_name']: z['allowed'] for z in r.json()['zones']}
        self.assertFalse(names['Operations & Testing Wing'])
        self.assertFalse(names['Data Centre & Server Vault'])
        self.assertNotIn('Dharwad Cantonment Security Zone', names)

    def test_my_permissions_returns_user_zone_rules(self):
        r = self.driver.get('/api/access/my-permissions/')
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data['assigned_vehicle_number'], 'EMP-1021')
        self.assertEqual(data['organisation_name'], 'Enterprise Operations Demo')
        self.assertEqual(data['organisation_id'], 'EMP-1021')
        self.assertTrue(any(z['zone_name'] == 'Data Centre & Server Vault' and not z['allowed'] for z in data['zones']))


class OrganisationAndDemoTests(SeededTestCase):
    def test_reseed_removes_legacy_demo_and_keeps_universal_data(self):
        from .access_demo import LEGACY_VEHICLES, LEGACY_ZONE_NAMES
        legacy_zone = LEGACY_ZONE_NAMES[0]
        legacy_vehicle = LEGACY_VEHICLES[0]
        RestrictedZone.objects.create(name=legacy_zone, zone_type='GENERAL',
                                      coordinates=[[15.44, 75.00], [15.44, 75.01], [15.43, 75.01], [15.44, 75.00]])
        Vehicle.objects.create(vehicle_number=legacy_vehicle, driver_name='Legacy')
        from .access_demo import seed_access_demo
        result = seed_access_demo()
        self.assertFalse(RestrictedZone.objects.filter(name=legacy_zone).exists())
        self.assertFalse(Vehicle.objects.filter(vehicle_number=legacy_vehicle).exists())
        self.assertEqual(RestrictedZone.objects.count(), result['zones'])
        self.assertEqual(Vehicle.objects.filter(subject_type='PERSON').count(), 16)
        self.assertIsNone(Vehicle.objects.get(vehicle_number='KA-25-MB-4412').access_role)

    def test_organisation_search_and_non_blocking_login_signup(self):
        # Searchable directory returns seeded organisations
        res = self.anon.get('/api/public/organisations/?q=Enterprise')
        self.assertEqual(res.status_code, 200)
        names = [o['name'] for o in res.json()['organisations']]
        self.assertIn('Enterprise Operations Demo', names)

        # New user can sign up with an unlisted organisation and custom org ID (never blocked)
        signup = self.anon.post('/api/auth/register/', {
            'role': 'MEMBER',
            'full_name': 'Priya Nair',
            'username': 'priya.nair',
            'password': 'OrgUser#2026x',
            'email': 'priya.nair@example.com',
            'phone': '+91 98765 43210',
            'organisation_name': 'Horizon Biotech Labs',
            'organisation_id': 'HBL/EMP/409',
        }, format='json')
        self.assertEqual(signup.status_code, 201, signup.content)
        user = signup.json()['user']
        self.assertEqual(user['organisation_name'], 'Horizon Biotech Labs')
        self.assertEqual(user['organisation_id'], 'HBL/EMP/409')
        self.assertTrue(Organisation.objects.filter(name='Horizon Biotech Labs').exists())

        # Sign-in takes a single account identifier and does not change organisation data.
        login_res = self.anon.post('/api/auth/login/', {
            'identifier': 'priya.nair@example.com',
            'password': 'OrgUser#2026x',
        }, format='json')
        self.assertEqual(login_res.status_code, 200, login_res.content)
        self.assertEqual(login_res.json()['user']['organisation_name'], 'Horizon Biotech Labs')
        self.assertEqual(login_res.json()['user']['organisation_id'], 'HBL/EMP/409')

    def test_residential_layout_and_rules(self):
        layout = RestrictedZone.objects.get(name='Residential Community Demo')
        self.assertEqual(layout.zone_type, 'RESIDENTIAL_LAYOUT')
        self.assertEqual(RestrictedZone.objects.filter(name__startswith='Community - ').count(), 5)
        tank = RestrictedZone.objects.get(name='Community - Water Tank & Pump House')
        self.assertTrue(is_inside(layout, tank))
        codes = {r['code'] for r in self.admin.get('/api/access/matrix/').json()['roles']}
        self.assertTrue({'resident', 'domestic-staff', 'maintenance', 'employee'} <= codes)

        resident = AccessRole.objects.get(code='resident')
        maintenance = AccessRole.objects.get(code='maintenance')
        employee = AccessRole.objects.get(code='employee')

        def ok(role, zone, when):
            return decide(SimpleNamespace(access_role=role), zone, load_rules_for_role(role), when).allowed
        self.assertTrue(ok(resident, layout, NIGHT_TIME))
        self.assertFalse(ok(resident, tank, REVIEW_TIME))
        self.assertTrue(ok(maintenance, tank, REVIEW_TIME))
        self.assertFalse(ok(maintenance, tank, SUNDAY))
        self.assertFalse(ok(employee, layout, REVIEW_TIME))

    def test_route7_visitor_warned_then_breach_at_pump_house(self):
        routes = {r['id']: r for r in self.security.get('/api/simulation/routes/').json()}
        with patch('tracking.services.access_now', return_value=REVIEW_TIME):
            results = walk(self.security, routes['visitor_utility_yard'])
        statuses = [r['status'] for r in results]
        first = statuses.index('VIOLATION_INSIDE')
        self.assertIn('APPROACHING_WARNING', statuses[:first])
        self.assertNotIn('VIOLATION_INSIDE', statuses[:first])
        self.assertTrue(all(s == 'NORMAL' for s in statuses[:3]), statuses)
        self.assertEqual(results[first]['zone_name'], 'Community - Water Tank & Pump House')
        self.assertEqual(ViolationLog.objects.filter(vehicle__vehicle_number='VIS-0612').count(), 1)


class MemberAccountTests(SeededTestCase):
    def test_public_roles_hide_admin_and_security(self):
        codes = {r['code'] for r in APIClient().get('/api/public/access-roles/').json()['roles']}
        self.assertIn('employee', codes)
        self.assertNotIn('admin', codes)
        self.assertNotIn('security', codes)

    def test_self_signup_gets_basic_role_and_can_sign_in(self):
        anon = APIClient()
        r = anon.post('/api/auth/register/', {'role': 'MEMBER', 'access_role': 'manager', 'full_name': 'Kiran Rao',
                                              'username': 'kiran.rao', 'password': 'OrgUser#2026x',
                                              'email': 'kiran.rao@example.com',
                                              'phone': '+91 98765 43210',
                                              'organisation_name': 'Horizon Labs',
                                              'organisation_id': 'HZN-901'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertFalse(r.json()['pending_approval'])
        user = r.json()['user']
        self.assertEqual(user['assigned_vehicle_number'], 'HZN-901')
        self.assertEqual(user['access_role'], 'basic')          # requested 'manager' is ignored
        subject = Vehicle.objects.get(vehicle_number=user['assigned_vehicle_number'])
        self.assertEqual(subject.subject_type, 'PERSON')
        self.assertEqual(subject.organisation.name, 'Horizon Labs')
        for identifier in ('kiran.rao@example.com', '919876543210', 'HZN-901'):
            with self.subTest(identifier=identifier):
                login = anon.post('/api/auth/login/', {
                    'identifier': identifier,
                    'password': 'OrgUser#2026x',
                }, format='json')
                self.assertEqual(login.status_code, 200, login.content)

    def test_self_signup_requires_phone_number(self):
        response = APIClient().post('/api/auth/register/', {
            'role': 'MEMBER', 'full_name': 'Kiran Rao', 'username': 'kiran.without.phone',
            'password': 'OrgUser#2026x', 'email': 'kiran.without.phone@example.com',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('phone', response.json()['error'].lower())

    def test_self_signup_requires_email(self):
        response = APIClient().post('/api/auth/register/', {
            'role': 'MEMBER', 'full_name': 'Kiran Rao', 'username': 'kiran.without.email',
            'password': 'OrgUser#2026x', 'phone': '+91 98765 43210',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('email', response.json()['error'].lower())

    def test_self_signup_cannot_claim_an_existing_id(self):
        r = APIClient().post('/api/auth/register/', {
            'role': 'MEMBER', 'full_name': 'Not Rahul', 'member_id': 'EMP-1021',
            'username': 'fake.rahul', 'password': 'OrgUser#2026x',
            'email': 'fake.rahul@example.com', 'phone': '+91 98765 43210',
        }, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Vehicle.objects.get(vehicle_number='EMP-1021').driver_name, 'Rahul Patil')

    def test_admin_generates_credentials_for_a_member(self):
        r = self.admin.post('/api/admin/users/', {'role': 'MEMBER', 'access_role': 'manager', 'full_name': 'Dr. Asha Rao',
                                                   'username': 'asha.rao', 'generate_password': True,
                                                   'assigned_vehicle_number': 'MGR-0999'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        pwd = r.json()['generated_password']
        self.assertGreaterEqual(len(pwd), 12)
        self.assertEqual(r.json()['user']['access_role'], 'manager')
        login = APIClient().post('/api/auth/login/', {'username': 'asha.rao', 'password': pwd}, format='json')
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json()['user']['assigned_vehicle_number'], 'MGR-0999')
        self.assertEqual(login.json()['user']['access_role_name'], 'Operations Lead')


class RoadRouteTests(SeededTestCase):
    def routes(self):
        return {r['id']: r for r in self.security.get('/api/simulation/routes/').json()}

    def test_registered_shuttle_enters_without_alert(self):
        with patch('tracking.services.access_now', return_value=REVIEW_TIME), \
                patch('tracking.services.query_osrm_road_distance', side_effect=lambda a, b, c, d: (999.0, 90.0, [], True)):
            results = walk(self.security, self.routes()['authorized_shuttle_permitted'])
        self.assertTrue(all(r['status'] == 'NORMAL' for r in results), [r['status'] for r in results])
        self.assertFalse(ViolationLog.objects.filter(vehicle__vehicle_number='KA-25-F-3456').exists())

    def test_vehicle_reports_road_and_straight_distance(self):
        from .services import haversine_distance

        def fake_osrm(lat1, lng1, lat2, lng2):
            straight = haversine_distance(lat1, lng1, lat2, lng2)
            return straight * 1.6, straight * 1.6 / 9.7, [], True

        route = self.routes()['restricted_perimeter_breach']
        with patch('tracking.services.access_now', return_value=REVIEW_TIME), \
                patch('tracking.services.query_osrm_road_distance', side_effect=fake_osrm):
            results = walk(self.security, {**route, 'waypoints': route['waypoints'][:3]})
        first = results[0]
        self.assertEqual(first['distance_method'], 'road (OSRM)')
        self.assertLess(first['straight_distance_meters'], first['distance_to_boundary'])

    def test_delivery_van_denied_after_hours(self):
        with patch('tracking.services.access_now', return_value=NIGHT_TIME), \
                patch('tracking.services.query_osrm_road_distance', side_effect=lambda a, b, c, d: (300.0, 30.0, [], True)):
            results = walk(self.security, self.routes()['delivery_van_hours'])
        self.assertEqual(results[-1]['status'], 'VIOLATION_INSIDE')
        log = ViolationLog.objects.get(vehicle__vehicle_number='KA-25-C-7781')
        self.assertIn('08:00', log.access_reason)


class IncidentDedupTests(SeededTestCase):
    def test_acknowledged_incident_is_not_duplicated_while_still_inside(self):
        inside = {'vehicle_number': 'KA-25-MB-4412', 'latitude': 15.4290, 'longitude': 75.0142, 'speed': 5, 'heading': 0}
        with patch('tracking.services.get_channel_layer'), \
                patch('tracking.services.async_to_sync', side_effect=lambda f: (lambda *a, **k: None)):
            self.security.post('/api/vehicles/location/', inside, format='json')
            incident = ViolationLog.objects.get(vehicle__vehicle_number='KA-25-MB-4412')
            self.security.patch(f'/api/violations/{incident.id}/', {'status': 'ACKNOWLEDGED'}, format='json')
            self.security.post('/api/vehicles/location/', inside, format='json')
        self.assertEqual(ViolationLog.objects.filter(vehicle__vehicle_number='KA-25-MB-4412').count(), 1)


def is_inside(outer, inner):
    from shapely.geometry import Polygon
    return Polygon([(p[1], p[0]) for p in outer.coordinates]).contains(
        Polygon([(p[1], p[0]) for p in inner.coordinates]))


class LoadDemoUpgradeTests(SeededTestCase):
    def test_existing_database_gets_new_demo_parts_without_changes(self):
        from io import StringIO
        from django.core.management import call_command
        RestrictedZone.objects.filter(name__startswith='Community').delete()
        ops = RestrictedZone.objects.get(name='Operations & Testing Wing')
        ops.warning_threshold_meters = 77
        ops.save()
        out = StringIO()
        call_command('load_demo', '--if-empty', stdout=out)
        self.assertIn('Residential Community Demo', out.getvalue())
        self.assertTrue(RestrictedZone.objects.filter(name='Residential Community Demo').exists())
        self.assertEqual(RestrictedZone.objects.get(name='Operations & Testing Wing').warning_threshold_meters, 77)
        out = StringIO()
        call_command('load_demo', '--if-empty', stdout=out)
        self.assertEqual(out.getvalue().strip(), 'Demo already loaded.')


class ShowcaseSiteTests(SeededTestCase):
    def test_site_seed_is_repeatable_and_marks_incidents_as_simulated(self):
        from .management.commands.seed_showcase_sites import SITE_DATA, seed_showcase

        people = [
            {'site': 'campus', 'id': 'CAMPUS-DEMO-101', 'name': 'Campus Test One',
             'role': 'campus-student', 'demo_incident_status': 'ACKNOWLEDGED'},
            {'site': 'campus', 'id': 'CAMPUS-DEMO-102', 'name': 'Campus Test Two',
             'role': 'campus-student', 'demo_incident_status': 'RESOLVED'},
        ]
        result = seed_showcase(people, 'admin')
        self.assertEqual(result['sites'], 2)
        self.assertEqual(result['incidents'], 4)
        self.assertEqual(Organisation.objects.filter(name__in=[
            data['name'] for data in SITE_DATA.values()
        ]).count(), 2)

        incidents = ViolationLog.objects.filter(vehicle__vehicle_number__startswith='CAMPUS-DEMO-')
        self.assertEqual(incidents.count(), 2)
        self.assertTrue(all('SIMULATED DEMO EVENT' in note
                            for note in incidents.values_list('security_notes', flat=True)))
        self.assertEqual(
            set(incidents.values_list('status', flat=True)), {'ACKNOWLEDGED', 'RESOLVED'})

        campus = Organisation.objects.get(name=SITE_DATA['campus']['name'])
        community = Organisation.objects.get(name=SITE_DATA['gandhinagar']['name'])
        campus_stats = self.admin.get(f'/api/dashboard/analytics/?organisation={campus.id}').json()['counters']
        community_stats = self.admin.get(f'/api/dashboard/analytics/?organisation={community.id}').json()['counters']
        self.assertEqual(campus_stats['open_incidents'], 2)
        self.assertEqual(campus_stats['incidents_today'], 4)
        self.assertEqual(community_stats['open_incidents'], 0)
        self.assertEqual(community_stats['active_zones'], 2)
        campus_matrix = self.admin.get(f'/api/access/matrix/?organisation={campus.id}').json()
        self.assertEqual({zone['organisation'] for zone in campus_matrix['zones']}, {campus.id})
        campus_role_codes = {role['code'] for role in campus_matrix['roles']}
        self.assertIn('campus-student', campus_role_codes)
        self.assertNotIn('community-resident', campus_role_codes)

        repeated = seed_showcase(people, 'admin')
        self.assertEqual(repeated['incidents'], 0)
        self.assertEqual(incidents.count(), 2)

    def test_seed_adds_named_campus_people_and_optional_logins(self):
        from .management.commands.seed_showcase_sites import seed_showcase

        result = seed_showcase([], create_accounts=True)
        credentials = result['created_credentials']
        self.assertEqual(set(credentials), {'2SD23CS030', '2SD23CS011', '2SD23CS062', '2SD23CS019'})
        campus_people = Vehicle.objects.filter(organisation__name='SDMCET Campus')
        self.assertEqual(campus_people.count(), 4)
        aryan = Vehicle.objects.get(vehicle_number='2SD23CS019')
        dharesh = Vehicle.objects.get(vehicle_number='2SD23CS030')
        self.assertEqual(aryan.driver_name, 'Aryan Shetty')
        self.assertEqual(dharesh.driver_name, 'Dharesh Dodmani')
        self.assertEqual(aryan.violations.get().status, 'ACKNOWLEDGED')
        self.assertEqual(dharesh.violations.get().status, 'RESOLVED')

        amogh = User.objects.get(username='2SD23CS011')
        self.assertEqual(amogh.profile.role, 'ADMIN')
        self.assertEqual(amogh.profile.assigned_vehicle_number, '2SD23CS011')
        login = APIClient().post('/api/auth/login/', {
            'username': '2SD23CS011', 'password': credentials['2SD23CS011'],
        }, format='json')
        self.assertEqual(login.status_code, 200, login.content)

    def test_seed_preserves_existing_live_tracking_and_incidents(self):
        from .management.commands.seed_showcase_sites import SITE_DATA, seed_showcase

        previous_site = Organisation.objects.create(name='Existing Campus')
        aryan = Vehicle.objects.create(
            vehicle_number='2SD23CS019', driver_name='Aryan Shetty',
            organisation=previous_site, subject_type='PERSON',
            current_latitude=12.345, current_longitude=67.89,
            current_status='APPROACHING_WARNING',
        )
        seed_showcase([], 'admin')
        aryan.refresh_from_db()
        self.assertEqual(aryan.organisation.name, SITE_DATA['campus']['name'])
        self.assertEqual(aryan.current_latitude, 12.345)
        self.assertEqual(aryan.current_longitude, 67.89)
        self.assertEqual(aryan.current_status, 'APPROACHING_WARNING')

        zone = RestrictedZone.objects.get(name='Exam Department Restricted Area')
        live_incident = ViolationLog.objects.create(
            vehicle=aryan, zone=zone, latitude=12.345, longitude=67.89,
            status='ACTIVE', security_notes='Live incident; do not overwrite.',
        )
        seed_showcase([], 'admin')
        live_incident.refresh_from_db()
        self.assertEqual(live_incident.status, 'ACTIVE')
        self.assertEqual(live_incident.security_notes, 'Live incident; do not overwrite.')
        simulated = ViolationLog.objects.filter(
            vehicle=aryan, zone=zone, security_notes__startswith='SIMULATED DEMO EVENT',
        )
        self.assertEqual(simulated.count(), 1)

    def test_subject_location_does_not_trigger_a_different_sites_zone(self):
        from .management.commands.seed_showcase_sites import SITE_DATA, seed_showcase
        from .services import process_vehicle_location

        seed_showcase([], 'admin')
        campus = Organisation.objects.get(name=SITE_DATA['campus']['name'])
        gandhinagar = SITE_DATA['gandhinagar']
        RestrictedZone.objects.filter(organisation__name=SITE_DATA['campus']['name']).update(is_active=False)
        member_role = AccessRole.objects.get(code='campus-student')
        subject = Vehicle.objects.create(
            vehicle_number='CAMPUS-SCOPE-101', driver_name='Site Scope Test',
            subject_type='PERSON', organisation=campus, access_role=member_role,
        )
        lat, lng = gandhinagar['zones'][1][4]
        with patch('tracking.services.get_channel_layer', return_value=None):
            result = process_vehicle_location(subject.id, lat, lng)
        self.assertEqual(result['status'], 'NORMAL')
        self.assertFalse(ViolationLog.objects.filter(vehicle=subject).exists())


class CampusGeofenceSeedTests(TestCase):
    def test_showcase_geofences_use_sdmcet_dhavalagiri_location(self):
        from .management.commands.seed_showcase_sites import SITE_DATA, seed_showcase

        seed_showcase([])
        campus = RestrictedZone.objects.get(name='SDMCET Engineering College Boundary')
        exam = RestrictedZone.objects.get(name='Exam Department Restricted Area')
        self.assertEqual(campus.coordinates, SITE_DATA['campus']['boundary'])
        self.assertEqual(SITE_DATA['campus']['center'], (15.4285932, 75.0150177))
        self.assertGreater(exam.coordinates[0][0], 15.425)
        self.assertLess(exam.coordinates[0][0], 15.433)
        self.assertGreater(exam.coordinates[0][1], 75.012)
        self.assertLess(exam.coordinates[0][1], 75.017)
