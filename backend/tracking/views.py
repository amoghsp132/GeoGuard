import math
import re

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .auth import (
    IsAdminRole,
    IsAnyRole,
    IsStaffRole,
    StaffWriteAuthenticatedRead,
    clear_login_failures,
    client_ip,
    ensure_profile,
    error_response,
    get_role,
    is_loopback_request,
    issue_token,
    lockout_remaining_seconds,
    record_login_failure,
    revoke_user_tokens,
    serialize_user,
)
from .models import (
    RestrictedZone,
    Vehicle,
    ViolationLog,
    UserProfile,
    UserLoginAudit,
    UserLockoutTracker,
)
from .serializers import (
    RestrictedZoneSerializer,
    VehicleSerializer,
    ViolationLogSerializer,
)
from .services import process_vehicle_location

USERNAME_RE = re.compile(r'^[A-Za-z0-9_.@+-]{3,150}$')
VEHICLE_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 \-]{2,29}$')
PHONE_RE = re.compile(r'^\+?[0-9\s().-]+$')


def _parse_float(value, name, low, high):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{name} must be a number.')
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f'{name} must be between {low} and {high}.')
    return number


def _validate_phone(phone):
    digits = re.sub(r'\D', '', phone or '')
    return bool(phone) and bool(PHONE_RE.fullmatch(phone)) and 7 <= len(digits) <= 15


# ---------------------------------------------------------------------------
# Zones, vehicles, telemetry, violations
# ---------------------------------------------------------------------------

class RestrictedZoneViewSet(viewsets.ModelViewSet):
    queryset = RestrictedZone.objects.all()
    serializer_class = RestrictedZoneSerializer
    permission_classes = [StaffWriteAuthenticatedRead]


class VehicleViewSet(viewsets.ModelViewSet):
    serializer_class = VehicleSerializer

    def get_permissions(self):
        if self.request.method in ('GET', 'HEAD', 'OPTIONS'):
            return [IsAnyRole()]
        return [IsStaffRole()]

    def get_queryset(self):
        queryset = Vehicle.objects.select_related('nearest_zone')
        if get_role(self.request.user) == 'DRIVER':
            # Drivers only see their own vehicle.
            assigned = ensure_profile(self.request.user).assigned_vehicle_number
            queryset = queryset.filter(vehicle_number=assigned) if assigned else queryset.none()
        status_filter = self.request.query_params.get('status')
        if status_filter:
            queryset = queryset.filter(current_status=status_filter)
        return queryset


class VehicleLocationUpdateAPIView(APIView):
    """
    GPS ping from a driver's phone (or the route simulator):
    {"vehicle_number": "KA-25-EA-1024", "latitude": 15.4418, "longitude": 75.0062,
     "speed": 42.5, "heading": 85.0}

    Drivers may only report their assigned vehicle. Security/admin accounts
    may report any vehicle (used by the route simulator).
    """
    permission_classes = [IsAnyRole]

    def post(self, request, *args, **kwargs):
        vehicle_number = str(request.data.get('vehicle_number') or '').strip().upper()
        latitude = request.data.get('latitude')
        longitude = request.data.get('longitude')

        if not vehicle_number or latitude is None or longitude is None:
            return error_response('vehicle_number, latitude, and longitude are required.')
        if not VEHICLE_RE.match(vehicle_number):
            return error_response('vehicle_number may contain letters, digits, spaces and hyphens (3-30).')

        try:
            latitude = _parse_float(latitude, 'latitude', -90, 90)
            longitude = _parse_float(longitude, 'longitude', -180, 180)
            speed = _parse_float(request.data.get('speed', 0.0) or 0.0, 'speed', 0, 400)
            heading = _parse_float(request.data.get('heading', 0.0) or 0.0, 'heading', -360, 720) % 360
        except ValueError as exc:
            return error_response(str(exc))

        if get_role(request.user) == 'DRIVER':
            assigned = ensure_profile(request.user).assigned_vehicle_number.strip().upper()
            if vehicle_number != assigned:
                return error_response('Drivers can only report the location of their assigned vehicle.',
                                      status.HTTP_403_FORBIDDEN)
        # Staff may report any vehicle; unknown vehicles are registered on first ping (simulator).

        result = process_vehicle_location(
            vehicle_id_or_number=vehicle_number,
            latitude=latitude,
            longitude=longitude,
            speed=speed,
            heading=heading
        )
        return Response(result, status=status.HTTP_200_OK)


class ViolationLogViewSet(mixins.ListModelMixin,
                          mixins.RetrieveModelMixin,
                          mixins.UpdateModelMixin,
                          viewsets.GenericViewSet):
    """Violations are created by the tracking engine; staff can only update status/notes."""
    serializer_class = ViolationLogSerializer
    permission_classes = [IsStaffRole]

    def get_queryset(self):
        qs = ViolationLog.objects.select_related('vehicle', 'zone').order_by('-timestamp')
        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)
        vehicle_param = self.request.query_params.get('vehicle_number')
        if vehicle_param:
            qs = qs.filter(vehicle__vehicle_number__icontains=vehicle_param)
        try:
            limit = min(max(int(self.request.query_params.get('limit', 500)), 1), 5000)
        except ValueError:
            limit = 500
        return qs[:limit] if self.action == 'list' else qs


class DashboardStatsAPIView(APIView):
    """Overview metrics for the Security Command Center."""
    permission_classes = [IsStaffRole]

    def get(self, request):
        recent_violations = ViolationLog.objects.select_related('vehicle', 'zone')[:10]
        return Response({
            'total_vehicles': Vehicle.objects.count(),
            'active_violations': ViolationLog.objects.filter(status='ACTIVE').count(),
            'approaching_warnings': Vehicle.objects.filter(current_status='APPROACHING_WARNING').count(),
            'active_zones': RestrictedZone.objects.filter(is_active=True).count(),
            'recent_violations': ViolationLogSerializer(recent_violations, many=True).data,
            'system_time': timezone.now().isoformat()
        })


class PresetRoutesAPIView(APIView):
    """
    Returns realistic pre-mapped GPS trajectories in the Dharwad region
    for instant simulation demonstrations of approaching warning and zone violations.
    """
    permission_classes = [IsAnyRole]

    def get(self, request):
        routes = [
            {
                'id': 'campus_cantonment_breach',
                'name': 'Route 1: Dhavalagiri Road Approach to Cantonment Zone (Violation Test)',
                'description': 'Starts 1.2km away on PB Road, approaches within 500m (triggers warning), then enters restricted zone (triggers violation).',
                'vehicle_number': 'KA-25-EA-1024',
                'driver_name': 'Demo Driver 1',
                'vehicle_type': 'CAR',
                'waypoints': [
                    {'lat': 15.4485, 'lng': 75.0020, 'speed': 45.0, 'heading': 135.0},
                    {'lat': 15.4468, 'lng': 75.0042, 'speed': 42.0, 'heading': 130.0},
                    {'lat': 15.4450, 'lng': 75.0065, 'speed': 38.0, 'heading': 125.0}, # Approaching 500m warning zone
                    {'lat': 15.4435, 'lng': 75.0080, 'speed': 35.0, 'heading': 120.0}, # Warning threshold crossed
                    {'lat': 15.4422, 'lng': 75.0092, 'speed': 30.0, 'heading': 115.0}, # Imminent breach warning
                    {'lat': 15.4408, 'lng': 75.0105, 'speed': 28.0, 'heading': 110.0}, # Crosses perimeter
                    {'lat': 15.4398, 'lng': 75.0118, 'speed': 25.0, 'heading': 110.0}, # Inside restricted polygon (Violation!)
                    {'lat': 15.4385, 'lng': 75.0125, 'speed': 20.0, 'heading': 105.0}, # Deep inside zone
                ]
            },
            {
                'id': 'campus_boundary_breach',
                'name': 'Route 2: Campus Boundary Breach Demo',
                'description': 'Approaches the mapped campus perimeter, triggers a warning, then enters the restricted campus geofence.',
                'vehicle_number': 'KA-25-MB-4412',
                'driver_name': 'Demo Driver 2',
                'vehicle_type': 'TRUCK',
                'waypoints': [
                    {'lat': 15.4360, 'lng': 75.0100, 'speed': 40.0, 'heading': 150.0},
                    {'lat': 15.4335, 'lng': 75.0110, 'speed': 35.0, 'heading': 155.0},
                    {'lat': 15.4310, 'lng': 75.0125, 'speed': 30.0, 'heading': 155.0},
                    {'lat': 15.4290, 'lng': 75.0140, 'speed': 25.0, 'heading': 155.0},
                    {'lat': 15.4270, 'lng': 75.0150, 'speed': 20.0, 'heading': 160.0},
                ]
            },
            {
                'id': 'safe_outer_bypass',
                'name': 'Route 3: Dharwad Outer Bypass (Safe Route - No Violation)',
                'description': 'Travels along outer highway safely outside all restricted zones. Proves zero false-positives.',
                'vehicle_number': 'KA-25-Z-9009',
                'driver_name': 'Demo Driver 3',
                'vehicle_type': 'BUS',
                'waypoints': [
                    {'lat': 15.4600, 'lng': 74.9950, 'speed': 60.0, 'heading': 210.0},
                    {'lat': 15.4540, 'lng': 74.9910, 'speed': 62.0, 'heading': 212.0},
                    {'lat': 15.4480, 'lng': 74.9870, 'speed': 65.0, 'heading': 215.0},
                    {'lat': 15.4420, 'lng': 74.9830, 'speed': 60.0, 'heading': 218.0},
                ]
            }
        ]
        from .access_demo import walking_routes
        return Response(routes + walking_routes())


class SeedDemoDataAPIView(APIView):
    """Development helper: demo zones, vehicles and the test accounts in cred.txt.

    Disabled unless GEOGUARD_ENABLE_DEMO_SEED is on (the default only in
    development). Allowed from the server computer itself (the Windows
    launcher) or for a signed-in administrator.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        if not settings.GEOGUARD['ENABLE_DEMO_SEED']:
            return error_response('Demo data is disabled on this server.', status.HTTP_404_NOT_FOUND)
        if not (is_loopback_request(request) or get_role(request.user) == 'ADMIN'):
            return error_response('Demo data can only be loaded from the server computer or by an administrator.',
                                  status.HTTP_403_FORBIDDEN)
        # 1. Cantonment Adjacent Zone (Dharwad)
        zone1, _ = RestrictedZone.objects.update_or_create(
            name="Dharwad Cantonment Security Zone",
            defaults={
                'description': 'High-security perimeter adjacent to military depot & radar installations. Strict vehicle prohibition without security clearance.',
                'zone_type': 'CANTONMENT',
                'severity': 'CRITICAL',
                'warning_threshold_meters': 500.0,
                'is_active': True,
                'color': '#ef4444',
                # Polygon coordinates around 15.4400, 75.0110 in Dharwad
                'coordinates': [
                    [15.4430, 75.0085],
                    [15.4430, 75.0145],
                    [15.4370, 75.0145],
                    [15.4370, 75.0085],
                    [15.4430, 75.0085]
                ]
            }
        )

        # 2. Campus Restricted Zone
        campus_zone_defaults = {
            'description': 'Restricted-area geofence following the SDM College of Engineering and Technology campus boundary mapped from OpenStreetMap.',
            'zone_type': 'CAMPUS_RESTRICTED',
            'severity': 'HIGH',
            'warning_threshold_meters': 400.0,
            'is_active': True,
            'color': '#f97316',
            # Campus outline from OpenStreetMap; stored as [latitude, longitude].
            'coordinates': [
                [15.4311411, 75.0122669],
                [15.4309472, 75.0123040],
                [15.4303640, 75.0127714],
                [15.4294168, 75.0134151],
                [15.4273797, 75.0141976],
                [15.4268949, 75.0141991],
                [15.4263716, 75.0141587],
                [15.4261208, 75.0143012],
                [15.4259164, 75.0143631],
                [15.4259373, 75.0145117],
                [15.4261461, 75.0151724],
                [15.4261632, 75.0155108],
                [15.4266764, 75.0156597],
                [15.4271422, 75.0159209],
                [15.4278694, 75.0161173],
                [15.4293170, 75.0164907],
                [15.4297153, 75.0166547],
                [15.4304989, 75.0169181],
                [15.4309726, 75.0156047],
                [15.4314469, 75.0146484],
                [15.4320167, 75.0136859],
                [15.4320346, 75.0132356],
                [15.4316990, 75.0126955],
                [15.4314424, 75.0125563],
                [15.4311411, 75.0122669]
            ]
        }
        zone2 = RestrictedZone.objects.filter(zone_type='CAMPUS_RESTRICTED').first()
        if zone2:
            zone2.name = "Campus Restricted Area"
            for field, value in campus_zone_defaults.items():
                setattr(zone2, field, value)
            zone2.save()
        else:
            zone2 = RestrictedZone.objects.create(
                name="Campus Restricted Area",
                **campus_zone_defaults
            )

        # 3. Dharwad Disaster Relief Emergency Corridor
        zone3, _ = RestrictedZone.objects.update_or_create(
            name="VIP Emergency Corridor",
            defaults={
                'description': 'Temporary restricted lane reserved exclusively for emergency convoy movement.',
                'zone_type': 'VIP_CORRIDOR',
                'severity': 'MEDIUM',
                'warning_threshold_meters': 350.0,
                'is_active': True,
                'color': '#eab308',
                'coordinates': [
                    [15.4580, 75.0220],
                    [15.4580, 75.0280],
                    [15.4530, 75.0280],
                    [15.4530, 75.0220],
                    [15.4580, 75.0220]
                ]
            }
        )

        # Sample Vehicles
        v1, _ = Vehicle.objects.update_or_create(
            vehicle_number="KA-25-EA-1024",
            defaults={
                'driver_name': 'Demo Driver 1',
                'driver_phone': '',
                'vehicle_type': 'CAR',
                'current_latitude': 15.4485,
                'current_longitude': 75.0020,
                'current_speed': 45.0,
                'current_heading': 135.0,
                'current_status': 'NORMAL',
                'distance_to_nearest_zone': None,
                'eta_to_nearest_zone': None,
                'nearest_zone': None,
                'is_active_tracking': True
            }
        )

        v2, _ = Vehicle.objects.update_or_create(
            vehicle_number="KA-25-MB-4412",
            defaults={
                'driver_name': 'Demo Driver 2',
                'driver_phone': '',
                'vehicle_type': 'TRUCK',
                'current_latitude': 15.4550,
                'current_longitude': 75.0150,
                'current_speed': 35.0,
                'current_heading': 180.0,
                'current_status': 'NORMAL',
                'distance_to_nearest_zone': None,
                'eta_to_nearest_zone': None,
                'nearest_zone': None,
                'is_active_tracking': True
            }
        )

        v3, _ = Vehicle.objects.update_or_create(
            vehicle_number="KA-25-Z-9009",
            defaults={
                'driver_name': 'Demo Driver 3',
                'driver_phone': '',
                'vehicle_type': 'BUS',
                'current_latitude': 15.4600,
                'current_longitude': 74.9950,
                'current_speed': 60.0,
                'current_heading': 210.0,
                'current_status': 'NORMAL',
                'distance_to_nearest_zone': None,
                'eta_to_nearest_zone': None,
                'nearest_zone': None,
                'is_active_tracking': True
            }
        )

        v4, _ = Vehicle.objects.update_or_create(
            vehicle_number="KA-25-X-7762",
            defaults={
                'driver_name': 'Demo Driver 4',
                'driver_phone': '',
                'vehicle_type': 'SECURITY_PATROL',
                'current_latitude': 15.4435,
                'current_longitude': 75.0080,
                'current_speed': 25.0,
                'current_heading': 90.0,
                'current_status': 'NORMAL',
                'distance_to_nearest_zone': None,
                'eta_to_nearest_zone': None,
                'nearest_zone': None,
                'is_active_tracking': True
            }
        )

        # Demo Users for Role-Based Access Control
        # 1. Admin
        admin_user, _ = User.objects.get_or_create(
            username="admin",
            defaults={'email': 'admin@example.com', 'first_name': 'System', 'last_name': 'Administrator'}
        )
        admin_user.email = 'admin@example.com'
        admin_user.first_name = 'System'
        admin_user.last_name = 'Administrator'
        admin_user.set_password("admin123")
        admin_user.is_staff = True
        admin_user.is_superuser = True
        admin_user.is_active = True
        admin_user.save()
        UserProfile.objects.update_or_create(
            user=admin_user,
            defaults={'role': 'ADMIN', 'phone': ''}
        )

        # 2. Security Personnel
        sec_user, _ = User.objects.get_or_create(
            username="security",
            defaults={'email': 'security@example.com', 'first_name': 'Security', 'last_name': 'Officer'}
        )
        sec_user.email = 'security@example.com'
        sec_user.first_name = 'Security'
        sec_user.last_name = 'Officer'
        sec_user.set_password("security123")
        sec_user.is_active = True
        sec_user.save()
        UserProfile.objects.update_or_create(
            user=sec_user,
            defaults={'role': 'SECURITY', 'phone': ''}
        )

        # 3. Vehicle Driver
        driver_user, _ = User.objects.get_or_create(
            username="driver",
            defaults={'email': 'driver@example.com', 'first_name': 'Demo', 'last_name': 'Driver'}
        )
        driver_user.email = 'driver@example.com'
        driver_user.first_name = 'Demo'
        driver_user.last_name = 'Driver'
        driver_user.set_password("driver123")
        driver_user.is_active = True
        driver_user.save()
        UserProfile.objects.update_or_create(
            user=driver_user,
            defaults={'role': 'DRIVER', 'phone': '', 'assigned_vehicle_number': 'KA-25-EA-1024'}
        )

        for username in ('admin', 'security', 'driver'):
            clear_login_failures(username)

        # Campus role-based access demo (sub-zones, people, rules)
        from .access_demo import seed_access_demo
        seed_access_demo()

        return Response({
            "message": "Demo restricted zones, vehicles, and role accounts initialized successfully!",
            "zones_count": RestrictedZone.objects.count(),
            "vehicles_count": Vehicle.objects.count(),
            "accounts": ["admin", "security", "driver"],
            "credentials_file": "cred.txt"
        })


class RegisterAPIView(APIView):
    """Self-service sign-up.

    Drivers are active immediately. Security and admin sign-ups are created
    inactive and must be approved by an administrator (Admin Panel -> Users).
    """
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'register'

    def post(self, request):
        if not settings.GEOGUARD['PUBLIC_SIGNUP']:
            return error_response('Self-service sign-up is disabled. Ask an administrator for an account.',
                                  status.HTTP_403_FORBIDDEN)

        username = str(request.data.get('username') or '').strip()
        password = str(request.data.get('password') or '')
        email = str(request.data.get('email') or '').strip()
        full_name = ' '.join(str(request.data.get('full_name') or '').split())[:150]
        role = str(request.data.get('role') or 'DRIVER').upper()
        phone = str(request.data.get('phone') or '').strip()
        vehicle_number = str(request.data.get('vehicle_number') or '').strip().upper()
        sms_opt_in = bool(request.data.get('sms_alerts_opt_in', False))
        reg_latitude = request.data.get('latitude')
        reg_longitude = request.data.get('longitude')

        if not username or not password:
            return error_response('Username and password are required.')
        if not USERNAME_RE.match(username):
            return error_response('Username must be 3-150 characters: letters, digits and . @ + - _ only.')
        if role not in ('ADMIN', 'SECURITY', 'DRIVER'):
            return error_response('Role must be DRIVER, SECURITY or ADMIN.')
        if email:
            try:
                validate_email(email)
            except DjangoValidationError:
                return error_response('Enter a valid email address.')
        if not _validate_phone(phone):
            return error_response('A valid phone number containing 7 to 15 digits is required.')
        if role == 'DRIVER' and vehicle_number and not VEHICLE_RE.match(vehicle_number):
            return error_response('Vehicle number may contain letters, digits, spaces and hyphens (3-30).')

        latitude = longitude = None
        if reg_latitude is not None or reg_longitude is not None:
            try:
                latitude = _parse_float(reg_latitude, 'latitude', -90, 90)
                longitude = _parse_float(reg_longitude, 'longitude', -180, 180)
            except ValueError:
                return error_response('Valid latitude and longitude must be provided together, within range.')

        if User.objects.filter(username__iexact=username).exists():
            return error_response('Username already exists.')

        first_name, _, last_name = full_name.partition(' ')
        candidate = User(username=username, email=email, first_name=first_name[:150], last_name=last_name[:150])
        try:
            validate_password(password, user=candidate)
        except DjangoValidationError as exc:
            return error_response(' '.join(exc.messages))

        needs_approval = role in ('ADMIN', 'SECURITY')
        with transaction.atomic():
            user = User.objects.create_user(
                username=username, email=email, password=password,
                first_name=first_name[:150], last_name=last_name[:150],
                is_active=not needs_approval,
            )
            profile = UserProfile.objects.create(
                user=user,
                role=role,
                phone=phone,
                assigned_vehicle_number=vehicle_number if role == 'DRIVER' else '',
                sms_alerts_opt_in=sms_opt_in,
                sms_opt_in_changed_at=timezone.now() if sms_opt_in else None,
            )
            if latitude is not None and longitude is not None:
                profile.last_known_latitude = latitude
                profile.last_known_longitude = longitude
                profile.location_updated_at = timezone.now()
                profile.save(update_fields=['last_known_latitude', 'last_known_longitude', 'location_updated_at'])

            if role == 'DRIVER' and vehicle_number:
                Vehicle.objects.get_or_create(
                    vehicle_number=vehicle_number,
                    defaults={'driver_name': full_name or username, 'driver_phone': phone, 'vehicle_type': 'CAR'}
                )

        if needs_approval:
            return Response({
                'message': 'Account created. An administrator must approve security/admin accounts '
                           'before you can sign in.',
                'pending_approval': True,
                'user': serialize_user(user),
            }, status=status.HTTP_201_CREATED)

        token, expires_at = issue_token(user, request)
        return Response({
            'message': 'Account created successfully',
            'pending_approval': False,
            'token': token,
            'expires_at': expires_at.isoformat(),
            'user': serialize_user(user),
        }, status=status.HTTP_201_CREATED)


class LoginAPIView(APIView):
    """Authenticate, enforce lockout, write the login audit trail and issue a token."""
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def _audit(self, request, username, ok, reason=None):
        UserLoginAudit.objects.create(
            username=username[:255],
            platform=str(request.data.get('platform', 'web'))[:50],
            device_id=str(request.data.get('deviceId', 'browser'))[:255],
            ip_address=client_ip(request),
            status='SUCCESS' if ok else 'FAILED',
            failure_reason=reason,
        )

    def post(self, request):
        username = str(request.data.get('username') or '').strip()
        password = str(request.data.get('password') or '')

        if not username or not password:
            return error_response('Username and password are required.')

        remaining = lockout_remaining_seconds(username)
        if remaining:
            self._audit(request, username, False, 'LOCKED_OUT')
            minutes = max(1, round(remaining / 60))
            return error_response(f'Too many failed attempts. Try again in about {minutes} minute(s).',
                                  status.HTTP_429_TOO_MANY_REQUESTS, retry_after_seconds=remaining)

        user = authenticate(request, username=username, password=password)
        if user is None:
            existing = User.objects.filter(username__iexact=username).first()
            if existing is not None and not existing.is_active and existing.check_password(password):
                self._audit(request, username, False, 'ACCOUNT_INACTIVE')
                return error_response('This account is waiting for administrator approval or has been disabled.',
                                      status.HTTP_403_FORBIDDEN)
            locked_until = record_login_failure(username)
            self._audit(request, username, False, 'INVALID_CREDENTIALS')
            if locked_until:
                return error_response('Too many failed attempts. The account is temporarily locked.',
                                      status.HTTP_429_TOO_MANY_REQUESTS)
            return error_response('Invalid username or password.', status.HTTP_401_UNAUTHORIZED)

        clear_login_failures(username)
        self._audit(request, user.username, True)
        profile = ensure_profile(user)

        login_lat = request.data.get('latitude')
        login_lng = request.data.get('longitude')
        if login_lat is not None and login_lng is not None:
            try:
                profile.last_known_latitude = _parse_float(login_lat, 'latitude', -90, 90)
                profile.last_known_longitude = _parse_float(login_lng, 'longitude', -180, 180)
                profile.location_updated_at = timezone.now()
                profile.save(update_fields=['last_known_latitude', 'last_known_longitude', 'location_updated_at'])
            except ValueError:
                pass

        User.objects.filter(pk=user.pk).update(last_login=timezone.now())
        token, expires_at = issue_token(user, request)
        return Response({
            'status': 'success',
            'message': 'Login successful',
            'token': token,
            'expires_at': expires_at.isoformat(),
            'user': {**serialize_user(user), 'redirectUrl': '/dashboard'},
        })


class LogoutAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = request.auth
        if token is not None:
            token.delete()
        return Response({'message': 'Signed out.'})


class MeAPIView(APIView):
    """Current user; PATCH updates own phone / SMS consent / password."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'user': serialize_user(request.user)})

    def patch(self, request):
        user = request.user
        profile = ensure_profile(user)
        fields = []
        if 'phone' in request.data:
            phone = str(request.data.get('phone') or '').strip()
            if not _validate_phone(phone):
                return error_response('A valid phone number containing 7 to 15 digits is required.')
            profile.phone = phone
            fields.append('phone')
        if 'sms_alerts_opt_in' in request.data:
            profile.sms_alerts_opt_in = bool(request.data.get('sms_alerts_opt_in'))
            profile.sms_opt_in_changed_at = timezone.now()
            fields += ['sms_alerts_opt_in', 'sms_opt_in_changed_at']
        if 'new_password' in request.data:
            current = str(request.data.get('current_password') or '')
            new_password = str(request.data.get('new_password') or '')
            if not user.check_password(current):
                return error_response('Current password is incorrect.')
            try:
                validate_password(new_password, user=user)
            except DjangoValidationError as exc:
                return error_response(' '.join(exc.messages))
            user.set_password(new_password)
            user.save(update_fields=['password'])
            # Sign out other sessions, keep this one.
            user.api_tokens.exclude(pk=getattr(request.auth, 'pk', None)).delete()
        if fields:
            profile.save(update_fields=fields)
        return Response({'user': serialize_user(user), 'message': 'Saved.'})


class UpdateLocationAPIView(APIView):
    """Store the signed-in user's browser geolocation (used for nearby SMS alerts)."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            latitude = _parse_float(request.data.get('latitude'), 'latitude', -90, 90)
            longitude = _parse_float(request.data.get('longitude'), 'longitude', -180, 180)
        except ValueError as exc:
            return error_response(str(exc))
        profile = ensure_profile(request.user)
        profile.last_known_latitude = latitude
        profile.last_known_longitude = longitude
        profile.location_updated_at = timezone.now()
        profile.save(update_fields=['last_known_latitude', 'last_known_longitude', 'location_updated_at'])
        return Response({'status': 'success', 'message': 'Location updated',
                         'latitude': latitude, 'longitude': longitude})


class PushSubscriptionAPIView(APIView):
    """Store a Web Push subscription for the signed-in user."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        subscription = request.data.get('subscription')
        if not isinstance(subscription, dict) or not subscription.get('endpoint'):
            return error_response('A Web Push subscription object is required.')
        profile = ensure_profile(request.user)
        profile.push_subscription = subscription
        profile.save(update_fields=['push_subscription'])
        return Response({'status': 'success', 'message': 'Push subscription saved'})


class NotifyNearbyDriversAPIView(APIView):
    """Warn people around one zone (web + push + SMS to opted-in users nearby)."""
    permission_classes = [IsStaffRole]

    def post(self, request):
        from .alerts.service import BroadcastError, start_broadcast

        try:
            zone = RestrictedZone.objects.get(id=int(request.data.get('zone_id')))
        except (TypeError, ValueError, RestrictedZone.DoesNotExist):
            return error_response('Zone not found.', status.HTTP_404_NOT_FOUND)
        try:
            broadcast = start_broadcast(zone=zone, channels=['web', 'push', 'sms'], created_by=request.user,
                                        sms_audience='NEARBY',
                                        sms_radius_meters=int(max(zone.warning_threshold_meters * 3, 500)))
        except BroadcastError as exc:
            return error_response(str(exc))
        sms = broadcast.results.get('sms', {})
        return Response({
            'status': 'success',
            'message': f'Alert broadcast started for {zone.name}.',
            'broadcast_id': broadcast.id,
            'notified_count': sms.get('queued', 0),
        })


# ---------------------------------------------------------------------------
# Administration
# ---------------------------------------------------------------------------

def _active_admin_count(exclude_user=None):
    qs = UserProfile.objects.filter(role='ADMIN', user__is_active=True)
    if exclude_user is not None:
        qs = qs.exclude(user=exclude_user)
    return qs.count()


def _admin_user_row(user):
    profile = getattr(user, 'profile', None)
    return {
        'id': user.id,
        'username': user.username,
        'email': user.email,
        'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
        'is_active': user.is_active,
        'is_staff': user.is_staff,
        'date_joined': user.date_joined.isoformat(),
        'last_login': user.last_login.isoformat() if user.last_login else None,
        'role': profile.role if profile else 'DRIVER',
        'phone': profile.phone if profile else '',
        'assigned_vehicle_number': profile.assigned_vehicle_number if profile else '',
        'sms_alerts_opt_in': profile.sms_alerts_opt_in if profile else False,
    }


class AdminUsersAPIView(APIView):
    """Admin: list users, or create an account (e.g. security staff)."""
    permission_classes = [IsAdminRole]

    def get(self, request):
        users = User.objects.all().select_related('profile').order_by('-date_joined')
        data = [_admin_user_row(user) for user in users]
        return Response({'users': data, 'results': data, 'total': len(data)})

    def post(self, request):
        username = str(request.data.get('username') or '').strip()
        password = str(request.data.get('password') or '')
        role = str(request.data.get('role') or 'SECURITY').upper()
        phone = str(request.data.get('phone') or '').strip()
        full_name = ' '.join(str(request.data.get('full_name') or '').split())[:150]
        email = str(request.data.get('email') or '').strip()
        vehicle_number = str(request.data.get('assigned_vehicle_number') or '').strip().upper()

        if not USERNAME_RE.match(username):
            return error_response('Username must be 3-150 characters: letters, digits and . @ + - _ only.')
        if role not in ('ADMIN', 'SECURITY', 'DRIVER'):
            return error_response('Role must be DRIVER, SECURITY or ADMIN.')
        if User.objects.filter(username__iexact=username).exists():
            return error_response('Username already exists.')
        if phone and not _validate_phone(phone):
            return error_response('Phone must contain 7 to 15 digits.')
        if email:
            try:
                validate_email(email)
            except DjangoValidationError:
                return error_response('Enter a valid email address.')
        first_name, _, last_name = full_name.partition(' ')
        candidate = User(username=username, email=email, first_name=first_name, last_name=last_name)
        try:
            validate_password(password, user=candidate)
        except DjangoValidationError as exc:
            return error_response(' '.join(exc.messages))
        with transaction.atomic():
            user = User.objects.create_user(username=username, password=password, email=email,
                                            first_name=first_name[:150], last_name=last_name[:150],
                                            is_staff=(role == 'ADMIN'), is_superuser=(role == 'ADMIN'))
            UserProfile.objects.create(user=user, role=role, phone=phone,
                                       assigned_vehicle_number=vehicle_number if role == 'DRIVER' else '')
        return Response({'user': _admin_user_row(user), 'message': f'User {username} created.'},
                        status=status.HTTP_201_CREATED)


class AdminUserDetailAPIView(APIView):
    """Admin: update role / active flag / password, or delete a user."""
    permission_classes = [IsAdminRole]

    def patch(self, request, user_id):
        try:
            user = User.objects.select_related('profile').get(id=user_id)
        except User.DoesNotExist:
            return error_response('User not found', status.HTTP_404_NOT_FOUND)
        profile = ensure_profile(user)
        is_self = user.pk == request.user.pk

        new_role = request.data.get('role')
        if new_role is not None:
            new_role = str(new_role).upper()
            if new_role not in ('ADMIN', 'SECURITY', 'DRIVER'):
                return error_response('Role must be DRIVER, SECURITY or ADMIN.')
            if profile.role == 'ADMIN' and new_role != 'ADMIN':
                if is_self:
                    return error_response('You cannot remove your own administrator role.')
                if user.is_active and _active_admin_count(exclude_user=user) == 0:
                    return error_response('At least one active administrator must remain.')
            profile.role = new_role
            profile.save(update_fields=['role'])
            user.is_staff = user.is_superuser = (new_role == 'ADMIN')

        if 'is_active' in request.data:
            active = bool(request.data.get('is_active'))
            if not active:
                if is_self:
                    return error_response('You cannot deactivate your own account.')
                if profile.role == 'ADMIN' and _active_admin_count(exclude_user=user) == 0:
                    return error_response('At least one active administrator must remain.')
                revoke_user_tokens(user)
            user.is_active = active

        if 'assigned_vehicle_number' in request.data:
            vehicle_number = str(request.data.get('assigned_vehicle_number') or '').strip().upper()
            if vehicle_number and not VEHICLE_RE.match(vehicle_number):
                return error_response('Vehicle number may contain letters, digits, spaces and hyphens (3-30).')
            profile.assigned_vehicle_number = vehicle_number
            profile.save(update_fields=['assigned_vehicle_number'])

        if request.data.get('password'):
            password = str(request.data.get('password'))
            try:
                validate_password(password, user=user)
            except DjangoValidationError as exc:
                return error_response(' '.join(exc.messages))
            user.set_password(password)
            revoke_user_tokens(user)
            UserLockoutTracker.objects.filter(username=user.username.lower()).delete()

        # Django admin-site access follows the GeoGuard role.
        user.is_staff = user.is_superuser = (profile.role == 'ADMIN')
        user.save()
        return Response({**_admin_user_row(user), 'message': 'User updated successfully'})

    def delete(self, request, user_id):
        try:
            user = User.objects.select_related('profile').get(id=user_id)
        except User.DoesNotExist:
            return error_response('User not found', status.HTTP_404_NOT_FOUND)
        if user.pk == request.user.pk:
            return error_response('You cannot delete your own account.')
        if get_role(user) == 'ADMIN' and user.is_active and _active_admin_count(exclude_user=user) == 0:
            return error_response('At least one active administrator must remain.')
        username = user.username
        user.delete()
        return Response({'message': f'User {username} deleted successfully'})


class AdminAuditLogsAPIView(APIView):
    """Admin: paginated login audit trail."""
    permission_classes = [IsAdminRole]

    def get(self, request):
        status_filter = request.query_params.get('status', '')
        try:
            limit = min(max(int(request.query_params.get('limit', 50)), 1), 500)
            offset = max(int(request.query_params.get('offset', 0)), 0)
        except ValueError:
            return error_response('limit and offset must be integers.')

        qs = UserLoginAudit.objects.all().order_by('-login_timestamp')
        if status_filter:
            qs = qs.filter(status=status_filter)

        total = qs.count()
        data = [{
            'id': log.id,
            'username': log.username,
            'platform': log.platform,
            'ip_address': str(log.ip_address) if log.ip_address else 'N/A',
            'status': log.status,
            'failure_reason': log.failure_reason or '',
            'timestamp': log.login_timestamp.isoformat(),
        } for log in qs[offset:offset + limit]]

        return Response({'logs': data, 'results': data, 'total': total, 'limit': limit, 'offset': offset})


class AdminMetricsAPIView(APIView):
    """Admin: system-level metrics."""
    permission_classes = [IsAdminRole]

    def get(self, request):
        today_start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        total_users = User.objects.count()
        active_users = User.objects.filter(is_active=True).count()
        todays = UserLoginAudit.objects.filter(login_timestamp__gte=today_start)
        return Response({
            'total_users': total_users,
            'active_users': active_users,
            'inactive_users': total_users - active_users,
            'role_breakdown': {
                'admin': UserProfile.objects.filter(role='ADMIN').count(),
                'security': UserProfile.objects.filter(role='SECURITY').count(),
                'driver': UserProfile.objects.filter(role='DRIVER').count(),
            },
            'login_stats_today': {
                'total': todays.count(),
                'success': todays.filter(status='SUCCESS').count(),
                'failed': todays.filter(status='FAILED').count(),
            },
            'active_lockouts': UserLockoutTracker.objects.filter(locked_until__gt=timezone.now()).count(),
            'system_time': timezone.now().isoformat(),
        })


class DashboardAnalyticsAPIView(APIView):
    """Time series and counters for the Live Map overview panels."""
    permission_classes = [IsStaffRole]

    def get(self, request):
        from datetime import timedelta

        from django.db.models import Count, F
        from django.db.models.functions import TruncHour

        from .models import BystanderBroadcast, ProximityWarningLog, VehicleTelemetry

        now = timezone.now()
        # Hour buckets in local time (India is UTC+05:30, so UTC hours would not line up).
        start = (timezone.localtime(now) - timedelta(hours=23)).replace(minute=0, second=0, microsecond=0)
        hours = [start + timedelta(hours=i) for i in range(24)]

        def hourly(qs, field):
            rows = (qs.filter(**{f'{field}__gte': start})
                    .annotate(h=TruncHour(field)).values('h').annotate(n=Count('id')))
            counts = {timezone.localtime(r['h']).isoformat(): r['n'] for r in rows}
            return [counts.get(h.isoformat(), 0) for h in hours]

        def hourly_active_vehicles():
            rows = (VehicleTelemetry.objects.filter(timestamp__gte=start)
                    .annotate(h=TruncHour('timestamp')).values('h')
                    .annotate(n=Count('vehicle', distinct=True)))
            counts = {timezone.localtime(r['h']).isoformat(): r['n'] for r in rows}
            return [counts.get(h.isoformat(), 0) for h in hours]

        day_start = timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
        today = ViolationLog.objects.filter(timestamp__gte=day_start)
        week = ViolationLog.objects.filter(timestamp__gte=now - timedelta(days=7))
        resolved = week.filter(status='RESOLVED', resolved_at__isnull=False).annotate(
            took=F('resolved_at') - F('timestamp')).values_list('took', flat=True)
        durations = [d.total_seconds() for d in resolved if d is not None and d.total_seconds() >= 0]
        tracked = Vehicle.objects.filter(is_active_tracking=True, current_latitude__isnull=False)
        tracked_count = tracked.count()
        inside = tracked.filter(current_status='VIOLATION_INSIDE').count()

        by_zone = list(week.values('zone__name').annotate(n=Count('id')).order_by('-n')[:6])
        return Response({
            'hours': [timezone.localtime(h).isoformat() for h in hours],
            'series': {
                'gps_pings': hourly(VehicleTelemetry.objects.all(), 'timestamp'),
                'active_vehicles': hourly_active_vehicles(),
                'warnings': hourly(ProximityWarningLog.objects.all(), 'timestamp'),
                'violations': hourly(ViolationLog.objects.all(), 'timestamp'),
            },
            'counters': {
                'incidents_today': today.count(),
                'open_incidents': ViolationLog.objects.filter(status__in=['ACTIVE', 'ACKNOWLEDGED']).count(),
                'active_incidents': ViolationLog.objects.filter(status='ACTIVE').count(),
                'resolved_today': today.filter(status='RESOLVED').count(),
                'warnings_24h': ProximityWarningLog.objects.filter(timestamp__gte=now - timedelta(hours=24)).count(),
                'breaches_24h': ViolationLog.objects.filter(timestamp__gte=now - timedelta(hours=24)).count(),
                'pings_24h': VehicleTelemetry.objects.filter(timestamp__gte=now - timedelta(hours=24)).count(),
                'broadcasts_24h': BystanderBroadcast.objects.filter(started_at__gte=now - timedelta(hours=24)).count(),
                'mean_minutes_to_resolve': round(sum(durations) / len(durations) / 60, 1) if durations else None,
                'tracked_vehicles': tracked_count,
                'compliance_percent': round(100 * (tracked_count - inside) / tracked_count, 1) if tracked_count else 100.0,
                'active_zones': RestrictedZone.objects.filter(is_active=True).count(),
            },
            'violations_by_zone': [{'zone': r['zone__name'], 'count': r['n']} for r in by_zone],
            'generated_at': now.isoformat(),
        })


class HealthAPIView(APIView):
    """Liveness/readiness probe for containers and uptime monitors."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            RestrictedZone.objects.exists()
            database = 'ok'
        except Exception:
            database = 'error'
        healthy = database == 'ok'
        return Response({'status': 'ok' if healthy else 'degraded', 'database': database,
                         'time': timezone.now().isoformat()},
                        status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE)
