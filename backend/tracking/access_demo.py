"""Demo data for role-based access.

* SDMCET campus, Dharwad: sub-zones inside the campus boundary, students, staff,
  visitors and vehicles, and the GeoGuard project team.
* Gandhinagar residential layout, Dharwad: layout boundary with restricted areas
  (pump house, transformer yard, clubhouse, park, society office), residents,
  domestic staff, maintenance crew and a visitor.
"""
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

# GeoGuard project team (shown in the People & Vehicles registry) and the guide.
TEAM = [
    ('STU-2SD23CS011', 'Amogh S Patil', 'student', 'CSE, 4th year - GeoGuard team lead', (15.4314, 75.0134)),
    ('STU-2SD23CS062', 'Neha B Hunshikatti', 'student', 'CSE, 4th year - GeoGuard team', (15.4313, 75.0131)),
    ('STU-2SD23CS019', 'Aryan Shetty', 'student', 'CSE, 4th year - GeoGuard team', (15.4316, 75.0130)),
    ('STU-2SD23CS030', 'Dharesh Dodmani', 'student', 'CSE, 4th year - GeoGuard team', (15.4316, 75.0135)),
    ('FAC-0101', 'Dr. S. B. Kulkarni', 'faculty', 'Dept. of CSE - project guide', (15.4291, 75.0147)),
]

# Gandhinagar residential layout, Dharwad (Yalakki Shettar Colony area, from OpenStreetMap).
GANDHINAGAR_NAME = 'Gandhinagar Residential Layout'
GANDHINAGAR_BOUNDARY = [
    [15.43930, 75.01470], [15.43930, 75.01860], [15.43745, 75.01875], [15.43600, 75.01860],
    [15.43600, 75.01480], [15.43700, 75.01460], [15.43930, 75.01470],
]
RESIDENTIAL_ZONES = [
    ('Gandhinagar - Water Tank & Pump House', 'WATER_TANK', 'CRITICAL', '#0e7490', (15.4386, 75.0178), 30.0,
     'Overhead tank and pump house. Maintenance crew (working hours) and security only.'),
    ('Gandhinagar - Transformer Yard', 'UTILITY_ROOM', 'CRITICAL', '#be123c', (15.4366, 75.0154), 25.0,
     'Electrical transformer. Maintenance crew (working hours) and security only.'),
    ('Gandhinagar - Clubhouse & Gym', 'CLUBHOUSE', 'MEDIUM', '#9333ea', (15.4377, 75.0167), 20.0,
     'Residents 06:00-22:00; maintenance crew during working hours.'),
    ("Gandhinagar - Children's Park", 'PARK', 'LOW', '#65a30d', (15.4370, 75.0177), 15.0,
     'Residents, their domestic staff and visitors 06:00-20:00.'),
    ('Gandhinagar - Society Office', 'GENERAL', 'LOW', '#ca8a04', (15.4364, 75.0172), 15.0,
     'Residents and visitors 10:00-18:00, Monday to Saturday.'),
]
RESIDENTS = [
    ('RES-0101', 'Prakash Hiremath', 'resident', 'House 12, 2nd Cross', (15.4372, 75.0158)),
    ('RES-0114', 'Lakshmi Desai', 'resident', 'House 27, 4th Cross', (15.4384, 75.0160)),
    ('DOM-0021', 'Gangamma', 'domestic-staff', 'Works at House 12', (15.4373, 75.0160)),
    ('MNT-0005', 'Shivu Electricals', 'maintenance', 'Society maintenance crew', (15.4368, 75.0165)),
    ('VIS-0612', 'Kiran Rao', 'visitor', 'Guest of House 27', (15.4366, 75.0183)),
    ('SEC-0019', 'Mallappa Kori', 'security', 'Gandhinagar layout watchman', (15.4362, 75.0150)),
]
RESIDENT_VEHICLES = [
    ('KA-25-P-1188', 'Prakash Hiremath', 'resident', 'CAR', 'Resident vehicle, House 12', (15.4371, 75.0155)),
    ('KA-25-D-5521', 'Water tanker - city supplies', 'contractor', 'TRUCK', 'Water supply contractor', (15.4363, 75.0185)),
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
    _seed_people(TEAM, roles)
    res_zones = seed_gandhinagar(roles)
    return {'zones': len(zones) + (1 if campus else 0) + res_zones,
            'people': len(PEOPLE) + len(TEAM) + len(RESIDENTS),
            'vehicles': len(VEHICLES) + len(RESIDENT_VEHICLES)}


def _seed_people(rows, roles):
    for ident, name, code, unit, (lat, lng) in rows:
        Vehicle.objects.update_or_create(vehicle_number=ident, defaults={
            'driver_name': name, 'subject_type': 'PERSON', 'vehicle_type': 'CAR',
            'access_role': roles[code], 'organisation_unit': unit,
            'current_latitude': lat, 'current_longitude': lng, 'current_speed': 0.0,
            'current_status': 'NORMAL', 'is_active_tracking': True})


def seed_gandhinagar(roles):
    """Residential layout with restricted areas, residents and their access rules."""
    site = SiteSettings.load()
    if site.site_type == 'CAMPUS':
        site.site_type = 'MIXED'      # campus and residential role sets side by side
        site.save()
    layout, _ = RestrictedZone.objects.update_or_create(name=GANDHINAGAR_NAME, defaults={
        'zone_type': 'RESIDENTIAL_LAYOUT', 'severity': 'MEDIUM', 'color': '#15803d', 'is_active': True,
        'warning_threshold_meters': 80.0, 'coordinates': GANDHINAGAR_BOUNDARY,
        'description': 'Gated residential layout in Gandhinagar, Dharwad. Residents and security at any '
                       'time; domestic staff, maintenance crew, visitors and contractors in set hours.'})
    z = {}
    for name, area, severity, color, (lat, lng), warn, desc in RESIDENTIAL_ZONES:
        z[name], _ = RestrictedZone.objects.update_or_create(name=name, defaults={
            'zone_type': area, 'severity': severity, 'color': color, 'is_active': True,
            'warning_threshold_meters': warn, 'description': desc, 'coordinates': _rect(lat, lng)})
    tank, transformer, club, park, office = (z[n[0]] for n in RESIDENTIAL_ZONES)
    mon_sat = '012345'
    plan = [
        (layout, 'resident', None, None, ''), (layout, 'security', None, None, ''),
        (layout, 'domestic-staff', T(6, 0), T(20, 0), ''),
        (layout, 'maintenance', T(8, 0), T(19, 0), mon_sat),
        (layout, 'visitor', T(8, 0), T(21, 0), ''),
        (layout, 'contractor', T(9, 0), T(18, 0), mon_sat),
        (tank, 'maintenance', T(9, 0), T(18, 0), mon_sat), (tank, 'security', None, None, ''),
        (transformer, 'maintenance', T(9, 0), T(18, 0), mon_sat), (transformer, 'security', None, None, ''),
        (club, 'resident', T(6, 0), T(22, 0), ''), (club, 'maintenance', T(9, 0), T(18, 0), mon_sat),
        (club, 'security', None, None, ''),
        (park, 'resident', T(6, 0), T(20, 0), ''), (park, 'domestic-staff', T(6, 0), T(20, 0), ''),
        (park, 'visitor', T(8, 0), T(20, 0), ''), (park, 'security', None, None, ''),
        (office, 'resident', T(10, 0), T(18, 0), mon_sat), (office, 'visitor', T(10, 0), T(18, 0), mon_sat),
        (office, 'maintenance', T(9, 0), T(18, 0), mon_sat), (office, 'security', None, None, ''),
    ]
    for zone, code, start, end, days in plan:
        ZoneAccessRule.objects.update_or_create(zone=zone, role=roles[code], defaults={
            'start_time': start, 'end_time': end, 'days': days})
    _seed_people(RESIDENTS, roles)
    for number, owner, code, vtype, unit, (lat, lng) in RESIDENT_VEHICLES:
        Vehicle.objects.update_or_create(vehicle_number=number, defaults={
            'driver_name': owner, 'subject_type': 'VEHICLE', 'vehicle_type': vtype,
            'access_role': roles[code], 'organisation_unit': unit,
            'current_latitude': lat, 'current_longitude': lng, 'current_speed': 0.0, 'current_heading': 0.0,
            'current_status': 'NORMAL', 'nearest_zone': None, 'distance_to_nearest_zone': None,
            'eta_to_nearest_zone': None, 'is_active_tracking': True})
    return 1 + len(RESIDENTIAL_ZONES)


# Vehicle approaches along real roads to the college gate on Someshwara Temple Road,
# sampled from OpenStreetMap routing (OSRM). Each point: (lat, lng, speed km/h, heading).
ROAD_WAYPOINTS = {
    'north': [
        (15.438154, 75.010187, 32.0, 145.9),
        (15.437769, 75.010457, 32.0, 130.9),
        (15.437513, 75.010764, 32.0, 169.4),
        (15.437235, 75.010818, 32.0, 144.3),
        (15.436742, 75.011185, 32.0, 148.2),
        (15.436445, 75.011376, 32.0, 205.9),
        (15.435872, 75.011087, 32.0, 170.8),
        (15.435232, 75.011195, 32.0, 162.8),
        (15.434895, 75.011303, 32.0, 154.6),
        (15.433881, 75.011802, 32.0, 150.1),
        (15.432692, 75.012512, 32.0, 171.9),
        (15.431775, 75.012648, 32.0, 215.1),
        (15.431356, 75.012342, 32.0, 193.2),
        (15.430893, 75.012229, 32.0, 145.0),
        (15.429615, 75.013157, 15.0, 155.1),
        (15.428814, 75.013542, 15.0, 79.0),
        (15.4289, 75.014, 15.0, 67.5),
        (15.4291, 75.0145, 15.0, 67.5),
    ],
    'south': [
        (15.421766, 75.012862, 30.0, 327.4),
        (15.422549, 75.012342, 30.0, 342.2),
        (15.423105, 75.012157, 30.0, 356.5),
        (15.423749, 75.012116, 30.0, 49.6),
        (15.42438, 75.012884, 30.0, 18.9),
        (15.424861, 75.013055, 30.0, 61.5),
        (15.425194, 75.013691, 30.0, 36.8),
        (15.425918, 75.014252, 30.0, 334.5),
        (15.426244, 75.014091, 30.0, 2.7),
        (15.427195, 75.014137, 30.0, 343.8),
        (15.428121, 75.013858, 12.0, 336.3),
        (15.428814, 75.013542, 12.0, 79.0),
        (15.4289, 75.014, 12.0, 67.5),
        (15.4291, 75.0145, 12.0, 67.5),
    ],
    'west': [
        (15.429754, 75.004145, 30.0, 101.3),
        (15.429584, 75.005025, 30.0, 25.0),
        (15.430765, 75.005597, 30.0, 33.7),
        (15.431872, 75.006363, 30.0, 147.2),
        (15.430112, 75.00754, 30.0, 117.7),
        (15.429645, 75.008464, 30.0, 133.7),
        (15.428859, 75.009318, 30.0, 27.9),
        (15.429718, 75.009789, 30.0, 51.1),
        (15.430388, 75.010649, 30.0, 58.3),
        (15.430925, 75.011552, 30.0, 61.1),
        (15.431231, 75.012127, 30.0, 152.8),
        (15.430567, 75.012481, 30.0, 145.6),
        (15.429615, 75.013157, 12.0, 155.1),
        (15.428814, 75.013542, 12.0, 79.0),
        (15.4289, 75.014, 12.0, 67.5),
        (15.4291, 75.0145, 12.0, 67.5),
    ],
}


VEHICLE_ROUTES = [
    {
        'id': 'campus_boundary_breach',
        'name': 'Route 1: Unregistered truck drives to the campus (no access role - violation)',
        'description': 'A truck not registered with the college comes down the road from the north. '
                       'Road distance to the campus stays longer than the straight line; warning, then violation at the gate.',
        'vehicle_number': 'KA-25-MB-4412', 'driver_name': 'Unregistered truck', 'vehicle_type': 'TRUCK',
        'waypoints': 'north',
    },
    {
        'id': 'college_bus_permitted',
        'name': 'Route 2: College bus arrives (registered, Staff role - permitted)',
        'description': 'The college bus comes up the road from the south and enters through the gate. '
                       'It is registered with an access role, so no warning and no incident.',
        'vehicle_number': 'KA-25-F-3456', 'driver_name': 'College Bus 3 - Basavaraj', 'vehicle_type': 'BUS',
        'waypoints': 'south',
    },
    {
        'id': 'delivery_van_hours',
        'name': 'Route 3: Delivery van (Contractor role - allowed 08:00-18:00 Mon-Sat)',
        'description': 'Canteen supplies van from the west. Permitted during working hours; '
                       'run it after 18:00 or on Sunday to see a time-window violation.',
        'vehicle_number': 'KA-25-C-7781', 'driver_name': 'Campus Canteen Supplies', 'vehicle_type': 'TRUCK',
        'waypoints': 'west',
    },
]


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
    {
        'id': 'visitor_gandhinagar_pump_house',
        'name': 'Route 7: Visitor heads for the Gandhinagar pump house (role denied)',
        'description': 'A guest inside the Gandhinagar residential layout (allowed 08:00-21:00) walks '
                       'towards the water tank and pump house, which only maintenance and security may enter.',
        'vehicle_number': 'VIS-0612', 'driver_name': 'Kiran Rao', 'subject_type': 'PERSON',
        'waypoints': [(15.4366, 75.0183), (15.4370, 75.0184), (15.4374, 75.0184), (15.4378, 75.0184),
                      (15.4381, 75.0183), (15.4383, 75.0182), (15.4385, 75.0180), (15.4386, 75.0178)],
    },
]


def vehicle_routes():
    routes = []
    for r in VEHICLE_ROUTES:
        points = ROAD_WAYPOINTS[r['waypoints']]
        routes.append({**r, 'subject_type': 'VEHICLE', 'waypoints': [
            {'lat': lat, 'lng': lng, 'speed': speed, 'heading': heading} for lat, lng, speed, heading in points]})
    return routes


def walking_routes():
    routes = []
    for r in WALKING_ROUTES:
        points = r['waypoints']
        routes.append({**r, 'vehicle_type': 'PERSON', 'waypoints': [
            {'lat': lat, 'lng': lng, 'speed': 5.0, 'heading': 0.0} for lat, lng in points]})
    return routes
