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
