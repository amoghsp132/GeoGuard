"""Backwards-compatible helpers.

Alert delivery now lives in `tracking.alerts` (SMS providers, Web Push,
beacon agents). These wrappers keep older imports working.
"""

import logging

logger = logging.getLogger(__name__)


def send_sms_notification(phone_number, message):
    """Send one SMS through the configured provider (GEOGUARD_SMS_PROVIDER)."""
    from .alerts.sms import get_provider, normalize_phone

    phone = normalize_phone(phone_number)
    if not phone:
        return False
    result = get_provider().send(phone, message)
    if not result.ok:
        logger.warning('SMS to %s failed: %s', phone, result.error)
    return result.ok


def notify_nearby_drivers(zone, vehicle_that_violated=None):
    """Start a bystander broadcast for `zone` (web + push + SMS to opted-in users nearby)."""
    from .alerts.service import start_broadcast

    broadcast = start_broadcast(
        zone=zone,
        channels=['web', 'push', 'sms'],
        sms_audience='NEARBY',
        sms_radius_meters=int(max(zone.warning_threshold_meters * 3, 500)),
    )
    return (broadcast.results.get('sms') or {}).get('queued', 0)
