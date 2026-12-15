import math
import re

from rest_framework import serializers
from django.utils import timezone
from shapely.geometry import Polygon

from .models import (RestrictedZone, Vehicle, VehicleTelemetry, ViolationLog, ProximityWarningLog,
                     AccessRole, AreaType, Organisation, SiteSettings, ZoneAccessRule)
from .access import describe_rule


class OrganisationSerializer(serializers.ModelSerializer):
    def validate_name(self, value):
        value = ' '.join(str(value).split())
        if len(value) < 2:
            raise serializers.ValidationError('Organisation name must be at least 2 characters.')
        if Organisation.objects.filter(name__iexact=value).exclude(pk=getattr(self.instance, 'pk', None)).exists():
            raise serializers.ValidationError('An organisation with this name already exists.')
        return value

    class Meta:
        model = Organisation
        fields = ('id', 'name', 'org_type', 'created_at')


HEX_COLOR = re.compile(r'^#[0-9a-fA-F]{6}$')
MAX_POLYGON_POINTS = 2000


class RestrictedZoneSerializer(serializers.ModelSerializer):
    zone_type_label = serializers.SerializerMethodField()
    organisation_name = serializers.ReadOnlyField(source='organisation.name')
    access_summary = serializers.SerializerMethodField()

    class Meta:
        model = RestrictedZone
        fields = '__all__'
        read_only_fields = ('created_at', 'updated_at')

    def get_zone_type_label(self, obj):
        return obj.get_zone_type_display()

    def get_access_summary(self, obj):
        return [{'role': r.role.name, 'role_code': r.role.code, 'when': describe_rule(r)}
                for r in obj.access_rules.select_related('role').all()]

    def validate_zone_type(self, value):
        value = str(value or '').strip()
        if not AreaType.objects.filter(code=value).exists():
            raise serializers.ValidationError('Unknown area type. Add it under Access control > Area types first.')
        return value

    def validate_name(self, value):
        value = ' '.join(str(value).split())
        if len(value) < 3:
            raise serializers.ValidationError('Zone name must be at least 3 characters.')
        return value

    def validate_coordinates(self, value):
        if not isinstance(value, list) or len(value) < 3:
            raise serializers.ValidationError('A zone needs at least 3 [latitude, longitude] points.')
        if len(value) > MAX_POLYGON_POINTS:
            raise serializers.ValidationError(f'A zone can have at most {MAX_POLYGON_POINTS} points.')
        points = []
        for point in value:
            if not isinstance(point, (list, tuple)) or len(point) != 2:
                raise serializers.ValidationError('Each point must be [latitude, longitude].')
            try:
                lat, lng = float(point[0]), float(point[1])
            except (TypeError, ValueError) as exc:
                raise serializers.ValidationError('Coordinates must be numbers.') from exc
            if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
                raise serializers.ValidationError('Latitude must be -90..90 and longitude -180..180.')
            points.append([round(lat, 7), round(lng, 7)])
        if points[0] != points[-1]:
            points.append(list(points[0]))
        if len({tuple(p) for p in points}) < 3:
            raise serializers.ValidationError('A zone needs at least 3 distinct points.')
        polygon = Polygon([(lng, lat) for lat, lng in points])
        if polygon.area <= 0:
            raise serializers.ValidationError('The zone outline has no area.')
        if not polygon.is_valid:
            raise serializers.ValidationError('The zone outline crosses itself. Redraw it without overlapping edges.')
        return points

    def validate_warning_threshold_meters(self, value):
        if not 10 <= value <= 20000:
            raise serializers.ValidationError('Warning distance must be between 10 and 20000 metres.')
        return value

    def validate_color(self, value):
        if not HEX_COLOR.match(value or ''):
            raise serializers.ValidationError('Color must look like #ef4444.')
        return value


class PublicZoneSerializer(serializers.ModelSerializer):
    """What anonymous visitors may see about a zone."""

    class Meta:
        model = RestrictedZone
        fields = ('id', 'name', 'zone_type', 'severity', 'warning_threshold_meters', 'color',
                  'coordinates', 'is_active')


class VehicleSerializer(serializers.ModelSerializer):
    nearest_zone_name = serializers.ReadOnlyField(source='nearest_zone.name')
    access_role_name = serializers.ReadOnlyField(source='access_role.name')
    access_role_code = serializers.ReadOnlyField(source='access_role.code')
    organisation_name = serializers.ReadOnlyField(source='organisation.name')

    def validate_vehicle_number(self, value):
        value = ' '.join(str(value).split()).upper()
        if not re.match(r'^[A-Z0-9][A-Z0-9 -]{1,28}[A-Z0-9]$', value):
            raise serializers.ValidationError('ID may contain letters, digits, spaces and hyphens (3-30).')
        existing = Vehicle.objects.filter(vehicle_number__iexact=value)
        if self.instance is not None:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise serializers.ValidationError('A subject with this ID already exists.')
        return value

    class Meta:
        model = Vehicle
        fields = '__all__'


class VehicleTelemetrySerializer(serializers.ModelSerializer):
    vehicle_number = serializers.ReadOnlyField(source='vehicle.vehicle_number')

    class Meta:
        model = VehicleTelemetry
        fields = '__all__'


class ViolationLogSerializer(serializers.ModelSerializer):
    vehicle_number = serializers.ReadOnlyField(source='vehicle.vehicle_number')
    driver_name = serializers.ReadOnlyField(source='vehicle.driver_name')
    driver_phone = serializers.ReadOnlyField(source='vehicle.driver_phone')
    zone_name = serializers.ReadOnlyField(source='zone.name')
    zone_type = serializers.ReadOnlyField(source='zone.get_zone_type_display')
    severity = serializers.ReadOnlyField(source='zone.severity')
    subject_type = serializers.ReadOnlyField(source='vehicle.subject_type')
    organisation_name = serializers.ReadOnlyField(source='zone.organisation.name')
    organisation_id = serializers.ReadOnlyField(source='zone.organisation_id')

    class Meta:
        model = ViolationLog
        fields = '__all__'
        read_only_fields = ('vehicle', 'zone', 'latitude', 'longitude', 'speed', 'timestamp', 'resolved_at',
                            'access_role_name', 'access_reason')

    def validate_security_notes(self, value):
        return str(value)[:2000]

    def update(self, instance, validated_data):
        new_status = validated_data.get('status')
        if new_status == 'RESOLVED' and instance.status != 'RESOLVED':
            validated_data['resolved_at'] = timezone.now()
        elif new_status and new_status != 'RESOLVED':
            validated_data['resolved_at'] = None
        return super().update(instance, validated_data)


class ProximityWarningLogSerializer(serializers.ModelSerializer):
    vehicle_number = serializers.ReadOnlyField(source='vehicle.vehicle_number')
    zone_name = serializers.ReadOnlyField(source='zone.name')

    class Meta:
        model = ProximityWarningLog
        fields = '__all__'


SLUG = re.compile(r'^[a-z0-9][a-z0-9-]{1,38}$')


class SiteSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteSettings
        fields = ('site_name', 'site_type', 'deny_by_default', 'updated_at')
        read_only_fields = ('updated_at', 'deny_by_default')


class AccessRoleSerializer(serializers.ModelSerializer):
    code = serializers.CharField(max_length=60)
    subject_count = serializers.SerializerMethodField()
    zone_count = serializers.SerializerMethodField()

    class Meta:
        model = AccessRole
        fields = ('id', 'code', 'name', 'role_set', 'description', 'color', 'is_builtin',
                  'subject_count', 'zone_count')
        read_only_fields = ('is_builtin',)

    def get_subject_count(self, obj):
        return obj.subjects.count()

    def get_zone_count(self, obj):
        return obj.zone_rules.count()

    def validate_code(self, value):
        value = str(value or '').strip().lower().replace(' ', '-')
        if not SLUG.match(value):
            raise serializers.ValidationError('Code: lowercase letters, digits and hyphens (2-40).')
        if self.instance and self.instance.is_builtin and value != self.instance.code:
            raise serializers.ValidationError('Built-in role codes cannot be changed.')
        clash = AccessRole.objects.filter(code=value).exclude(pk=getattr(self.instance, 'pk', None))
        if clash.exists():
            raise serializers.ValidationError('A role with this code already exists.')
        return value

    def validate_name(self, value):
        value = ' '.join(str(value).split())
        if len(value) < 2:
            raise serializers.ValidationError('Name is too short.')
        return value

    def validate_color(self, value):
        if not HEX_COLOR.match(value or ''):
            raise serializers.ValidationError('Color must look like #2563eb.')
        return value


class AreaTypeSerializer(serializers.ModelSerializer):
    code = serializers.CharField(max_length=60)
    zone_count = serializers.SerializerMethodField()

    class Meta:
        model = AreaType
        fields = ('id', 'code', 'name', 'category', 'description', 'is_builtin', 'zone_count')
        read_only_fields = ('is_builtin',)

    def get_zone_count(self, obj):
        return RestrictedZone.objects.filter(zone_type=obj.code).count()

    def validate_code(self, value):
        value = str(value or '').strip().upper().replace(' ', '_').replace('-', '_')
        if not re.match(r'^[A-Z0-9][A-Z0-9_]{1,39}$', value):
            raise serializers.ValidationError('Code: letters, digits and underscores (2-40).')
        if self.instance and self.instance.is_builtin and value != self.instance.code:
            raise serializers.ValidationError('Built-in area type codes cannot be changed.')
        clash = AreaType.objects.filter(code=value).exclude(pk=getattr(self.instance, 'pk', None))
        if clash.exists():
            raise serializers.ValidationError('An area type with this code already exists.')
        return value


class ZoneAccessRuleSerializer(serializers.ModelSerializer):
    role_name = serializers.ReadOnlyField(source='role.name')
    role_code = serializers.ReadOnlyField(source='role.code')
    zone_name = serializers.ReadOnlyField(source='zone.name')
    window = serializers.SerializerMethodField()

    class Meta:
        model = ZoneAccessRule
        fields = ('id', 'zone', 'zone_name', 'role', 'role_name', 'role_code',
                  'start_time', 'end_time', 'days', 'window')

    def get_window(self, obj):
        return describe_rule(obj)

    def validate_days(self, value):
        value = ''.join(sorted(set(str(value or ''))))
        if any(ch not in '0123456' for ch in value):
            raise serializers.ValidationError('Days are digits 0 (Mon) to 6 (Sun).')
        return '' if len(value) == 7 else value

    def validate(self, attrs):
        start = attrs.get('start_time', getattr(self.instance, 'start_time', None))
        end = attrs.get('end_time', getattr(self.instance, 'end_time', None))
        if (start is None) != (end is None):
            raise serializers.ValidationError('Give both a start and an end time, or neither.')
        if start is not None and start == end:
            raise serializers.ValidationError('Start and end time must differ.')
        return attrs
