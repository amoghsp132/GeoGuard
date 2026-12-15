from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class Organisation(models.Model):
    """Any organisation using GeoGuard (enterprise, residential society, facility, etc.)."""
    name = models.CharField(max_length=150, unique=True)
    org_type = models.CharField(max_length=40, blank=True, default='GENERAL')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('ADMIN', 'System Administrator'),
        ('SECURITY', 'Security Personnel'),
        ('DRIVER', 'Member / Vehicle Driver'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='SECURITY')
    phone = models.CharField(max_length=20, blank=True, default='')
    assigned_vehicle_number = models.CharField(max_length=30, blank=True, default='')
    organisation = models.ForeignKey(Organisation, on_delete=models.SET_NULL, null=True, blank=True, related_name='members')
    organisation_name = models.CharField(max_length=150, blank=True, default='')
    org_identifier = models.CharField(max_length=60, blank=True, default='',
                                      help_text='Optional organisation-issued ID (e.g. employee, resident, or badge ID)')

    # Location captured at registration/login
    last_known_latitude = models.FloatField(null=True, blank=True)
    last_known_longitude = models.FloatField(null=True, blank=True)
    location_updated_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"


class UserLoginAudit(models.Model):
    """Reused from AngelRide auth audit core"""
    username = models.CharField(max_length=255)
    device_id = models.CharField(max_length=255, null=True, blank=True)
    platform = models.CharField(max_length=50, default='web')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    login_timestamp = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default='SUCCESS') # SUCCESS, FAILED
    failure_reason = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        ordering = ['-login_timestamp']


class UserLockoutTracker(models.Model):
    """Reused from AngelRide brute-force protection core"""
    username = models.CharField(max_length=255, unique=True)
    failed_attempts = models.IntegerField(default=0)
    last_failed_attempt = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)
    lockout_reason = models.CharField(max_length=100, null=True, blank=True)


class RestrictedZone(models.Model):
    ZONE_TYPE_CHOICES = [
        ('CANTONMENT', 'Cantonment / Military Zone'),
        ('DISASTER_AREA', 'Disaster Hit Area'),
        ('VIP_CORRIDOR', 'VIP Movement Corridor'),
        ('RESTRICTED_PERIMETER', 'Restricted Perimeter'),
        ('GENERAL', 'General Restricted Zone'),
    ]

    SEVERITY_CHOICES = [
        ('LOW', 'Low Priority'),
        ('MEDIUM', 'Medium Alert'),
        ('HIGH', 'High Alert'),
        ('CRITICAL', 'Critical High Security'),
    ]

    name = models.CharField(max_length=150)
    organisation = models.ForeignKey(
        Organisation, on_delete=models.SET_NULL, null=True, blank=True, related_name='zones')
    description = models.TextField(blank=True, default='')
    # Code of an AreaType (built-in or custom). ZONE_TYPE_CHOICES are the original built-ins.
    zone_type = models.CharField(max_length=40, default='GENERAL')
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='HIGH')
    
    # Stored as [[lat, lng], [lat, lng], ...] representing the closed polygon boundary
    coordinates = models.JSONField(help_text="Array of [lat, lng] coordinates forming polygon boundary")
    
    warning_threshold_meters = models.FloatField(
        default=500.0,
        help_text="Road-network distance threshold (in meters) to trigger warning"
    )
    is_active = models.BooleanField(default=True)
    color = models.CharField(max_length=20, default='#ef4444')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def get_zone_type_display(self):
        label = AreaType.objects.filter(code=self.zone_type).values_list('name', flat=True).first()
        if label:
            return label
        return dict(self.ZONE_TYPE_CHOICES).get(self.zone_type, self.zone_type)

    def __str__(self):
        return f"{self.name} ({self.get_zone_type_display()})"


class Vehicle(models.Model):
    """A tracked subject: a person (badge/ID card holder) or a vehicle.

    The table keeps its historical name; vehicle_number is the tracking ID
    (badge number or registration plate) and driver_name the person's name.
    """
    SUBJECT_TYPE_CHOICES = [
        ('PERSON', 'Person'),
        ('VEHICLE', 'Vehicle'),
    ]

    STATUS_CHOICES = [
        ('NORMAL', 'Normal Operation'),
        ('APPROACHING_WARNING', 'Approaching Restricted Zone Warning'),
        ('VIOLATION_INSIDE', 'Active Violation - Inside Zone'),
    ]

    VEHICLE_TYPE_CHOICES = [
        ('CAR', 'Car / Light Vehicle'),
        ('TRUCK', 'Truck / Heavy Goods Vehicle'),
        ('BUS', 'Bus / Passenger Vehicle'),
        ('BIKE', 'Motorcycle / Two Wheeler'),
        ('EMERGENCY', 'Emergency Response Vehicle'),
        ('SECURITY_PATROL', 'Security Patrol'),
    ]

    vehicle_number = models.CharField(max_length=30, unique=True)
    organisation = models.ForeignKey(
        Organisation, on_delete=models.SET_NULL, null=True, blank=True, related_name='tracked_subjects')
    driver_name = models.CharField(max_length=100)
    driver_phone = models.CharField(max_length=20, blank=True, default='')
    vehicle_type = models.CharField(max_length=30, choices=VEHICLE_TYPE_CHOICES, default='CAR')
    subject_type = models.CharField(max_length=10, choices=SUBJECT_TYPE_CHOICES, default='VEHICLE')
    # Straight-line distance to the same boundary point as distance_to_nearest_zone (road for vehicles)
    straight_distance_to_nearest_zone = models.FloatField(null=True, blank=True)
    access_role = models.ForeignKey('AccessRole', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='subjects')
    organisation_unit = models.CharField(max_length=100, blank=True, default='',
                                         help_text='Department, unit, building, or residence')
    
    current_latitude = models.FloatField(null=True, blank=True)
    current_longitude = models.FloatField(null=True, blank=True)
    current_speed = models.FloatField(default=0.0) # km/h
    current_heading = models.FloatField(default=0.0) # degrees
    
    current_status = models.CharField(max_length=30, choices=STATUS_CHOICES, default='NORMAL')
    distance_to_nearest_zone = models.FloatField(null=True, blank=True, help_text="Road distance in meters")
    eta_to_nearest_zone = models.FloatField(null=True, blank=True, help_text="ETA in seconds via OSRM")
    nearest_zone = models.ForeignKey(RestrictedZone, on_delete=models.SET_NULL, null=True, blank=True, related_name='approaching_vehicles')
    
    is_active_tracking = models.BooleanField(default=True)
    last_ping_time = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['vehicle_number']

    def __str__(self):
        return f"{self.vehicle_number} ({self.driver_name})"


class VehicleTelemetry(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='telemetry_logs')
    latitude = models.FloatField()
    longitude = models.FloatField()
    speed = models.FloatField(default=0.0)
    heading = models.FloatField(default=0.0)
    status = models.CharField(max_length=30)
    road_distance_to_zone = models.FloatField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']


class ViolationLog(models.Model):
    STATUS_CHOICES = [
        ('ACTIVE', 'Active Violation'),
        ('ACKNOWLEDGED', 'Acknowledged by Security'),
        ('RESOLVED', 'Resolved'),
        ('ESCALATED', 'Escalated to Authorities'),
    ]

    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='violations')
    zone = models.ForeignKey(RestrictedZone, on_delete=models.CASCADE, related_name='violations')
    latitude = models.FloatField()
    longitude = models.FloatField()
    speed = models.FloatField(default=0.0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ACTIVE')
    # Snapshot of why entry was refused (role not permitted / outside hours)
    access_role_name = models.CharField(max_length=80, blank=True, default='')
    access_reason = models.CharField(max_length=255, blank=True, default='')
    security_notes = models.TextField(blank=True, default='')
    timestamp = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"Violation {self.vehicle.vehicle_number} in {self.zone.name} at {self.timestamp.strftime('%Y-%m-%d %H:%M:%S')}"


class ProximityWarningLog(models.Model):
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='warning_logs')
    zone = models.ForeignKey(RestrictedZone, on_delete=models.CASCADE, related_name='warning_logs')
    road_distance_meters = models.FloatField()
    eta_seconds = models.FloatField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

class AuthToken(models.Model):
    """API session token. Only a SHA-256 hash of the token is stored."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='api_tokens')
    key_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default='')

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'expires_at'])]

    def __str__(self):
        return f"Token for {self.user.username} (expires {self.expires_at:%Y-%m-%d %H:%M})"

    @property
    def is_expired(self):
        return self.expires_at <= timezone.now()


# ---------------------------------------------------------------------------
# Role-based access control
# ---------------------------------------------------------------------------

ROLE_SET_CHOICES = [
    ('COMMON', 'All organisations'),
    ('ENTERPRISE', 'Enterprise & industrial'),
    ('RESIDENTIAL', 'Residential community'),
    ('CUSTOM', 'Custom'),
]


class SiteSettings(models.Model):
    """Single row: default organisation profile and active role sets."""
    SITE_TYPE_CHOICES = [
        ('UNIVERSAL', 'All organisations (universal)'),
        ('ENTERPRISE', 'Enterprise / corporate & industrial'),
        ('RESIDENTIAL', 'Residential community / society'),
        ('CUSTOM', 'Custom roles only'),
    ]
    site_name = models.CharField(max_length=150, default='GeoGuard Organization')
    site_type = models.CharField(max_length=20, choices=SITE_TYPE_CHOICES, default='UNIVERSAL')
    deny_by_default = models.BooleanField(
        default=True, help_text='A zone with no rule for a role is closed to that role.')
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def active_role_sets(self):
        sets = {'COMMON', 'CUSTOM'}
        if self.site_type in ('UNIVERSAL', 'MIXED', 'ALL'):
            sets.update({'ENTERPRISE', 'RESIDENTIAL'})
        elif self.site_type == 'ENTERPRISE':
            sets.add('ENTERPRISE')
        elif self.site_type == 'RESIDENTIAL':
            sets.add('RESIDENTIAL')
        return sets


class AccessRole(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    role_set = models.CharField(max_length=20, choices=ROLE_SET_CHOICES, default='CUSTOM')
    description = models.CharField(max_length=255, blank=True, default='')
    color = models.CharField(max_length=20, default='#2563eb')
    is_builtin = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['role_set', 'name']

    def __str__(self):
        return self.name


class AreaType(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    category = models.CharField(max_length=20, choices=ROLE_SET_CHOICES, default='CUSTOM')
    description = models.CharField(max_length=255, blank=True, default='')
    is_builtin = models.BooleanField(default=False)

    class Meta:
        ordering = ['category', 'name']

    def __str__(self):
        return self.name


class ZoneAccessRule(models.Model):
    """Grants one role entry to one zone, optionally only on some days/hours."""
    zone = models.ForeignKey(RestrictedZone, on_delete=models.CASCADE, related_name='access_rules')
    role = models.ForeignKey(AccessRole, on_delete=models.CASCADE, related_name='zone_rules')
    # Local time window; both empty = all day. end < start = overnight window.
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    # Weekdays allowed, Monday=0 ... Sunday=6, e.g. "01234". Empty = every day.
    days = models.CharField(max_length=7, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('zone', 'role')
        ordering = ['zone_id', 'role__name']

    def __str__(self):
        return f"{self.role} -> {self.zone}"
