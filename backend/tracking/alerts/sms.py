"""SMS delivery for bystander broadcasts.

Providers (GEOGUARD_SMS_PROVIDER):
- console          Development default. Logs each message; nothing is sent.
- android_gateway  "SMS Gateway for Android" (open source, capcom6) in Local
                   Server mode. Sends through the SIM card of an Android phone
                   on the same network. No SMS contract needed.
- twilio           Twilio Programmable Messaging REST API.

Only users who explicitly opted in (UserProfile.sms_alerts_opt_in) and whose
phone number normalises to E.164 receive messages. Each phone number gets at
most one SMS per broadcast (database constraint).
"""

import base64
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.db import close_old_connections, transaction
from django.utils import timezone

logger = logging.getLogger(__name__)

_E164 = re.compile(r'^\+[1-9][0-9]{7,14}$')


def _alerts():
    return settings.GEOGUARD['ALERTS']


def normalize_phone(raw, default_country_code=None):
    """Normalise a user-entered number to E.164 (+<country><number>) or None."""
    if not raw:
        return None
    text = str(raw).strip()
    has_plus = text.startswith('+')
    digits = re.sub(r'\D', '', text)
    if not digits:
        return None
    if has_plus:
        candidate = '+' + digits
    elif digits.startswith('00'):
        candidate = '+' + digits[2:]
    else:
        cc = re.sub(r'\D', '', default_country_code or _alerts()['SMS_DEFAULT_COUNTRY_CODE'] or '')
        national = digits[1:] if digits.startswith('0') else digits
        if cc and len(national) == 10:
            candidate = f'+{cc}{national}'
        elif cc and digits.startswith(cc) and len(digits) == len(cc) + 10:
            candidate = '+' + digits
        else:
            return None
    return candidate if _E164.match(candidate) else None


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------

class SmsResult:
    __slots__ = ('ok', 'ref', 'error')

    def __init__(self, ok, ref='', error=''):
        self.ok = ok
        self.ref = str(ref or '')[:120]
        self.error = str(error or '')[:255]


class ConsoleProvider:
    name = 'console'

    def status(self):
        return {'configured': True, 'detail': 'Development mode: messages are logged, not sent.'}

    def send(self, phone, text):
        logger.info('[SMS console] to=%s text=%s', phone, text)
        return SmsResult(True, ref=f'console-{int(time.time() * 1000)}')


def _http_post_json(url, payload, headers, timeout):
    body = json.dumps(payload).encode('utf-8')
    request = urllib.request.Request(url, data=body, method='POST', headers={
        'Content-Type': 'application/json', 'Accept': 'application/json', **headers,
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - URL is admin-configured
        raw = response.read().decode('utf-8', 'replace')
        return response.status, raw


class AndroidGatewayProvider:
    name = 'android_gateway'

    def __init__(self):
        cfg = _alerts()
        self.url = cfg['SMS_GATEWAY_URL']
        self.path = cfg['SMS_GATEWAY_PATH'] or '/message'
        self.username = cfg['SMS_GATEWAY_USERNAME']
        self.password = cfg['SMS_GATEWAY_PASSWORD']
        self.timeout = cfg['SMS_TIMEOUT_SECONDS']

    def status(self):
        if not (self.url and self.username and self.password):
            return {'configured': False, 'detail': 'Set GEOGUARD_SMS_GATEWAY_URL, _USERNAME and _PASSWORD.'}
        return {'configured': True, 'detail': f'Android SMS gateway at {self.url}'}

    def send(self, phone, text):
        if not self.status()['configured']:
            return SmsResult(False, error='Android SMS gateway is not configured.')
        token = base64.b64encode(f'{self.username}:{self.password}'.encode('utf-8')).decode('ascii')
        payload = {'textMessage': {'text': text}, 'phoneNumbers': [phone]}
        try:
            status, raw = _http_post_json(
                self.url + self.path, payload, {'Authorization': f'Basic {token}'}, self.timeout
            )
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode('utf-8', 'replace')[:200]
            return SmsResult(False, error=f'Gateway HTTP {exc.code}: {detail}')
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return SmsResult(False, error=f'Gateway unreachable: {exc}')
        if status not in (200, 201, 202):
            return SmsResult(False, error=f'Gateway HTTP {status}: {raw[:200]}')
        try:
            ref = json.loads(raw).get('id', '')
        except ValueError:
            ref = ''
        return SmsResult(True, ref=ref)


class TwilioProvider:
    name = 'twilio'

    def __init__(self):
        cfg = _alerts()
        self.sid = cfg['TWILIO_ACCOUNT_SID']
        self.token = cfg['TWILIO_AUTH_TOKEN']
        self.sender = cfg['TWILIO_FROM_NUMBER']
        self.timeout = cfg['SMS_TIMEOUT_SECONDS']

    def status(self):
        if not (self.sid and self.token and self.sender):
            return {'configured': False, 'detail': 'Set GEOGUARD_TWILIO_ACCOUNT_SID, _AUTH_TOKEN and _FROM_NUMBER.'}
        return {'configured': True, 'detail': f'Twilio from {self.sender}'}

    def send(self, phone, text):
        if not self.status()['configured']:
            return SmsResult(False, error='Twilio is not configured.')
        url = f'https://api.twilio.com/2010-04-01/Accounts/{urllib.parse.quote(self.sid)}/Messages.json'
        body = urllib.parse.urlencode({'To': phone, 'From': self.sender, 'Body': text}).encode('utf-8')
        auth = base64.b64encode(f'{self.sid}:{self.token}'.encode('utf-8')).decode('ascii')
        request = urllib.request.Request(url, data=body, method='POST', headers={
            'Authorization': f'Basic {auth}', 'Content-Type': 'application/x-www-form-urlencoded',
        })
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                data = json.loads(response.read().decode('utf-8', 'replace') or '{}')
                return SmsResult(True, ref=data.get('sid', ''))
        except urllib.error.HTTPError as exc:
            try:
                message = json.loads(exc.read().decode('utf-8', 'replace')).get('message', '')
            except ValueError:
                message = ''
            return SmsResult(False, error=f'Twilio HTTP {exc.code}: {message}'[:255])
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return SmsResult(False, error=f'Twilio unreachable: {exc}')


PROVIDERS = {
    'console': ConsoleProvider,
    'android_gateway': AndroidGatewayProvider,
    'twilio': TwilioProvider,
}


def get_provider():
    name = _alerts()['SMS_PROVIDER']
    provider_class = PROVIDERS.get(name)
    if provider_class is None:
        logger.error('Unknown GEOGUARD_SMS_PROVIDER %r; falling back to console', name)
        provider_class = ConsoleProvider
    return provider_class()


def provider_status():
    provider = get_provider()
    return {'provider': provider.name, **provider.status()}


# ---------------------------------------------------------------------------
# Recipients and dispatch
# ---------------------------------------------------------------------------

def select_recipients(zone, audience, radius_meters):
    """Return (list of (user, e164_phone), skipped_count)."""
    from ..models import UserProfile
    from ..services import distance_to_zone_meters

    profiles = (UserProfile.objects.select_related('user')
                .filter(sms_alerts_opt_in=True, user__is_active=True)
                .exclude(phone=''))
    recipients, seen, skipped = [], set(), 0
    for profile in profiles.order_by('-location_updated_at', 'id'):
        phone = normalize_phone(profile.phone)
        if not phone:
            skipped += 1
            continue
        if audience == 'NEARBY' and zone is not None:
            if profile.last_known_latitude is None or profile.last_known_longitude is None:
                continue
            distance = distance_to_zone_meters(
                profile.last_known_latitude, profile.last_known_longitude, zone.coordinates
            )
            if distance is None or distance > radius_meters:
                continue
        if phone in seen:
            continue
        seen.add(phone)
        recipients.append((profile.user, phone))
    return recipients, skipped


def queue_sms(broadcast):
    """Create delivery rows and start sending in the background."""
    from ..models import SmsDelivery

    limit = max(0, int(_alerts()['SMS_MAX_RECIPIENTS']))
    recipients, invalid = select_recipients(broadcast.zone, broadcast.sms_audience, broadcast.sms_radius_meters)
    truncated = max(0, len(recipients) - limit)
    recipients = recipients[:limit]
    provider = get_provider()
    SmsDelivery.objects.bulk_create(
        [SmsDelivery(broadcast=broadcast, user=user, phone=phone, provider=provider.name)
         for user, phone in recipients],
        ignore_conflicts=True,
    )
    summary = {
        'provider': provider.name,
        'queued': len(recipients),
        'sent': 0,
        'failed': 0,
        'invalid_numbers': invalid,
        'over_limit': truncated,
        'state': 'sending' if recipients else 'no_recipients',
    }
    if recipients:
        run_task(dispatch_queued_sms, broadcast.id)
    return summary


def dispatch_queued_sms(broadcast_id):
    from ..models import BystanderBroadcast, SmsDelivery
    from .service import update_results

    provider = get_provider()
    interval = max(0.0, float(_alerts()['SMS_SEND_INTERVAL_SECONDS']))
    try:
        broadcast = BystanderBroadcast.objects.get(pk=broadcast_id)
    except BystanderBroadcast.DoesNotExist:
        return
    pending = list(SmsDelivery.objects.filter(broadcast_id=broadcast_id, status='QUEUED').order_by('id'))
    for index, delivery in enumerate(pending):
        # Stop sending if the operator ended the broadcast meanwhile.
        if index and not BystanderBroadcast.objects.filter(pk=broadcast_id, status='ACTIVE').exists():
            SmsDelivery.objects.filter(broadcast_id=broadcast_id, status='QUEUED').update(
                status='SKIPPED', error='Broadcast ended before sending.'
            )
            break
        try:
            result = provider.send(delivery.phone, broadcast.sms_text)
        except Exception as exc:  # provider bugs must not kill the worker
            logger.exception('SMS provider crashed')
            result = SmsResult(False, error=f'Provider error: {exc}')
        delivery.status = 'SENT' if result.ok else 'FAILED'
        delivery.provider_ref = result.ref
        delivery.error = result.error
        delivery.sent_at = timezone.now() if result.ok else None
        delivery.save(update_fields=['status', 'provider_ref', 'error', 'sent_at'])
        if not result.ok:
            logger.warning('SMS to %s failed: %s', delivery.masked_phone, result.error)
        if interval and index < len(pending) - 1:
            time.sleep(interval)

    counts = {status: SmsDelivery.objects.filter(broadcast_id=broadcast_id, status=status).count()
              for status in ('QUEUED', 'SENT', 'FAILED', 'SKIPPED')}
    update_results(broadcast_id, 'sms', {
        'sent': counts['SENT'],
        'failed': counts['FAILED'],
        'skipped': counts['SKIPPED'],
        'state': 'done' if counts['QUEUED'] == 0 else 'sending',
    })


# ---------------------------------------------------------------------------
# Background execution
# ---------------------------------------------------------------------------

def run_task(func, *args):
    """Run `func(*args)` after the current transaction commits.

    Uses a daemon thread so the HTTP request returns immediately. Tests set
    GEOGUARD_RUN_TASKS_INLINE = True to run synchronously.
    """
    def runner():
        close_old_connections()
        try:
            func(*args)
        except Exception:
            logger.exception('Background task %s failed', getattr(func, '__name__', func))
        finally:
            close_old_connections()

    def start():
        if getattr(settings, 'GEOGUARD_RUN_TASKS_INLINE', False):
            try:
                func(*args)
            except Exception:
                logger.exception('Inline task %s failed', getattr(func, '__name__', func))
            return
        threading.Thread(target=runner, name=f'geoguard-{func.__name__}', daemon=True).start()

    transaction.on_commit(start)
