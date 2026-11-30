import logging
import json
from django.conf import settings

logger = logging.getLogger(__name__)


def send_sms_notification(phone_number, message):
    """
    Send SMS notification to a phone number.
    In production, integrate with Twilio/MSG91/AWS SNS.
    For this prototype, we log the SMS and return success.

    To enable Twilio in production:
    1. pip install twilio
    2. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER in settings
    3. Uncomment the twilio block below
    """
    if not phone_number:
        return False

    # --- Production Twilio integration (uncomment when ready) ---
    # try:
    #     from twilio.rest import Client
    #     client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
    #     client.messages.create(
    #         body=message,
    #         from_=settings.TWILIO_FROM_NUMBER,
    #         to=phone_number
    #     )
    #     logger.info(f"SMS sent to {phone_number}")
    #     return True
    # except Exception as e:
    #     logger.error(f"Twilio SMS failed: {e}")
    #     return False

    # Prototype mode: log the SMS
    logger.info(f"[SMS PROTOTYPE] To: {phone_number} | Message: {message}")
    print(f"📱 SMS → {phone_number}: {message}")
    return True


def send_push_notification(subscription_info, title, body, data=None):
    """
    Send Web Push notification using VAPID protocol.
    In production, use pywebpush library.
    For prototype, we log the push.

    To enable real Web Push in production:
    1. pip install pywebpush
    2. Generate VAPID keys: vapid --gen
    3. Set VAPID_PRIVATE_KEY, VAPID_PUBLIC_KEY, VAPID_CLAIMS_EMAIL in settings
    """
    if not subscription_info:
        return False

    # --- Production Web Push integration (uncomment when ready) ---
    # try:
    #     from pywebpush import webpush
    #     webpush(
    #         subscription_info=subscription_info,
    #         data=json.dumps({"title": title, "body": body, "data": data or {}}),
    #         vapid_private_key=settings.VAPID_PRIVATE_KEY,
    #         vapid_claims={"sub": f"mailto:{settings.VAPID_CLAIMS_EMAIL}"}
    #     )
    #     logger.info(f"Push notification sent: {title}")
    #     return True
    # except Exception as e:
    #     logger.error(f"Web Push failed: {e}")
    #     return False

    logger.info(f"[PUSH PROTOTYPE] Title: {title} | Body: {body}")
    print(f"🔔 PUSH → {title}: {body}")
    return True


def notify_nearby_drivers(zone, vehicle_that_violated=None):
    """
    Find all drivers within a configurable radius of a restricted zone
    and send them SMS + Push warnings. Called when a violation is detected
    or when a new restricted zone is activated.
    """
    from .models import UserProfile, Vehicle
    from .services import haversine_distance

    # Get zone centroid for proximity calculation
    if not zone.coordinates or len(zone.coordinates) < 3:
        return 0

    centroid_lat = sum(pt[0] for pt in zone.coordinates) / len(zone.coordinates)
    centroid_lng = sum(pt[1] for pt in zone.coordinates) / len(zone.coordinates)

    # Notification radius: zone warning threshold * 3 (so we catch drivers approaching from afar)
    notify_radius_meters = zone.warning_threshold_meters * 3

    notified_count = 0

    # Method 1: Notify drivers with known vehicle positions
    nearby_vehicles = Vehicle.objects.filter(
        is_active_tracking=True,
        current_latitude__isnull=False,
        current_longitude__isnull=False
    ).exclude(current_status='VIOLATION_INSIDE')

    for v in nearby_vehicles:
        if vehicle_that_violated and v.vehicle_number == vehicle_that_violated.vehicle_number:
            continue  # Skip the violator itself

        dist = haversine_distance(v.current_latitude, v.current_longitude, centroid_lat, centroid_lng)
        if dist <= notify_radius_meters:
            sms_msg = (
                f"⚠️ GeoGuard Alert: Restricted zone '{zone.name}' is active near your location. "
                f"Distance: ~{dist:.0f}m. Do NOT enter. Reroute immediately."
            )
            if v.driver_phone:
                send_sms_notification(v.driver_phone, sms_msg)
                notified_count += 1

    # Method 2: Notify registered users with known locations and push subscriptions
    profiles_with_location = UserProfile.objects.filter(
        role='DRIVER',
        last_known_latitude__isnull=False,
        last_known_longitude__isnull=False,
    )

    for profile in profiles_with_location:
        dist = haversine_distance(
            profile.last_known_latitude, profile.last_known_longitude,
            centroid_lat, centroid_lng
        )
        if dist <= notify_radius_meters:
            # Send push notification
            if profile.push_subscription:
                send_push_notification(
                    profile.push_subscription,
                    title="⚠️ Restricted Zone Alert",
                    body=f"'{zone.name}' is {dist:.0f}m away. Do NOT enter.",
                    data={
                        'zone_id': zone.id,
                        'zone_name': zone.name,
                        'distance': dist,
                        'type': 'ZONE_WARNING'
                    }
                )
                notified_count += 1

            # Send SMS
            if profile.phone:
                send_sms_notification(
                    profile.phone,
                    f"⚠️ GeoGuard: '{zone.name}' restricted zone is ~{dist:.0f}m from you. Reroute."
                )
                notified_count += 1

    logger.info(f"Notified {notified_count} nearby drivers about zone '{zone.name}'")
    return notified_count
