"""Periodic housekeeping started by the ASGI server (not by manage.py).

Every 6 hours: data retention (purge_old_data with default retention).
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

    while True:
        close_old_connections()
        try:
            call_command('purge_old_data', verbosity=0)
        except Exception:
            logger.exception('Maintenance sweep failed')
        finally:
            close_old_connections()
        time.sleep(interval_seconds)


def start_background_maintenance(interval_seconds=PURGE_EVERY_SECONDS):
    global _started
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, args=(interval_seconds,), name='geoguard-maintenance', daemon=True).start()
