import React, { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Bell, BellOff, MapPin, Radio, Square } from 'lucide-react';
import { fetchZones, playAlertTone } from '../api';

function isInsideZone(latitude, longitude, coordinates) {
  let inside = false;

  for (let i = 0, j = coordinates.length - 1; i < coordinates.length; j = i++) {
    const [latI, lngI] = coordinates[i];
    const [latJ, lngJ] = coordinates[j];
    const crossesLatitude = (latI > latitude) !== (latJ > latitude);
    const crossingLongitude = ((lngJ - lngI) * (latitude - latI)) / (latJ - latI) + lngI;
    if (crossesLatitude && longitude < crossingLongitude) inside = !inside;
  }

  return inside;
}

function distanceToZoneBoundaryMeters(latitude, longitude, coordinates) {
  const metersPerDegreeLat = 110540;
  const metersPerDegreeLng = 111320 * Math.cos((latitude * Math.PI) / 180);
  let nearestDistance = Infinity;

  for (let i = 0; i < coordinates.length; i += 1) {
    const [startLat, startLng] = coordinates[i];
    const [endLat, endLng] = coordinates[(i + 1) % coordinates.length];
    const startX = (startLng - longitude) * metersPerDegreeLng;
    const startY = (startLat - latitude) * metersPerDegreeLat;
    const endX = (endLng - longitude) * metersPerDegreeLng;
    const endY = (endLat - latitude) * metersPerDegreeLat;
    const segmentX = endX - startX;
    const segmentY = endY - startY;
    const segmentLengthSquared = segmentX ** 2 + segmentY ** 2;
    const projection = segmentLengthSquared === 0
      ? 0
      : Math.max(0, Math.min(1, -(startX * segmentX + startY * segmentY) / segmentLengthSquared));
    const distance = Math.hypot(
      startX + projection * segmentX,
      startY + projection * segmentY
    );
    nearestDistance = Math.min(nearestDistance, distance);
  }

  return nearestDistance;
}

function findNearbyZone(latitude, longitude, zones) {
  let nearestWarning = null;

  for (const zone of zones) {
    if (!zone.is_active || !Array.isArray(zone.coordinates) || zone.coordinates.length < 3) continue;

    const inside = isInsideZone(latitude, longitude, zone.coordinates);
    const distance = inside
      ? 0
      : distanceToZoneBoundaryMeters(latitude, longitude, zone.coordinates);
    const threshold = Number(zone.warning_threshold_meters) || 500;

    if ((inside || distance <= threshold) && (!nearestWarning || distance < nearestWarning.distance)) {
      nearestWarning = { zone, distance, inside };
    }
  }

  return nearestWarning;
}

export default function NearbyWarningDemo() {
  const [monitoring, setMonitoring] = useState(false);
  const [status, setStatus] = useState('idle');
  const [location, setLocation] = useState(null);
  const [warning, setWarning] = useState(null);
  const [error, setError] = useState('');
  const [notificationStatus, setNotificationStatus] = useState('');
  const watchId = useRef(null);
  const lastAlertKey = useRef('');
  const zonesRef = useRef([]);

  const notify = async (title, body, tag) => {
    if (!('Notification' in window) || Notification.permission !== 'granted') return;

    try {
      if ('serviceWorker' in navigator) {
        const registration = await navigator.serviceWorker.getRegistration();
        if (registration) {
          await registration.showNotification(title, {
            body,
            icon: '/favicon.svg',
            tag,
            renotify: false,
            data: { url: window.location.href }
          });
        } else {
          new Notification(title, { body, tag });
        }
      } else {
        new Notification(title, { body, tag });
      }
      setNotificationStatus('Browser notifications are enabled.');
    } catch (notificationError) {
      console.error('Could not show browser notification:', notificationError);
      setNotificationStatus('Browser notification could not be displayed; the on-page warning remains available.');
    }
  };

  const requestNotificationPermission = async () => {
    if (!('Notification' in window)) {
      setNotificationStatus('This browser does not support system notifications; on-page warnings will still work.');
      return;
    }

    if (Notification.permission === 'default') {
      const permission = await Notification.requestPermission();
      if (permission !== 'granted') {
        setNotificationStatus('Notification permission was not granted; on-page warnings will still work.');
      }
    } else if (Notification.permission === 'denied') {
      setNotificationStatus('Notifications are blocked in browser settings; on-page warnings will still work.');
    }
  };

  const handlePosition = (position) => {
    const { latitude, longitude, accuracy } = position.coords;
    const nearby = findNearbyZone(latitude, longitude, zonesRef.current);
    setLocation({ latitude, longitude, accuracy });
    setWarning(nearby);
    setError('');

    if (!nearby) {
      setStatus('clear');
      lastAlertKey.current = '';
      return;
    }

    const level = nearby.inside ? 'inside' : 'approaching';
    const alertKey = `${nearby.zone.id}:${level}`;
    setStatus(level);

    if (alertKey !== lastAlertKey.current) {
      lastAlertKey.current = alertKey;
      const title = nearby.inside ? 'Restricted area warning' : 'Restricted area nearby';
      const body = nearby.inside
        ? `You appear to be inside ${nearby.zone.name}. Leave the area safely.`
        : `${nearby.zone.name} is about ${Math.round(nearby.distance)} m away. Do not enter; follow local signs and instructions.`;
      playAlertTone(nearby.inside ? 'violation' : 'warning');
      notify(title, body, `geoguard-zone-${nearby.zone.id}`);
    }
  };

  const stopMonitoring = () => {
    if (watchId.current !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchId.current);
      watchId.current = null;
    }
    setMonitoring(false);
    setStatus('idle');
    setLocation(null);
    setWarning(null);
    lastAlertKey.current = '';
  };

  const startMonitoring = async () => {
    setError('');

    if (!navigator.geolocation) {
      setError('Location services are not available in this browser.');
      return;
    }
    if (!window.isSecureContext) {
      setError('Location access requires HTTPS or localhost. Open this prototype on a secure connection.');
      return;
    }

    try {
      await requestNotificationPermission();
      const zones = await fetchZones();
      zonesRef.current = zones;
      if (!zones.some(zone => zone.is_active)) {
        setError('There are no active restricted zones to monitor. Add or activate a zone in the dashboard first.');
        return;
      }

      if ('serviceWorker' in navigator) {
        try {
          await navigator.serviceWorker.register('/sw.js');
        } catch (registrationError) {
          console.error('Could not register the notification service worker:', registrationError);
          setNotificationStatus('Background notification support could not be prepared; on-page warnings will still work.');
        }
      }

      setMonitoring(true);
      setStatus('waiting');
      watchId.current = navigator.geolocation.watchPosition(
        handlePosition,
        (geolocationError) => {
          setError(`Could not get your location: ${geolocationError.message}`);
          stopMonitoring();
        },
        { enableHighAccuracy: true, maximumAge: 5000, timeout: 15000 }
      );
    } catch (startError) {
      console.error('Could not start nearby warning demo:', startError);
      setError(startError.message || 'Could not start nearby alerts. Check the API and try again.');
    }
  };

  const previewWarning = async () => {
    setError('');
    try {
      await requestNotificationPermission();
      playAlertTone('warning');
      await notify(
        'GeoGuard test alert',
        'This is a prototype notification preview. It does not indicate your actual location.',
        'geoguard-test-preview'
      );
      setStatus('preview');
    } catch (previewError) {
      console.error('Could not preview the browser notification:', previewError);
      setError(previewError.message || 'Could not preview the browser notification.');
    }
  };

  useEffect(() => () => {
    if (watchId.current !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchId.current);
    }
  }, []);

  return (
    <section className="w-full max-w-7xl mx-auto px-4 sm:px-6 pb-10">
      <div className="rounded-3xl border border-amber-900/70 bg-amber-950/20 p-5 sm:p-7">
        <div className="flex flex-col gap-5 md:flex-row md:items-start md:justify-between">
          <div className="max-w-2xl">
            <div className="flex items-center gap-2 text-amber-300">
              <Radio className="h-5 w-5" />
              <span className="text-xs font-bold uppercase tracking-wider">Account-free phone prototype</span>
            </div>
            <h2 className="mt-2 text-xl font-bold text-white sm:text-2xl">Try a nearby-zone warning</h2>
            <p className="mt-2 text-sm leading-relaxed text-neutral-300">
              Open this page on a phone, allow location, and keep it open. It checks active GeoGuard zones on this device and
              can show a browser notification. No account or phone number is needed.
            </p>
            <p className="mt-2 text-xs leading-relaxed text-neutral-400">
              This is an opt-in demo, not a broadcast: it cannot alert phones that have not opened the page. Location works
              only on HTTPS or localhost, and browser background behavior varies.
            </p>
          </div>

          <div className="flex shrink-0 flex-col gap-2 sm:flex-row md:flex-col">
            <button
              type="button"
              onClick={monitoring ? stopMonitoring : startMonitoring}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-amber-300 px-4 py-3 text-sm font-bold text-black transition hover:bg-amber-200"
            >
              {monitoring ? <Square className="h-4 w-4" /> : <MapPin className="h-4 w-4" />}
              {monitoring ? 'Stop location alerts' : 'Enable nearby alerts'}
            </button>
            <button
              type="button"
              onClick={previewWarning}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-neutral-700 bg-neutral-900 px-4 py-3 text-sm font-semibold text-white transition hover:border-neutral-500"
            >
              {notificationStatus.includes('enabled')
                ? <Bell className="h-4 w-4" />
                : <BellOff className="h-4 w-4" />}
              Preview notification
            </button>
          </div>
        </div>

        {(status !== 'idle' || error || notificationStatus) && (
          <div className="mt-5 rounded-2xl border border-neutral-800 bg-black/40 p-4" aria-live="polite">
            {error ? (
              <p className="flex items-start gap-2 text-sm text-red-300">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                {error}
              </p>
            ) : status === 'waiting' ? (
              <p className="text-sm text-neutral-300">Waiting for a GPS fix…</p>
            ) : status === 'approaching' && warning ? (
              <p className="flex items-start gap-2 text-sm font-semibold text-amber-300">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                {warning.zone.name} is about {Math.round(warning.distance)} m away. Do not enter; follow local signs.
              </p>
            ) : status === 'inside' && warning ? (
              <p className="flex items-start gap-2 text-sm font-semibold text-red-300">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                You appear to be inside {warning.zone.name}. Leave safely and follow local instructions.
              </p>
            ) : status === 'clear' ? (
              <p className="text-sm font-semibold text-emerald-300">No active restricted zone is within its configured warning distance.</p>
            ) : status === 'preview' ? (
              <p className="text-sm font-semibold text-amber-200">Test notification requested. This is not a location-based warning.</p>
            ) : null}
            {location && (
              <p className="mt-2 text-xs text-neutral-500">
                GPS accuracy ±{Math.round(location.accuracy)} m
              </p>
            )}
            {notificationStatus && <p className="mt-2 text-xs text-neutral-400">{notificationStatus}</p>}
          </div>
        )}
      </div>
    </section>
  );
}
