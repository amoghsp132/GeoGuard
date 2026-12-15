import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { MapContainer, Marker, Polygon, Polyline, Tooltip, useMap, useMapEvents } from 'react-leaflet';
import L from 'leaflet';
import {
  Activity,
  AlertTriangle,
  Car,
  CheckCircle2,
  Clock,
  Crosshair,
  Gauge,
  Layers,
  MapPin,
  Minus,
  Navigation,
  Pause,
  Play,
  Plus,
  Radio,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  StepForward,
  Timer,
  Volume2,
  VolumeX,
  X,
  User as UserIcon,
} from 'lucide-react';
import BaseLayers from './map/BaseLayers';
import { LineChart, SparkBars } from './charts/MiniCharts';
import {
  acknowledgeViolation,
  fetchDashboardAnalytics,
  resolveViolation,
  sendLocationPing,
  unlockAlertAudio,
} from '../api';

const DHARWAD_CENTER = [15.437, 75.015];
const ZONE_TYPE_LABEL = {
  CANTONMENT: 'Cantonment',
  DISASTER_AREA: 'Disaster area',
  VIP_CORRIDOR: 'VIP corridor',
  RESTRICTED_PERIMETER: 'Perimeter',
  GENERAL: 'General',
};
const STATUS = {
  VIOLATION_INSIDE: { label: 'Inside zone', color: '#c22a2a', text: 'text-red-400', chip: 'bg-red-500/15 text-red-300 border-red-500/30' },
  APPROACHING_WARNING: { label: 'Approaching', color: '#d08a12', text: 'text-amber-400', chip: 'bg-amber-400/15 text-amber-300 border-amber-400/30' },
  NORMAL: { label: 'Normal', color: '#16935f', text: 'text-emerald-400', chip: 'bg-emerald-950 text-emerald-300 border-emerald-700' },
};

function timeAgo(iso, now) {
  if (!iso) return '';
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

const PERSON_SVG = '<svg width="13" height="13" viewBox="0 0 24 24" fill="#ffffff"><circle cx="12" cy="7" r="4"/><path d="M4 21c0-4.4 3.6-8 8-8s8 3.6 8 8z"/></svg>';

function vehicleIcon(status, heading = 0, selected = false, isPerson = false) {
  const st = STATUS[status] || STATUS.NORMAL;
  const pulse = status === 'VIOLATION_INSIDE' ? 'pulsing-violation' : status === 'APPROACHING_WARNING' ? 'pulsing-warning' : '';
  const fg = '#ffffff';
  const ring = selected ? `box-shadow:0 0 0 2px #ffffff,0 0 0 5px ${st.color};` : 'box-shadow:0 0 0 2px #ffffff,0 1px 4px rgba(15,27,45,.45);';
  if (isPerson) {
    return L.divIcon({
      className: 'custom-vehicle-marker',
      html: `<div style="position:relative;width:28px;height:28px;display:flex;align-items:center;justify-content:center">
        <div class="${pulse}" style="position:absolute;inset:2px;border-radius:4px"></div>
        <div style="width:22px;height:22px;border-radius:4px;background:${st.color};${ring}display:flex;align-items:center;justify-content:center">${PERSON_SVG}</div></div>`,
      iconSize: [28, 28],
      iconAnchor: [14, 14],
    });
  }
  return L.divIcon({
    className: 'custom-vehicle-marker',
    html: `<div style="position:relative;width:30px;height:30px;display:flex;align-items:center;justify-content:center">
      <div class="${pulse}" style="position:absolute;inset:2px;border-radius:9999px"></div>
      <div style="width:24px;height:24px;border-radius:9999px;background:${st.color};${ring}display:flex;align-items:center;justify-content:center;transform:rotate(${heading}deg)">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="${fg}"><polygon points="12 2 19 21 12 17 5 21 12 2"/></svg>
      </div></div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });
}

function riskScore(vehicle) {
  if (vehicle.current_status === 'VIOLATION_INSIDE') return Math.min(99, 90 + Math.round((vehicle.current_speed || 0) / 10));
  if (vehicle.current_status === 'APPROACHING_WARNING') {
    const d = vehicle.distance_to_nearest_zone ?? 500;
    return Math.max(50, Math.min(89, Math.round(89 - d / 15)));
  }
  return null;
}

/** Imperative map helpers: fit to zones once, fly to search/selection targets. */
// Keep zones clear of the floating side panels on wide screens.
function fitPadding() {
  return window.innerWidth >= 1024
    ? { paddingTopLeft: [380, 50], paddingBottomRight: [360, 50] }
    : { padding: [30, 30] };
}

function MapClickTester({ enabled, onPick }) {
  useMapEvents({
    click(e) {
      if (enabled) onPick(e.latlng.lat, e.latlng.lng);
    },
  });
  return null;
}

function MapController({ zones, focus, mapRef }) {
  const map = useMap();
  const fittedZones = useRef('');
  useEffect(() => { mapRef.current = map; }, [map, mapRef]);
  useEffect(() => {
    if (focus) return;
    const active = zones.filter(z => z.is_active);
    const key = active.map(zone => zone.id).join(',');
    if (!key || fittedZones.current === key) return;
    const pts = active.flatMap(z => z.coordinates || []);
    if (pts.length >= 3) {
      map.fitBounds(L.latLngBounds(pts), { ...fitPadding(), maxZoom: 16 });
      fittedZones.current = key;
    }
  }, [zones, focus, map]);
  useEffect(() => {
    if (!focus) return;
    if (focus.type === 'zone' && focus.item.coordinates?.length) {
      map.flyToBounds(L.latLngBounds(focus.item.coordinates), { ...fitPadding(), maxZoom: 17, duration: 0.8 });
    } else if (focus.type === 'incident') {
      const latitude = focus.item.current_latitude ?? focus.item.latitude;
      const longitude = focus.item.current_longitude ?? focus.item.longitude;
      if (latitude == null || longitude == null) return;
      map.flyTo([Number(latitude), Number(longitude)], 19, { duration: 0.8 });
    } else if (focus.type === 'vehicle' && focus.item.current_latitude != null) {
      map.flyTo([focus.item.current_latitude, focus.item.current_longitude], 18, { duration: 0.8 });
    }
  }, [focus, map]);
  return null;
}

function Panel({ title, icon: Icon, action, children, className = '' }) {
  return (
    <section className={`gg-panel p-3.5 ${className}`}>
      <div className="mb-2.5 flex items-center justify-between">
        <h2 className="flex items-center gap-2 text-[12.5px] font-semibold text-neutral-100">
          {Icon && <Icon className="h-3.5 w-3.5 text-neutral-400" />}{title}
        </h2>
        {action}
      </div>
      {children}
    </section>
  );
}

function Counter({ icon: Icon, label, value, tone = 'text-white' }) {
  return (
    <div className="min-w-0">
      <p className="flex items-center gap-1.5 truncate text-[10.5px] text-neutral-400"><Icon className="h-3 w-3 shrink-0" />{label}</p>
      <p className={`mt-0.5 text-base font-semibold tabular ${tone}`}>{value}</p>
    </div>
  );
}

export default function LiveMap({
  zones = [],
  vehicles = [],
  violations = [],
  presetRoutes = [],
  latestAlert,
  soundEnabled,
  setSoundEnabled,
  onRefresh,
  focusTarget,
}) {
  const mapRef = useRef(null);
  const [basemap, setBasemap] = useState('satellite');
  const [analytics, setAnalytics] = useState(null);
  const [queueFilter, setQueueFilter] = useState('ALL');
  const [selectedId, setSelectedId] = useState(null);
  const [dismissedFocusAt, setDismissedFocusAt] = useState(0);
  const [focus, setFocus] = useState(null);
  const [feed, setFeed] = useState([]);
  const [now, setNow] = useState(() => Date.now());
  const [busyId, setBusyId] = useState(null);

  // Bundled Route Simulator & GPS Test state
  const [simOpen, setSimOpen] = useState(false);
  const [selectedRouteId, setSelectedRouteId] = useState('');
  const [simStep, setSimStep] = useState(0);
  const [simPlaying, setSimPlaying] = useState(false);
  const [clickPingMode, setClickPingMode] = useState(false);
  const [simFeedback, setSimFeedback] = useState('');
  const [selectedSite, setSelectedSite] = useState(null);

  const siteNames = useMemo(() => [...new Set(
    [...zones, ...vehicles].map(item => item.organisation_name).filter(Boolean)
  )].sort(), [zones, vehicles]);
  // The latest active local selection or header focus wins.
  const activeFocus = [focus, focusTarget]
    .filter(item => item && (item !== focusTarget || item.at > dismissedFocusAt))
    .sort((a, b) => b.at - a.at)[0] || null;
  const activeSite = activeFocus?.type === 'incident' && activeFocus.item.organisation_name
    ? activeFocus.item.organisation_name
    : selectedSite ?? (siteNames.includes('SDMCET Campus') ? 'SDMCET Campus' : '');
  const activeSiteId = activeSite
    ? zones.find(zone => zone.organisation_name === activeSite)?.organisation
      ?? vehicles.find(vehicle => vehicle.organisation_name === activeSite)?.organisation
    : null;
  const activeZones = zones.filter(z => z.is_active
    && (!activeSite || z.organisation_name === activeSite));
  const located = vehicles.filter(v => v.current_latitude != null && v.current_longitude != null
    && (!activeSite || v.organisation_name === activeSite));

  const loadAnalytics = useCallback(() => {
    fetchDashboardAnalytics(activeSiteId).then(setAnalytics).catch(() => {});
  }, [activeSiteId]);

  useEffect(() => {
    loadAnalytics();
    const timer = setInterval(() => { loadAnalytics(); setNow(Date.now()); }, 15000);
    return () => clearInterval(timer);
  }, [loadAnalytics]);

  useEffect(() => {
    if (latestAlert) loadAnalytics();
  }, [latestAlert, loadAnalytics]);

  // Live feed: new warnings and breaches.
  useEffect(() => {
    if (!latestAlert || latestAlert.status === 'NORMAL') return;
    const key = latestAlert.violation_id
      ? `v:${latestAlert.violation_id}`
      : `${latestAlert.vehicle_number}:${latestAlert.status}:${latestAlert.zone_id}`;
    setFeed(prev => {
      if (prev[0]?.key === key) return prev;
      return [{
        key, kind: latestAlert.status, at: latestAlert.timestamp || new Date().toISOString(),
        vehicle_number: latestAlert.vehicle_number,
        organisation_name: latestAlert.organisation_name,
        title: latestAlert.status === 'VIOLATION_INSIDE' ? `${latestAlert.vehicle_number} entered ${latestAlert.zone_name}` : `${latestAlert.vehicle_number} approaching ${latestAlert.zone_name}`,
        detail: latestAlert.status === 'VIOLATION_INSIDE'
          ? 'Incident logged · security notified'
          : `${Math.round(latestAlert.distance_to_boundary || 0)} m by road · ETA ${Math.round(latestAlert.eta_seconds || 0)} s`,
      }, ...prev].slice(0, 12);
    });
  }, [latestAlert]);

  const feedItems = useMemo(() => {
    if (feed.length) {
      return activeSite ? feed.filter(item => {
        const incident = violations.find(v => `v:${v.id}` === item.key)
          || vehicles.find(v => v.vehicle_number === item.vehicle_number);
        return (item.organisation_name || incident?.organisation_name) === activeSite;
      }) : feed;
    }
    return violations.slice(0, 6).map(v => ({
      key: `v:${v.id}`, vehicle_number: v.vehicle_number,
      kind: v.status === 'RESOLVED' ? 'RESOLVED' : 'VIOLATION_INSIDE', at: v.timestamp,
      organisation_name: v.organisation_name,
      title: `${v.vehicle_number} in ${v.zone_name}`,
      detail: `${v.status.toLowerCase()} · ${Number(v.speed || 0).toFixed(0)} km/h`,
    })).filter(item => !activeSite || item.organisation_name === activeSite);
  }, [activeSite, feed, vehicles, violations]);

  const focusedIncidentVehicle = activeFocus?.type === 'incident'
    ? located.find(v => v.vehicle_number === activeFocus.item.vehicle_number)?.id
    : null;
  const effectiveSelectedId = focusedIncidentVehicle ?? (selectedId !== null && selectedId !== -1
    ? selectedId
    : ((focusTarget?.type === 'vehicle' || focusTarget?.type === 'incident')
      && activeFocus === focusTarget && focusTarget.at > dismissedFocusAt
      ? focusTarget.type === 'vehicle' ? focusTarget.item.id : located.find(v => v.vehicle_number === focusTarget.item.vehicle_number)?.id
      : null));
  const selected = located.find(v => v.id === effectiveSelectedId) || null;

  const activeRoute = useMemo(
    () => presetRoutes.find(r => r.id === selectedRouteId) || presetRoutes[0] || null,
    [presetRoutes, selectedRouteId]
  );

  const sendSimPing = useCallback(async (vehicleNumber, lat, lng, speed = 32, heading = 120) => {
    try {
      const resp = await sendLocationPing({
        vehicle_number: vehicleNumber,
        latitude: lat,
        longitude: lng,
        speed,
        heading,
      });
      setSimFeedback(`${resp.vehicle_number}: ${resp.status.replace('_', ' ')}${resp.zone_name ? ` (${resp.zone_name})` : ''}`);
      if (onRefresh) onRefresh();
    } catch (err) {
      setSimFeedback(err.message || 'Could not send simulated GPS ping.');
    }
  }, [onRefresh]);

  useEffect(() => {
    if (!simPlaying || !activeRoute?.waypoints?.length) return undefined;
    const timer = setInterval(() => {
      setSimStep(prev => {
        const next = prev + 1;
        if (next < activeRoute.waypoints.length) {
          const wp = activeRoute.waypoints[next];
          sendSimPing(activeRoute.vehicle_number, wp.lat, wp.lng, wp.speed, wp.heading);
          return next;
        }
        setSimPlaying(false);
        return prev;
      });
    }, 2200);
    return () => clearInterval(timer);
  }, [simPlaying, activeRoute, sendSimPing]);
  const openViolationByVehicle = useMemo(() => {
    const map = {};
    violations.filter(v => v.status === 'ACTIVE' || v.status === 'ACKNOWLEDGED').forEach(v => {
      if (!map[v.vehicle_number]) map[v.vehicle_number] = v;
    });
    return map;
  }, [violations]);

  const queue = useMemo(() => {
    const rows = located
      .filter(v => v.current_status !== 'NORMAL' || openViolationByVehicle[v.vehicle_number])
      .map(v => ({ vehicle: v, violation: openViolationByVehicle[v.vehicle_number], score: riskScore(v) ?? 40 }))
      .filter(r => queueFilter === 'ALL'
        || (queueFilter === 'BREACH' && (r.vehicle.current_status === 'VIOLATION_INSIDE' || r.violation))
        || (queueFilter === 'APPROACH' && r.vehicle.current_status === 'APPROACHING_WARNING'));
    return rows.sort((a, b) => b.score - a.score);
  }, [located, openViolationByVehicle, queueFilter]);

  const act = async (violation, action) => {
    setBusyId(violation.id);
    try {
      if (action === 'ack') await acknowledgeViolation(violation.id);
      else await resolveViolation(violation.id);
      if (onRefresh) onRefresh();
      loadAnalytics();
    } catch (err) {
      window.alert(err.message || 'Could not update the incident.');
    } finally {
      setBusyId(null);
    }
  };

  const c = analytics?.counters || {};
  const series = analytics?.series || {};
  const hours = analytics?.hours || [];
  const last12 = (arr) => (arr || []).slice(-12);
  const showBanner = latestAlert?.status === 'VIOLATION_INSIDE' && now - new Date(latestAlert.timestamp || 0).getTime() < 60000;

  return (
    <div className="relative flex flex-col lg:block lg:h-[calc(100dvh-56px)]">
      {/* Map canvas */}
      <div className={`relative h-[58vh] w-full lg:absolute lg:inset-0 lg:h-full gg-map-${basemap}`}>
        <MapContainer center={DHARWAD_CENTER} zoom={14} zoomControl={false} scrollWheelZoom className={`h-full w-full ${clickPingMode ? 'cursor-crosshair' : ''}`}>
          <BaseLayers mode={basemap} />
          <MapController zones={activeZones} focus={activeFocus} mapRef={mapRef} />
          <MapClickTester
            enabled={clickPingMode && Boolean(activeRoute?.vehicle_number)}
            onPick={(lat, lng) => sendSimPing(activeRoute.vehicle_number, lat, lng, 35, 90)}
          />

          {activeZones.map(zone => (
            <Polygon key={zone.id} positions={zone.coordinates}
              pathOptions={{ color: zone.color || '#1d5fc4', weight: 2, dashArray: '6 6', fillColor: zone.color || '#1d5fc4', fillOpacity: 0.14 }}
              eventHandlers={{ click: () => setFocus({ type: 'zone', item: zone, at: Date.now() }) }}>
              <Tooltip permanent direction="center" className="gg-zone-label">{zone.name}</Tooltip>
            </Polygon>
          ))}

          {latestAlert?.route_geometry?.length >= 2 && latestAlert.status !== 'NORMAL' && (
            <Polyline positions={latestAlert.route_geometry}
              pathOptions={{ color: latestAlert.status === 'VIOLATION_INSIDE' ? '#c22a2a' : '#1d5fc4', weight: 3, opacity: 0.9, dashArray: '10 8', className: 'gg-route-animated' }} />
          )}

          {located.map(v => (
            <Marker key={v.id} position={[v.current_latitude, v.current_longitude]}
              icon={vehicleIcon(v.current_status, v.current_heading || 0, v.id === effectiveSelectedId, v.subject_type === 'PERSON')}
              eventHandlers={{ click: () => setSelectedId(v.id) }}>
              <Tooltip direction="top" offset={[0, -14]}>
                <b>{v.driver_name}</b> ({v.vehicle_number}){v.access_role_name ? ` · ${v.access_role_name}` : ''} · {(STATUS[v.current_status] || STATUS.NORMAL).label}
              </Tooltip>
            </Marker>
          ))}
        </MapContainer>

        {/* Map controls */}
        <div className="absolute bottom-4 right-4 z-[500] flex flex-col gap-1.5 lg:bottom-6 lg:right-[352px]">
          {[
            { icon: Play, label: simOpen ? 'Hide route simulator' : 'Open route simulator', active: simOpen, onClick: () => setSimOpen(o => !o) },
            { icon: Plus, label: 'Zoom in', onClick: () => mapRef.current?.zoomIn() },
            { icon: Minus, label: 'Zoom out', onClick: () => mapRef.current?.zoomOut() },
            {
              icon: Crosshair, label: 'Fit all zones', onClick: () => {
                const pts = activeZones.flatMap(z => z.coordinates || []);
                if (pts.length) mapRef.current?.flyToBounds(L.latLngBounds(pts), { ...fitPadding(), duration: 0.8 });
              },
            },
            { icon: Layers, label: basemap === 'satellite' ? 'Street map' : 'Satellite map', onClick: () => setBasemap(b => (b === 'satellite' ? 'dark' : 'satellite')) },
            { icon: soundEnabled ? Volume2 : VolumeX, label: soundEnabled ? 'Mute alert sounds' : 'Enable alert sounds', onClick: () => {
              if (!soundEnabled) unlockAlertAudio();
              setSoundEnabled(!soundEnabled);
            } },
          ].map(({ icon: Icon, label, active, onClick }) => (
            <button key={label} type="button" onClick={onClick} title={label} aria-label={label}
              className={`gg-panel flex h-9 w-9 items-center justify-center !rounded-xl transition ${active ? 'bg-lime-300 text-black' : 'text-neutral-200 hover:text-lime-300'}`}>
              <Icon className="h-4 w-4" />
            </button>
          ))}
        </div>

        {/* Bundled Route Simulator & GPS Test Drawer */}
        {simOpen && presetRoutes.length > 0 && (
          <div className="absolute top-4 left-1/2 z-[600] w-[min(420px,92%)] -translate-x-1/2 gg-fade-up">
            <div className="gg-panel p-3.5 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <p className="flex items-center gap-1.5 text-xs font-semibold text-white">
                  <Car className="h-3.5 w-3.5 text-lime-300" /> Route simulator &amp; GPS test
                </p>
                <button type="button" onClick={() => { setSimOpen(false); setSimPlaying(false); setClickPingMode(false); }}
                  aria-label="Close simulator" className="text-neutral-400 hover:text-white">
                  <X className="h-4 w-4" />
                </button>
              </div>
              <select
                value={activeRoute?.id || ''}
                onChange={(e) => { setSelectedRouteId(e.target.value); setSimPlaying(false); setSimStep(0); setSimFeedback(''); }}
                className="ent-select w-full text-xs"
              >
                {presetRoutes.map(r => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </select>
              {activeRoute?.description && (
                <p className="text-[11px] text-neutral-400 leading-snug">{activeRoute.description}</p>
              )}
              <div className="flex items-center justify-between text-[11px] text-neutral-400 font-mono">
                <span>Subject: {activeRoute?.vehicle_number}</span>
                <span>Waypoint {simStep + 1}/{activeRoute?.waypoints?.length || 0}</span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                {!simPlaying ? (
                  <button type="button" onClick={() => {
                    setClickPingMode(false);
                    setSimPlaying(true);
                    const wp = activeRoute?.waypoints?.[simStep];
                    if (wp) sendSimPing(activeRoute.vehicle_number, wp.lat, wp.lng, wp.speed, wp.heading);
                  }} className="ent-btn ent-btn-primary ent-btn-sm">
                    <Play className="h-3 w-3" /> Play
                  </button>
                ) : (
                  <button type="button" onClick={() => setSimPlaying(false)} className="ent-btn ent-btn-sm">
                    <Pause className="h-3 w-3" /> Pause
                  </button>
                )}
                <button type="button" onClick={() => {
                  const next = Math.min(simStep + 1, (activeRoute?.waypoints?.length || 1) - 1);
                  setSimStep(next);
                  const wp = activeRoute?.waypoints?.[next];
                  if (wp) sendSimPing(activeRoute.vehicle_number, wp.lat, wp.lng, wp.speed, wp.heading);
                }} className="ent-btn ent-btn-sm" title="Next waypoint">
                  <StepForward className="h-3 w-3" /> Step
                </button>
                <button type="button" onClick={() => {
                  setSimPlaying(false);
                  setSimStep(0);
                  const wp = activeRoute?.waypoints?.[0];
                  if (wp) sendSimPing(activeRoute.vehicle_number, wp.lat, wp.lng, wp.speed, wp.heading);
                }} className="ent-btn ent-btn-sm" title="Reset route">
                  <RotateCcw className="h-3 w-3" /> Reset
                </button>
                <button type="button" onClick={() => { setSimPlaying(false); setClickPingMode(m => !m); }}
                  className={`ent-btn ent-btn-sm ml-auto ${clickPingMode ? 'ent-btn-primary' : ''}`}>
                  <Crosshair className="h-3 w-3" /> {clickPingMode ? 'Click map: ON' : 'Click map test'}
                </button>
              </div>
              {simFeedback && (
                <p className="text-[11px] font-mono text-lime-300 truncate">{simFeedback}</p>
              )}
            </div>
          </div>
        )}

        {/* Breach banner */}
        {showBanner && (
          <div className="pointer-events-none absolute left-1/2 top-4 z-[600] w-[min(520px,90%)] -translate-x-1/2 gg-fade-up" role="alert">
            <div className="flex items-center gap-3 rounded-2xl border border-red-500/40 bg-red-950/85 px-4 py-3 shadow-2xl backdrop-blur">
              <ShieldAlert className="h-5 w-5 shrink-0 text-red-400" />
              <div className="min-w-0">
                <p className="text-[10px] font-bold uppercase tracking-widest text-red-300">Geofence breach</p>
                <p className="truncate text-sm font-semibold text-white">{latestAlert.vehicle_number} is inside {latestAlert.zone_name}</p>
              </div>
            </div>
          </div>
        )}

        {/* Selected vehicle */}
        {selected && (
          <div className="absolute bottom-4 left-1/2 z-[600] w-[min(440px,92%)] -translate-x-1/2 gg-fade-up lg:bottom-6">
            <div className="gg-panel p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-white">{selected.vehicle_number}</p>
                  <p className="text-[11px] text-neutral-400">{selected.driver_name} · {selected.subject_type === 'PERSON' ? 'person' : selected.vehicle_type?.toLowerCase()}{selected.access_role_name ? ` · ${selected.access_role_name}` : ' · no role'}</p>
                </div>
                <div className="flex items-center gap-2">
                  <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${(STATUS[selected.current_status] || STATUS.NORMAL).chip}`}>
                    {(STATUS[selected.current_status] || STATUS.NORMAL).label}
                  </span>
                  <button type="button" onClick={() => { setSelectedId(-1); setDismissedFocusAt(Date.now()); setFocus(null); }} aria-label="Close details" className="text-neutral-400 hover:text-white">
                    <X className="h-4 w-4" />
                  </button>
                </div>
              </div>
              <div className="mt-3 grid grid-cols-4 gap-3">
                <Counter icon={Gauge} label="Speed" value={`${Number(selected.current_speed || 0).toFixed(0)} km/h`} />
                <Counter icon={Navigation} label="Heading" value={`${Math.round(selected.current_heading || 0)}°`} />
                <Counter icon={MapPin} label={selected.subject_type === 'PERSON' ? 'Distance' : 'Road dist.'} value={selected.distance_to_nearest_zone != null ? `${Math.round(selected.distance_to_nearest_zone)} m` : '—'} />
                <Counter icon={Timer} label="ETA" value={selected.eta_to_nearest_zone != null ? `${Math.round(selected.eta_to_nearest_zone)} s` : '—'} />
              </div>
              {selected.subject_type !== 'PERSON' && selected.distance_to_nearest_zone != null && selected.straight_distance_to_nearest_zone != null
                && selected.current_status !== 'VIOLATION_INSIDE' && (
                <p className="mt-2.5 text-[11px] text-neutral-300">
                  To {selected.nearest_zone_name || 'nearest barred zone'}: <b>{Math.round(selected.distance_to_nearest_zone)} m by road</b>
                  {' '}vs {Math.round(selected.straight_distance_to_nearest_zone)} m straight line
                  {selected.straight_distance_to_nearest_zone > 0 ? ` (×${(selected.distance_to_nearest_zone / selected.straight_distance_to_nearest_zone).toFixed(2)})` : ''}
                  {selected.distance_method ? ` · ${selected.distance_method}` : ''}
                </p>
              )}
              <p className="mt-2.5 text-[10.5px] text-neutral-500">Last GPS ping {timeAgo(selected.last_ping_time, now)}</p>
            </div>
          </div>
        )}
      </div>

      {/* Left column */}
      <div className="z-[500] space-y-3 p-3 lg:absolute lg:bottom-4 lg:left-4 lg:top-4 lg:w-[340px] lg:overflow-y-auto lg:p-0 gg-scroll">
        <Panel title="Operations overview" icon={Activity}
          action={<button type="button" onClick={() => { if (onRefresh) onRefresh(); loadAnalytics(); }} title="Refresh" aria-label="Refresh data" className="text-neutral-500 hover:text-white"><RefreshCw className="h-3.5 w-3.5" /></button>}>
          <div className="grid grid-cols-2 gap-2.5">
            <div className="gg-card p-3">
              <p className="flex items-center gap-1.5 text-[10.5px] text-neutral-400"><ShieldAlert className="h-3 w-3" />Open incidents</p>
              <p className="mt-1 text-2xl font-semibold text-white tabular">
                {c.open_incidents ?? '—'}<span className="text-sm text-neutral-500">/{c.incidents_today ?? 0}</span>
              </p>
              <p className="text-[10px] text-neutral-500">active / today</p>
              <div className="mt-2"><SparkBars values={last12(series.violations)} labels={last12(hours)} color="#c22a2a" unit=" breaches" /></div>
            </div>
            <div className="gg-card p-3">
              <p className="flex items-center gap-1.5 text-[10.5px] text-neutral-400"><CheckCircle2 className="h-3 w-3" />Compliance</p>
              <p className="mt-1 text-2xl font-semibold text-white tabular">{c.compliance_percent != null ? `${Math.round(c.compliance_percent)}%` : '—'}</p>
              <p className="text-[10px] text-neutral-500">tracked records within their access rights</p>
              <div className="mt-2"><SparkBars values={last12(series.warnings)} labels={last12(hours)} color="#d08a12" unit=" warnings" /></div>
            </div>
          </div>
        </Panel>

        <Panel title="Risk queue" icon={AlertTriangle}
          action={<span className="text-[10.5px] text-neutral-500">by severity</span>}>
          <div className="mb-2 grid grid-cols-3 gap-1 rounded-lg bg-black/40 p-0.5 text-[11px]">
            {[['ALL', 'All'], ['BREACH', 'Breaches'], ['APPROACH', 'Approaching']].map(([id, label]) => (
              <button key={id} type="button" onClick={() => setQueueFilter(id)}
                className={`rounded-md py-1 font-medium ${queueFilter === id ? 'bg-neutral-800 text-white' : 'text-neutral-400 hover:text-white'}`}>{label}</button>
            ))}
          </div>
          {queue.length === 0 ? (
            <div className="flex items-center gap-2.5 rounded-xl border border-dashed border-white/10 px-3 py-4 text-xs text-neutral-400">
              <CheckCircle2 className="h-4 w-4 text-lime-300" /> Everyone is within their access rights.
            </div>
          ) : (
            <ul className="space-y-1">
              {queue.slice(0, 6).map(({ vehicle, violation, score }) => {
                const st = STATUS[vehicle.current_status] || STATUS.NORMAL;
                return (
                  <li key={vehicle.id} className="rounded-xl px-2 py-2 hover:bg-white/[0.04]">
                    <button type="button" className="flex w-full items-center gap-2.5 text-left"
                      onClick={() => {
                        if (violation) {
                          setSelectedId(-1);
                          setFocus({ type: 'incident', item: violation, at: Date.now() });
                        } else {
                          setSelectedId(vehicle.id);
                          setFocus({ type: 'vehicle', item: vehicle, at: Date.now() });
                        }
                      }}>
                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-neutral-800 text-neutral-200">
                        {vehicle.subject_type === 'PERSON' ? <UserIcon className="h-4 w-4" /> : <Car className="h-4 w-4" />}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[12px] font-semibold text-white">{vehicle.driver_name} · {vehicle.vehicle_number}{vehicle.access_role_name ? ` · ${vehicle.access_role_name}` : ''}</span>
                        <span className="block truncate text-[10.5px] text-neutral-400">
                          {vehicle.current_status === 'APPROACHING_WARNING'
                            ? `Approaching · ${Math.round(vehicle.distance_to_nearest_zone || 0)} m${vehicle.subject_type === 'PERSON' ? '' : ` by road${vehicle.straight_distance_to_nearest_zone != null ? ` (${Math.round(vehicle.straight_distance_to_nearest_zone)} m straight)` : ''}`}`
                            : `${violation ? `Inside ${violation.zone_name}` : st.label} · ${timeAgo(violation?.timestamp || vehicle.last_ping_time, now)}`}
                        </span>
                      </span>
                      <span className="flex items-center gap-1 text-[12px] font-semibold text-white tabular">
                        <span className="h-1.5 w-1.5 rounded-full" style={{ background: st.color }} />{score}
                      </span>
                    </button>
                    {violation?.status === 'ACTIVE' && (
                      <div className="mt-1.5 flex gap-1.5 pl-[42px]">
                        <button type="button" disabled={busyId === violation.id} onClick={() => act(violation, 'ack')}
                          className="rounded-lg border border-amber-400/30 px-2.5 py-1 text-[10.5px] font-semibold text-amber-300 hover:bg-amber-400/10 disabled:opacity-50">Acknowledge</button>
                        <button type="button" disabled={busyId === violation.id} onClick={() => act(violation, 'resolve')}
                          className="rounded-lg bg-lime-300 px-2.5 py-1 text-[10.5px] font-semibold text-black hover:bg-lime-200 disabled:opacity-50">Resolve</button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </Panel>

        <Panel title="Tracked people & vehicles" icon={Car}
          action={<span className="text-[10.5px] text-neutral-500">last 24 h</span>}>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-semibold text-white tabular">{c.tracked_vehicles ?? located.length}</span>
            <span className="text-[11px] text-neutral-400">tracked · {c.pings_24h ?? 0} location updates</span>
          </div>
          <div className="mt-1.5">
            <LineChart values={series.active_vehicles || []} labels={hours} valueLabel="active records" height={110} />
          </div>
          <div className="mt-3 grid grid-cols-3 gap-x-3 gap-y-2.5 border-t border-white/[0.06] pt-3">
            <Counter icon={AlertTriangle} label="Warnings" value={c.warnings_24h ?? 0} tone="text-amber-300" />
            <Counter icon={ShieldAlert} label="Breaches" value={c.breaches_24h ?? 0} tone="text-red-400" />
            <Counter icon={CheckCircle2} label="Resolved" value={c.resolved_today ?? 0} />
            <Counter icon={Clock} label="Avg resolve" value={c.mean_minutes_to_resolve != null ? `${c.mean_minutes_to_resolve} m` : '—'} />
            <Counter icon={Radio} label="Tracked" value={vehicles.length} />
            <Counter icon={MapPin} label="Zones" value={c.active_zones ?? activeZones.length} />
          </div>
        </Panel>
      </div>

      {/* Right column: Legend is pinned/fixed so it is always visible without scrolling */}
      <div className="z-[500] flex flex-col gap-3 p-3 pt-0 lg:absolute lg:bottom-4 lg:right-4 lg:top-4 lg:w-[320px] lg:overflow-hidden lg:p-0">
        <div className="space-y-3 lg:min-h-0 lg:flex-1 lg:overflow-y-auto gg-scroll">
          <Panel title="Live feed" icon={Activity}
            action={<span className="flex items-center gap-1.5 text-[10.5px] text-lime-300"><span className="h-1.5 w-1.5 rounded-full bg-lime-300 pulsing-lime" />live</span>}>
            {feedItems.length === 0 ? (
              <p className="text-xs text-neutral-400">Warnings and breaches appear here as they happen.</p>
            ) : (
              <ul className="space-y-2">
                {feedItems.map(item => {
                  const Icon = item.kind === 'VIOLATION_INSIDE' ? ShieldAlert : item.kind === 'BROADCAST' ? Radio : item.kind === 'RESOLVED' ? CheckCircle2 : AlertTriangle;
                  const tone = item.kind === 'VIOLATION_INSIDE' ? 'text-red-400 bg-red-500/10' : item.kind === 'BROADCAST' ? 'text-lime-300 bg-lime-300/10' : item.kind === 'RESOLVED' ? 'text-neutral-300 bg-white/5' : 'text-amber-300 bg-amber-400/10';
                  return (
                    <li key={item.key} className="gg-fade-up">
                      <button
                        type="button"
                        disabled={!violations.some(v => `v:${v.id}` === item.key)
                          && !vehicles.some(v => v.vehicle_number === item.vehicle_number)}
                        onClick={() => {
                          const incident = violations.find(v => `v:${v.id}` === item.key)
                            || (() => {
                              const vehicle = vehicles.find(v => v.vehicle_number === item.vehicle_number);
                              return vehicle ? {
                                vehicle_number: vehicle.vehicle_number,
                                latitude: vehicle.current_latitude,
                                longitude: vehicle.current_longitude,
                                organisation_name: vehicle.organisation_name,
                              } : null;
                            })();
                          if (!incident || incident.latitude == null || incident.longitude == null) return;
                          const vehicle = vehicles.find(v => v.vehicle_number === incident.vehicle_number);
                          setSelectedId(-1);
                          setFocus({
                            type: 'incident',
                            item: {
                              ...incident,
                              current_latitude: vehicle?.current_latitude,
                              current_longitude: vehicle?.current_longitude,
                            },
                            at: Date.now(),
                          });
                        }}
                        className="flex w-full gap-2.5 rounded-lg text-left hover:bg-white/[0.04] disabled:cursor-default"
                      >
                        <span className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${tone}`}><Icon className="h-3.5 w-3.5" /></span>
                        <span className="min-w-0">
                          <span className="block text-[12px] font-medium leading-snug text-neutral-100">{item.title}</span>
                          <span className="block text-[10.5px] text-neutral-500">{item.detail} · {timeAgo(item.at, now)}</span>
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </Panel>

          <Panel title="Geofences" icon={MapPin} action={siteNames.length > 0 && (
            <label className="flex min-w-0 items-center gap-1.5">
              <span className="sr-only">Select site</span>
              <select
                value={activeSite}
                onChange={(event) => {
                  const nextSite = event.target.value;
                  setSelectedSite(nextSite);
                  setSelectedId(-1);
                  setFocus(null);
                  setDismissedFocusAt(Date.now());
                  const nextZones = zones.filter(zone => zone.is_active
                    && (!nextSite || zone.organisation_name === nextSite));
                  const points = nextZones.flatMap(zone => zone.coordinates || []);
                  if (points.length) mapRef.current?.flyToBounds(L.latLngBounds(points), { ...fitPadding(), maxZoom: 17 });
                }}
                className="max-w-[145px] truncate bg-transparent text-[10.5px] font-semibold text-neutral-100 outline-none"
                aria-label="Select site"
              >
                <option value="">All sites</option>
                {siteNames.map(name => <option key={name} value={name}>{name}</option>)}
              </select>
            </label>
          )}>
            <p className="mb-2 text-[10px] text-neutral-500">{activeZones.length} active zones</p>
            <ul className="space-y-1">
              {activeZones.map(zone => {
                const near = located.filter(v => v.nearest_zone === zone.id && v.current_status !== 'NORMAL').length;
                return (
                  <li key={zone.id}>
                    <button type="button" onClick={() => setFocus({ type: 'zone', item: zone, at: Date.now() })}
                      className="flex w-full items-center gap-2.5 rounded-xl px-2 py-2 text-left hover:bg-white/[0.04]">
                      <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: zone.color }} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[12px] font-medium text-white">{zone.name}</span>
                        <span className="block truncate text-[10.5px] text-neutral-400">
                          {zone.zone_type_label || ZONE_TYPE_LABEL[zone.zone_type] || 'Zone'} · warns at {Math.round(zone.warning_threshold_meters)} m
                        </span>
                      </span>
                      <span className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ${zone.severity === 'CRITICAL' ? 'bg-red-500/15 text-red-300' : zone.severity === 'HIGH' ? 'bg-amber-400/15 text-amber-300' : 'bg-white/5 text-neutral-300'}`}>
                        {zone.severity?.toLowerCase()}
                      </span>
                      {near > 0 && <span className="text-[10px] text-amber-300 tabular">{near}</span>}
                    </button>
                  </li>
                );
              })}
            </ul>
            {analytics?.violations_by_zone?.length > 0 && (
              <div className="mt-3 border-t border-white/[0.06] pt-3">
                <p className="mb-2 text-[10.5px] text-neutral-400">Breaches by zone · 7 days</p>
                {analytics.violations_by_zone.map(row => {
                  const max = Math.max(...analytics.violations_by_zone.map(r => r.count));
                  return (
                    <div key={row.zone} className="mb-1.5" title={`${row.zone}: ${row.count}`}>
                      <div className="flex justify-between text-[10.5px] text-neutral-300"><span className="truncate">{row.zone}</span><span className="tabular">{row.count}</span></div>
                      <div className="mt-0.5 h-1.5 rounded-full bg-white/[0.06]"><div className="h-1.5 rounded-full bg-lime-300" style={{ width: `${(row.count / max) * 100}%` }} /></div>
                    </div>
                  );
                })}
              </div>
            )}
          </Panel>
        </div>

        <Panel title="Legend" icon={Layers} className="shrink-0">
          <div className="grid grid-cols-3 gap-1.5 text-[10.5px] text-neutral-300 pb-2 border-b border-white/[0.06]">
            {Object.entries(STATUS).reverse().map(([key, st]) => (
              <span key={key} className="flex items-center gap-1.5 truncate">
                <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: st.color }} />
                <span className="truncate">{st.label}</span>
              </span>
            ))}
          </div>
          <ul className="mt-2 space-y-1 text-[10.5px] text-neutral-300">
            <li className="flex items-center gap-2"><span className="h-2.5 w-2.5 shrink-0 rounded-[2px] border border-neutral-400" />Square = person · round arrow = vehicle</li>
            <li className="flex items-center gap-2"><span className="h-0 w-4 shrink-0 border-t-2 border-dashed border-neutral-300" />Route to nearest barred zone (road / walking)</li>
          </ul>
        </Panel>
      </div>
    </div>
  );
}
