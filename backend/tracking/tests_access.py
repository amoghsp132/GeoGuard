"""Role-based zone access: decisions, time windows, API and walking routes."""
import datetime as dt
from unittest.mock import patch

from django.utils import timezone

from .access import AccessDecision, decide, load_rules_for_role
from .models import AccessRole, AreaType, RestrictedZone, Vehicle, ViolationLog, ZoneAccessRule
from rest_framework.test import APIClient

from .tests import SeededTestCase

# Wednesday 9 Dec 2026, 14:30 IST (inside visitor and faculty hours)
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
        self.exam = RestrictedZone.objects.get(name='Examination Cell')
        self.server = RestrictedZone.objects.get(name='Server Room - IT Block')

    def subject(self, ident):
        return Vehicle.objects.select_related('access_role').get(vehicle_number=ident)

    def test_role_without_rule_is_denied(self):
        student = self.subject('STU-1021')
        d = decide(student, self.exam, load_rules_for_role(student.access_role), REVIEW_TIME)
        self.assertFalse(d.allowed)
        self.assertIn("'Student' is not permitted", d.reason)

    def test_time_window_allows_then_denies(self):
        faculty = self.subject('FAC-0204')
        rules = load_rules_for_role(faculty.access_role)
        self.assertTrue(decide(faculty, self.exam, rules, REVIEW_TIME).allowed)
        late = decide(faculty, self.exam, rules, NIGHT_TIME)
        self.assertFalse(late.allowed)
        self.assertIn('08:00', late.reason)

    def test_weekday_restriction(self):
        visitor = self.subject('VIS-0457')
        rules = load_rules_for_role(visitor.access_role)
        self.assertTrue(decide(visitor, self.campus, rules, REVIEW_TIME).allowed)
        self.assertFalse(decide(visitor, self.campus, rules, SUNDAY).allowed)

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
        self.assertFalse(decide(truck, self.campus, {}, REVIEW_TIME).allowed)

    def test_admin_role_is_always_allowed(self):
        person = self.subject('STU-1021')
        person.access_role = AccessRole.objects.get(code='admin')
        self.assertTrue(decide(person, self.exam, {}, NIGHT_TIME).allowed)


class WalkingRouteTests(SeededTestCase):
    def routes(self):
        return {r['id']: r for r in self.security.get('/api/simulation/routes/').json()}

    def test_visitor_warned_then_violation_with_reason(self):
        with patch('tracking.services.access_now', return_value=REVIEW_TIME):
            results = walk(self.security, self.routes()['visitor_exam_cell'])
        statuses = [r['status'] for r in results]
        self.assertIn('APPROACHING_WARNING', statuses)
        self.assertEqual(statuses[-1], 'VIOLATION_INSIDE')
        self.assertEqual(results[-1]['zone_name'], 'Examination Cell')
        log = ViolationLog.objects.get(vehicle__vehicle_number='VIS-0457')
        self.assertEqual(log.access_role_name, 'Visitor')
        self.assertIn('not permitted', log.access_reason)

    def test_student_allowed_in_hostel_without_alert(self):
        with patch('tracking.services.access_now', return_value=REVIEW_TIME):
            results = walk(self.security, self.routes()['student_hostel_ok'])
        self.assertTrue(all(r['status'] == 'NORMAL' for r in results), [r['status'] for r in results])
        self.assertIn('Hostel Block', results[-1]['authorized_zones'])
        self.assertFalse(ViolationLog.objects.filter(vehicle__vehicle_number='STU-1021').exists())

    def test_student_denied_in_server_room(self):
        with patch('tracking.services.access_now', return_value=REVIEW_TIME):
            results = walk(self.security, self.routes()['student_server_room'])
        self.assertEqual(results[-1]['status'], 'VIOLATION_INSIDE')
        self.assertEqual(results[-1]['zone_name'], 'Server Room - IT Block')


class AccessApiTests(SeededTestCase):
    def test_matrix_readable_by_security_not_driver(self):
        self.assertEqual(self.security.get('/api/access/matrix/').status_code, 200)
        self.assertEqual(self.driver.get('/api/access/matrix/').status_code, 403)

    def test_only_admin_changes_rules(self):
        exam = RestrictedZone.objects.get(name='Examination Cell')
        student = AccessRole.objects.get(code='student')
        body = {'zone': exam.id, 'rules': [{'role': student.id, 'start_time': '10:00', 'end_time': '12:00',
                                            'days': '0123456'}]}
        self.assertEqual(self.security.put('/api/access/matrix/', body, format='json').status_code, 403)
        r = self.admin.put('/api/access/matrix/', body, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(ZoneAccessRule.objects.filter(zone=exam).count(), 1)
        self.assertEqual(ZoneAccessRule.objects.get(zone=exam).days, '')  # all 7 days = every day

    def test_rule_needs_both_times(self):
        exam = RestrictedZone.objects.get(name='Examination Cell')
        student = AccessRole.objects.get(code='student')
        r = self.admin.put('/api/access/matrix/', {'zone': exam.id, 'rules': [
            {'role': student.id, 'start_time': '10:00'}]}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_custom_role_and_area_type_lifecycle(self):
        r = self.admin.post('/api/access/roles/', {'code': 'Lab Assistant', 'name': 'Lab assistant',
                                                   'role_set': 'CUSTOM', 'color': '#334155'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['code'], 'lab-assistant')
        builtin = AccessRole.objects.get(code='student')
        self.assertEqual(self.admin.delete(f'/api/access/roles/{builtin.id}/').status_code, 409)
        self.assertEqual(self.admin.delete(f"/api/access/roles/{r.json()['id']}/").status_code, 204)

        a = self.admin.post('/api/access/area-types/', {'code': 'seminar hall', 'name': 'Seminar hall',
                                                        'category': 'CUSTOM'}, format='json')
        self.assertEqual(a.status_code, 201, a.content)
        self.assertTrue(AreaType.objects.filter(code='SEMINAR_HALL').exists())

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
        self.assertNotIn('student', codes)
        self.assertIn('security', codes)

    def test_access_check_lists_every_zone(self):
        r = self.security.get('/api/access/check/?subject=STU-1021')
        self.assertEqual(r.status_code, 200)
        names = {z['zone_name']: z['allowed'] for z in r.json()['zones']}
        self.assertFalse(names['Examination Cell'])
        self.assertFalse(names['Server Room - IT Block'])
        self.assertNotIn('Dharwad Cantonment Security Zone', names)


class CollegeDemoTests(SeededTestCase):
    def test_reseed_removes_city_demo_and_keeps_college_only(self):
        RestrictedZone.objects.create(name='Dharwad Cantonment Security Zone', zone_type='CANTONMENT',
                                      coordinates=[[15.44, 75.00], [15.44, 75.01], [15.43, 75.01], [15.44, 75.00]])
        Vehicle.objects.create(vehicle_number='KA-25-EA-1024', driver_name='Old demo')
        from .access_demo import seed_access_demo
        result = seed_access_demo()
        self.assertFalse(RestrictedZone.objects.filter(name='Dharwad Cantonment Security Zone').exists())
        self.assertFalse(Vehicle.objects.filter(vehicle_number='KA-25-EA-1024').exists())
        self.assertEqual(RestrictedZone.objects.count(), result['zones'])
        self.assertEqual(Vehicle.objects.filter(subject_type='PERSON').count(), 21)
        self.assertIsNone(Vehicle.objects.get(vehicle_number='KA-25-MB-4412').access_role)


class MemberAccountTests(SeededTestCase):
    def test_public_roles_hide_admin_and_security(self):
        codes = {r['code'] for r in APIClient().get('/api/public/access-roles/').json()['roles']}
        self.assertIn('student', codes)
        self.assertNotIn('admin', codes)
        self.assertNotIn('security', codes)

    def test_self_signup_gets_basic_role_and_can_sign_in(self):
        anon = APIClient()
        r = anon.post('/api/auth/register/', {'role': 'MEMBER', 'access_role': 'faculty', 'full_name': 'Kiran Rao',
                                              'username': 'kiran.rao', 'password': 'Campus#2026x'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertFalse(r.json()['pending_approval'])
        user = r.json()['user']
        self.assertTrue(user['assigned_vehicle_number'].startswith('USR-'))
        self.assertEqual(user['access_role'], 'basic')          # requested 'faculty' is ignored
        subject = Vehicle.objects.get(vehicle_number=user['assigned_vehicle_number'])
        self.assertEqual(subject.subject_type, 'PERSON')
        login = anon.post('/api/auth/login/', {'username': 'kiran.rao', 'password': 'Campus#2026x'}, format='json')
        self.assertEqual(login.status_code, 200)

    def test_self_signup_cannot_claim_an_existing_id(self):
        r = APIClient().post('/api/auth/register/', {'role': 'MEMBER', 'full_name': 'Not Rahul', 'member_id': 'STU-1021',
                                                     'username': 'fake.rahul', 'password': 'Campus#2026x'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Vehicle.objects.get(vehicle_number='STU-1021').driver_name, 'Rahul Patil')

    def test_admin_generates_credentials_for_a_member(self):
        r = self.admin.post('/api/admin/users/', {'role': 'MEMBER', 'access_role': 'faculty', 'full_name': 'Dr. Asha Rao',
                                                   'username': 'asha.rao', 'generate_password': True,
                                                   'assigned_vehicle_number': 'FAC-0999'}, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        pwd = r.json()['generated_password']
        self.assertGreaterEqual(len(pwd), 12)
        self.assertEqual(r.json()['user']['access_role'], 'faculty')
        login = APIClient().post('/api/auth/login/', {'username': 'asha.rao', 'password': pwd}, format='json')
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json()['user']['assigned_vehicle_number'], 'FAC-0999')
        self.assertEqual(login.json()['user']['access_role_name'], 'Faculty')


class RoadRouteTests(SeededTestCase):
    def routes(self):
        return {r['id']: r for r in self.security.get('/api/simulation/routes/').json()}

    def test_registered_bus_enters_without_alert(self):
        with patch('tracking.services.access_now', return_value=REVIEW_TIME), \
                patch('tracking.services.query_osrm_road_distance', side_effect=lambda a, b, c, d: (999.0, 90.0, [], True)):
            results = walk(self.security, self.routes()['college_bus_permitted'])
        self.assertTrue(all(r['status'] == 'NORMAL' for r in results), [r['status'] for r in results])
        self.assertFalse(ViolationLog.objects.filter(vehicle__vehicle_number='KA-25-F-3456').exists())

    def test_vehicle_reports_road_and_straight_distance(self):
        from .services import haversine_distance

        def fake_osrm(lat1, lng1, lat2, lng2):
            straight = haversine_distance(lat1, lng1, lat2, lng2)
            return straight * 1.6, straight * 1.6 / 9.7, [], True

        route = self.routes()['campus_boundary_breach']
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


class DemoDataTests(SeededTestCase):
    def test_project_team_and_guide_are_listed(self):
        names = set(Vehicle.objects.values_list('driver_name', flat=True))
        for name in ('Amogh S Patil', 'Neha B Hunshikatti', 'Aryan Shetty', 'Dharesh Dodmani', 'Dr. S. B. Kulkarni'):
            self.assertIn(name, names)
        amogh = Vehicle.objects.get(vehicle_number='STU-2SD23CS011')
        self.assertEqual(amogh.access_role.code, 'student')
        self.assertEqual(amogh.subject_type, 'PERSON')

    def test_gandhinagar_layout_and_restricted_areas(self):
        layout = RestrictedZone.objects.get(name='Gandhinagar Residential Layout')
        self.assertEqual(layout.zone_type, 'RESIDENTIAL_LAYOUT')
        self.assertEqual(RestrictedZone.objects.filter(name__startswith='Gandhinagar - ').count(), 5)
        tank = RestrictedZone.objects.get(name='Gandhinagar - Water Tank & Pump House')
        self.assertTrue(is_inside(layout, tank))
        # Residential roles appear next to the campus ones.
        codes = {r['code'] for r in self.admin.get('/api/access/matrix/').json()['roles']}
        self.assertTrue({'resident', 'domestic-staff', 'maintenance', 'student'} <= codes)

    def test_residential_rules(self):
        layout = RestrictedZone.objects.get(name='Gandhinagar Residential Layout')
        tank = RestrictedZone.objects.get(name='Gandhinagar - Water Tank & Pump House')
        resident = AccessRole.objects.get(code='resident')
        maintenance = AccessRole.objects.get(code='maintenance')
        student = AccessRole.objects.get(code='student')
        from types import SimpleNamespace

        def ok(role, zone, when):
            return decide(SimpleNamespace(access_role=role), zone, load_rules_for_role(role), when).allowed
        self.assertTrue(ok(resident, layout, NIGHT_TIME))
        self.assertFalse(ok(resident, tank, REVIEW_TIME))
        self.assertTrue(ok(maintenance, tank, REVIEW_TIME))
        self.assertFalse(ok(maintenance, tank, SUNDAY))
        self.assertFalse(ok(student, layout, REVIEW_TIME))

    def test_route7_visitor_warned_then_breach_at_pump_house(self):
        routes = {r['id']: r for r in self.security.get('/api/simulation/routes/').json()}
        with patch('tracking.services.access_now', return_value=REVIEW_TIME):
            results = walk(self.security, routes['visitor_gandhinagar_pump_house'])
        statuses = [r['status'] for r in results]
        first = statuses.index('VIOLATION_INSIDE')
        self.assertIn('APPROACHING_WARNING', statuses[:first])
        self.assertNotIn('VIOLATION_INSIDE', statuses[:first])
        self.assertTrue(all(s == 'NORMAL' for s in statuses[:3]), statuses)
        self.assertEqual(results[first]['zone_name'], 'Gandhinagar - Water Tank & Pump House')
        self.assertEqual(ViolationLog.objects.filter(vehicle__vehicle_number='VIS-0612').count(), 1)


def is_inside(outer, inner):
    from shapely.geometry import Polygon
    return Polygon([(p[1], p[0]) for p in outer.coordinates]).contains(
        Polygon([(p[1], p[0]) for p in inner.coordinates]))


class LoadDemoUpgradeTests(SeededTestCase):
    def test_existing_database_gets_new_demo_parts_without_changes(self):
        from io import StringIO
        from django.core.management import call_command
        RestrictedZone.objects.filter(name__startswith='Gandhinagar').delete()
        Vehicle.objects.filter(vehicle_number__startswith='STU-2SD23').delete()
        exam = RestrictedZone.objects.get(name='Examination Cell')
        exam.warning_threshold_meters = 77
        exam.save()
        out = StringIO()
        call_command('load_demo', '--if-empty', stdout=out)
        self.assertIn('Gandhinagar', out.getvalue())
        self.assertTrue(RestrictedZone.objects.filter(name='Gandhinagar Residential Layout').exists())
        self.assertTrue(Vehicle.objects.filter(vehicle_number='STU-2SD23CS011').exists())
        self.assertEqual(RestrictedZone.objects.get(name='Examination Cell').warning_threshold_meters, 77)
        out = StringIO()
        call_command('load_demo', '--if-empty', stdout=out)
        self.assertEqual(out.getvalue().strip(), 'Demo already loaded.')
