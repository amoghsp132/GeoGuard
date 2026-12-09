from django.contrib import admin

from .models import (
    AuthToken,
    ProximityWarningLog,
    RestrictedZone,
    UserLockoutTracker,
    UserLoginAudit,
    UserProfile,
    Vehicle,
    VehicleTelemetry,
    ViolationLog,
)


@admin.register(RestrictedZone)
class RestrictedZoneAdmin(admin.ModelAdmin):
    list_display = ('name', 'zone_type', 'severity', 'warning_threshold_meters', 'is_active', 'created_at')
    list_filter = ('zone_type', 'severity', 'is_active')
    search_fields = ('name', 'description')


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ('vehicle_number', 'driver_name', 'vehicle_type', 'current_status', 'distance_to_nearest_zone', 'last_ping_time')
    list_filter = ('current_status', 'vehicle_type')
    search_fields = ('vehicle_number', 'driver_name')


@admin.register(ViolationLog)
class ViolationLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'vehicle', 'zone', 'speed', 'status', 'timestamp')
    list_filter = ('status', 'zone__zone_type')
    search_fields = ('vehicle__vehicle_number', 'zone__name')


@admin.register(ProximityWarningLog)
class ProximityWarningLogAdmin(admin.ModelAdmin):
    list_display = ('id', 'vehicle', 'zone', 'road_distance_meters', 'eta_seconds', 'timestamp')
    list_filter = ('zone',)


@admin.register(VehicleTelemetry)
class VehicleTelemetryAdmin(admin.ModelAdmin):
    list_display = ('id', 'vehicle', 'latitude', 'longitude', 'speed', 'status', 'timestamp')
    list_filter = ('status',)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'phone', 'assigned_vehicle_number')
    list_filter = ('role',)
    search_fields = ('user__username', 'phone')


@admin.register(UserLoginAudit)
class UserLoginAuditAdmin(admin.ModelAdmin):
    list_display = ('username', 'status', 'failure_reason', 'ip_address', 'login_timestamp')
    list_filter = ('status',)
    search_fields = ('username',)


@admin.register(UserLockoutTracker)
class UserLockoutTrackerAdmin(admin.ModelAdmin):
    list_display = ('username', 'failed_attempts', 'locked_until', 'lockout_reason')


@admin.register(AuthToken)
class AuthTokenAdmin(admin.ModelAdmin):
    list_display = ('user', 'created_at', 'expires_at', 'last_used_at', 'ip_address')
    readonly_fields = ('key_hash',)
