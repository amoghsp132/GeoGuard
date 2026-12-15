"""Token authentication, role permissions and login protection for GeoGuard."""

import hashlib
import ipaddress
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import exceptions, status
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response

from .models import AuthToken, UserLockoutTracker, UserProfile

logger = logging.getLogger(__name__)

TOKEN_PREFIX = 'ggt_'
AGENT_KEY_PREFIX = 'gga_'
ROLES = ('ADMIN', 'SECURITY', 'DRIVER')
STAFF_ROLES = ('ADMIN', 'SECURITY')


def hash_secret(raw):
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def client_ip(request):
    """Best-effort client IP. X-Forwarded-For is only trusted behind a proxy."""
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    if forwarded and getattr(settings, 'SECURE_PROXY_SSL_HEADER', None):
        candidate = forwarded.split(',')[0].strip()
    else:
        candidate = request.META.get('REMOTE_ADDR', '')
    try:
        ipaddress.ip_address(candidate)
        return candidate
    except ValueError:
        return None


def is_loopback_request(request):
    """True only for requests that reached Django directly from this machine."""
    if request.META.get('HTTP_X_FORWARDED_FOR'):
        return False
    try:
        return ipaddress.ip_address(request.META.get('REMOTE_ADDR', '')).is_loopback
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

def get_role(user):
    if not user or not user.is_authenticated:
        return None
    profile = getattr(user, 'profile', None)
    if profile is not None:
        return profile.role
    return 'ADMIN' if user.is_superuser else None


def ensure_profile(user):
    profile, _ = UserProfile.objects.get_or_create(
        user=user,
        defaults={'role': 'ADMIN' if user.is_superuser else 'DRIVER'},
    )
    return profile


def assign_organisation(profile, organisation_name='', organisation_id=''):
    """Link/store an optional organisation name and org ID on a profile without ever blocking."""
    from .models import Organisation
    changed = []
    name = ' '.join(str(organisation_name or '').split())[:150]
    org_id = ' '.join(str(organisation_id or '').split())[:60]
    if name:
        org = Organisation.objects.filter(name__iexact=name).first()
        if org is None:
            org, _ = Organisation.objects.get_or_create(name=name)
        if profile.organisation_id != org.id:
            profile.organisation = org
            changed.append('organisation')
        if profile.organisation_name != org.name:
            profile.organisation_name = org.name
            changed.append('organisation_name')
    if org_id and profile.org_identifier != org_id:
        profile.org_identifier = org_id
        changed.append('org_identifier')
    if changed:
        profile.save(update_fields=changed)


def serialize_user(user):
    profile = ensure_profile(user)
    org_name = profile.organisation_name or (profile.organisation.name if profile.organisation else '')
    return {
        'id': user.id,
        'username': user.username,
        'full_name': f"{user.first_name} {user.last_name}".strip() or user.username,
        'email': user.email,
        'role': profile.role,
        'phone': profile.phone,
        'assigned_vehicle_number': profile.assigned_vehicle_number,
        'organisation_name': org_name,
        'organisation_id': profile.org_identifier,
        'is_active': user.is_active,
        **member_info(profile),
    }


def member_info(profile):
    """Tracked-subject details for individual/driver accounts (empty for staff accounts)."""
    from .models import Vehicle
    number = (profile.assigned_vehicle_number or '').strip()
    if not number:
        return {'subject_type': None, 'access_role': None, 'access_role_name': None}
    subject = Vehicle.objects.select_related('access_role').filter(vehicle_number=number).first()
    if subject is None:
        return {'subject_type': None, 'access_role': None, 'access_role_name': None}
    role = subject.access_role
    return {'subject_type': subject.subject_type,
            'access_role': role.code if role else None,
            'access_role_name': role.name if role else None}


class _RolePermission(BasePermission):
    allowed_roles = ()
    message = 'Your account role is not allowed to perform this action.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated
                    and get_role(request.user) in self.allowed_roles)


class IsAdminRole(_RolePermission):
    allowed_roles = ('ADMIN',)
    message = 'Administrator access is required.'


class IsStaffRole(_RolePermission):
    allowed_roles = STAFF_ROLES
    message = 'Security or administrator access is required.'


class IsAnyRole(_RolePermission):
    allowed_roles = ROLES


class StaffWriteAuthenticatedRead(BasePermission):
    """Any signed-in user may read; security/admin may write."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return get_role(request.user) in ROLES
        return get_role(request.user) in STAFF_ROLES


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------

def issue_token(user, request=None):
    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    ttl_hours = max(1, int(settings.GEOGUARD['TOKEN_TTL_HOURS']))
    expires_at = timezone.now() + timedelta(hours=ttl_hours)
    AuthToken.objects.create(
        user=user,
        key_hash=hash_secret(raw),
        expires_at=expires_at,
        ip_address=client_ip(request) if request is not None else None,
        user_agent=(request.META.get('HTTP_USER_AGENT', '')[:255] if request is not None else ''),
    )
    # Housekeeping: drop this user's expired sessions.
    AuthToken.objects.filter(user=user, expires_at__lte=timezone.now()).delete()
    return raw, expires_at


def resolve_token(raw):
    """Return (user, token) for a valid raw token, else None."""
    if not raw or not raw.startswith(TOKEN_PREFIX) or len(raw) > 200:
        return None
    try:
        token = AuthToken.objects.select_related('user', 'user__profile').get(key_hash=hash_secret(raw))
    except AuthToken.DoesNotExist:
        return None
    now = timezone.now()
    if token.expires_at <= now or not token.user.is_active:
        return None
    if token.last_used_at is None or now - token.last_used_at > timedelta(minutes=1):
        AuthToken.objects.filter(pk=token.pk).update(last_used_at=now)
    return token.user, token


def revoke_user_tokens(user):
    AuthToken.objects.filter(user=user).delete()


class GeoGuardTokenAuthentication(BaseAuthentication):
    """`Authorization: Bearer ggt_...` (the `Token` keyword is also accepted)."""

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() not in (b'bearer', b'token'):
            return None
        if len(parts) != 2:
            raise exceptions.AuthenticationFailed('Invalid authorization header.')
        try:
            raw = parts[1].decode('ascii')
        except UnicodeDecodeError as exc:
            raise exceptions.AuthenticationFailed('Invalid token.') from exc
        resolved = resolve_token(raw)
        if resolved is None:
            raise exceptions.AuthenticationFailed('Your session has expired. Please log in again.')
        return resolved

    def authenticate_header(self, request):
        return 'Bearer'


# ---------------------------------------------------------------------------
# Brute-force protection
# ---------------------------------------------------------------------------

def lockout_remaining_seconds(username):
    tracker = UserLockoutTracker.objects.filter(username__iexact=username).first()
    if tracker and tracker.locked_until and tracker.locked_until > timezone.now():
        return int((tracker.locked_until - timezone.now()).total_seconds()) + 1
    return 0


def record_login_failure(username):
    max_failures = max(1, int(settings.GEOGUARD['LOGIN_MAX_FAILURES']))
    lock_minutes = max(1, int(settings.GEOGUARD['LOGIN_LOCKOUT_MINUTES']))
    key = username.lower()[:255]
    with transaction.atomic():
        tracker, _ = UserLockoutTracker.objects.select_for_update().get_or_create(username=key)
        now = timezone.now()
        # Failures older than the lockout window do not count.
        if tracker.last_failed_attempt and now - tracker.last_failed_attempt > timedelta(minutes=lock_minutes):
            tracker.failed_attempts = 0
        tracker.failed_attempts += 1
        tracker.last_failed_attempt = now
        if tracker.failed_attempts >= max_failures:
            tracker.locked_until = now + timedelta(minutes=lock_minutes)
            tracker.lockout_reason = f'{tracker.failed_attempts} failed sign-in attempts'
            tracker.failed_attempts = 0
            logger.warning('Account %s locked for %s minutes after repeated failures', key, lock_minutes)
        tracker.save()
        return tracker.locked_until if tracker.locked_until and tracker.locked_until > now else None


def clear_login_failures(username):
    UserLockoutTracker.objects.filter(username=username.lower()[:255]).update(
        failed_attempts=0, locked_until=None, lockout_reason=None
    )


# ---------------------------------------------------------------------------
# Error format
# ---------------------------------------------------------------------------

def error_response(message, http_status=status.HTTP_400_BAD_REQUEST, **extra):
    return Response({'error': message, **extra}, status=http_status)
