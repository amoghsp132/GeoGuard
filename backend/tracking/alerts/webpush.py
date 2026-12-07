"""Web Push for anonymous bystander subscriptions.

A visitor opens /alert/ once (for example by scanning a QR code at the gate),
taps "Get alerts on this phone" and the browser creates a push subscription.
Later broadcasts reach that phone even when the page is closed, without an
account or phone number.

Requirements: `pip install pywebpush`, VAPID keys
(`python manage.py generate_vapid_keys`) and an HTTPS origin (localhost is
also accepted by browsers for testing). Push services are operated by the
browser vendors, so the server needs internet access.
"""

import json
import logging

from django.conf import settings
from django.db.models import F, Q
from django.utils import timezone

logger = logging.getLogger(__name__)

MAX_FAILURES_BEFORE_DISABLE = 5


def _alerts():
    return settings.GEOGUARD['ALERTS']


def library_available():
    try:
        import pywebpush  # noqa: F401
    except ImportError:
        return False
    return True


def is_configured():
    cfg = _alerts()
    return bool(library_available() and cfg['VAPID_PUBLIC_KEY'] and cfg['VAPID_PRIVATE_KEY'])


def status():
    from ..models import PublicPushSubscription

    if not library_available():
        return {'configured': False, 'detail': 'Install pywebpush (pip install -r backend/requirements.txt).'}
    if not is_configured():
        return {'configured': False, 'detail': 'Run: python manage.py generate_vapid_keys'}
    return {
        'configured': True,
        'detail': 'Web Push ready (needs HTTPS for phones).',
        'subscribers': PublicPushSubscription.objects.filter(is_active=True).count(),
    }


def build_payload(broadcast):
    return {
        'title': broadcast.title,
        'body': broadcast.message,
        'level': broadcast.level,
        'tag': f'geoguard-broadcast-{broadcast.id}',
        'broadcast_id': broadcast.id,
        'zone_name': broadcast.zone_name,
        'url': f'/alert/?b={broadcast.id}',
    }


def subscriptions_for(broadcast):
    from ..models import PublicPushSubscription

    qs = PublicPushSubscription.objects.filter(is_active=True)
    if broadcast.zone_id:
        qs = qs.filter(Q(zone__isnull=True) | Q(zone_id=broadcast.zone_id))
    return qs


def queue_push(broadcast):
    from .sms import run_task

    if not is_configured():
        return {'state': 'not_configured', **status()}
    count = subscriptions_for(broadcast).count()
    if count:
        run_task(send_push_for_broadcast, broadcast.id)
    return {'state': 'sending' if count else 'no_subscribers', 'targeted': count, 'sent': 0, 'failed': 0}


def send_push_for_broadcast(broadcast_id):
    from pywebpush import WebPushException, webpush

    from ..models import BystanderBroadcast, PublicPushSubscription
    from .service import update_results

    cfg = _alerts()
    try:
        broadcast = BystanderBroadcast.objects.get(pk=broadcast_id)
    except BystanderBroadcast.DoesNotExist:
        return
    data = json.dumps(build_payload(broadcast))
    sent = failed = removed = 0
    for sub in subscriptions_for(broadcast).iterator():
        try:
            webpush(
                subscription_info={'endpoint': sub.endpoint, 'keys': {'p256dh': sub.p256dh, 'auth': sub.auth}},
                data=data,
                vapid_private_key=cfg['VAPID_PRIVATE_KEY'],
                vapid_claims={'sub': cfg['VAPID_SUBJECT']},
                ttl=cfg['PUSH_TTL_SECONDS'],
                headers={'Urgency': 'high'},
                timeout=10,
            )
            sent += 1
            PublicPushSubscription.objects.filter(pk=sub.pk).update(
                failure_count=0, last_success_at=timezone.now()
            )
        except WebPushException as exc:
            code = getattr(getattr(exc, 'response', None), 'status_code', None)
            if code in (404, 410):
                # The browser unsubscribed or the subscription expired.
                PublicPushSubscription.objects.filter(pk=sub.pk).update(is_active=False)
                removed += 1
            else:
                failed += 1
                PublicPushSubscription.objects.filter(pk=sub.pk).update(failure_count=F('failure_count') + 1)
                PublicPushSubscription.objects.filter(
                    pk=sub.pk, failure_count__gte=MAX_FAILURES_BEFORE_DISABLE
                ).update(is_active=False)
                logger.warning('Web Push failed (HTTP %s): %s', code, exc)
        except Exception as exc:  # network errors, bad keys
            failed += 1
            logger.warning('Web Push error: %s', exc)
    update_results(broadcast_id, 'push', {
        'sent': sent, 'failed': failed, 'expired_removed': removed, 'state': 'done',
    })
