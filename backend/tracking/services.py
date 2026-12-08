import math
import logging
import threading
import time

import requests
from django.conf import settings
from django.utils import timezone
from shapely.geometry import Point, Polygon
from shapely.ops import nearest_points
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from .access import access_now, decide, load_rules_for_role
from .models import RestrictedZone, Vehicle, VehicleTelemetry, ViolationLog, ProximityWarningLog

logger = logging.getLogger(__name__)


def haversine_distance(lat1, lon1, lat2, lon2):
    """
    Computes straight-line great-circle distance between two coordinates in meters.
    Used for boundary proximity selection and graceful fallback if OSRM is offline.
    """
    R = 6371000  # Earth radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = math.sin(delta_phi / 2.0) ** 2 + \
        math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def is_point_inside_polygon(latitude, longitude, polygon_coords):
    """
    Check if a (lat, lng) point is inside a polygon defined by list of [lat, lng].
    Uses Shapely with ray-casting fallback.
    """
    if not polygon_coords or len(polygon_coords) < 3:
        return False
        
    try:
        # Shapely convention: (x, y) = (lng, lat)
        shapely_poly = Polygon([(pt[1], pt[0]) for pt in polygon_coords])
        if not shapely_poly.is_valid:
            shapely_poly = shapely_poly.buffer(0)
        test_pt = Point(longitude, latitude)
        return shapely_poly.contains(test_pt) or shapely_poly.touches(test_pt)
    except Exception as e:
        logger.warning(f"Shapely point check failed, using ray casting fallback: {e}")
        # Standard ray-casting fallback
        inside = False
        n = len(polygon_coords)
        p1lat, p1lon = polygon_coords[0]
        for i in range(1, n + 1):
            p2lat, p2lon = polygon_coords[i % n]
            if latitude > min(p1lat, p2lat):
                if latitude <= max(p1lat, p2lat):
                    if longitude <= max(p1lon, p2lon):
                        if p1lat != p2lat:
                            xinters = (latitude - p1lat) * (p2lon - p1lon) / (p2lat - p1lat) + p1lon
                        if p1lon == p2lon or longitude <= xinters:
                            inside = not inside
            p1lat, p1lon = p2lat, p2lon
        return inside


def find_nearest_boundary_point(latitude, longitude, polygon_coords):
    """
    Finds the closest point on the polygon boundary to the vehicle.
    Returns (boundary_lat, boundary_lng).
    """
    if not polygon_coords or len(polygon_coords) < 3:
        return (latitude, longitude)

    try:
        # Shapely coordinates: (lng, lat)
        shapely_poly = Polygon([(pt[1], pt[0]) for pt in polygon_coords])
        if not shapely_poly.is_valid:
            shapely_poly = shapely_poly.buffer(0)
        exterior = shapely_poly.exterior
        test_pt = Point(longitude, latitude)
        nearest_poly_pt, _ = nearest_points(exterior, test_pt)
        return (nearest_poly_pt.y, nearest_poly_pt.x) # (lat, lng)
    except Exception as e:
        logger.warning(f"Shapely nearest boundary calculation failed: {e}")
        # Fallback to closest polygon vertex
        closest_pt = min(polygon_coords, key=lambda pt: haversine_distance(latitude, longitude, pt[0], pt[1]))
        return (closest_pt[0], closest_pt[1])


def distance_to_zone_meters(latitude, longitude, polygon_coords):
    """Straight-line metres from a point to a zone (0 inside); None if the zone is invalid."""
    if not polygon_coords or len(polygon_coords) < 3:
        return None
    if is_point_inside_polygon(latitude, longitude, polygon_coords):
        return 0.0
    bound_lat, bound_lng = find_nearest_boundary_point(latitude, longitude, polygon_coords)
    return haversine_distance(latitude, longitude, bound_lat, bound_lng)


# OSRM circuit breaker: after a failure, skip OSRM for a short time so that a
# routing outage cannot make every GPS ping wait for network timeouts.
_osrm_lock = threading.Lock()
_osrm_disabled_until = 0.0
OSRM_RETRY_AFTER_SECONDS = 60
# Zones further than this (straight line) are not worth a routing query.
OSRM_MAX_STRAIGHT_LINE_METERS = 5000


def _osrm_available():
    with _osrm_lock:
        return time.monotonic() >= _osrm_disabled_until


def _osrm_mark_failed():
    global _osrm_disabled_until
    with _osrm_lock:
        _osrm_disabled_until = time.monotonic() + OSRM_RETRY_AFTER_SECONDS


def _road_estimate(from_lat, from_lng, to_lat, to_lng):
    straight_line = haversine_distance(from_lat, from_lng, to_lat, to_lng)
    road_estimate = round(straight_line * 1.28, 1)
    time_estimate = round(road_estimate / 9.72, 1) if road_estimate > 0 else 0.0
    return road_estimate, time_estimate, [[from_lat, from_lng], [to_lat, to_lng]], False


WALKING_SPEED_MPS = 1.4


def walking_estimate(from_lat, from_lng, to_lat, to_lng):
    """People on foot: straight-line distance and walking time (no road routing)."""
    distance = round(haversine_distance(from_lat, from_lng, to_lat, to_lng), 1)
    return distance, round(distance / WALKING_SPEED_MPS, 1), [[from_lat, from_lng], [to_lat, to_lng]], False


def query_osrm_road_distance(from_lat, from_lng, to_lat, to_lng):
    """
    Queries the OSRM Routing Engine for actual road-network driving distance (meters),
    estimated duration (seconds), and full route polyline geometry coordinates.
    Falls back gracefully to road-adjusted distance if OSRM is unreachable.
    """
    if (not _osrm_available()
            or haversine_distance(from_lat, from_lng, to_lat, to_lng) > OSRM_MAX_STRAIGHT_LINE_METERS):
        return _road_estimate(from_lat, from_lng, to_lat, to_lng)

    osrm_base = getattr(settings, 'OSRM_BASE_URL', 'https://router.project-osrm.org').rstrip('/')
    url = f"{osrm_base}/route/v1/driving/{from_lng},{from_lat};{to_lng},{to_lat}?overview=full&geometries=geojson"

    try:
        resp = requests.get(url, timeout=getattr(settings, 'OSRM_TIMEOUT_SECONDS', 2.5))
        if resp.status_code == 200:
            data = resp.json()
            if data.get('code') == 'Ok' and data.get('routes'):
                primary_route = data['routes'][0]
                distance = float(primary_route.get('distance', 0.0)) # in meters
                duration = float(primary_route.get('duration', 0.0)) # in seconds
                raw_coords = primary_route.get('geometry', {}).get('coordinates', [])
                # Convert [lng, lat] from GeoJSON to Leaflet [lat, lng] format
                geometry = [[pt[1], pt[0]] for pt in raw_coords]
                return distance, duration, geometry, True
            # OSRM answered but found no route: not an outage.
            return _road_estimate(from_lat, from_lng, to_lat, to_lng)
        _osrm_mark_failed()
    except Exception as e:
        _osrm_mark_failed()
        logger.info("OSRM unavailable (%s); using road-distance estimate for %ss.", e, OSRM_RETRY_AFTER_SECONDS)

    # Fallback: great-circle distance * 1.28 road winding factor
    return _road_estimate(from_lat, from_lng, to_lat, to_lng)


def process_vehicle_location(vehicle_id_or_number, latitude, longitude, speed=0.0, heading=0.0):
    """
    Core business logic following Fig. 5.1 Location-Update Processing Flow:
    1. Look up vehicle
    2. Check point-in-polygon against all active restricted zones
    3. If inside:
       - Log violation
       - Broadcast alert to Security Dashboard and Driver
    4. If not inside:
       - Query OSRM for road-network distance & ETA to nearest zone boundary
       - If within warning threshold (e.g. 500m):
         - Push in-app WARNING to driver
         - Broadcast warning to security
       - Else:
         - Continue normal monitoring
    5. Update vehicle record and return response payload
    """
    try:
        if isinstance(vehicle_id_or_number, int):
            vehicle = Vehicle.objects.get(id=vehicle_id_or_number)
        else:
            vehicle = Vehicle.objects.get(vehicle_number=vehicle_id_or_number)
    except Vehicle.DoesNotExist:
        # Create a default registered vehicle if not found
        vehicle = Vehicle.objects.create(
            vehicle_number=str(vehicle_id_or_number),
            driver_name=f"Driver of {vehicle_id_or_number}",
            vehicle_type='CAR',
            current_latitude=latitude,
            current_longitude=longitude
        )

    active_zones = list(RestrictedZone.objects.filter(is_active=True))
    role = vehicle.access_role
    rules_by_zone = load_rules_for_role(role)
    now = access_now()
    decisions = {zone.id: decide(vehicle, zone, rules_by_zone, now) for zone in active_zones}
    # Zones this subject may not be in right now (role not granted, or outside its hours)
    restricted_zones = [zone for zone in active_zones if not decisions[zone.id].allowed]
    is_person = vehicle.subject_type == 'PERSON'

    violated_zone = None
    authorized_zones = []
    # 1. Point-in-polygon check against every active zone
    for zone in active_zones:
        if is_point_inside_polygon(latitude, longitude, zone.coordinates):
            if decisions[zone.id].allowed:
                authorized_zones.append(zone)
            elif violated_zone is None:
                violated_zone = zone

    channel_layer = get_channel_layer()
    new_violation = None
    result_data = {
        'vehicle_id': vehicle.id,
        'vehicle_number': vehicle.vehicle_number,
        'driver_name': vehicle.driver_name,
        'subject_type': vehicle.subject_type,
        'access_role': role.name if role else None,
        'access_role_code': role.code if role else None,
        'authorized_zones': [z.name for z in authorized_zones],
        'latitude': latitude,
        'longitude': longitude,
        'speed': speed,
        'heading': heading,
        'timestamp': timezone.now().isoformat(),
        'status': 'NORMAL',
        'is_osrm_calculated': False,
        'zone_info': None,
        'alert_message': None,
    }

    if violated_zone:
        # VIOLATION DETECTED!
        vehicle.current_status = 'VIOLATION_INSIDE'
        vehicle.nearest_zone = violated_zone
        vehicle.distance_to_nearest_zone = 0.0
        vehicle.straight_distance_to_nearest_zone = 0.0
        vehicle.eta_to_nearest_zone = 0.0
        
        # One incident per stay: reuse the open (active or acknowledged) incident for this zone
        # instead of opening a new one on every GPS update.
        recent_violation = ViolationLog.objects.filter(
            vehicle=vehicle,
            zone=violated_zone,
            status__in=('ACTIVE', 'ACKNOWLEDGED'),
        ).order_by('-timestamp').first()

        decision = decisions[violated_zone.id]
        subject_label = 'Person' if is_person else 'Vehicle'
        if not recent_violation:
            new_violation = violation_record = ViolationLog.objects.create(
                vehicle=vehicle,
                zone=violated_zone,
                latitude=latitude,
                longitude=longitude,
                speed=speed,
                status='ACTIVE',
                access_role_name=role.name if role else '',
                access_reason=decision.reason[:255],
                security_notes=(f"{subject_label} {vehicle.driver_name} ({vehicle.vehicle_number}) entered "
                                f"{violated_zone.name} ({violated_zone.get_zone_type_display()}). {decision.reason}.")
            )
        else:
            violation_record = recent_violation
            violation_record.latitude = latitude
            violation_record.longitude = longitude
            violation_record.speed = speed
            violation_record.save()

        alert_msg = (f"CRITICAL: {subject_label} {vehicle.driver_name} ({vehicle.vehicle_number}) "
                     f"entered {violated_zone.name}. {decision.reason}.")
        result_data.update({
            'status': 'VIOLATION_INSIDE',
            'violation_id': violation_record.id,
            'zone_id': violated_zone.id,
            'zone_name': violated_zone.name,
            'zone_type': violated_zone.get_zone_type_display(),
            'severity': violated_zone.severity,
            'access_reason': decision.reason,
            'distance_to_boundary': 0.0,
            'eta_seconds': 0.0,
            'alert_message': alert_msg,
        })

    elif restricted_zones:
        # Subject is NOT inside any zone it is barred from.
        # Compute road-network distance to the nearest zone boundary using OSRM
        nearest_zone = None
        min_road_distance = float('inf')
        min_eta = None
        best_geometry = []
        is_osrm = False

        best_straight = None
        # Road distance is never shorter than the straight line, so zones are tried
        # nearest-first and skipped once they cannot beat the best result (fewer OSRM calls).
        candidates = []
        for zone in restricted_zones:
            bound_lat, bound_lng = find_nearest_boundary_point(latitude, longitude, zone.coordinates)
            straight = haversine_distance(latitude, longitude, bound_lat, bound_lng)
            candidates.append((straight, zone, bound_lat, bound_lng))
        candidates.sort(key=lambda c: c[0])

        for straight, zone, bound_lat, bound_lng in candidates:
            best_in_range = (nearest_zone is not None
                             and min_road_distance <= nearest_zone.warning_threshold_meters)
            if straight > min_road_distance and (best_in_range or straight > zone.warning_threshold_meters):
                continue
            if is_person:
                road_dist, eta, geom, from_osrm = walking_estimate(latitude, longitude, bound_lat, bound_lng)
            else:
                road_dist, eta, geom, from_osrm = query_osrm_road_distance(latitude, longitude, bound_lat, bound_lng)

            # Prefer zones inside their own warning distance, then the nearest one.
            in_range = road_dist <= zone.warning_threshold_meters
            if (in_range and not best_in_range) or (in_range == best_in_range and road_dist < min_road_distance):
                min_road_distance = road_dist
                min_eta = eta
                best_geometry = geom
                nearest_zone = zone
                is_osrm = from_osrm
                best_straight = round(straight, 1)

        vehicle.nearest_zone = nearest_zone
        vehicle.distance_to_nearest_zone = min_road_distance
        vehicle.straight_distance_to_nearest_zone = best_straight
        vehicle.eta_to_nearest_zone = min_eta
        result_data['straight_distance_meters'] = best_straight
        result_data['distance_method'] = 'walking' if is_person else ('road (OSRM)' if is_osrm else 'road estimate')

        # Proximity threshold check (default 500 meters or zone-specific threshold)
        threshold = nearest_zone.warning_threshold_meters if nearest_zone else 500.0

        if min_road_distance <= threshold:
            vehicle.current_status = 'APPROACHING_WARNING'
            near_decision = decisions[nearest_zone.id]
            alert_msg = (
                f"WARNING: Approaching {nearest_zone.name}! "
                f"Distance: {min_road_distance:.0f}m {'walking' if is_person else 'along road network'}. "
                f"ETA: {int(min_eta)}s. {near_decision.reason}."
            )
            # Log proximity warning
            ProximityWarningLog.objects.create(
                vehicle=vehicle,
                zone=nearest_zone,
                road_distance_meters=min_road_distance,
                eta_seconds=min_eta
            )
            result_data.update({
                'status': 'APPROACHING_WARNING',
                'zone_id': nearest_zone.id,
                'zone_name': nearest_zone.name,
                'zone_type': nearest_zone.get_zone_type_display(),
                'severity': nearest_zone.severity,
                'distance_to_boundary': min_road_distance,
                'eta_seconds': min_eta,
                'threshold_meters': threshold,
                'access_reason': near_decision.reason,
                'is_osrm_calculated': is_osrm,
                'route_geometry': best_geometry,
                'alert_message': alert_msg,
            })
        else:
            vehicle.current_status = 'NORMAL'
            result_data.update({
                'status': 'NORMAL',
                'zone_id': nearest_zone.id if nearest_zone else None,
                'zone_name': nearest_zone.name if nearest_zone else None,
                'distance_to_boundary': min_road_distance,
                'eta_seconds': min_eta,
                'is_osrm_calculated': is_osrm,
                'route_geometry': best_geometry,
                'alert_message': None,
            })
    else:
        # No zone is closed to this subject right now
        vehicle.current_status = 'NORMAL'
        vehicle.nearest_zone = None
        vehicle.distance_to_nearest_zone = None
        vehicle.straight_distance_to_nearest_zone = None
        vehicle.eta_to_nearest_zone = None
        result_data['status'] = 'NORMAL'

    # Save vehicle telemetry & updated coordinates
    vehicle.current_latitude = latitude
    vehicle.current_longitude = longitude
    vehicle.current_speed = speed
    vehicle.current_heading = heading
    vehicle.save()

    VehicleTelemetry.objects.create(
        vehicle=vehicle,
        latitude=latitude,
        longitude=longitude,
        speed=speed,
        heading=heading,
        status=vehicle.current_status,
        road_distance_to_zone=vehicle.distance_to_nearest_zone
    )

    # Broadcast via WebSockets
    if channel_layer:
        # 1. Broadcast to Security Dashboard
        async_to_sync(channel_layer.group_send)(
            "security_room",
            {
                "type": "vehicle_update",
                "payload": result_data
            }
        )
        # 2. Broadcast to specific Driver app channel
        from .consumers import driver_group_name
        driver_group = driver_group_name(vehicle.vehicle_number)
        async_to_sync(channel_layer.group_send)(
            driver_group,
            {
                "type": "driver_alert",
                "payload": result_data
            }
        )

    # 3. Warn bystanders around the zone (web/push by default; see settings).
    if new_violation is not None:
        try:
            from .alerts.service import auto_broadcast_for_violation
            broadcast = auto_broadcast_for_violation(new_violation)
            if broadcast is not None:
                result_data['bystander_broadcast_id'] = broadcast.id
        except Exception:
            logger.exception("Automatic bystander broadcast failed")

    return result_data
