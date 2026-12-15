"""Seed two site-specific GeoGuard showcases without storing account credentials."""
import json
import math
import os
import re
import secrets

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from tracking.access import ensure_builtins
from tracking.models import (
    AccessRole,
    Organisation,
    RestrictedZone,
    UserProfile,
    Vehicle,
    ViolationLog,
    ZoneAccessRule,
)


SITE_DATA = {
    'campus': {
        'name': 'SDMCET Campus',
        'org_type': 'CUSTOM',
        'center': (15.4285932, 75.0150177),
        'boundary': [
            [15.4320167, 75.0136859], [15.4320346, 75.0132356], [15.4316990, 75.0126955],
            [15.4314424, 75.0125563], [15.4311411, 75.0122669], [15.4309472, 75.0123040],
            [15.4303640, 75.0127714], [15.4294168, 75.0134151], [15.4273797, 75.0141976],
            [15.4268949, 75.0141991], [15.4263716, 75.0141587], [15.4261208, 75.0143012],
            [15.4259164, 75.0143631], [15.4259373, 75.0145117], [15.4261461, 75.0151724],
            [15.4261632, 75.0155108], [15.4266764, 75.0156597], [15.4271422, 75.0159209],
            [15.4278694, 75.0161173], [15.4293170, 75.0164907], [15.4297153, 75.0166547],
            [15.4304989, 75.0169181], [15.4309726, 75.0156047], [15.4314469, 75.0146484],
            [15.4320167, 75.0136859],
        ],
        'zones': [
            ('SDMCET Engineering College Boundary', 'RESTRICTED_PERIMETER', 'HIGH', '#1d5fc4', (15.4285932, 75.0150177), 120),
            ('Exam Department Restricted Area', 'OPERATIONS_FLOOR', 'CRITICAL', '#c22a2a', (15.4290, 75.0150), 35),
        ],
        'roles': [
            ('campus-student', 'Campus member', '#2563eb'),
            ('campus-security', 'Campus security', '#0f766e'),
        ],
    },
    'gandhinagar': {
        'name': 'Gandhinagar Community',
        'org_type': 'RESIDENTIAL',
        'center': (23.2156, 72.6369),
        'boundary': [[23.2172, 72.6348], [23.2172, 72.6390], [23.2140, 72.6390],
                     [23.2140, 72.6348], [23.2172, 72.6348]],
        'zones': [
            ('Gandhinagar Community Perimeter', 'RESIDENTIAL_LAYOUT', 'HIGH', '#15803d', (23.2156, 72.6369), 100),
            ('Gandhinagar Utility Restricted Area', 'UTILITY_ROOM', 'CRITICAL', '#be123c', (23.2160, 72.6376), 30),
        ],
        'roles': [
            ('community-resident', 'Resident', '#15803d'),
            ('community-security', 'Community security', '#0f766e'),
        ],
    },
}

DEMO_PEOPLE = [
    ('GND-DEMO-001', 'Demo Resident One', 'community-resident', (23.2153, 72.6363)),
    ('GND-DEMO-002', 'Demo Resident Two', 'community-resident', (23.2151, 72.6370)),
    ('GND-DEMO-003', 'Demo Security One', 'community-security', (23.2162, 72.6361)),
]
DEFAULT_CAMPUS_PEOPLE = [
    {'site': 'campus', 'id': '2SD23CS030', 'name': 'Dharesh Dodmani', 'role': 'campus-student',
     'login_username': '2SD23CS030', 'account_role': 'DRIVER', 'demo_incident_status': 'RESOLVED'},
    {'site': 'campus', 'id': '2SD23CS011', 'name': 'Amogh Patil', 'role': 'campus-security',
     'login_username': '2SD23CS011', 'account_role': 'ADMIN'},
    {'site': 'campus', 'id': '2SD23CS062', 'name': 'Neha Hunashikatti', 'role': 'campus-student',
     'login_username': '2SD23CS062', 'account_role': 'DRIVER'},
    {'site': 'campus', 'id': '2SD23CS019', 'name': 'Aryan Shetty', 'role': 'campus-student',
     'login_username': '2SD23CS019', 'account_role': 'DRIVER', 'demo_incident_status': 'ACKNOWLEDGED'},
]
TRACKING_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 -]{1,28}[A-Za-z0-9]$')
SIMULATED_INCIDENT_NOTE = 'SIMULATED DEMO EVENT — not a live enforcement record.'


def _rectangle(center, half_height=0.00025, half_width=0.0003):
    lat, lng = center
    return [
        [lat + half_height, lng - half_width],
        [lat + half_height, lng + half_width],
        [lat - half_height, lng + half_width],
        [lat - half_height, lng - half_width],
        [lat + half_height, lng - half_width],
    ]


def _load_people():
    raw = os.environ.get('GEOGUARD_SHOWCASE_PEOPLE_JSON', '')
    if not raw:
        return []
    try:
        people = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CommandError('GEOGUARD_SHOWCASE_PEOPLE_JSON must be a JSON array.') from exc
    if not isinstance(people, list):
        raise CommandError('GEOGUARD_SHOWCASE_PEOPLE_JSON must be a JSON array.')
    seen = set()
    for person in people:
        if not isinstance(person, dict):
            raise CommandError('Each showcase person must be a JSON object.')
        site = person.get('site')
        number = str(person.get('id') or '').strip().upper()
        name = ' '.join(str(person.get('name') or '').split())
        role = str(person.get('role') or '').strip()
        if not isinstance(site, str) or site not in SITE_DATA or not name or len(name) > 100 \
                or not TRACKING_ID_RE.fullmatch(number) or role not in dict(
                (r[0], r[1]) for r in SITE_DATA[site]['roles']):
            raise CommandError('Each person needs a valid site, name, tracking ID, and site role code.')
        if person.get('demo_incident_status') not in (None, 'ACKNOWLEDGED', 'RESOLVED'):
            raise CommandError('Demo incident status must be ACKNOWLEDGED or RESOLVED.')
        if person.get('account_role') not in (None, 'ADMIN', 'DRIVER'):
            raise CommandError('A linked account role must be ADMIN or DRIVER.')
        login_username = person.get('login_username')
        if login_username is not None and (
                not isinstance(login_username, str)
                or not re.fullmatch(r'[A-Za-z0-9.@+_-]{3,150}', login_username.strip())):
            raise CommandError('A linked login username must contain 3-150 valid username characters.')
        if login_username:
            person['require_existing_login'] = True
        if number in seen:
            raise CommandError('Showcase tracking IDs must be unique.')
        seen.add(number)
        if 'position' in person:
            position = person['position']
            if not isinstance(position, (list, tuple)) or len(position) != 2:
                raise CommandError('A showcase position must contain latitude and longitude.')
            try:
                lat, lng = float(position[0]), float(position[1])
            except (TypeError, ValueError) as exc:
                raise CommandError('Showcase positions must use numeric coordinates.') from exc
            if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
                raise CommandError('Showcase positions must use valid latitude and longitude.')
        person['id'], person['name'], person['role'] = number, name, role
    return people


def _ensure_role(code, name, color):
    role, _ = AccessRole.objects.update_or_create(
        code=code,
        defaults={'name': name, 'role_set': 'CUSTOM', 'color': color,
                  'description': 'Site-specific showcase access role', 'is_builtin': False},
    )
    return role


@transaction.atomic
def seed_showcase(people, owner_username='', create_accounts=False):
    ensure_builtins()
    sites = {}
    roles = {}
    zones = {}
    for key, data in SITE_DATA.items():
        site, _ = Organisation.objects.update_or_create(
            name=data['name'], defaults={'org_type': data['org_type']})
        sites[key] = site
        for code, name, color in data['roles']:
            roles[code] = _ensure_role(code, name, color)

        outer, _ = RestrictedZone.objects.update_or_create(
            name=data['zones'][0][0],
            defaults={
                'organisation': site, 'zone_type': data['zones'][0][1], 'severity': data['zones'][0][2],
                'color': data['zones'][0][3], 'coordinates': data['boundary'],
                'warning_threshold_meters': data['zones'][0][5], 'is_active': True,
                'description': f"SIMULATED SHOWCASE for {data['name']}; not a live monitored boundary.",
            },
        )
        inner_data = data['zones'][1]
        inner, _ = RestrictedZone.objects.update_or_create(
            name=inner_data[0],
            defaults={
                'organisation': site, 'zone_type': inner_data[1], 'severity': inner_data[2],
                'color': inner_data[3], 'coordinates': _rectangle(inner_data[4]),
                'warning_threshold_meters': inner_data[5], 'is_active': True,
                'description': 'SIMULATED SHOWCASE restricted area; access is denied by default.',
            },
        )
        zones[key] = (outer, inner)

    campus_outer, campus_inner = zones['campus']
    campus_student = roles['campus-student']
    campus_guard = roles['campus-security']
    community_outer, community_inner = zones['gandhinagar']
    resident = roles['community-resident']
    community_guard = roles['community-security']
    for zone, role in (
        (campus_outer, campus_student), (campus_outer, campus_guard), (campus_inner, campus_guard),
        (community_outer, resident), (community_outer, community_guard), (community_inner, community_guard),
    ):
        ZoneAccessRule.objects.get_or_create(zone=zone, role=role)

    configured_people = {person['id']: {**person} for person in DEFAULT_CAMPUS_PEOPLE}
    configured_people.update({person['id']: {**configured_people.get(person['id'], {}), **person}
                              for person in people})
    for number, name, role_code, position in DEMO_PEOPLE:
        if number not in configured_people:
            configured_people[number] = {
                'site': 'gandhinagar', 'id': number, 'name': name,
                'role': role_code, 'position': position,
            }

    tracked = {}
    created_credentials = {}
    for person in configured_people.values():
        site_key = person.get('site')
        site = sites[site_key]
        center = SITE_DATA[site_key]['center']
        incident_status = person.get('demo_incident_status')
        position = (SITE_DATA[site_key]['zones'][1][4] if incident_status
                    else person.get('position') or center)
        try:
            lat, lng = float(position[0]), float(position[1])
        except (TypeError, ValueError, IndexError) as exc:
            raise CommandError('A showcase person has an invalid position.') from exc
        if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
            raise CommandError('A showcase person has an invalid position.')
        subject, subject_created = Vehicle.objects.get_or_create(
            vehicle_number=person['id'],
            defaults={
                'organisation': site, 'driver_name': person['name'], 'subject_type': 'PERSON',
                'vehicle_type': 'CAR', 'access_role': roles[person['role']],
                'organisation_unit': SITE_DATA[site_key]['name'],
                'current_latitude': lat, 'current_longitude': lng, 'current_speed': 0,
                'current_status': 'NORMAL', 'is_active_tracking': True,
            },
        )
        if not subject_created:
            subject.organisation = site
            subject.driver_name = person['name']
            subject.subject_type = 'PERSON'
            subject.vehicle_type = 'CAR'
            subject.access_role = roles[person['role']]
            subject.organisation_unit = SITE_DATA[site_key]['name']
            subject.save(update_fields=[
                'organisation', 'driver_name', 'subject_type', 'vehicle_type',
                'access_role', 'organisation_unit',
            ])
        tracked[person['id']] = (subject, person, (lat, lng), subject_created)

        login_username = str(person.get('login_username') or '').strip()
        if login_username:
            user = User.objects.filter(username__iexact=login_username).first()
            if user is None and create_accounts:
                password = secrets.token_urlsafe(24)
                user = User.objects.create_user(
                    username=login_username, password=password,
                    first_name=person['name'].split()[0],
                    last_name=' '.join(person['name'].split()[1:]),
                )
                created_credentials[login_username] = password
            elif user is None and person.get('require_existing_login'):
                raise CommandError('A linked login account does not exist; seed never creates passwords.')
            if user is not None:
                profile, _ = UserProfile.objects.get_or_create(user=user)
                profile.organisation = site
                profile.organisation_name = site.name
                profile.org_identifier = person['id']
                profile.assigned_vehicle_number = person['id']
                changed_fields = ['organisation', 'organisation_name', 'org_identifier', 'assigned_vehicle_number']
                if person.get('account_role'):
                    profile.role = person['account_role']
                    changed_fields.append('role')
                profile.save(update_fields=changed_fields)

    if owner_username:
        owner = User.objects.filter(username__iexact=owner_username).first()
        if owner is None:
            raise CommandError('The owner login does not exist; create it before seeding sites.')
        profile, _ = UserProfile.objects.get_or_create(user=owner)
        if profile.role != 'ADMIN':
            profile.role = 'ADMIN'
            profile.save(update_fields=['role'])

    incidents_created = 0
    for person in configured_people.values():
        incident_status = person.get('demo_incident_status')
        if incident_status not in ('ACKNOWLEDGED', 'RESOLVED'):
            continue
        subject, _, (latitude, longitude), subject_created = tracked[person['id']]
        site_key = person['site']
        restricted_zone = zones[site_key][1]
        incident, created = ViolationLog.objects.get_or_create(
            vehicle=subject,
            zone=restricted_zone,
            security_notes=SIMULATED_INCIDENT_NOTE,
            defaults={
                'latitude': latitude, 'longitude': longitude,
                'speed': 0, 'status': incident_status,
                'access_role_name': subject.access_role.name if subject.access_role else '',
                'access_reason': 'Simulated restricted-area entry for the showcase.',
                'resolved_at': timezone.now() if incident_status == 'RESOLVED' else None,
            },
        )
        incidents_created += int(created)
        if not created:
            incident.latitude = latitude
            incident.longitude = longitude
            incident.speed = 0
            incident.status = incident_status
            incident.access_role_name = subject.access_role.name if subject.access_role else ''
            incident.access_reason = 'Simulated restricted-area entry for the showcase.'
            incident.resolved_at = (
                incident.resolved_at or timezone.now() if incident_status == 'RESOLVED' else None
            )
            incident.save(update_fields=[
                'latitude', 'longitude', 'speed', 'status', 'access_role_name',
                'access_reason', 'resolved_at',
            ])
        if subject_created:
            if incident_status == 'ACKNOWLEDGED':
                subject.current_status = 'VIOLATION_INSIDE'
                subject.nearest_zone = restricted_zone
            else:
                subject.current_status = 'NORMAL'
                subject.nearest_zone = None
            subject.save(update_fields=['current_status', 'nearest_zone'])

    return {
        'sites': len(sites), 'zones': 4, 'people': len(tracked), 'incidents': incidents_created,
        'created_credentials': created_credentials,
    }


class Command(BaseCommand):
    help = 'Seed campus and Gandhinagar showcase data; optionally create demo logins with random passwords.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--owner-username', default=os.environ.get('GEOGUARD_SHOWCASE_OWNER_USERNAME', ''),
            help='Existing administrator account that owns both showcase sites.',
        )
        parser.add_argument(
            '--create-accounts', action='store_true',
            help='Create missing demo logins with random passwords and print each password once.',
        )

    def handle(self, *args, **options):
        people = _load_people()
        result = seed_showcase(people, options['owner_username'].strip(), options['create_accounts'])
        self.stdout.write(self.style.SUCCESS(
            f"Showcase seeded: {result['sites']} sites, {result['zones']} zones, "
            f"{result['people']} tracked people, {result['incidents']} new simulated incidents."))
        for username, password in result['created_credentials'].items():
            self.stdout.write(f"Demo login (share privately): {username} / {password}")
