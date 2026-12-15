"""Load universal demo data on a server (used by the container on start).

Passwords come from the environment so a public deployment never uses the
well-known demo passwords:
  GEOGUARD_DEMO_ADMIN_PASSWORD, GEOGUARD_DEMO_SECURITY_PASSWORD, GEOGUARD_DEMO_DRIVER_PASSWORD
"""
import os

from django.core.management.base import BaseCommand, CommandError

from tracking.models import Vehicle
from tracking.views import seed_demo_data


def add_missing_demo_parts():
    """On a database that already has data, add residential demo parts if missing."""
    from tracking.access import ensure_builtins
    from tracking.access_demo import (
        RESIDENTIAL_LAYOUT_NAME, RESIDENT_VEHICLES, RESIDENTIAL_ZONES, RESIDENTS, seed_residential,
    )
    from tracking.models import AccessRole, RestrictedZone

    ensure_builtins()
    roles = {r.code: r for r in AccessRole.objects.all()}
    added = []
    required_zone_names = [RESIDENTIAL_LAYOUT_NAME] + [zone[0] for zone in RESIDENTIAL_ZONES]
    required_tracking_ids = [person[0] for person in RESIDENTS]
    required_tracking_ids.extend(vehicle[0] for vehicle in RESIDENT_VEHICLES)
    if (
        any(not RestrictedZone.objects.filter(name=name).exists() for name in required_zone_names)
        or any(not Vehicle.objects.filter(vehicle_number=number).exists() for number in required_tracking_ids)
    ):
        seed_residential(roles)
        added.append('Residential Community Demo')
    return added


class Command(BaseCommand):
    help = 'Load universal demo data (zones, people, vehicles, access rules, organisations, demo accounts).'

    def add_arguments(self, parser):
        parser.add_argument('--if-empty', action='store_true', help='Skip if people are already registered.')

    def handle(self, *args, **options):
        if options['if_empty'] and Vehicle.objects.filter(subject_type='PERSON').exists():
            added = add_missing_demo_parts()
            self.stdout.write('Demo already loaded.' + (f' Added: {", ".join(added)}.' if added else ''))
            return
        passwords = {k: os.environ.get(f'GEOGUARD_DEMO_{k.upper()}_PASSWORD', '') for k in ('admin', 'security', 'driver')}
        missing = [k for k, v in passwords.items() if not v]
        if missing and os.environ.get('GEOGUARD_ENV', '').lower() == 'production':
            raise CommandError('Set GEOGUARD_DEMO_ADMIN_PASSWORD, GEOGUARD_DEMO_SECURITY_PASSWORD and '
                               'GEOGUARD_DEMO_DRIVER_PASSWORD before loading the demo on a public server.')
        seed_demo_data({k: v for k, v in passwords.items() if v})
        self.stdout.write(self.style.SUCCESS('Demo data loaded.'))
