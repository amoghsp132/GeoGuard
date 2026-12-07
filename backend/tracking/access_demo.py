"""Campus demo for role-based access: sub-zones inside the SDMCET boundary,
people with roles, and the access rules between them."""
import datetime as dt

from .access import ensure_builtins
from .models import AccessRole, RestrictedZone, SiteSettings, Vehicle, ZoneAccessRule


def _rect(lat, lng, dlat=0.00022, dlng=0.0003):
    return [[lat + dlat, lng - dlng], [lat + dlat, lng + dlng], [lat - dlat, lng + dlng],
            [lat - dlat, lng - dlng], [lat + dlat, lng - dlng]]


SUB_ZONES = [
    # name, area type, severity, colour, centre, warning metres, description
    ('Examination Cell', 'EXAM_CELL', 'HIGH', '#dc2626', (15.4297, 75.0150), 40.0,
     'Question papers and answer scripts. Faculty and exam staff only.'),
    ('Server Room - IT Block', 'SERVER_ROOM', 'CRITICAL', '#7c3aed', (15.4279, 75.0152), 40.0,
     'College data centre. IT staff during working hours; security on patrol.'),
    ('Hostel Block', 'HOSTEL', 'MEDIUM', '#0891b2', (15.4310, 75.0140), 30.0,
     'Residents (students) and security only. No visitors.'),
]

PEOPLE = [
    # id, name, role code, unit, start position
    ('STU-1021', 'Rahul Patil', 'student', 'CSE, 4th year', (15.4268, 75.0149)),
    ('FAC-0204', 'Dr. Meera Joshi', 'faculty', 'Dept. of CSE', (15.4290, 75.0145)),
    ('STF-0118', 'Anil Kulkarni', 'staff', 'IT Services', (15.4283, 75.0150)),
    ('VIS-0457', 'Suresh Kumar', 'visitor', 'Visitor pass - Admissions', (15.4268, 75.0149)),
    ('SEC-0007', 'Ramesh Naik', 'security', 'Campus security', (15.4300, 75.0150)),
]

T = dt.time


def seed_access_demo():
    ensure_builtins()
    site = SiteSettings.load()
    if not site.site_name:
        site.site_name = 'SDM College of Engineering and Technology'
    site.save()

    roles = {r.code: r for r in AccessRole.objects.all()}
    zones = {}
    for name, area, severity, color, (lat, lng), warn, desc in SUB_ZONES:
        zone, _ = RestrictedZone.objects.update_or_create(name=name, defaults={
            'zone_type': area, 'severity': severity, 'color': color, 'is_active': True,
            'warning_threshold_meters': warn, 'description': desc, 'coordinates': _rect(lat, lng)})
        zones[area] = zone
    campus = RestrictedZone.objects.filter(zone_type='CAMPUS_RESTRICTED').first()

    weekdays = '012345'  # Mon-Sat
    plan = []
    if campus:
        plan += [(campus, 'student', None, None, ''), (campus, 'faculty', None, None, ''),
                 (campus, 'staff', None, None, ''), (campus, 'security', None, None, ''),
                 (campus, 'visitor', T(9, 0), T(17, 0), weekdays),
                 (campus, 'contractor', T(8, 0), T(18, 0), weekdays)]
    plan += [
        (zones['EXAM_CELL'], 'faculty', T(8, 0), T(18, 0), weekdays),
        (zones['EXAM_CELL'], 'security', None, None, ''),
        (zones['SERVER_ROOM'], 'staff', T(8, 0), T(20, 0), weekdays),
        (zones['SERVER_ROOM'], 'security', None, None, ''),
        (zones['HOSTEL'], 'student', None, None, ''),
        (zones['HOSTEL'], 'security', None, None, ''),
    ]
    for zone, code, start, end, days in plan:
        ZoneAccessRule.objects.update_or_create(zone=zone, role=roles[code], defaults={
            'start_time': start, 'end_time': end, 'days': days})

    for ident, name, code, unit, (lat, lng) in PEOPLE:
        Vehicle.objects.update_or_create(vehicle_number=ident, defaults={
            'driver_name': name, 'subject_type': 'PERSON', 'vehicle_type': 'CAR',
            'access_role': roles[code], 'organisation_unit': unit,
            'current_latitude': lat, 'current_longitude': lng, 'current_speed': 0.0,
            'current_status': 'NORMAL', 'is_active_tracking': True})
    patrol = Vehicle.objects.filter(vehicle_number='KA-25-X-7762').first()
    if patrol:
        patrol.access_role = roles['security']
        patrol.save(update_fields=['access_role'])
    return {'zones': len(zones), 'people': len(PEOPLE)}


WALKING_ROUTES = [
    {
        'id': 'visitor_exam_cell',
        'name': 'Route 4: Visitor walks into the Examination Cell (role denied)',
        'description': 'A visitor with a valid campus pass walks from the main block towards the '
                       'Examination Cell: warning near the door, violation on entry.',
        'vehicle_number': 'VIS-0457', 'driver_name': 'Suresh Kumar', 'subject_type': 'PERSON',
        'waypoints': [(15.4268, 75.0149), (15.4276, 75.0150), (15.4284, 75.0150),
                      (15.4289, 75.0150), (15.4293, 75.0150), (15.4297, 75.0150)],
    },
    {
        'id': 'student_server_room',
        'name': 'Route 5: Student enters the Server Room (role denied)',
        'description': 'A student is allowed on campus but not in the IT server room.',
        'vehicle_number': 'STU-1021', 'driver_name': 'Rahul Patil', 'subject_type': 'PERSON',
        'waypoints': [(15.4268, 75.0149), (15.4271, 75.0150), (15.4274, 75.0151),
                      (15.4277, 75.0152), (15.4279, 75.0152)],
    },
    {
        'id': 'student_hostel_ok',
        'name': 'Route 6: Student returns to the Hostel (permitted - no alert)',
        'description': 'Same student walks into the hostel block, where the Student role is allowed.',
        'vehicle_number': 'STU-1021', 'driver_name': 'Rahul Patil', 'subject_type': 'PERSON',
        'waypoints': [(15.4290, 75.0140), (15.4298, 75.0139), (15.4304, 75.0139), (15.4310, 75.0140)],
    },
]


def walking_routes():
    routes = []
    for r in WALKING_ROUTES:
        points = r['waypoints']
        routes.append({**r, 'vehicle_type': 'PERSON', 'waypoints': [
            {'lat': lat, 'lng': lng, 'speed': 5.0, 'heading': 0.0} for lat, lng in points]})
    return routes
