"""Load the SDMCET campus demo on a server (used by the container on start).

Passwords come from the environment so a public deployment never uses the
well-known demo passwords:
  GEOGUARD_DEMO_ADMIN_PASSWORD, GEOGUARD_DEMO_SECURITY_PASSWORD, GEOGUARD_DEMO_DRIVER_PASSWORD
"""
import os

from django.core.management.base import BaseCommand, CommandError

from tracking.models import Vehicle
from tracking.views import seed_demo_data


class Command(BaseCommand):
    help = 'Load the college demo (zones, people, vehicles, access rules, demo accounts).'

    def add_arguments(self, parser):
        parser.add_argument('--if-empty', action='store_true', help='Skip if people are already registered.')

    def handle(self, *args, **options):
        if options['if_empty'] and Vehicle.objects.filter(subject_type='PERSON').exists():
            self.stdout.write('Demo already loaded.')
            return
        passwords = {k: os.environ.get(f'GEOGUARD_DEMO_{k.upper()}_PASSWORD', '') for k in ('admin', 'security', 'driver')}
        missing = [k for k, v in passwords.items() if not v]
        if missing and os.environ.get('GEOGUARD_ENV', '').lower() == 'production':
            raise CommandError('Set GEOGUARD_DEMO_ADMIN_PASSWORD, GEOGUARD_DEMO_SECURITY_PASSWORD and '
                               'GEOGUARD_DEMO_DRIVER_PASSWORD before loading the demo on a public server.')
        seed_demo_data({k: v for k, v in passwords.items() if v})
        self.stdout.write(self.style.SUCCESS('College demo loaded.'))
