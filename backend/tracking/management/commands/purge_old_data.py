"""Data retention: run daily (Task Scheduler / cron / the Docker maintenance service).

    python manage.py purge_old_data --telemetry-days 30 --audit-days 180
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from tracking.alerts.service import expire_due_broadcasts
from tracking.models import (
    AuthToken,
    ProximityWarningLog,
    PublicPushSubscription,
    UserLoginAudit,
    VehicleTelemetry,
)


class Command(BaseCommand):
    help = 'Delete old telemetry/audit rows, expired sessions and dead push subscriptions.'

    def add_arguments(self, parser):
        parser.add_argument('--telemetry-days', type=int, default=30)
        parser.add_argument('--warning-days', type=int, default=90)
        parser.add_argument('--audit-days', type=int, default=180)

    def handle(self, *args, **options):
        now = timezone.now()
        expired = expire_due_broadcasts()
        telemetry = VehicleTelemetry.objects.filter(
            timestamp__lt=now - timedelta(days=options['telemetry_days'])).delete()[0]
        warnings = ProximityWarningLog.objects.filter(
            timestamp__lt=now - timedelta(days=options['warning_days'])).delete()[0]
        audits = UserLoginAudit.objects.filter(
            login_timestamp__lt=now - timedelta(days=options['audit_days'])).delete()[0]
        tokens = AuthToken.objects.filter(expires_at__lt=now).delete()[0]
        subs = PublicPushSubscription.objects.filter(is_active=False).delete()[0]
        if options['verbosity']:
            self.stdout.write(self.style.SUCCESS(
                f'Expired {expired} broadcast(s); deleted {telemetry} telemetry, {warnings} warning, '
                f'{audits} login-audit rows, {tokens} expired session(s), {subs} inactive push subscription(s).'
            ))
