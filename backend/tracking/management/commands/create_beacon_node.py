"""Register a beacon agent and (optionally) write its config file.

    python manage.py create_beacon_node --name "Gate laptop" --zones 1,2 \
        --server-url https://alerts.example.com --write-config ../beacon_agent/agent_config.json

With --replace, an existing node with the same name gets a new key instead.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from tracking.alerts.agents import generate_agent_key
from tracking.auth import hash_secret
from tracking.models import BeaconNode, RestrictedZone


class Command(BaseCommand):
    help = 'Create a beacon node (on-site Wi-Fi/BLE agent) and print or save its key.'

    def add_arguments(self, parser):
        parser.add_argument('--name', required=True)
        parser.add_argument('--zones', default='', help='Comma-separated zone ids (empty = all zones).')
        parser.add_argument('--server-url', default='http://127.0.0.1:8000')
        parser.add_argument('--write-config', default='', help='Path of agent_config.json to write.')
        parser.add_argument('--replace', action='store_true', help='Rotate the key of an existing node with this name.')
        parser.add_argument('--ensure', action='store_true',
                            help='Keep an existing --write-config file if its key is still valid (used by the launcher).')
        parser.add_argument('--no-wifi', action='store_true')
        parser.add_argument('--no-ble', action='store_true')

    def handle(self, *args, **options):
        name = ' '.join(options['name'].split())[:80]
        if options['ensure'] and options['write_config']:
            existing = Path(options['write_config'])
            if existing.is_file():
                try:
                    key = json.loads(existing.read_text(encoding='utf-8-sig')).get('agent_key', '')
                except ValueError:
                    key = ''
                if key and BeaconNode.objects.filter(key_hash=hash_secret(key), is_enabled=True).exists():
                    self.stdout.write(f'Beacon agent config {existing} is valid; keeping it.')
                    return
            options['replace'] = True
        zone_ids = [int(z) for z in options['zones'].split(',') if z.strip().isdigit()]
        if len(zone_ids) != RestrictedZone.objects.filter(pk__in=zone_ids).count():
            raise CommandError('One or more zone ids do not exist.')
        raw_key, prefix, key_hash = generate_agent_key()
        with transaction.atomic():
            node = BeaconNode.objects.filter(name=name).first()
            if node and not options['replace']:
                raise CommandError(f'A node named "{name}" exists. Use --replace to issue a new key.')
            node = node or BeaconNode(name=name)
            node.key_prefix, node.key_hash = prefix, key_hash
            node.is_enabled = True
            node.wifi_enabled = not options['no_wifi']
            node.ble_enabled = not options['no_ble']
            node.save()
            if zone_ids or options['zones'] == '':
                node.zones.set(zone_ids)

        config = {
            'server_url': options['server_url'].rstrip('/'),
            'agent_key': raw_key,
            'poll_seconds': 3,
            'wifi': {'enabled': node.wifi_enabled},
            'ble': {'enabled': node.ble_enabled},
        }
        if options['write_config']:
            path = Path(options['write_config'])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(config, indent=2), encoding='utf-8')
            self.stdout.write(self.style.SUCCESS(f'Beacon node "{name}" ready. Config written to {path}.'))
        else:
            self.stdout.write(self.style.SUCCESS(f'Beacon node "{name}" created.'))
            self.stdout.write('Agent key (shown once): ' + raw_key)
