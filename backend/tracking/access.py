"""Role-based zone access: who may be inside which zone, and when.

Rule model
----------
* Every tracked subject (person or vehicle) may carry an AccessRole.
* A ZoneAccessRule grants one role entry to one zone, optionally limited to
  weekdays and a local time window.
* A zone with no rule for the subject's role is closed to it (deny by
  default). A subject without a role may enter no zone, which keeps the
  original behaviour: every active zone is restricted for everyone.
"""
from dataclasses import dataclass

from django.utils import timezone

from .models import AccessRole, AreaType, SiteSettings, ZoneAccessRule

DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

BUILTIN_ROLES = [
    # code, name, set, colour, description
    ('admin', 'Administrator', 'COMMON', '#1e3a8a', 'Site administration; unrestricted access'),
    ('security', 'Security staff', 'COMMON', '#0f766e', 'Guards and patrol teams'),
    ('visitor', 'Visitor', 'COMMON', '#b45309', 'Registered guest with a visitor pass'),
    ('contractor', 'Contractor', 'COMMON', '#6d28d9', 'Vendors, delivery and maintenance contractors'),
    ('basic', 'Basic user', 'COMMON', '#64748b', 'Self-registered account; minimal access until the admin assigns a role'),
    ('student', 'Student', 'CAMPUS', '#2563eb', 'Enrolled student'),
    ('faculty', 'Faculty', 'CAMPUS', '#0369a1', 'Teaching staff'),
    ('staff', 'Non-teaching staff', 'CAMPUS', '#475569', 'Office, lab and support staff'),
    ('resident', 'Resident', 'RESIDENTIAL', '#15803d', 'Flat owner or tenant'),
    ('domestic-staff', 'Domestic staff', 'RESIDENTIAL', '#a16207', 'Housekeeping, cooks, drivers employed by residents'),
    ('maintenance', 'Maintenance crew', 'RESIDENTIAL', '#7c2d12', 'Society electricians, plumbers, cleaners'),
]

BUILTIN_AREA_TYPES = [
    ('GENERAL', 'General restricted zone', 'COMMON'),
    ('CANTONMENT', 'Cantonment / military zone', 'COMMON'),
    ('DISASTER_AREA', 'Disaster-hit area', 'COMMON'),
    ('VIP_CORRIDOR', 'VIP movement corridor', 'COMMON'),
    ('PARKING', 'Parking area', 'COMMON'),
    ('CAMPUS_RESTRICTED', 'Campus boundary', 'CAMPUS'),
    ('ACADEMIC_BLOCK', 'Academic block', 'CAMPUS'),
    ('LABORATORY', 'Laboratory', 'CAMPUS'),
    ('EXAM_CELL', 'Examination cell', 'CAMPUS'),
    ('HOSTEL', 'Hostel', 'CAMPUS'),
    ('SERVER_ROOM', 'Server / data room', 'CAMPUS'),
    ('ADMIN_OFFICE', 'Administrative office', 'CAMPUS'),
    ('RESIDENTIAL_TOWER', 'Residential tower', 'RESIDENTIAL'),
    ('CLUBHOUSE', 'Clubhouse', 'RESIDENTIAL'),
    ('POOL', 'Swimming pool', 'RESIDENTIAL'),
    ('GYM', 'Gymnasium', 'RESIDENTIAL'),
    ('ROOFTOP', 'Terrace / rooftop', 'RESIDENTIAL'),
    ('UTILITY_ROOM', 'Electrical / utility room', 'RESIDENTIAL'),
    ('RESIDENTIAL_LAYOUT', 'Residential layout boundary', 'RESIDENTIAL'),
    ('WATER_TANK', 'Water tank / pump house', 'RESIDENTIAL'),
    ('PARK', 'Park / playground', 'RESIDENTIAL'),
]


def ensure_builtins():
    """Create the built-in roles, area types and site settings if missing."""
    for code, name, role_set, color, desc in BUILTIN_ROLES:
        AccessRole.objects.get_or_create(
            code=code, defaults={'name': name, 'role_set': role_set, 'color': color,
                                 'description': desc, 'is_builtin': True})
    for code, name, category in BUILTIN_AREA_TYPES:
        AreaType.objects.get_or_create(
            code=code, defaults={'name': name, 'category': category, 'is_builtin': True})
    SiteSettings.load()


@dataclass
class AccessDecision:
    allowed: bool
    reason: str
    window: str = ''


def describe_rule(rule):
    parts = []
    if rule.days and len(rule.days) < 7:
        parts.append(', '.join(DAY_NAMES[int(d)] for d in rule.days if d.isdigit() and int(d) < 7))
    if rule.start_time and rule.end_time:
        parts.append(f"{rule.start_time.strftime('%H:%M')}–{rule.end_time.strftime('%H:%M')}")
    return ' '.join(parts) or 'any time'


def _within(rule, local_dt):
    if rule.days and str(local_dt.weekday()) not in rule.days:
        # An overnight window that started yesterday still counts.
        if not (rule.start_time and rule.end_time and rule.end_time < rule.start_time
                and str((local_dt.weekday() - 1) % 7) in rule.days
                and local_dt.time() < rule.end_time):
            return False
        return True
    if not (rule.start_time and rule.end_time):
        return True
    now = local_dt.time()
    if rule.start_time <= rule.end_time:
        return rule.start_time <= now < rule.end_time
    return now >= rule.start_time or now < rule.end_time  # overnight


def access_now():
    """Clock used for access windows (patched in tests)."""
    return timezone.now()


def load_rules_for_role(role):
    """{zone_id: rule} for one role (one query per location update)."""
    if role is None:
        return {}
    return {r.zone_id: r for r in ZoneAccessRule.objects.filter(role=role)}


def decide(subject, zone, rules_by_zone, now=None):
    """Return AccessDecision for this subject being inside this zone now."""
    role = subject.access_role
    if role is None:
        return AccessDecision(False, f"No access role assigned; {zone.name} is restricted")
    if role.code == 'admin':
        return AccessDecision(True, 'Administrator')
    rule = rules_by_zone.get(zone.id)
    if rule is None:
        return AccessDecision(False, f"Role '{role.name}' is not permitted in {zone.name}")
    local_dt = timezone.localtime(now or timezone.now())
    window = describe_rule(rule)
    if _within(rule, local_dt):
        return AccessDecision(True, f"Role '{role.name}' permitted ({window})", window)
    return AccessDecision(False, f"Role '{role.name}' permitted in {zone.name} only {window}", window)


# ---------------------------------------------------------------------------
# Accounts for tracked people ("campus members")
# ---------------------------------------------------------------------------

# Self sign-up never chooses a role: it always gets the Basic user role.
# Real roles (student, faculty, ...) come from credentials issued by an administrator.
SELF_SERVICE_ROLE = 'basic'
SELF_SERVICE_EXCLUDED = ('admin', 'security')
ID_PREFIX = {'basic': 'USR', 'student': 'STU', 'faculty': 'FAC', 'staff': 'STF', 'visitor': 'VIS', 'contractor': 'CON',
             'resident': 'RES', 'domestic-staff': 'DOM', 'maintenance': 'MNT', 'security': 'SEC', 'admin': 'ADM'}


def next_member_id(role):
    """Suggest the next free ID such as STU-1004 for a role."""
    from .models import Vehicle
    prefix = ID_PREFIX.get(role.code, role.code[:3].upper())
    n = Vehicle.objects.filter(vehicle_number__startswith=f'{prefix}-').count() + 1001
    while Vehicle.objects.filter(vehicle_number=f'{prefix}-{n}').exists():
        n += 1
    return f'{prefix}-{n}'


def link_member(profile, member_id, full_name, phone, role, unit=''):
    """Make this account a tracked person with an access role.

    An existing record with the same ID keeps the role an administrator gave it.
    """
    from .models import Vehicle
    subject, created = Vehicle.objects.get_or_create(vehicle_number=member_id, defaults={
        'driver_name': full_name or profile.user.username, 'driver_phone': phone or '',
        'subject_type': 'PERSON', 'vehicle_type': 'CAR', 'access_role': role,
        'organisation_unit': unit, 'is_active_tracking': True})
    if not created and subject.access_role is None and role is not None:
        subject.access_role = role
        subject.save(update_fields=['access_role'])
    profile.role = 'DRIVER'
    profile.assigned_vehicle_number = member_id
    profile.save(update_fields=['role', 'assigned_vehicle_number'])
    return subject


def generate_password(length=12):
    import secrets
    import string
    alphabet = string.ascii_letters + string.digits
    while True:
        core = ''.join(secrets.choice(alphabet) for _ in range(length - 2))
        pwd = core + secrets.choice('@#$%&*') + secrets.choice(string.digits)
        if any(c.islower() for c in pwd) and any(c.isupper() for c in pwd):
            return pwd
