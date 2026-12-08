import signal

from django.core.management.base import BaseCommand, CommandError

from tracking import backup


class Command(BaseCommand):
    help = ('Keep off-site copies of the SQLite database (GEOGUARD_BACKUP_DIR or a private GitHub '
            'repository). --restore-if-empty on start, --watch while the server runs, --now once.')

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument('--restore-if-empty', action='store_true',
                          help='Download the newest copy if the local database is missing or empty.')
        mode.add_argument('--restore-force', action='store_true',
                          help='Replace the local database with the newest copy (stop the server first).')
        mode.add_argument('--now', action='store_true', help='Upload one snapshot now.')
        mode.add_argument('--watch', action='store_true',
                          help='Upload after every change until stopped; final upload on SIGTERM/SIGINT.')
        mode.add_argument('--list', action='store_true', help='List the stored copies.')

    def handle(self, *args, **opts):
        try:
            store = backup.get_store()
        except backup.BackupError as exc:
            raise CommandError(str(exc))
        if store is None:
            self.stdout.write('Off-site backup is not configured (GEOGUARD_BACKUP_DIR or '
                              'GEOGUARD_BACKUP_GITHUB_REPO); nothing to do.')
            return
        db_path = backup.database_path()
        if db_path is None:
            self.stdout.write('The database is not SQLite; off-site SQLite backup is not needed.')
            return
        cfg = backup.config()
        try:
            if opts['list']:
                for name in store.list():
                    self.stdout.write(name)
            elif opts['restore_if_empty'] or opts['restore_force']:
                digest = backup.restore_if_needed(store, db_path, force=opts['restore_force'])
                self.stdout.write('Database restored from backup.' if digest else 'Nothing restored.')
            elif opts['now']:
                backup.backup_now(store, db_path, keep=cfg.get('KEEP', 3))
                self.stdout.write(f'Backup uploaded to {store.describe()}.')
            else:
                watcher = backup.BackupWatcher(store, db_path, interval=cfg.get('INTERVAL_SECONDS', 60),
                                               keep=cfg.get('KEEP', 3))

                def stop(*_):
                    watcher.stopping = True
                signal.signal(signal.SIGTERM, stop)
                signal.signal(signal.SIGINT, stop)
                watcher.run()
                self.stdout.write('Backup watcher stopped after a final upload.')
        except backup.BackupError as exc:
            raise CommandError(str(exc))
