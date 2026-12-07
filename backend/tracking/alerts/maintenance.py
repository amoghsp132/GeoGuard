"""Periodic housekeeping started by the ASGI server (not by manage.py).

- every 15 s: expire timed broadcasts and notify listeners
- every 6 h:  data retention (purge_old_data with default retention)
"""

import logging
import threading
import time

from django.db import close_old_connections

logger = logging.getLogger(__name__)
_started = False
_lock = threading.Lock()
PURGE_EVERY_SECONDS = 6 * 3600


def _loop(interval_seconds):
    from django.core.management import call_command

    from .service import expire_due_broadcasts

    last_purge = None
    while True:
        time.sleep(interval_seconds)
        close_old_connections()
        try:
            expire_due_broadcasts()
            if last_purge is None or time.monotonic() - last_purge > PURGE_EVERY_SECONDS:
                last_purge = time.monotonic()
                call_command('purge_old_data', verbosity=0)
        except Exception:
            logger.exception('Maintenance sweep failed')
        finally:
            close_old_connections()


def start_background_maintenance(interval_seconds=15):
    global _started
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, args=(interval_seconds,), name='geoguard-maintenance', daemon=True).start()
