"""Bystander alerting: one-to-many warnings for people near restricted zones.

Channels
- web   Live WebSocket page (/alert/) and dashboards; works on a LAN or the
        laptop's own Wi-Fi hotspot without internet.
- push  Web Push to phones that subscribed once on /alert/ (page may be closed).
- sms   SMS to registered users who opted in.
- wifi  On-site agents rename a Wi-Fi hotspot so the warning appears in every
        nearby phone's Wi-Fi list. No app, no connection, no GPS needed.
- ble   On-site agents advertise a Bluetooth LE beacon with a compact payload
        for receiver apps.
"""
