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
    ('admin', 'Administrator', 'COMMON', '#1e3a8a', 'Organisation administration; unrestricted access'),
    ('security', 'Security staff', 'COMMON', '#0f766e', 'Guards and patrol teams'),
    ('visitor', 'Visitor', 'COMMON', '#b45309', 'Registered guest with a visitor pass'),
    ('contractor', 'Contractor', 'COMMON', '#6d28d9', 'Vendors, delivery and maintenance contractors'),
    ('basic', 'Basic user', 'COMMON', '#64748b', 'Self-registered account; starter access until an admin assigns a role'),
    ('employee', 'Employee / Staff', 'ENTERPRISE', '#2563eb', 'Organisation employee or operational staff'),
    ('manager', 'Operations Lead', 'ENTERPRISE', '#0369a1', 'Department head, supervisor, or facility lead'),
    ('logistics', 'Logistics / Fleet', 'ENTERPRISE', '#475569', 'Authorized fleet and internal transport operators'),
    ('resident', 'Resident', 'RESIDENTIAL', '#15803d', 'Resident, owner or tenant'),
    ('domestic-staff', 'Support staff', 'RESIDENTIAL', '#a16207', 'Housekeeping, attendants and support personnel'),
    ('maintenance', 'Maintenance crew', 'RESIDENTIAL', '#7c2d12', 'Facility electricians, technicians and utility crew'),
]

BUILTIN_AREA_TYPES = [
    ('GENERAL', 'General restricted zone', 'COMMON'),
    ('RESTRICTED_PERIMETER', 'Organisation perimeter', 'COMMON'),
    ('CANTONMENT', 'Cantonment / defence zone', 'COMMON'),
    ('DISASTER_AREA', 'Hazard / disaster area', 'COMMON'),
    ('VIP_CORRIDOR', 'VIP movement corridor', 'COMMON'),
    ('PARKING', 'Parking & loading bay', 'COMMON'),
    ('SERVER_ROOM', 'Server / data centre', 'ENTERPRISE'),
    ('OPERATIONS_FLOOR', 'Operations / lab facility', 'ENTERPRISE'),
    ('ADMIN_OFFICE', 'Executive / admin wing', 'ENTERPRISE'),
    ('WAREHOUSE', 'Warehouse / storage vault', 'ENTERPRISE'),
    ('RESIDENTIAL_TOWER', 'Residential block / tower', 'RESIDENTIAL'),
    ('CLUBHOUSE', 'Clubhouse & amenities', 'RESIDENTIAL'),
    ('POOL', 'Swimming pool', 'RESIDENTIAL'),
    ('GYM', 'Gymnasium', 'RESIDENTIAL'),
    ('ROOFTOP', 'Terrace / rooftop', 'RESIDENTIAL'),
    ('UTILITY_ROOM', 'Electrical / utility yard', 'RESIDENTIAL'),
    ('RESIDENTIAL_LAYOUT', 'Residential community boundary', 'RESIDENTIAL'),
    ('WATER_TANK', 'Water tank / pump house', 'RESIDENTIAL'),
    ('PARK', 'Park / common ground', 'RESIDENTIAL'),
]


def ensure_builtins():
    """Create or update the built-in roles, area types, organisations and site settings."""
    from .models import Organisation

    for code, name, role_set, color, desc in BUILTIN_ROLES:
        AccessRole.objects.update_or_create(
            code=code, defaults={'name': name, 'role_set': role_set, 'color': color,
                                 'description': desc, 'is_builtin': True})
    for code, name, category in BUILTIN_AREA_TYPES:
        AreaType.objects.update_or_create(
            code=code, defaults={'name': name, 'category': category, 'is_builtin': True})

    # Remove obsolete built-in role and area codes after their references are cleared.
    legacy_roles = ('student', 'faculty', 'staff')
    for old_role in AccessRole.objects.filter(code__in=legacy_roles, is_builtin=True):
        if not old_role.subjects.exists() and not old_role.zone_rules.exists():
            old_role.delete()
    legacy_areas = ('CAMPUS_RESTRICTED', 'ACADEMIC_BLOCK', 'LABORATORY', 'EXAM_CELL', 'HOSTEL')
    for old_area in AreaType.objects.filter(code__in=legacy_areas, is_builtin=True):
        from .models import RestrictedZone
        if not RestrictedZone.objects.filter(zone_type=old_area.code).exists():
            old_area.delete()

    SiteSettings.load()
    for org_name, org_type in (
        ('GeoGuard Organization', 'UNIVERSAL'),
        ('Enterprise Operations Demo', 'ENTERPRISE'),
        ('Residential Community Demo', 'RESIDENTIAL'),
        ('Logistics Facility Demo', 'ENTERPRISE'),
    ):
        Organisation.objects.get_or_create(name=org_name, defaults={'org_type': org_type})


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
# Accounts for tracked people ("organisation members")
# ---------------------------------------------------------------------------

# Self sign-up never chooses an elevated role: it always gets the Basic user role.
# Specific roles (employee, manager, resident, ...) are assigned by an administrator.
SELF_SERVICE_ROLE = 'basic'
SELF_SERVICE_EXCLUDED = ('admin', 'security')
ID_PREFIX = {'basic': 'USR', 'employee': 'EMP', 'manager': 'MGR', 'logistics': 'LOG',
             'visitor': 'VIS', 'contractor': 'CON', 'resident': 'RES', 'domestic-staff': 'DOM',
             'maintenance': 'MNT', 'security': 'SEC', 'admin': 'ADM'}


def next_member_id(role):
    """Suggest the next free ID such as EMP-1004 for a role."""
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
        'organisation': profile.organisation,
        'organisation_unit': unit or profile.organisation_name or '', 'is_active_tracking': True})
    if not created and subject.access_role is None and role is not None:
        subject.access_role = role
        subject.save(update_fields=['access_role'])
    if not created and subject.organisation_id is None and profile.organisation_id:
        subject.organisation = profile.organisation
        subject.save(update_fields=['organisation'])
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
