from django.core.management.base import BaseCommand

from tracking.access import ensure_builtins
from tracking.access_demo import remove_legacy_demo, seed_access_demo
from tracking.models import Vehicle


class Command(BaseCommand):
    help = 'Load the campus role-based access demo (sub-zones, people, access rules).'

    def add_arguments(self, parser):
        parser.add_argument('--if-empty', action='store_true',
                            help='Do nothing if any person is already registered.')

    def handle(self, *args, **options):
        ensure_builtins()
        removed = remove_legacy_demo()
        if removed:
            self.stdout.write(f'Removed {removed} non-college demo records.')
        if options['if_empty'] and Vehicle.objects.filter(subject_type='PERSON').exists():
            self.stdout.write('People already registered; access demo not reloaded.')
            return
        result = seed_access_demo()
        self.stdout.write(self.style.SUCCESS(
            f"College demo loaded: {result['zones']} zones, {result['people']} people, {result['vehicles']} vehicles."))
