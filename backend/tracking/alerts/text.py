"""Builds the human-readable texts and radio payloads for a broadcast.

Every channel has hard limits:
- Wi-Fi network name (SSID): at most 32 bytes. ASCII keeps it readable on
  every phone and avoids encoding issues in the Windows hotspot API.
- SMS: plain GSM-7 characters keep one segment = 160 chars (2 segments = 306).
- BLE legacy advertisement: ~20 bytes of manufacturer data on Windows.
"""

import re
import struct

SSID_MAX_BYTES = 32
SMS_MAX_CHARS = 306
TITLE_MAX = 80
MESSAGE_MAX = 320

BLE_MAGIC = b'GG'
BLE_VERSION = 1
BLE_MAX_BYTES = 20
LEVEL_CODES = {'INFO': b'I', 'WARNING': b'W', 'CRITICAL': b'C'}

_SSID_ALLOWED = re.compile(r"[^A-Za-z0-9 \-_.,:!()/+&#@'*]")
_MULTI_SPACE = re.compile(r'\s+')

# Typographic characters that would push an SMS out of the GSM-7 alphabet.
_GSM_REPLACEMENTS = {
    '‘': "'", '’': "'", '“': '"', '”': '"',
    '–': '-', '—': '-', '…': '...', ' ': ' ',
    '•': '*', '₹': 'Rs',
}
_GSM_BASIC = set(
    "@$\n\r !\"#%&'()*+,-./0123456789:;<=>?ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz_"
)

ZONE_TYPE_HINTS = {
    'CANTONMENT': 'Military / defence area',
    'DISASTER_AREA': 'Disaster or hazard area',
    'VIP_CORRIDOR': 'Reserved convoy corridor',
    'CAMPUS_RESTRICTED': 'Restricted campus area',
    'GENERAL': 'Restricted area',
}


def level_for_zone(zone):
    severity = getattr(zone, 'severity', 'HIGH') if zone else 'HIGH'
    if severity in ('CRITICAL', 'HIGH'):
        return 'CRITICAL' if severity == 'CRITICAL' else 'WARNING'
    return 'WARNING' if severity == 'MEDIUM' else 'INFO'


def clean_line(text, max_len):
    text = _MULTI_SPACE.sub(' ', str(text or '')).strip()
    return text[:max_len].rstrip()


def default_title(zone, trigger='MANUAL'):
    if trigger == 'AUTO_VIOLATION':
        return 'Unauthorised vehicle in restricted area'
    if zone is None:
        return 'Restricted area alert'
    return clean_line(f'Keep out: {zone.name}', TITLE_MAX)


def default_message(zone, trigger='MANUAL'):
    place = zone.name if zone is not None else 'the restricted area'
    if trigger == 'AUTO_VIOLATION':
        return clean_line(
            f'A vehicle has entered {place} without authorisation. Stay clear of moving vehicles '
            f'in and around the area and follow instructions from security staff.',
            MESSAGE_MAX,
        )
    kind = ZONE_TYPE_HINTS.get(getattr(zone, 'zone_type', 'GENERAL'), 'Restricted area')
    return clean_line(
        f'{kind}: {place} is closed to unauthorised people and vehicles. Do not enter. '
        f'Follow posted signs and instructions from security staff.',
        MESSAGE_MAX,
    )


def sanitize_ssid(text):
    """Return an ASCII SSID of at most 32 bytes (empty string if nothing usable)."""
    text = _SSID_ALLOWED.sub('', str(text or ''))
    text = _MULTI_SPACE.sub(' ', text).strip()
    return text.encode('ascii', 'ignore')[:SSID_MAX_BYTES].decode('ascii').strip()


def _fit_words(prefix, name):
    """prefix + as many whole words of name as fit in 32 bytes."""
    words = sanitize_ssid(name).split(' ')
    text = prefix.rstrip()
    for word in words:
        candidate = f'{text} {word}' if text != prefix.rstrip() else f'{prefix}{word}'
        if len(candidate) > SSID_MAX_BYTES:
            break
        text = candidate
    return text if text != prefix.rstrip() else ''


def default_ssid(zone, level='WARNING', trigger='MANUAL'):
    fallback = 'RESTRICTED ZONE AHEAD - KEEP OUT'
    if trigger == 'AUTO_VIOLATION':
        return 'ALERT: VEHICLE IN RESTRICTED AREA'[:SSID_MAX_BYTES].strip()
    if zone is None:
        return fallback
    prefixes = ['NO ENTRY - ', 'KEEP OUT: '] if level == 'CRITICAL' else ['RESTRICTED: ', 'KEEP OUT: ']
    name = sanitize_ssid(zone.name)
    for prefix in prefixes:
        if name and len(prefix + name) <= SSID_MAX_BYTES:
            return prefix + name
    shortened = _fit_words('KEEP OUT: ', name)
    return shortened if len(shortened) >= 16 else fallback


def to_gsm_text(text):
    out = []
    for char in str(text or ''):
        char = _GSM_REPLACEMENTS.get(char, char)
        for sub in char:
            out.append(sub if sub in _GSM_BASIC else '')
    return _MULTI_SPACE.sub(' ', ''.join(out)).strip()


def build_sms_text(site_name, title, message, public_base_url=''):
    body = f'{site_name} ALERT: {title}. {message}'
    if public_base_url:
        body = f'{body} Live updates: {public_base_url}/alert/'
    body = to_gsm_text(body)
    if len(body) > SMS_MAX_CHARS:
        body = body[:SMS_MAX_CHARS - 3].rstrip() + '...'
    return body


def build_ble_payload(broadcast_id, zone_id, level, short_text):
    """Compact manufacturer-data payload (see docs/BYSTANDER_ALERTS.md).

    Layout (little endian):
      0-1  'GG' magic
      2    version (1)
      3    level  'I' | 'W' | 'C'
      4-5  broadcast id (uint16, wraps)
      6-7  zone id (uint16, 0 = site-wide)
      8-   ASCII text, up to 12 bytes
    """
    header = BLE_MAGIC + bytes([BLE_VERSION]) + LEVEL_CODES.get(level, b'W')
    header += struct.pack('<HH', int(broadcast_id or 0) & 0xFFFF, int(zone_id or 0) & 0xFFFF)
    text = sanitize_ssid(short_text).encode('ascii', 'ignore')[: BLE_MAX_BYTES - len(header)]
    return (header + text).hex()


def parse_ble_payload(payload_hex):
    """Inverse of build_ble_payload (used by tests and receivers)."""
    data = bytes.fromhex(payload_hex)
    if len(data) < 8 or data[:2] != BLE_MAGIC:
        raise ValueError('Not a GeoGuard payload')
    broadcast_id, zone_id = struct.unpack('<HH', data[4:8])
    level = {v: k for k, v in LEVEL_CODES.items()}.get(data[3:4], 'WARNING')
    return {
        'version': data[2],
        'level': level,
        'broadcast_id': broadcast_id,
        'zone_id': zone_id,
        'text': data[8:].decode('ascii', 'ignore'),
    }
