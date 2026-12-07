"""Generate the VAPID key pair used for Web Push.

Writes backend/vapid_keys.json (git-ignored). Alternatively copy the printed
values into GEOGUARD_VAPID_PUBLIC_KEY / GEOGUARD_VAPID_PRIVATE_KEY.
"""

import base64
import json
import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


class Command(BaseCommand):
    help = 'Generate VAPID keys for Web Push alerts.'

    def add_arguments(self, parser):
        parser.add_argument('--subject', default=os.environ.get('GEOGUARD_VAPID_SUBJECT', 'mailto:admin@example.com'),
                            help='Contact for push services, e.g. mailto:security@yourdomain.com')
        parser.add_argument('--output', default=os.environ.get('GEOGUARD_VAPID_FILE',
                                                               str(Path(settings.BASE_DIR) / 'vapid_keys.json')))
        parser.add_argument('--force', action='store_true', help='Overwrite existing keys (breaks old subscriptions).')
        parser.add_argument('--print-only', action='store_true', help='Print keys instead of writing the file.')

    def handle(self, *args, **options):
        try:
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric import ec
        except ImportError as exc:
            raise CommandError('Install the requirements first: pip install -r requirements.txt') from exc

        if not options['subject'].startswith(('mailto:', 'https://')):
            raise CommandError('--subject must start with mailto: or https://')
        path = Path(options['output'])
        if path.exists() and not (options['force'] or options['print_only']):
            raise CommandError(f'{path} already exists. Use --force to replace it '
                               '(existing phone subscriptions will stop working).')

        key = ec.generate_private_key(ec.SECP256R1())
        private_raw = key.private_numbers().private_value.to_bytes(32, 'big')
        public_raw = key.public_key().public_bytes(serialization.Encoding.X962,
                                                   serialization.PublicFormat.UncompressedPoint)
        data = {
            'public_key': _b64url(public_raw),
            'private_key': _b64url(private_raw),
            'subject': options['subject'],
        }
        if options['print_only']:
            self.stdout.write(f"GEOGUARD_VAPID_PUBLIC_KEY={data['public_key']}")
            self.stdout.write(f"GEOGUARD_VAPID_PRIVATE_KEY={data['private_key']}")
            self.stdout.write(f"GEOGUARD_VAPID_SUBJECT={data['subject']}")
            return
        path.write_text(json.dumps(data, indent=2), encoding='utf-8')
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        self.stdout.write(self.style.SUCCESS(f'VAPID keys written to {path}. Restart the server to enable Web Push.'))
