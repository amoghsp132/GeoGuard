import gzip
import shutil
import sqlite3
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from tracking import backup


def make_db(path, rows):
    con = sqlite3.connect(path)
    con.execute('pragma journal_mode=wal')
    con.execute('create table if not exists t (v text)')
    con.executemany('insert into t values (?)', [(r,) for r in rows])
    con.commit()
    con.close()


def read_rows(path):
    con = sqlite3.connect(path)
    try:
        return [r[0] for r in con.execute('select v from t order by rowid')]
    finally:
        con.close()


class DirBackupTests(SimpleTestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db = self.tmp / 'data' / 'db.sqlite3'
        self.db.parent.mkdir()
        self.store = backup.DirStore(self.tmp / 'copies')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def wipe_disk(self):
        shutil.rmtree(self.db.parent)

    def test_restore_after_disk_wipe(self):
        make_db(self.db, ['zone polygon', 'admin credential'])
        backup.backup_now(self.store, self.db)
        self.wipe_disk()
        self.assertIsNotNone(backup.restore_if_needed(self.store, self.db))
        self.assertEqual(read_rows(self.db), ['zone polygon', 'admin credential'])

    def test_uncommitted_wal_data_is_included(self):
        # WAL mode keeps recent commits in the -wal file; the snapshot must include them.
        make_db(self.db, ['a'])
        con = sqlite3.connect(self.db)
        con.execute('pragma wal_autocheckpoint=0')
        con.execute("insert into t values ('in wal only')")
        con.commit()
        backup.backup_now(self.store, self.db)
        con.close()
        self.wipe_disk()
        backup.restore_if_needed(self.store, self.db)
        self.assertEqual(read_rows(self.db), ['a', 'in wal only'])

    def test_existing_data_is_never_overwritten(self):
        make_db(self.db, ['old'])
        backup.backup_now(self.store, self.db)
        make_db(self.db, ['newer local change'])
        self.assertIsNone(backup.restore_if_needed(self.store, self.db))
        self.assertEqual(read_rows(self.db), ['old', 'newer local change'])

    def test_unchanged_data_is_not_uploaded_again(self):
        make_db(self.db, ['x'])
        h = backup.backup_now(self.store, self.db)
        self.assertEqual(backup.backup_now(self.store, self.db, last_hash=h), h)
        self.assertEqual(len(self.store.list()), 1)

    def test_old_copies_are_pruned_and_damaged_copy_skipped(self):
        make_db(self.db, ['v1'])
        backup.backup_now(self.store, self.db, keep=2)
        make_db(self.db, ['v2'])
        backup.backup_now(self.store, self.db, keep=2)
        make_db(self.db, ['v3'])
        backup.backup_now(self.store, self.db, keep=2)
        names = self.store.list()
        self.assertEqual(len(names), 2)
        # Damage the newest copy: the restore falls back to the one before it.
        (self.store.folder / names[-1]).write_bytes(gzip.compress(b'not a database'))
        self.wipe_disk()
        backup.restore_if_needed(self.store, self.db)
        self.assertEqual(read_rows(self.db), ['v1', 'v2'])

    def test_no_backup_yet_starts_fresh(self):
        self.assertIsNone(backup.restore_if_needed(self.store, self.db))
        self.assertFalse(self.db.exists())

    def test_watcher_uploads_on_change_and_on_shutdown(self):
        make_db(self.db, ['first'])
        w = backup.BackupWatcher(self.store, self.db, interval=5, sleep=lambda s: None)
        w.tick()
        self.assertEqual(len(self.store.list()), 1)
        w.tick()                                   # nothing changed
        self.assertEqual(len(self.store.list()), 1)
        make_db(self.db, ['second'])
        w.tick()
        self.assertEqual(len(self.store.list()), 2)
        make_db(self.db, ['saved just before shutdown'])
        w.final()
        self.wipe_disk()
        backup.restore_if_needed(self.store, self.db)
        self.assertEqual(read_rows(self.db), ['first', 'second', 'saved just before shutdown'])


class FakeResponse:
    def __init__(self, status, payload=None, content=b''):
        self.status_code, self._payload, self.content = status, payload, content
        self.text = str(payload)

    def json(self):
        return self._payload


class FakeGitHub:
    """Enough of the GitHub releases API for the store."""

    def __init__(self, private=True):
        self.headers = {}
        self.private = private
        self.release = None
        self.assets = {}
        self.next_id = 1

    def get(self, url, **kw):
        if url.endswith('/releases/tags/geoguard-db-backup'):
            return FakeResponse(200, self.release) if self.release else FakeResponse(404, {})
        if url.endswith('/repos/me/data'):
            return FakeResponse(200, {'private': self.private})
        if url.endswith('/releases/1/assets'):
            return FakeResponse(200, [{'id': i, 'name': n} for i, (n, _) in self.assets.items()])
        if '/releases/assets/' in url:
            return FakeResponse(200, content=self.assets[int(url.rsplit('/', 1)[1])][1])
        return FakeResponse(404, {})

    def post(self, url, json=None, params=None, data=None, **kw):
        if url.endswith('/releases'):
            self.release = {'id': 1, 'upload_url': 'https://uploads.example/repos/me/data/releases/1/assets{?name,label}'}
            return FakeResponse(201, self.release)
        if url.startswith('https://uploads.example/'):
            self.assets[self.next_id] = (params['name'], data)
            self.next_id += 1
            return FakeResponse(201, {})
        return FakeResponse(404, {})

    def delete(self, url, **kw):
        self.assets.pop(int(url.rsplit('/', 1)[1]), None)
        return FakeResponse(204)


class GitHubBackupTests(SimpleTestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db = self.tmp / 'db.sqlite3'

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_round_trip_through_release_assets(self):
        gh = FakeGitHub()
        store = backup.GitHubStore('me/data', 'token', 'geoguard-db-backup', session=gh)
        make_db(self.db, ['credential for STU-1021'])
        backup.backup_now(store, self.db, keep=3)
        make_db(self.db, ['new zone'])
        backup.backup_now(store, self.db, keep=3)
        self.assertEqual(len(store.list()), 2)
        self.db.unlink()
        Path(str(self.db) + '-wal').unlink(missing_ok=True)
        backup.restore_if_needed(store, self.db)
        self.assertEqual(read_rows(self.db), ['credential for STU-1021', 'new zone'])

    def test_public_repository_is_refused(self):
        store = backup.GitHubStore('me/data', 'token', 'geoguard-db-backup', session=FakeGitHub(private=False))
        make_db(self.db, ['secret'])
        with self.assertRaises(backup.BackupError):
            backup.backup_now(store, self.db)
