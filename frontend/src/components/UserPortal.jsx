import React, { useCallback, useEffect, useRef, useState } from 'react';
import { MapContainer, Marker, Polygon, Polyline, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  Compass,
  Crosshair,
  Lock,
  Navigation,
  Power,
  Radio,
  ShieldAlert,
  ShieldCheck,
  Volume2,
  VolumeX,
} from 'lucide-react';
import BaseLayers from './map/BaseLayers';
import { fetchMyPermissions, notifyGeofenceAlert, sendLocationPing, unlockAlertAudio } from '../api';

const userMarkerIcon = L.divIcon({
  className: 'user-portal-marker',
  html: `
    <div style="position:relative;width:32px;height:32px;display:flex;align-items:center;justify-content:center;">
      <div style="width:28px;height:28px;border-radius:9999px;background:#0f1f3a;border:2px solid #ffffff;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 10px rgba(0,0,0,0.45);">
        <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="white">
          <polygon points="12 2 19 21 12 17 5 21 12 2"></polygon>
        </svg>
      </div>
    </div>
  `,
  iconSize: [32, 32],
  iconAnchor: [16, 16],
});

function MiniMapClick({ onMapClick }) {
  useMapEvents({
    click(e) {
      onMapClick(e.latlng.lat, e.latlng.lng);
    },
  });
  return null;
}

export default function UserPortal({
  currentUser,
  zones = [],
  driverAlert,
  soundEnabled,
  setSoundEnabled,
  onLocationSent,
}) {
  const assignedId = currentUser?.assigned_vehicle_number || '';
  const [permissions, setPermissions] = useState(null);
  const [isOnline, setIsOnline] = useState(true);
  const [deviceGpsActive, setDeviceGpsActive] = useState(false);
  const [deviceGpsError, setDeviceGpsError] = useState('');
  const [pingError, setPingError] = useState('');
  const [deviceCoords, setDeviceCoords] = useState(null);
  const [deviceAccuracy, setDeviceAccuracy] = useState(null);
  const watchIdRef = useRef(null);

  const [currentPos, setCurrentPos] = useState([15.4290, 75.0145]);
  const [routeGeometry, setRouteGeometry] = useState([]);
  const [hudState, setHudState] = useState({
    status: 'NORMAL',
    speed: 0,
    heading: 0,
    distance_to_boundary: null,
    straight_distance: null,
    eta_seconds: null,
    zone_name: '',
    access_reason: '',
    is_osrm_calculated: false,
  });

  useEffect(() => {
    fetchMyPermissions().then(setPermissions).catch(() => {});
  }, [currentUser?.assigned_vehicle_number]);

  useEffect(() => {
    if (!driverAlert) return;
    setHudState(prev => ({
      ...prev,
      status: driverAlert.status,
      distance_to_boundary: driverAlert.distance_to_boundary,
      straight_distance: driverAlert.straight_distance_meters ?? null,
      eta_seconds: driverAlert.eta_seconds,
      zone_name: driverAlert.zone_name || prev.zone_name,
      access_reason: driverAlert.access_reason || prev.access_reason,
      is_osrm_calculated: driverAlert.is_osrm_calculated ?? true,
    }));
    if (driverAlert.latitude && driverAlert.longitude) {
      setCurrentPos([driverAlert.latitude, driverAlert.longitude]);
    }
    if (driverAlert.route_geometry?.length >= 2) {
      setRouteGeometry(driverAlert.route_geometry);
    }
    if (driverAlert.status === 'VIOLATION_INSIDE' || driverAlert.status === 'APPROACHING_WARNING') {
      notifyGeofenceAlert(
        driverAlert.status === 'VIOLATION_INSIDE' ? 'violation' : 'warning',
        `${assignedId}:${driverAlert.zone_id || driverAlert.zone_name || ''}`,
        soundEnabled,
      );
    }
  }, [assignedId, driverAlert, soundEnabled]);

  const dispatchGpsPing = useCallback(async (lat, lng, speed = 0.0, heading = 0.0) => {
    if (!assignedId) {
      setPingError('No vehicle or tracking ID is linked to this account yet. Ask an administrator to assign one, or register with a vehicle/ID.');
      return;
    }
    setCurrentPos([lat, lng]);
    setHudState(prev => ({ ...prev, speed, heading }));
    try {
      const resp = await sendLocationPing({
        vehicle_number: assignedId,
        latitude: lat,
        longitude: lng,
        speed,
        heading,
      });
      setPingError('');
      if (resp) {
        setHudState(prev => ({
          ...prev,
          status: resp.status,
          distance_to_boundary: resp.distance_to_boundary,
          straight_distance: resp.straight_distance_meters ?? null,
          eta_seconds: resp.eta_seconds,
          zone_name: resp.zone_name || prev.zone_name,
          access_reason: resp.access_reason || '',
          is_osrm_calculated: resp.is_osrm_calculated,
        }));
        setRouteGeometry(resp.route_geometry?.length >= 2 ? resp.route_geometry : []);
        if (resp.status === 'VIOLATION_INSIDE' || resp.status === 'APPROACHING_WARNING') {
          notifyGeofenceAlert(
            resp.status === 'VIOLATION_INSIDE' ? 'violation' : 'warning',
            `${assignedId}:${resp.zone_id || resp.zone_name || ''}`,
            soundEnabled,
          );
        }
        if (onLocationSent) onLocationSent(resp);
      }
    } catch (err) {
      setPingError(err.message || 'Could not send GPS update.');
    }
  }, [assignedId, onLocationSent, soundEnabled]);

  useEffect(() => {
    if (!deviceGpsActive) {
      if (watchIdRef.current !== null) {
        navigator.geolocation.clearWatch(watchIdRef.current);
        watchIdRef.current = null;
      }
      return undefined;
    }
    if (!navigator.geolocation) {
      setDeviceGpsError('Geolocation is not supported by your browser.');
      setDeviceGpsActive(false);
      return undefined;
    }
    watchIdRef.current = navigator.geolocation.watchPosition(
      (position) => {
        const { latitude: lat, longitude: lng, accuracy } = position.coords;
        const speed = position.coords.speed ? position.coords.speed * 3.6 : 0.0;
        const heading = position.coords.heading || 0.0;
        setDeviceCoords({ lat, lng });
        setDeviceAccuracy(accuracy);
        setDeviceGpsError('');
        if (isOnline) dispatchGpsPing(lat, lng, speed, heading);
      },
      (err) => {
        if (err.code === 3) {
          setDeviceGpsError('Waiting for a GPS fix… move near a window or outdoors.');
          return;
        }
        setDeviceGpsError(err.code === 1
          ? 'Location permission is blocked. Allow location access in your browser settings.'
          : err.message);
        setDeviceGpsActive(false);
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 5000 }
    );
    return () => {
      if (watchIdRef.current !== null) {
        navigator.geolocation.clearWatch(watchIdRef.current);
        watchIdRef.current = null;
      }
    };
  }, [deviceGpsActive, dispatchGpsPing, isOnline]);

  const orgName = permissions?.organisation_name || currentUser?.organisation_name || 'GeoGuard Organization';
  const orgId = permissions?.organisation_id || currentUser?.organisation_id || '';
  const accessRoleName = permissions?.access_role_name || currentUser?.access_role_name || 'Basic / Unassigned';
  const isPerson = currentUser?.subject_type === 'PERSON';

  const bannerColors = hudState.status === 'VIOLATION_INSIDE'
    ? { background: '#c22a2a', color: '#ffffff', badgeBg: 'rgba(0,0,0,0.28)' }
    : hudState.status === 'APPROACHING_WARNING'
    ? { background: '#f59e0b', color: '#0f1b2d', badgeBg: 'rgba(15,27,45,0.12)' }
    : { background: '#ffffff', color: '#0f1b2d', badgeBg: '#eef1f5' };

  return (
    <div className="space-y-4 max-w-5xl mx-auto">
      {/* Organisation & Individual Identity Summary */}
      <div className="ent-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-[4px] bg-lime-950 text-lime-300 border border-lime-800">
            <Building2 className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold text-white">{orgName}</p>
            <p className="text-xs text-neutral-400">
              {currentUser?.full_name || currentUser?.username}
              {orgId ? ` · Organisation ID: ${orgId}` : ''}
              {assignedId ? ` · Tracking ID: ${assignedId}` : ''}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="ent-badge ent-badge-blue">Role: {accessRoleName}</span>
        </div>
      </div>

      {pingError && (
        <div className="ent-error" role="alert">{pingError}</div>
      )}

      {/* Geofence Warning / Violation Banner */}
      <div
        className="rounded-2xl border border-neutral-800 p-6 shadow-xl transition-all"
        style={{ background: bannerColors.background, color: bannerColors.color }}
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl" style={{ background: bannerColors.badgeBg }}>
              <Navigation className="w-6 h-6" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs uppercase font-bold tracking-widest flex items-center gap-1.5">
                  {hudState.status === 'VIOLATION_INSIDE' ? (
                    <><ShieldAlert className="w-4 h-4" /> Restricted Area Breach</>
                  ) : hudState.status === 'APPROACHING_WARNING' ? (
                    <><AlertTriangle className="w-4 h-4" /> Restricted Zone Ahead</>
                  ) : (
                    <><ShieldCheck className="w-4 h-4" /> All Clear</>
                  )}
                </span>
                {assignedId && (
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded font-semibold" style={{ background: bannerColors.badgeBg }}>
                    {assignedId}
                  </span>
                )}
              </div>
              <h2 className="text-lg sm:text-xl font-semibold mt-1">
                {hudState.status === 'VIOLATION_INSIDE'
                  ? `Unauthorised entry: ${hudState.zone_name}`
                  : hudState.status === 'APPROACHING_WARNING'
                  ? `${Math.round(hudState.distance_to_boundary || 0)} m to ${hudState.zone_name} — restricted for your role`
                  : 'Outside all restricted boundaries'}
              </h2>
              <p className="text-xs sm:text-sm mt-1 opacity-90">
                {hudState.status === 'VIOLATION_INSIDE'
                  ? (hudState.access_reason || 'Security has been notified and the incident is logged.')
                  : hudState.status === 'APPROACHING_WARNING'
                  ? (hudState.access_reason || `Estimated arrival: ${Math.round(hudState.eta_seconds || 0)} s.`)
                  : `Nearest restricted zone: ${hudState.distance_to_boundary != null ? `${Math.round(hudState.distance_to_boundary)} m` : 'none nearby'}.`}
              </p>
            </div>
          </div>

          <div className="flex sm:flex-col items-center sm:items-end justify-between shrink-0 gap-2">
            <button
              type="button"
              onClick={() => {
                if (!soundEnabled) unlockAlertAudio();
                setSoundEnabled(!soundEnabled);
              }}
              className="p-2.5 rounded-full transition"
              style={{ background: bannerColors.badgeBg }}
              aria-label={soundEnabled ? 'Mute alert sounds' : 'Enable alert sounds'}
            >
              {soundEnabled ? <Volume2 className="w-5 h-5" /> : <VolumeX className="w-5 h-5 opacity-70" />}
            </button>
            <span className="text-[11px] font-mono font-semibold px-2.5 py-1 rounded" style={{ background: bannerColors.badgeBg }}>
              {isPerson ? 'Walking distance' : hudState.is_osrm_calculated ? 'Road distance (OSRM)' : 'Road estimate'}
            </span>
          </div>
        </div>
      </div>

      {/* Telemetry & GPS Controls */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="ent-card p-5 flex flex-col items-center justify-center text-center">
          <p className="ent-kpi-label">Speed</p>
          <div className="my-2 flex items-baseline">
            <span className="text-4xl font-semibold text-white tabular">{Number(hudState.speed || 0).toFixed(0)}</span>
            <span className="text-sm font-semibold text-neutral-400 ml-1">km/h</span>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-neutral-400">
            <Compass className="w-3.5 h-3.5" />
            <span>Heading: {Math.round(hudState.heading || 0)}°</span>
          </div>
        </div>

        <div className="ent-card p-5 flex flex-col items-center justify-center text-center">
          <p className="ent-kpi-label">Distance to nearest barred zone</p>
          <div className="my-2 flex items-baseline">
            <span className="text-4xl font-semibold text-amber-400 tabular">
              {hudState.distance_to_boundary != null ? Math.round(hudState.distance_to_boundary) : '--'}
            </span>
            <span className="text-sm font-semibold text-neutral-400 ml-1">m</span>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-emerald-400 font-medium">
            <Clock className="w-3.5 h-3.5" />
            <span>ETA: {hudState.eta_seconds != null ? `${Math.round(hudState.eta_seconds)}s` : '--'}</span>
          </div>
          {!isPerson && hudState.straight_distance != null && hudState.distance_to_boundary != null && hudState.status !== 'VIOLATION_INSIDE' && (
            <p className="mt-2 text-[11px] text-neutral-400">
              Straight: {Math.round(hudState.straight_distance)} m · Road: {Math.round(hudState.distance_to_boundary)} m
            </p>
          )}
        </div>

        <div className="ent-card p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className={`w-2.5 h-2.5 rounded-full ${isOnline ? 'bg-emerald-400' : 'bg-red-500'}`} />
              <span className="text-xs font-bold uppercase tracking-wider text-white">
                {isOnline ? 'Location sharing enabled' : 'Sharing paused'}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setIsOnline(!isOnline)}
              className={`p-2 rounded-full transition ${
                isOnline ? 'bg-emerald-950 text-emerald-300 border border-emerald-700' : 'bg-red-950 text-red-300 border border-red-700'
              }`}
              title={isOnline ? 'Pause reporting' : 'Enable reporting'}
            >
              <Power className="w-4 h-4" />
            </button>
          </div>
          <p className="text-xs text-neutral-400 my-2">
            Updates are evaluated against {orgName}&apos;s restricted zones and your access role.
          </p>
          <button
            type="button"
            disabled={!assignedId}
            onClick={() => setDeviceGpsActive(!deviceGpsActive)}
            className={`w-full py-2.5 rounded-[4px] text-xs font-bold transition flex items-center justify-center gap-2 disabled:opacity-50 ${
              deviceGpsActive
                ? 'bg-red-600 text-[#ffffff]'
                : 'bg-lime-300 hover:bg-lime-200 text-black'
            }`}
          >
            <Radio className="w-4 h-4" />
            <span>{deviceGpsActive ? 'Stop Live Device GPS' : 'Share Live Device GPS'}</span>
          </button>
          {deviceGpsError && <p className="mt-2 ent-error text-[11px]">{deviceGpsError}</p>}
          {deviceGpsActive && deviceCoords && (
            <p className="mt-2 text-[11px] text-neutral-400 tabular">
              GPS: {deviceCoords.lat.toFixed(5)}, {deviceCoords.lng.toFixed(5)}
              {deviceAccuracy != null ? ` (±${Math.round(deviceAccuracy)}m)` : ''}
            </p>
          )}
        </div>
      </div>

      {/* Zone Permissions & Interactive Self-Check Map */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="ent-card overflow-hidden flex flex-col">
          <div className="ent-card-head">
            <div>
              <p className="ent-card-title">My zone permissions</p>
              <p className="ent-card-sub">Zones configured for your organisation and what your role allows right now.</p>
            </div>
          </div>
          <div className="max-h-72 overflow-y-auto">
            {!permissions ? (
              <p className="p-4 text-xs text-neutral-400">Loading permissions…</p>
            ) : permissions.zones.length === 0 ? (
              <p className="p-4 text-xs text-neutral-400">No active geofences configured yet.</p>
            ) : (
              <table className="ent-table">
                <thead>
                  <tr><th>Zone</th><th>Status</th><th>Rule / reason</th></tr>
                </thead>
                <tbody>
                  {permissions.zones.map(z => (
                    <tr key={z.zone}>
                      <td>
                        <p className="font-semibold">{z.zone_name}</p>
                        <p className="text-[11px] ent-muted">{z.zone_type_label}</p>
                      </td>
                      <td>
                        <span className={`ent-badge ${z.allowed ? 'ent-badge-green' : 'ent-badge-red'}`}>
                          {z.allowed ? <><CheckCircle2 className="h-3 w-3" /> Allowed</> : <><Lock className="h-3 w-3" /> Restricted</>}
                        </span>
                      </td>
                      <td className="ent-muted text-[11.5px]">{z.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>

        <div className="ent-card p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between pb-2 border-b border-neutral-800">
              <div className="flex items-center gap-2">
                <Crosshair className="w-4 h-4 text-lime-300" />
                <h3 className="text-sm font-semibold text-white">Interactive proximity map</h3>
              </div>
              <span className="text-[11px] font-mono text-neutral-400">Click map to check position</span>
            </div>
            <div className="mt-3 h-56 w-full rounded overflow-hidden border border-neutral-800 relative">
              <MapContainer center={currentPos} zoom={14} scrollWheelZoom={false} className="w-full h-full gg-map-satellite">
                <BaseLayers mode="satellite" />
                <MiniMapClick onMapClick={(lat, lng) => {
                  setDeviceGpsActive(false);
                  if (isOnline) dispatchGpsPing(lat, lng, 35.0, 90.0);
                }} />
                {zones.filter(z => z.is_active).map(z => (
                  <Polygon key={z.id} positions={z.coordinates}
                    pathOptions={{ color: z.color || '#dc2626', fillOpacity: 0.25, weight: 2 }} />
                ))}
                {routeGeometry.length >= 2 && (
                  <Polyline positions={routeGeometry} pathOptions={{
                    color: hudState.status === 'APPROACHING_WARNING' ? '#f59e0b' : hudState.status === 'VIOLATION_INSIDE' ? '#c22a2a' : '#1d5fc4',
                    weight: 3, opacity: 0.9, dashArray: '7 5',
                  }} />
                )}
                <Marker position={currentPos} icon={userMarkerIcon} />
              </MapContainer>
            </div>
          </div>
          <div className="pt-2.5 flex justify-between text-[11px] text-neutral-500 font-mono">
            <span>Lat: {currentPos[0].toFixed(5)}</span>
            <span>Lng: {currentPos[1].toFixed(5)}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
