"""Create (or reset) an administrator account for a fresh deployment.

    python manage.py bootstrap_admin --username owner
    python manage.py bootstrap_admin --username owner --password-env GEOGUARD_ADMIN_PASSWORD
"""

import getpass
import os

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from tracking.auth import clear_login_failures, revoke_user_tokens
from tracking.models import UserProfile


class Command(BaseCommand):
    help = 'Create or reset a GeoGuard administrator account.'

    def add_arguments(self, parser):
        parser.add_argument('--username', default=os.environ.get('GEOGUARD_ADMIN_USERNAME', ''))
        parser.add_argument('--email', default=os.environ.get('GEOGUARD_ADMIN_EMAIL', ''))
        parser.add_argument('--phone', default='')
        parser.add_argument('--password-env', default='GEOGUARD_ADMIN_PASSWORD',
                            help='Read the password from this environment variable if set.')
        parser.add_argument('--if-missing', action='store_true',
                            help='Do nothing when any active administrator already exists.')

    def handle(self, *args, **options):
        if options['if_missing'] and UserProfile.objects.filter(role='ADMIN', user__is_active=True).exists():
            self.stdout.write('An active administrator already exists; nothing to do.')
            return
        username = (options['username'] or '').strip() or input('Admin username: ').strip()
        if not username:
            raise CommandError('A username is required.')
        password = os.environ.get(options['password_env'] or '', '')
        if not password:
            password = getpass.getpass('Password: ')
            if password != getpass.getpass('Password (again): '):
                raise CommandError('Passwords do not match.')
        user = User.objects.filter(username__iexact=username).first() or User(username=username)
        user.email = options['email'] or user.email
        try:
            validate_password(password, user=user)
        except ValidationError as exc:
            raise CommandError(' '.join(exc.messages)) from exc

        with transaction.atomic():
            user.set_password(password)
            user.is_active = user.is_staff = user.is_superuser = True
            user.save()
            profile, _ = UserProfile.objects.get_or_create(user=user, defaults={'role': 'ADMIN'})
            profile.role = 'ADMIN'
            if options['phone']:
                profile.phone = options['phone']
            profile.save()
        revoke_user_tokens(user)
        clear_login_failures(user.username)
        self.stdout.write(self.style.SUCCESS(f'Administrator "{user.username}" is ready.'))
