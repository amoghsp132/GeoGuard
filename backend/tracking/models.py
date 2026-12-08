from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('ADMIN', 'System Administrator'),
        ('SECURITY', 'Security Personnel'),
        ('DRIVER', 'Tracked User / Driver'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='SECURITY')
    phone = models.CharField(max_length=20, blank=True, default='')
    assigned_vehicle_number = models.CharField(max_length=30, blank=True, default='')

    # Location captured at registration/login
    last_known_latitude = models.FloatField(null=True, blank=True)
    last_known_longitude = models.FloatField(null=True, blank=True)
    location_updated_at = models.DateTimeField(null=True, blank=True)

    # Push notification subscription (Web Push API / VAPID)
    push_subscription = models.JSONField(null=True, blank=True, help_text="Web Push subscription object {endpoint, keys}")

    # Explicit consent to receive SMS safety alerts (bystander broadcasts).
    sms_alerts_opt_in = models.BooleanField(default=False)
    sms_opt_in_changed_at = models.DateTimeField(null=True, blank=True)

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
        ('CAMPUS_RESTRICTED', 'Campus Restricted Zone'),
        ('GENERAL', 'General Restricted Zone'),
    ]

    SEVERITY_CHOICES = [
        ('LOW', 'Low Priority'),
        ('MEDIUM', 'Medium Alert'),
        ('HIGH', 'High Alert'),
        ('CRITICAL', 'Critical High Security'),
    ]

    name = models.CharField(max_length=150)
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
    driver_name = models.CharField(max_length=100)
    driver_phone = models.CharField(max_length=20, blank=True, default='')
    vehicle_type = models.CharField(max_length=30, choices=VEHICLE_TYPE_CHOICES, default='CAR')
    subject_type = models.CharField(max_length=10, choices=SUBJECT_TYPE_CHOICES, default='VEHICLE')
    # Straight-line distance to the same boundary point as distance_to_nearest_zone (road for vehicles)
    straight_distance_to_nearest_zone = models.FloatField(null=True, blank=True)
    access_role = models.ForeignKey('AccessRole', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='subjects')
    organisation_unit = models.CharField(max_length=100, blank=True, default='',
                                         help_text='Department, flat/tower or company')
    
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
# Bystander alerting
# ---------------------------------------------------------------------------

class BeaconNode(models.Model):
    """An on-site computer running beacon_agent/geoguard_beacon_agent.py.

    The agent polls the server and drives the computer's own radios:
    a Wi-Fi access point whose network name (SSID) is the warning text, and
    a Bluetooth LE advertisement carrying a compact alert payload.
    """

    name = models.CharField(max_length=80)
    zones = models.ManyToManyField(
        RestrictedZone, blank=True, related_name='beacon_nodes',
        help_text='Zones this node covers. Leave empty to cover every zone.'
    )
    key_prefix = models.CharField(max_length=16, help_text='First characters of the key, for identification')
    key_hash = models.CharField(max_length=64, unique=True)
    is_enabled = models.BooleanField(default=True)
    wifi_enabled = models.BooleanField(default=True)
    ble_enabled = models.BooleanField(default=True)
    hotspot_passphrase = models.CharField(
        max_length=63, blank=True, default='',
        help_text='Optional Wi-Fi password for the alert hotspot (8-63 chars). '
                  'Blank keeps the password already configured on the computer.'
    )
    notes = models.CharField(max_length=255, blank=True, default='')

    last_seen_at = models.DateTimeField(null=True, blank=True)
    last_ip = models.GenericIPAddressField(null=True, blank=True)
    agent_version = models.CharField(max_length=40, blank=True, default='')
    hostname = models.CharField(max_length=120, blank=True, default='')
    platform = models.CharField(max_length=120, blank=True, default='')
    capabilities = models.JSONField(default=dict, blank=True)
    radio_state = models.JSONField(default=dict, blank=True)
    applied_broadcast_id = models.IntegerField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class BystanderBroadcast(models.Model):
    """A one-to-many warning sent to people near a restricted zone."""

    CHANNEL_WEB = 'web'      # live page / dashboards over WebSocket (Wi-Fi / LAN / internet)
    CHANNEL_PUSH = 'push'    # Web Push to subscribed phones (page can be closed)
    CHANNEL_SMS = 'sms'      # SMS to opted-in registered users
    CHANNEL_WIFI = 'wifi'    # Wi-Fi SSID beacon from on-site agents
    CHANNEL_BLE = 'ble'      # BLE advertisement from on-site agents
    ALL_CHANNELS = [CHANNEL_WEB, CHANNEL_PUSH, CHANNEL_SMS, CHANNEL_WIFI, CHANNEL_BLE]

    STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('ENDED', 'Ended by operator'),
        ('EXPIRED', 'Expired'),
        ('SUPERSEDED', 'Replaced by a newer broadcast'),
    ]
    TRIGGER_CHOICES = [
        ('MANUAL', 'Started by operator'),
        ('AUTO_VIOLATION', 'Automatic on zone breach'),
    ]
    LEVEL_CHOICES = [
        ('INFO', 'Information'),
        ('WARNING', 'Warning'),
        ('CRITICAL', 'Critical'),
    ]
    AUDIENCE_CHOICES = [
        ('NEARBY', 'Opted-in users last seen near the zone'),
        ('ALL', 'All opted-in users'),
    ]

    zone = models.ForeignKey(
        RestrictedZone, on_delete=models.SET_NULL, null=True, blank=True, related_name='broadcasts'
    )
    zone_name = models.CharField(max_length=150, blank=True, default='', help_text='Snapshot of the zone name')
    level = models.CharField(max_length=10, choices=LEVEL_CHOICES, default='WARNING')
    title = models.CharField(max_length=80)
    message = models.CharField(max_length=320)
    sms_text = models.CharField(max_length=320, blank=True, default='')
    ssid = models.CharField(max_length=64, blank=True, default='')
    ble_payload_hex = models.CharField(max_length=64, blank=True, default='')
    channels = models.JSONField(default=list)

    sms_audience = models.CharField(max_length=10, choices=AUDIENCE_CHOICES, default='NEARBY')
    sms_radius_meters = models.PositiveIntegerField(default=2000)

    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default='ACTIVE')
    trigger = models.CharField(max_length=16, choices=TRIGGER_CHOICES, default='MANUAL')
    violation = models.ForeignKey(
        'ViolationLog', on_delete=models.SET_NULL, null=True, blank=True, related_name='broadcasts'
    )
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='broadcasts_started'
    )
    ended_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='broadcasts_ended'
    )
    started_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    # Per-channel delivery summary, e.g. {"sms": {"queued": 4, "sent": 3, "failed": 1}}
    results = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-started_at']
        indexes = [models.Index(fields=['status', 'expires_at'])]

    def __str__(self):
        return f"[{self.status}] {self.title} ({self.zone_name or 'site-wide'})"

    @property
    def is_live(self):
        return self.status == 'ACTIVE' and (self.expires_at is None or self.expires_at > timezone.now())


class SmsDelivery(models.Model):
    STATUS_CHOICES = [
        ('QUEUED', 'Queued'),
        ('SENT', 'Accepted by provider'),
        ('FAILED', 'Failed'),
        ('SKIPPED', 'Skipped'),
    ]

    broadcast = models.ForeignKey(BystanderBroadcast, on_delete=models.CASCADE, related_name='sms_deliveries')
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    phone = models.CharField(max_length=20)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='QUEUED')
    provider = models.CharField(max_length=30, blank=True, default='')
    provider_ref = models.CharField(max_length=120, blank=True, default='')
    error = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['broadcast', 'phone'], name='unique_sms_per_broadcast_phone'),
        ]

    @property
    def masked_phone(self):
        if len(self.phone) <= 4:
            return self.phone
        return f"{self.phone[:3]}{'*' * max(0, len(self.phone) - 6)}{self.phone[-3:]}"


class PublicPushSubscription(models.Model):
    """Anonymous Web Push subscription created from the bystander page."""

    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    zone = models.ForeignKey(
        RestrictedZone, on_delete=models.CASCADE, null=True, blank=True, related_name='push_subscriptions',
        help_text='Only receive alerts for this zone. Empty = all zones.'
    )
    user_agent = models.CharField(max_length=255, blank=True, default='')
    is_active = models.BooleanField(default=True)
    failure_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_success_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']


# ---------------------------------------------------------------------------
# Role-based access control for zones
# ---------------------------------------------------------------------------

ROLE_SET_CHOICES = [
    ('COMMON', 'All sites'),
    ('CAMPUS', 'Campus'),
    ('RESIDENTIAL', 'Residential'),
    ('CUSTOM', 'Custom'),
]


class SiteSettings(models.Model):
    """Single row: which kind of site this deployment protects."""
    SITE_TYPE_CHOICES = [
        ('CAMPUS', 'Campus / institution'),
        ('RESIDENTIAL', 'Residential community'),
        ('MIXED', 'Campus and residential'),
        ('CUSTOM', 'Custom roles only'),
    ]
    site_name = models.CharField(max_length=150, default='SDM College of Engineering and Technology')
    site_type = models.CharField(max_length=20, choices=SITE_TYPE_CHOICES, default='CAMPUS')
    deny_by_default = models.BooleanField(
        default=True, help_text='A zone with no rule for a role is closed to that role.')
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def active_role_sets(self):
        sets = {'COMMON', 'CUSTOM'}
        if self.site_type in ('CAMPUS', 'MIXED'):
            sets.add('CAMPUS')
        if self.site_type in ('RESIDENTIAL', 'MIXED'):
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
