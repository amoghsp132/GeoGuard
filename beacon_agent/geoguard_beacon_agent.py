#!/usr/bin/env python3
"""GeoGuard on-site beacon agent.

Runs on a Windows computer placed near a restricted zone (a laptop, mini PC or
the security desk PC). It polls the GeoGuard server and, while an alert that
uses the "wifi" or "ble" channel is active, drives this computer's radios:

* Wi-Fi: Windows Mobile Hotspot is started with the warning text as its
  network name (SSID). Every phone nearby lists it in its Wi-Fi networks
  without connecting, without an app and without GPS. The original hotspot
  name/password are restored when the alert ends.
* Bluetooth LE: a manufacturer-data advertisement carrying a compact alert
  payload (see docs/BYSTANDER_ALERTS.md) for receiver apps and scanners.

Only the Python standard library is used. Python 3.8+.

    python geoguard_beacon_agent.py                  # uses agent_config.json next to this file
    python geoguard_beacon_agent.py --config other.json
    python geoguard_beacon_agent.py --self-test      # check the radios and exit
    python geoguard_beacon_agent.py --simulate       # fake radios (testing without hardware)
"""

import argparse
import atexit
import base64
import json
import logging
import logging.handlers
import os
import platform
import queue
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

VERSION = '1.0.0'
HERE = Path(__file__).resolve().parent
SCRIPTS = HERE / 'scripts'
STATE_DIR = HERE / 'state'
IS_WINDOWS = os.name == 'nt'
CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0
CAPABILITY_REFRESH_SECONDS = 300
MAX_BACKOFF_SECONDS = 30

log = logging.getLogger('geoguard.agent')


def utcnow():
    return datetime.now(timezone.utc)


def parse_iso(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None


def powershell_exe():
    """Windows PowerShell 5.1 (pwsh 7 cannot load Windows Runtime types)."""
    system_root = os.environ.get('SystemRoot', r'C:\Windows')
    candidate = Path(system_root) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    return str(candidate) if candidate.exists() else 'powershell.exe'


def run_ps_json(script, args, timeout=60):
    """Run a PowerShell script that prints one JSON object on its last line."""
    cmd = [powershell_exe(), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
           '-File', str(SCRIPTS / script)] + args
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace',
                              timeout=timeout, creationflags=CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        return {'ok': False, 'available': False, 'detail': f'{script} timed out'}
    except OSError as exc:
        return {'ok': False, 'available': False, 'detail': f'Could not start PowerShell: {exc}'}
    lines = [line for line in (proc.stdout or '').splitlines() if line.strip().startswith('{')]
    if not lines:
        detail = (proc.stderr or proc.stdout or 'no output').strip().splitlines()
        return {'ok': False, 'available': False, 'detail': f'{script}: ' + (detail[-1] if detail else 'no output')}
    try:
        return json.loads(lines[-1])
    except ValueError:
        return {'ok': False, 'available': False, 'detail': f'{script} returned invalid JSON'}


# ---------------------------------------------------------------------------
# Radios
# ---------------------------------------------------------------------------

class WifiBeacon:
    """Windows Mobile Hotspot used as a one-to-many SSID beacon."""

    def __init__(self, enabled, simulate=False):
        self.enabled = enabled
        self.simulate = simulate
        self.backup_path = STATE_DIR / 'hotspot_backup.json'
        self.current = None          # (ssid, passphrase) currently applied
        self.state = {'state': 'off'}
        self.last_attempt = 0.0

    def probe(self):
        if not self.enabled:
            return {'available': False, 'detail': 'Disabled in agent_config.json'}
        if self.simulate:
            return {'available': True, 'detail': 'Simulated Wi-Fi radio'}
        if not IS_WINDOWS:
            return {'available': False, 'detail': 'Wi-Fi beacon requires Windows Mobile Hotspot'}
        result = run_ps_json('wifi_beacon.ps1', ['-Action', 'probe'])
        return {k: result.get(k) for k in ('available', 'detail', 'state', 'ssid', 'clients') if k in result}

    def _config_b64(self, payload):
        return base64.b64encode(json.dumps(payload).encode('utf-8')).decode('ascii')

    def apply(self, ssid, passphrase):
        desired = (ssid, passphrase or None)
        if self.current == desired and self.state.get('state') == 'on':
            return
        # Do not hammer Windows if starting keeps failing.
        if self.state.get('state') == 'error' and time.monotonic() - self.last_attempt < 20:
            return
        self.last_attempt = time.monotonic()
        if self.simulate:
            log.info('[simulated] Wi-Fi SSID now "%s"', ssid)
            self.current, self.state = desired, {'state': 'on', 'ssid': ssid, 'detail': 'simulated'}
            return
        if not IS_WINDOWS:
            self.state = {'state': 'unsupported', 'detail': 'Not Windows'}
            return
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        result = run_ps_json('wifi_beacon.ps1', ['-Action', 'start', '-ConfigB64', self._config_b64({
            'ssid': ssid, 'passphrase': passphrase or '', 'backupPath': str(self.backup_path),
        })])
        if result.get('ok'):
            self.current = desired
            self.state = {'state': 'on', 'ssid': ssid, 'detail': result.get('detail', '')}
            log.info('Wi-Fi beacon on: "%s"', ssid)
        else:
            self.current = None
            self.state = {'state': 'error', 'detail': result.get('detail', 'unknown error')}
            log.error('Wi-Fi beacon failed: %s', self.state['detail'])

    def clear(self):
        if self.current is None and not self.backup_path.exists():
            self.state = {'state': 'off'}
            return
        if self.simulate:
            log.info('[simulated] Wi-Fi beacon off')
        elif IS_WINDOWS:
            result = run_ps_json('wifi_beacon.ps1', ['-Action', 'stop', '-ConfigB64', self._config_b64({
                'backupPath': str(self.backup_path),
            })])
            if result.get('ok'):
                log.info('Wi-Fi beacon off; original hotspot settings restored')
            else:
                log.error('Could not stop the Wi-Fi beacon: %s', result.get('detail'))
                self.state = {'state': 'error', 'detail': result.get('detail', '')}
                self.current = None
                return
        self.current = None
        self.state = {'state': 'off'}


class BleBeacon:
    """Bluetooth LE manufacturer-data advertisement (runs while the process lives)."""

    def __init__(self, enabled, simulate=False):
        self.enabled = enabled
        self.simulate = simulate
        self.proc = None
        self.current = None          # (company_id, payload_hex)
        self.state = {'state': 'off'}
        self.lines = queue.Queue()
        self.last_attempt = 0.0

    def probe(self):
        if not self.enabled:
            return {'available': False, 'detail': 'Disabled in agent_config.json'}
        if self.simulate:
            return {'available': True, 'detail': 'Simulated BLE radio'}
        if not IS_WINDOWS:
            return {'available': False, 'detail': 'BLE beacon requires Windows Bluetooth LE APIs'}
        result = run_ps_json('ble_beacon.ps1', ['-Action', 'probe'], timeout=30)
        return {k: result.get(k) for k in ('available', 'detail', 'peripheral_supported') if k in result}

    def _reader(self, proc):
        for line in proc.stdout:
            self.lines.put(line.strip())

    def _drain(self):
        last = None
        while True:
            try:
                line = self.lines.get_nowait()
            except queue.Empty:
                return last
            if line.startswith('{'):
                try:
                    last = json.loads(line)
                except ValueError:
                    pass

    def apply(self, company_id, payload_hex):
        desired = (int(company_id), payload_hex)
        if self.current == desired and (self.simulate or (self.proc and self.proc.poll() is None)):
            update = self._drain()
            if update:
                self.state = {'state': 'on' if update.get('status') == 'Started' else update.get('status', 'on'),
                              'detail': update.get('detail', '')}
            return
        if self.state.get('state') == 'error' and time.monotonic() - self.last_attempt < 20:
            return
        self.last_attempt = time.monotonic()
        self.clear()
        if self.simulate:
            log.info('[simulated] BLE advertising company=0x%04X payload=%s', desired[0], payload_hex)
            self.current, self.state = desired, {'state': 'on', 'detail': 'simulated'}
            return
        if not IS_WINDOWS:
            self.state = {'state': 'unsupported', 'detail': 'Not Windows'}
            return
        cmd = [powershell_exe(), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
               '-File', str(SCRIPTS / 'ble_beacon.ps1'), '-Action', 'advertise',
               '-CompanyId', str(desired[0]), '-PayloadHex', payload_hex]
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                         encoding='utf-8', errors='replace', creationflags=CREATE_NO_WINDOW)
        except OSError as exc:
            self.state = {'state': 'error', 'detail': f'Could not start PowerShell: {exc}'}
            return
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()
        deadline = time.monotonic() + 15
        status = None
        while time.monotonic() < deadline and self.proc.poll() is None:
            update = self._drain()
            if update:
                status = update
                if update.get('status') in ('Started', 'Waiting') or update.get('ok') is False:
                    break
            time.sleep(0.2)
        if self.proc.poll() is not None or (status and status.get('ok') is False):
            detail = (status or {}).get('detail') or 'BLE advertiser exited'
            self.state = {'state': 'error', 'detail': detail}
            log.error('BLE beacon failed: %s', detail)
            self.clear(keep_state=True)
            return
        self.current = desired
        self.state = {'state': 'on', 'detail': (status or {}).get('status', 'starting')}
        log.info('BLE beacon on (company 0x%04X, %s)', desired[0], payload_hex)

    def clear(self, keep_state=False):
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self.proc = None
            log.info('BLE beacon off')
        elif self.simulate and self.current:
            log.info('[simulated] BLE beacon off')
        self.current = None
        if not keep_state:
            self.state = {'state': 'off'}


# ---------------------------------------------------------------------------
# Agent
# ---------------------------------------------------------------------------

class Agent:
    def __init__(self, config, simulate=False):
        self.server = config['server_url'].rstrip('/')
        self.key = config['agent_key']
        self.poll_seconds = max(1, int(config.get('poll_seconds', 3)))
        self.ssl_context = None
        if config.get('ca_file'):
            self.ssl_context = ssl.create_default_context(cafile=config['ca_file'])
        self.wifi = WifiBeacon(bool(config.get('wifi', {}).get('enabled', True)), simulate)
        self.ble = BleBeacon(bool(config.get('ble', {}).get('enabled', True)), simulate)
        self.capabilities = {}
        self.capabilities_at = 0.0
        self.applied_id = None
        self.applied_expires = None
        self.stopping = threading.Event()
        self.cleaned_up = False

    def refresh_capabilities(self, force=False):
        if force or time.monotonic() - self.capabilities_at > CAPABILITY_REFRESH_SECONDS:
            self.capabilities = {'wifi': self.wifi.probe(), 'ble': self.ble.probe()}
            self.capabilities_at = time.monotonic()
            log.info('Radios: wifi=%s, ble=%s', self.capabilities['wifi'].get('detail'),
                     self.capabilities['ble'].get('detail'))

    def heartbeat(self):
        body = json.dumps({
            'agent_version': VERSION,
            'hostname': socket.gethostname(),
            'platform': f'{platform.system()} {platform.release()}',
            'capabilities': self.capabilities,
            'radio_state': {'wifi': self.wifi.state, 'ble': self.ble.state},
            'applied_broadcast_id': self.applied_id,
        }).encode('utf-8')
        request = urllib.request.Request(
            self.server + '/api/agent/heartbeat/', data=body, method='POST',
            headers={'Content-Type': 'application/json', 'X-GeoGuard-Agent-Key': self.key,
                     'User-Agent': f'GeoGuardBeaconAgent/{VERSION}'})
        with urllib.request.urlopen(request, timeout=15, context=self.ssl_context) as response:
            return json.loads(response.read().decode('utf-8'))

    def reconcile(self, desired):
        broadcast = (desired or {}).get('broadcast')
        if not broadcast:
            if self.applied_id is not None:
                log.info('No active radio alert; turning beacons off')
            self.wifi.clear()
            self.ble.clear()
            self.applied_id = None
            self.applied_expires = None
            return
        if broadcast['id'] != self.applied_id:
            log.info('Applying alert #%s: %s', broadcast['id'], broadcast.get('title'))
        wifi, ble = broadcast.get('wifi'), broadcast.get('ble')
        if wifi and self.capabilities.get('wifi', {}).get('available'):
            self.wifi.apply(wifi['ssid'], wifi.get('passphrase'))
        else:
            self.wifi.clear()
        if ble and self.capabilities.get('ble', {}).get('available'):
            self.ble.apply(ble['company_id'], ble['payload_hex'])
        else:
            self.ble.clear()
        self.applied_id = broadcast['id']
        self.applied_expires = parse_iso(broadcast.get('expires_at'))

    def failsafe(self):
        """Server unreachable: keep the current alert only until it expires."""
        if self.applied_expires and utcnow() >= self.applied_expires:
            log.warning('Server unreachable and alert #%s expired; turning beacons off', self.applied_id)
            self.reconcile({'broadcast': None})

    def cleanup(self):
        if self.cleaned_up:
            return
        self.cleaned_up = True
        log.info('Shutting down: turning beacons off')
        try:
            self.ble.clear()
        finally:
            self.wifi.clear()

    def run(self, once=False):
        self.refresh_capabilities(force=True)
        backoff = self.poll_seconds
        while not self.stopping.is_set():
            try:
                reply = self.heartbeat()
                backoff = self.poll_seconds
                before = (self.applied_id, json.dumps([self.wifi.state, self.ble.state], sort_keys=True))
                self.reconcile(reply.get('desired'))
                after = (self.applied_id, json.dumps([self.wifi.state, self.ble.state], sort_keys=True))
                interval = max(1, int(reply.get('poll_seconds', self.poll_seconds)))
                if before != after:
                    interval = 0.3   # report the new radio state to the dashboard right away
            except urllib.error.HTTPError as exc:
                if exc.code == 401:
                    log.error('Server rejected the agent key (disabled, deleted or rotated). Turning beacons off.')
                    self.reconcile({'broadcast': None})
                else:
                    log.warning('Server returned HTTP %s', exc.code)
                    self.failsafe()
                interval = backoff = min(MAX_BACKOFF_SECONDS, backoff * 2)
            except (urllib.error.URLError, OSError, ValueError) as exc:
                log.warning('Cannot reach %s (%s); retrying in %ss', self.server, exc, backoff)
                self.failsafe()
                interval = backoff = min(MAX_BACKOFF_SECONDS, backoff * 2)
            if once:
                return
            self.refresh_capabilities()
            self.stopping.wait(interval)


def load_config(path):
    try:
        config = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        sys.exit(f'Config file not found: {path}\nCreate it with: python manage.py create_beacon_node '
                 f'--name "My beacon" --write-config "{path}"')
    except ValueError as exc:
        sys.exit(f'Config file {path} is not valid JSON: {exc}')
    for key in ('server_url', 'agent_key'):
        if not config.get(key):
            sys.exit(f'"{key}" is missing in {path}')
    if not str(config['server_url']).startswith(('http://', 'https://')):
        sys.exit('server_url must start with http:// or https://')
    return config


def setup_logging(verbose):
    level = logging.DEBUG if verbose else logging.INFO
    fmt = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
    root = logging.getLogger()
    root.setLevel(level)
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    root.addHandler(console)
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(STATE_DIR / 'agent.log', maxBytes=1_000_000,
                                                            backupCount=3, encoding='utf-8')
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)
    except OSError:
        pass


def install_shutdown_handlers(agent):
    def stop(*_):
        agent.stopping.set()

    signal.signal(signal.SIGINT, stop)
    if hasattr(signal, 'SIGTERM'):
        signal.signal(signal.SIGTERM, stop)
    if hasattr(signal, 'SIGBREAK'):
        signal.signal(signal.SIGBREAK, stop)
    atexit.register(agent.cleanup)

    if IS_WINDOWS:
        # Closing the console window: Windows gives ~5 s to clean up.
        import ctypes

        handler_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_uint)

        def on_console_event(event):
            if event in (2, 5, 6):  # CTRL_CLOSE, CTRL_LOGOFF, CTRL_SHUTDOWN
                agent.stopping.set()
                agent.cleanup()
            return False

        agent._console_handler = handler_type(on_console_event)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(agent._console_handler, True)


def main():
    parser = argparse.ArgumentParser(description='GeoGuard on-site Wi-Fi/BLE beacon agent')
    parser.add_argument('--config', default=str(HERE / 'agent_config.json'))
    parser.add_argument('--self-test', action='store_true', help='Probe the radios, print JSON and exit')
    parser.add_argument('--simulate', action='store_true', help='Fake radios (log only)')
    parser.add_argument('--once', action='store_true', help='Send one heartbeat and exit')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args()
    setup_logging(args.verbose)

    if args.self_test:
        wifi, ble = WifiBeacon(True, args.simulate), BleBeacon(True, args.simulate)
        print(json.dumps({'agent_version': VERSION, 'platform': platform.platform(),
                          'wifi': wifi.probe(), 'ble': ble.probe()}, indent=2))
        return

    config = load_config(args.config)
    agent = Agent(config, simulate=args.simulate)
    install_shutdown_handlers(agent)
    log.info('GeoGuard beacon agent %s -> %s%s', VERSION, agent.server, ' (simulated radios)' if args.simulate else '')
    try:
        agent.run(once=args.once)
    finally:
        if not args.once:
            agent.cleanup()


if __name__ == '__main__':
    main()
