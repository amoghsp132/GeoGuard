"""Campus demo for role-based access: sub-zones inside the SDMCET boundary,
people with roles, and the access rules between them."""
import datetime as dt

from .access import ensure_builtins
from .models import AccessRole, RestrictedZone, SiteSettings, Vehicle, ZoneAccessRule


def _rect(lat, lng, dlat=0.00022, dlng=0.0003):
    return [[lat + dlat, lng - dlng], [lat + dlat, lng + dlng], [lat - dlat, lng + dlng],
            [lat - dlat, lng - dlng], [lat + dlat, lng - dlng]]


SUB_ZONES = [
    # name, area type, severity, colour, centre, warning metres, description, (half-height, half-width) in degrees
    ('Examination Cell', 'EXAM_CELL', 'HIGH', '#dc2626', (15.4297, 75.0150), 40.0,
     'Question papers and answer scripts. Faculty (working hours) and security only.', None),
    ('Server Room - IT Block', 'SERVER_ROOM', 'CRITICAL', '#7c3aed', (15.4279, 75.0152), 40.0,
     'College data centre. IT staff during working hours; security on patrol.', None),
    ('Hostel Block', 'HOSTEL', 'MEDIUM', '#0891b2', (15.4310, 75.0140), 30.0,
     'Resident students and security only. No visitors.', None),
    ('Central Library', 'ACADEMIC_BLOCK', 'LOW', '#0f766e', (15.4289, 75.0158), 25.0,
     'Students, faculty and staff 08:00-20:00, Monday to Saturday.', None),
    ('Administrative Office', 'ADMIN_OFFICE', 'MEDIUM', '#b45309', (15.4302, 75.0161), 25.0,
     'Principal and office staff. Visitors and students 10:00-16:00 on weekdays.', None),
    ('CSE Laboratory', 'LABORATORY', 'MEDIUM', '#2563eb', (15.4315, 75.0132), 25.0,
     'Department of CSE labs. Students only during lab hours.', (0.00018, 0.00025)),
    ('Canteen', 'GENERAL', 'LOW', '#16a34a', (15.4283, 75.0144), 15.0,
     'Open to everyone on campus during canteen hours.', (0.00012, 0.00018)),
]

PEOPLE = [
    # id, name, role code, unit, start position
    ('STU-1021', 'Rahul Patil', 'student', 'CSE, 4th year', (15.4268, 75.0149)),
    ('STU-1088', 'Sneha Kulkarni', 'student', 'ECE, 3rd year', (15.4292, 75.0152)),
    ('STU-1135', 'Arjun Hegde', 'student', 'Mechanical, 2nd year', (15.4300, 75.0145)),
    ('FAC-0204', 'Dr. Meera Joshi', 'faculty', 'Dept. of CSE', (15.4290, 75.0145)),
    ('FAC-0231', 'Prof. Vinay Desai', 'faculty', 'Dept. of ISE', (15.4285, 75.0150)),
    ('STF-0118', 'Anil Kulkarni', 'staff', 'IT Services', (15.4283, 75.0150)),
    ('STF-0142', 'Savita Patil', 'staff', 'Administrative office', (15.4298, 75.0158)),
    ('VIS-0457', 'Suresh Kumar', 'visitor', 'Visitor pass - Admissions', (15.4268, 75.0149)),
    ('CON-0031', 'Mahesh Electricals', 'contractor', 'Electrical maintenance contractor', (15.4275, 75.0148)),
    ('SEC-0007', 'Ramesh Naik', 'security', 'Campus security', (15.4300, 75.0150)),
]

VEHICLES = [
    # number, driver/owner, role code (None = not registered), vehicle type, unit, position
    ('KA-25-F-3456', 'College Bus 3 - Basavaraj', 'staff', 'BUS', 'College transport', (15.4266, 75.0152)),
    ('KA-25-MA-2210', 'Dr. Meera Joshi', 'faculty', 'CAR', 'Staff vehicle', (15.4287, 75.0147)),
    ('KA-25-C-7781', 'Campus Canteen Supplies', 'contractor', 'TRUCK', 'Delivery vendor', (15.4280, 75.0146)),
    ('KA-25-X-7762', 'Campus Patrol', 'security', 'SECURITY_PATROL', 'Campus security', (15.4295, 75.0142)),
    ('KA-25-MB-4412', 'Unregistered truck', None, 'TRUCK', 'Not registered with the college', (15.4360, 75.0100)),
]

# Demo zones and records from the earlier city-wide demo; removed so only the college remains.
LEGACY_ZONE_NAMES = ['Dharwad Cantonment Security Zone', 'VIP Emergency Corridor']
LEGACY_VEHICLES = ['KA-25-EA-1024', 'KA-25-Z-9009']


def remove_legacy_demo():
    """Delete the old non-college demo zones and vehicles (and their logs)."""
    zones = RestrictedZone.objects.filter(name__in=LEGACY_ZONE_NAMES).delete()[0]
    vehicles = Vehicle.objects.filter(vehicle_number__in=LEGACY_VEHICLES).delete()[0]
    return zones + vehicles


T = dt.time


def seed_access_demo():
    ensure_builtins()
    site = SiteSettings.load()
    if not site.site_name:
        site.site_name = 'SDM College of Engineering and Technology'
    site.save()

    roles = {r.code: r for r in AccessRole.objects.all()}
    zones = {}
    remove_legacy_demo()
    for name, area, severity, color, (lat, lng), warn, desc, size in SUB_ZONES:
        coords = _rect(lat, lng, *size) if size else _rect(lat, lng)
        zone, _ = RestrictedZone.objects.update_or_create(name=name, defaults={
            'zone_type': area, 'severity': severity, 'color': color, 'is_active': True,
            'warning_threshold_meters': warn, 'description': desc, 'coordinates': coords})
        zones[name] = zone
    campus = RestrictedZone.objects.filter(zone_type='CAMPUS_RESTRICTED').first()

    weekdays = '012345'  # Mon-Sat
    plan = []
    if campus:
        plan += [(campus, 'student', None, None, ''), (campus, 'faculty', None, None, ''),
                 (campus, 'staff', None, None, ''), (campus, 'security', None, None, ''),
                 (campus, 'visitor', T(9, 0), T(17, 0), weekdays),
                 (campus, 'contractor', T(8, 0), T(18, 0), weekdays)]
    exam, server, hostel = zones['Examination Cell'], zones['Server Room - IT Block'], zones['Hostel Block']
    library, office = zones['Central Library'], zones['Administrative Office']
    lab, canteen = zones['CSE Laboratory'], zones['Canteen']
    weekdays_only = '01234'  # Mon-Fri
    plan += [
        (exam, 'faculty', T(8, 0), T(18, 0), weekdays),
        (exam, 'security', None, None, ''),
        (server, 'staff', T(8, 0), T(20, 0), weekdays),
        (server, 'security', None, None, ''),
        (hostel, 'student', None, None, ''),
        (hostel, 'security', None, None, ''),
        (library, 'student', T(8, 0), T(20, 0), weekdays),
        (library, 'faculty', T(8, 0), T(20, 0), weekdays),
        (library, 'staff', T(8, 0), T(20, 0), weekdays),
        (library, 'security', None, None, ''),
        (office, 'faculty', T(9, 0), T(17, 30), weekdays),
        (office, 'staff', T(9, 0), T(17, 30), weekdays),
        (office, 'student', T(10, 0), T(16, 0), weekdays_only),
        (office, 'visitor', T(10, 0), T(16, 0), weekdays_only),
        (office, 'security', None, None, ''),
        (lab, 'student', T(9, 0), T(17, 0), weekdays),
        (lab, 'faculty', T(8, 0), T(18, 0), weekdays),
        (lab, 'staff', T(8, 0), T(18, 0), weekdays),
        (lab, 'security', None, None, ''),
    ] + [(canteen, code, T(8, 0), T(20, 0), '') for code in ('student', 'faculty', 'staff', 'visitor', 'contractor')] + [
        (canteen, 'security', None, None, ''),
        # Basic user (self-registered): campus by day and the canteen only
        (canteen, 'basic', T(8, 0), T(20, 0), ''),
    ]
    if campus:
        plan.append((campus, 'basic', T(8, 0), T(18, 0), weekdays))
    for zone, code, start, end, days in plan:
        ZoneAccessRule.objects.update_or_create(zone=zone, role=roles[code], defaults={
            'start_time': start, 'end_time': end, 'days': days})

    for ident, name, code, unit, (lat, lng) in PEOPLE:
        Vehicle.objects.update_or_create(vehicle_number=ident, defaults={
            'driver_name': name, 'subject_type': 'PERSON', 'vehicle_type': 'CAR',
            'access_role': roles[code], 'organisation_unit': unit,
            'current_latitude': lat, 'current_longitude': lng, 'current_speed': 0.0,
            'current_status': 'NORMAL', 'is_active_tracking': True})
    for number, owner, code, vtype, unit, (lat, lng) in VEHICLES:
        Vehicle.objects.update_or_create(vehicle_number=number, defaults={
            'driver_name': owner, 'subject_type': 'VEHICLE', 'vehicle_type': vtype,
            'access_role': roles[code] if code else None, 'organisation_unit': unit,
            'current_latitude': lat, 'current_longitude': lng, 'current_speed': 0.0, 'current_heading': 0.0,
            'current_status': 'NORMAL', 'nearest_zone': None, 'distance_to_nearest_zone': None,
            'eta_to_nearest_zone': None, 'is_active_tracking': True})
    return {'zones': len(zones) + (1 if campus else 0), 'people': len(PEOPLE), 'vehicles': len(VEHICLES)}


WALKING_ROUTES = [
    {
        'id': 'visitor_exam_cell',
        'name': 'Route 2: Visitor walks into the Examination Cell (role denied)',
        'description': 'A visitor with a valid campus pass walks from the main block towards the '
                       'Examination Cell: warning near the door, violation on entry.',
        'vehicle_number': 'VIS-0457', 'driver_name': 'Suresh Kumar', 'subject_type': 'PERSON',
        'waypoints': [(15.4268, 75.0149), (15.4276, 75.0150), (15.4284, 75.0150),
                      (15.4289, 75.0150), (15.4293, 75.0150), (15.4297, 75.0150)],
    },
    {
        'id': 'student_server_room',
        'name': 'Route 3: Student enters the Server Room (role denied)',
        'description': 'A student is allowed on campus but not in the IT server room.',
        'vehicle_number': 'STU-1021', 'driver_name': 'Rahul Patil', 'subject_type': 'PERSON',
        'waypoints': [(15.4268, 75.0149), (15.4271, 75.0150), (15.4274, 75.0151),
                      (15.4277, 75.0152), (15.4279, 75.0152)],
    },
    {
        'id': 'student_hostel_ok',
        'name': 'Route 4: Student returns to the Hostel (permitted - no alert)',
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
