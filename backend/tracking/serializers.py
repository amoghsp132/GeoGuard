import math
import re

from rest_framework import serializers
from django.utils import timezone
from shapely.geometry import Polygon

from .models import RestrictedZone, Vehicle, VehicleTelemetry, ViolationLog, ProximityWarningLog


HEX_COLOR = re.compile(r'^#[0-9a-fA-F]{6}$')
MAX_POLYGON_POINTS = 2000


class RestrictedZoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = RestrictedZone
        fields = '__all__'
        read_only_fields = ('created_at', 'updated_at')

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

    class Meta:
        model = ViolationLog
        fields = '__all__'
        read_only_fields = ('vehicle', 'zone', 'latitude', 'longitude', 'speed', 'timestamp', 'resolved_at')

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
