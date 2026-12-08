"""Off-site copies of the SQLite database.

Some free hosts (Render free web services) wipe the local disk whenever the
service sleeps or redeploys. This module keeps the SQLite file alive anyway:

* on start, ``restore_if_needed`` downloads the newest copy when the local
  database file is missing or empty;
* while running, ``BackupWatcher`` takes a consistent snapshot (SQLite online
  backup API) whenever the data changed and uploads it;
* on shutdown (SIGTERM) a final snapshot is uploaded.

Storage is either a folder (``GEOGUARD_BACKUP_DIR``) or release assets of a
*private* GitHub repository (``GEOGUARD_BACKUP_GITHUB_REPO`` + token). Release
assets are replaced, not committed, so the repository does not grow.
"""
import datetime as dt
import gzip
import hashlib
import logging
import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

import requests
from django.conf import settings

log = logging.getLogger(__name__)

PREFIX = 'geoguard-db-'
SUFFIX = '.sqlite3.gz'
API = 'https://api.github.com'


class BackupError(RuntimeError):
    pass


def config():
    return getattr(settings, 'GEOGUARD_BACKUP', {}) or {}


def database_path():
    db = settings.DATABASES['default']
    if db['ENGINE'] != 'django.db.backends.sqlite3':
        return None
    return Path(db['NAME'])


def _new_name():
    return f"{PREFIX}{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}{SUFFIX}"


# ---------------------------------------------------------------- storage backends
class DirStore:
    """Copies in a folder: a mounted disk, a synced cloud-drive folder, a USB drive."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def describe(self):
        return f'folder {self.folder}'

    def list(self):
        if not self.folder.is_dir():
            return []
        return sorted(p.name for p in self.folder.iterdir()
                      if p.name.startswith(PREFIX) and p.name.endswith(SUFFIX))

    def upload(self, name, data):
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.folder / (name + '.part')
        with open(tmp, 'wb') as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.folder / name)

    def download(self, name):
        return (self.folder / name).read_bytes()

    def delete(self, name):
        (self.folder / name).unlink(missing_ok=True)


class GitHubStore:
    """Copies as assets of one release in a private GitHub repository."""

    def __init__(self, repo, token, tag, api=API, session=None):
        if '/' not in repo:
            raise BackupError('GEOGUARD_BACKUP_GITHUB_REPO must look like owner/name')
        self.repo, self.tag, self.api = repo, tag, api.rstrip('/')
        self.s = session or requests.Session()
        self.s.headers.update({'Authorization': f'Bearer {token}',
                               'Accept': 'application/vnd.github+json',
                               'X-GitHub-Api-Version': '2022-11-28',
                               'User-Agent': 'geoguard-backup'})
        self._release = None

    def describe(self):
        return f'GitHub {self.repo} (release {self.tag})'

    def _check(self, r, what):
        if r.status_code >= 300:
            raise BackupError(f'{what} failed: HTTP {r.status_code} {r.text[:200]}')
        return r

    def release(self, create=True, refresh=False):
        if self._release is not None and not refresh:
            return self._release
        r = self.s.get(f'{self.api}/repos/{self.repo}/releases/tags/{self.tag}', timeout=30)
        if r.status_code == 404:
            repo = self._check(self.s.get(f'{self.api}/repos/{self.repo}', timeout=30), 'Reading the repository')
            if not repo.json().get('private'):
                raise BackupError(f'{self.repo} is public. The database holds password hashes and '
                                  'locations: use a PRIVATE repository.')
            if not create:
                return None
            r = self._check(self.s.post(f'{self.api}/repos/{self.repo}/releases', json={
                'tag_name': self.tag, 'name': 'GeoGuard database backups', 'prerelease': True,
                'body': 'Automatic SQLite snapshots written by the GeoGuard server. Do not edit.'},
                timeout=30), 'Creating the backup release (the repository needs at least one commit, '
                             'e.g. a README)')
        else:
            self._check(r, 'Reading the backup release')
        self._release = r.json()
        return self._release

    def _assets(self):
        rel = self.release(create=False, refresh=True)
        if rel is None:
            return {}
        r = self._check(self.s.get(f"{self.api}/repos/{self.repo}/releases/{rel['id']}/assets",
                                   params={'per_page': 100}, timeout=30), 'Listing backups')
        return {a['name']: a for a in r.json()}

    def list(self):
        return sorted(n for n in self._assets() if n.startswith(PREFIX) and n.endswith(SUFFIX))

    def upload(self, name, data):
        rel = self.release()
        upload_url = rel['upload_url'].split('{')[0]
        self._check(self.s.post(upload_url, params={'name': name}, data=data,
                                headers={'Content-Type': 'application/gzip'}, timeout=120),
                    'Uploading the backup')

    def download(self, name):
        asset = self._assets().get(name)
        if not asset:
            raise BackupError(f'Backup {name} not found')
        # The API answers with a redirect to storage; requests drops the token on the new host.
        r = self._check(self.s.get(f"{self.api}/repos/{self.repo}/releases/assets/{asset['id']}",
                                   headers={'Accept': 'application/octet-stream'}, timeout=120),
                        'Downloading the backup')
        return r.content

    def delete(self, name):
        asset = self._assets().get(name)
        if asset:
            r = self.s.delete(f"{self.api}/repos/{self.repo}/releases/assets/{asset['id']}", timeout=30)
            if r.status_code not in (204, 404):
                self._check(r, 'Deleting an old backup')


def get_store():
    cfg = config()
    if cfg.get('GITHUB_REPO'):
        if not cfg.get('GITHUB_TOKEN'):
            raise BackupError('GEOGUARD_BACKUP_GITHUB_TOKEN is not set')
        return GitHubStore(cfg['GITHUB_REPO'], cfg['GITHUB_TOKEN'], cfg.get('GITHUB_TAG') or 'geoguard-db-backup')
    if cfg.get('DIR'):
        return DirStore(cfg['DIR'])
    return None


# ---------------------------------------------------------------- snapshot / restore
def snapshot_bytes(db_path):
    """Consistent copy of a live SQLite database (works while the server writes)."""
    fd, tmp = tempfile.mkstemp(suffix='.sqlite3')
    os.close(fd)
    try:
        src = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True, timeout=30)
        dst = sqlite3.connect(tmp)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        raw = Path(tmp).read_bytes()
    finally:
        os.unlink(tmp)
    return raw


def _is_sqlite(raw):
    return raw[:16] == b'SQLite format 3\x00'


def backup_now(store, db_path, last_hash=None, keep=3):
    """Upload a snapshot if it differs from ``last_hash``. Returns the snapshot's hash."""
    raw = snapshot_bytes(db_path)
    digest = hashlib.sha256(raw).hexdigest()
    if digest == last_hash:
        return digest
    name = _new_name()
    store.upload(name, gzip.compress(raw, compresslevel=6))
    for old in store.list()[:-max(keep, 1)]:     # newest copies are kept, oldest removed
        try:
            store.delete(old)
        except Exception:  # an old copy that refuses to go is not worth failing over
            log.warning('Could not delete old backup %s', old, exc_info=True)
    log.info('Database backup %s uploaded to %s (%d KB)', name, store.describe(), len(raw) // 1024)
    return digest


def _local_is_empty(db_path):
    if not db_path.exists() or db_path.stat().st_size == 0:
        return True
    try:
        con = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
        try:
            n = con.execute("select count(*) from sqlite_master where type='table'").fetchone()[0]
        finally:
            con.close()
        return n == 0
    except sqlite3.DatabaseError:
        return True


def restore_if_needed(store, db_path, force=False):
    """Bring back the newest copy when the local database is missing or empty.

    Returns the restored snapshot's hash, or None if nothing was restored.
    """
    if not force and not _local_is_empty(db_path):
        log.info('Local database %s already has data; nothing restored.', db_path)
        return None
    names = store.list()
    for name in reversed(names):                  # newest first; fall back if one is damaged
        try:
            raw = gzip.decompress(store.download(name))
        except Exception:
            log.warning('Backup %s could not be read, trying an older one', name, exc_info=True)
            continue
        if not _is_sqlite(raw):
            log.warning('Backup %s is not a SQLite database, trying an older one', name)
            continue
        db_path.parent.mkdir(parents=True, exist_ok=True)
        for extra in ('-wal', '-shm'):
            Path(str(db_path) + extra).unlink(missing_ok=True)
        tmp = db_path.with_suffix(db_path.suffix + '.restore')
        tmp.write_bytes(raw)
        os.replace(tmp, db_path)
        log.info('Database restored from %s (%s)', name, store.describe())
        return hashlib.sha256(raw).hexdigest()
    log.info('No backup found in %s; starting with a new database.', store.describe())
    return None


class BackupWatcher:
    """Uploads a snapshot after every change, at most once per interval."""

    def __init__(self, store, db_path, interval=60, keep=3, last_hash=None, sleep=time.sleep):
        self.store, self.db_path = store, db_path
        self.interval, self.keep = max(5, interval), keep
        self.last_hash = last_hash
        self.sleep = sleep
        self.stopping = False
        self._version = None

    def changed(self):
        """Cheap check: SQLite's data_version moves when another connection commits."""
        try:
            if not hasattr(self, '_con'):
                self._con = sqlite3.connect(f'file:{self.db_path}?mode=ro', uri=True, timeout=30)
                self._version = None
            v = self._con.execute('pragma data_version').fetchone()[0]
        except sqlite3.Error:
            return True
        if v != self._version:
            self._version = v
            return True
        return False

    def tick(self):
        if not self.db_path.exists():
            return
        if self.changed():
            try:
                self.last_hash = backup_now(self.store, self.db_path, self.last_hash, self.keep)
            except Exception:
                self._version = None          # retry next tick
                log.exception('Database backup failed; will retry')

    def final(self):
        """Last upload on shutdown, whatever data_version says."""
        try:
            self.last_hash = backup_now(self.store, self.db_path, self.last_hash, self.keep)
        except Exception:
            log.exception('Final database backup failed')

    def run(self):
        log.info('Backing up %s to %s every %ss when it changes', self.db_path,
                 self.store.describe(), self.interval)
        while not self.stopping:
            self.tick()
            waited = 0
            while waited < self.interval and not self.stopping:
                self.sleep(1)
                waited += 1
        self.final()
