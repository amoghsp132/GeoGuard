import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import LandingPage from './components/LandingPage';
import SignupPage from './components/SignupPage';
import LoginPage from './components/LoginPage';
import Header from './components/Header';
import LiveMap from './components/LiveMap';
import UserPortal from './components/UserPortal';
import ZoneStudio from './components/ZoneStudio';
import AuditTrail from './components/AuditTrail';
import AdminPanel from './components/AdminPanel';
import Sidebar from './components/Sidebar';
import AccessControl from './components/AccessControl';
import Registry from './components/Registry';
import {
  fetchStats,
  fetchZones,
  fetchVehicles,
  fetchViolations,
  fetchPresetRoutes,
  createSecurityWebSocket,
  createDriverWebSocket,
  notifyGeofenceAlert,
  sendLocationPing,
  getStoredUser,
  logoutUser,
  fetchMe,
  fetchSiteSettings,
  fetchOrganisations,
} from './api';

// ?demo=1 (used by start_system.bat) auto-runs the road-network demo route once after staff login.
const DEMO_MODE = new URLSearchParams(window.location.search).get('demo') === '1';
const STAFF_ROLES = ['ADMIN', 'SECURITY'];

function clearDemoFlagFromUrl() {
  try {
    const url = new URL(window.location.href);
    url.searchParams.delete('demo');
    window.history.replaceState(null, '', url.pathname + url.search + url.hash);
  } catch {
    // Ignore: the flag only controls an optional simulation.
  }
}

/** Keeps a WebSocket open, reconnecting with backoff. Returns a cleanup function. */
function keepSocketOpen(open, { onUp, onDown, onAuthFailure }) {
  let socket = null;
  let stopped = false;
  let retryMs = 1000;
  let timer = null;

  const connect = () => {
    socket = open(
      () => {
        retryMs = 1000;
        if (onUp) onUp();
      },
      () => {},
      (event) => {
        if (onDown) onDown();
        if (stopped) return;
        if (event && (event.code === 4401 || event.code === 4403)) {
          if (onAuthFailure) onAuthFailure(event.code);
          return;
        }
        timer = setTimeout(connect, retryMs);
        retryMs = Math.min(retryMs * 2, 15000);
      },
    );
  };
  connect();
  return () => {
    stopped = true;
    clearTimeout(timer);
    if (socket) socket.close();
  };
}

export default function App() {
  const [currentUser, setCurrentUser] = useState(() => getStoredUser());
  // Navigation View: 'landing' | 'signup' | 'login' | 'dashboard'
  const [currentView, setCurrentView] = useState(() => {
    if (getStoredUser()) return 'dashboard';
    return 'landing';
  });
  const [authNotice, setAuthNotice] = useState('');

  const userRole = currentUser?.role || '';
  const userName = currentUser?.username || '';
  const assignedVehicle = currentUser?.assigned_vehicle_number || '';
  const isStaff = STAFF_ROLES.includes(userRole);
  const [activeTab, setActiveTab] = useState(() => (getStoredUser()?.role === 'DRIVER' ? 'portal' : 'security'));
  const [stats, setStats] = useState(null);
  const [zones, setZones] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [violations, setViolations] = useState([]);
  const [presetRoutes, setPresetRoutes] = useState([]);
  const [organisations, setOrganisations] = useState([]);
  const [wsConnected, setWsConnected] = useState(false);
  const [latestAlert, setLatestAlert] = useState(null);
  const [driverAlert, setDriverAlert] = useState(null);
  const [focusTarget, setFocusTarget] = useState(null);
  const [soundEnabled, setSoundEnabled] = useState(false);
  const [siteName, setSiteName] = useState('');
  const [selectedSiteId, setSelectedSiteId] = useState(null);
  const soundRef = useRef(soundEnabled);
  const demoStartedRef = useRef(false);

  const siteOptions = useMemo(() => {
    const sites = new Map();
    organisations.forEach((organisation) => {
      sites.set(String(organisation.id), {
        id: String(organisation.id),
        name: organisation.name,
      });
    });
    [...zones, ...vehicles].forEach((item) => {
      if (item.organisation == null || !item.organisation_name) return;
      sites.set(String(item.organisation), {
        id: String(item.organisation),
        name: item.organisation_name,
      });
    });
    return [...sites.values()].sort((a, b) => a.name.localeCompare(b.name));
  }, [zones, vehicles, organisations]);
  const preferredSiteId = selectedSiteId ?? (
    siteOptions.find(site => site.name === 'SDMCET Campus')?.id ?? siteOptions[0]?.id ?? ''
  );
  const effectiveSiteId = siteOptions.some(site => site.id === preferredSiteId) ? preferredSiteId : '';
  const selectedSiteName = siteOptions.find(site => site.id === effectiveSiteId)?.name || '';
  const visibleZones = useMemo(() => zones.filter(zone =>
    !effectiveSiteId || String(zone.organisation) === effectiveSiteId), [zones, effectiveSiteId]);
  const visibleVehicles = useMemo(() => vehicles.filter(vehicle =>
    !effectiveSiteId || String(vehicle.organisation) === effectiveSiteId), [vehicles, effectiveSiteId]);
  const visibleViolations = useMemo(() => violations.filter(violation =>
    !effectiveSiteId || String(violation.organisation_id) === effectiveSiteId),
  [violations, effectiveSiteId]);
  const scopedStats = useMemo(() => {
    if (!stats || !effectiveSiteId) return stats;
    return {
      ...stats,
      active_violations: visibleViolations.filter(item => item.status === 'ACTIVE').length,
      active_zones: visibleZones.filter(item => item.is_active).length,
      total_vehicles: visibleVehicles.length,
    };
  }, [stats, effectiveSiteId, visibleViolations, visibleZones, visibleVehicles]);

  useEffect(() => { soundRef.current = soundEnabled; }, [soundEnabled]);

  const handleAuthSuccess = (user) => {
    setAuthNotice('');
    setCurrentUser(user);
    setActiveTab(user?.role === 'DRIVER' ? 'portal' : 'security');
    setCurrentView('dashboard');
  };

  const signOutLocally = useCallback((notice = '') => {
    setCurrentUser(null);
    setWsConnected(false);
    setAuthNotice(notice);
    setCurrentView('login');
  }, []);

  const handleLogout = async () => {
    await logoutUser();
    signOutLocally('');
  };

  // Any API call that gets 401 fires this event (expired/revoked session).
  useEffect(() => {
    const onExpired = () => signOutLocally('Your session has ended. Please sign in again.');
    window.addEventListener('geoguard:auth-expired', onExpired);
    return () => window.removeEventListener('geoguard:auth-expired', onExpired);
  }, [signOutLocally]);

  // Refresh the profile once per session (role changes, deactivation).
  useEffect(() => {
    if (currentView !== 'dashboard' || !userName) return;
    fetchMe().then((data) => {
      if (data?.user) {
        setCurrentUser(prev => ({ ...prev, ...data.user }));
      }
    }).catch(() => {});
  }, [currentView, userName]);

  useEffect(() => {
    if (currentView !== 'dashboard' || !STAFF_ROLES.includes(userRole)) return;
    fetchSiteSettings().then(s => setSiteName(s?.site_name || '')).catch(() => {});
  }, [currentView, userRole]);

  // Reload all data the current role may see
  const loadAllData = useCallback(async () => {
    if (!userName) return;
    const staff = STAFF_ROLES.includes(userRole);
    const [sData, zData, vData, violData, rData, orgData] = await Promise.all([
      staff ? fetchStats().catch(() => null) : Promise.resolve(null),
      fetchZones().catch(() => null),
      fetchVehicles().catch(() => null),
      staff ? fetchViolations().catch(() => null) : Promise.resolve(null),
      staff ? fetchPresetRoutes().catch(() => null) : Promise.resolve(null),
      staff ? fetchOrganisations().catch(() => null) : Promise.resolve(null),
    ]);
    if (sData) setStats(sData);
    if (Array.isArray(zData)) setZones(zData);
    if (Array.isArray(vData)) setVehicles(vData);
    if (Array.isArray(violData)) setViolations(violData);
    if (Array.isArray(rData)) setPresetRoutes(rData);
    if (Array.isArray(orgData)) setOrganisations(orgData);
  }, [userName, userRole]);

  const handleLocationSent = useCallback((res) => {
    if (res && res.status !== 'NORMAL') {
      setLatestAlert(res);
    }
    loadAllData();
  }, [loadAllData]);

  useEffect(() => {
    if (currentView === 'dashboard') {
      loadAllData();
    }
  }, [currentView, loadAllData]);

  // RBAC: the visible tab is always one the role may see
  let visibleTab = activeTab;
  if (userRole === 'DRIVER') visibleTab = 'portal';
  else if (userRole !== 'ADMIN' && activeTab === 'admin') visibleTab = 'security';
  else if (isStaff && activeTab === 'portal') visibleTab = 'security';

  // Security room stream (staff only)
  useEffect(() => {
    if (currentView !== 'dashboard' || !userName || !STAFF_ROLES.includes(userRole)) return undefined;

    const handleMessage = (msg) => {
      if (msg.type === 'CONNECTION_ESTABLISHED') {
        setWsConnected(true);
      } else if (msg.type === 'VEHICLE_UPDATE') {
        const update = msg.data;
        setVehicles(prev => {
          const index = prev.findIndex(v => v.id === update.vehicle_id || v.vehicle_number === update.vehicle_number);
          const updatedVehicle = {
            id: update.vehicle_id,
            vehicle_number: update.vehicle_number,
            driver_name: update.driver_name,
            organisation_name: update.organisation_name,
            subject_type: update.subject_type,
            access_role_name: update.access_role,
            current_latitude: update.latitude,
            current_longitude: update.longitude,
            current_speed: update.speed,
            current_heading: update.heading,
            current_status: update.status,
            distance_to_nearest_zone: update.distance_to_boundary,
            straight_distance_to_nearest_zone: update.straight_distance_meters ?? (update.status === 'VIOLATION_INSIDE' ? 0 : null),
            distance_method: update.distance_method,
            eta_to_nearest_zone: update.eta_seconds,
            last_ping_time: update.timestamp,
          };
          if (index >= 0) {
            const copy = [...prev];
            copy[index] = { ...copy[index], ...updatedVehicle };
            return copy;
          }
          return [...prev, updatedVehicle];
        });

        if (update.status === 'VIOLATION_INSIDE' || update.status === 'APPROACHING_WARNING') {
          setLatestAlert(update);
          notifyGeofenceAlert(
            update.status === 'VIOLATION_INSIDE' ? 'violation' : 'warning',
            `${update.vehicle_number}:${update.zone_id || update.zone_name || ''}`,
            soundRef.current,
          );
          fetchViolations().then(v => Array.isArray(v) && setViolations(v)).catch(() => {});
          fetchStats().then(s => s && setStats(s)).catch(() => {});
        }
      }
    };

    return keepSocketOpen(
      (onOpen, onError, onClose) => createSecurityWebSocket(handleMessage, onOpen, onError, onClose),
      {
        onDown: () => setWsConnected(false),
        onAuthFailure: () => window.dispatchEvent(new CustomEvent('geoguard:auth-expired')),
      },
    );
  }, [currentView, userName, userRole]);

  // Individual user / driver live warning stream
  useEffect(() => {
    if (currentView !== 'dashboard' || !userName || userRole !== 'DRIVER' || !assignedVehicle) return undefined;
    return keepSocketOpen(
      (onOpen, onError, onClose) => createDriverWebSocket(
        assignedVehicle,
        (msg) => {
          if (msg.type === 'DRIVER_CONNECTED') setWsConnected(true);
          if (msg.type === 'HUD_ALERT') setDriverAlert(msg.data);
        },
        onOpen, onError, onClose,
      ),
      {
        onDown: () => setWsConnected(false),
        onAuthFailure: () => window.dispatchEvent(new CustomEvent('geoguard:auth-expired')),
      },
    );
  }, [currentView, userName, userRole, assignedVehicle]);

  // start_system.bat opens ?demo=1: run the perimeter breach route once after a staff login.
  useEffect(() => {
    if (!DEMO_MODE || demoStartedRef.current) return;
    if (currentView !== 'dashboard' || !isStaff || !wsConnected || !presetRoutes.length) return;

    const route = presetRoutes.find(item => item.id === 'restricted_perimeter_breach') || presetRoutes[0];
    if (!route) return;
    demoStartedRef.current = true;
    clearDemoFlagFromUrl();

    let cancelled = false;
    const runDemo = async () => {
      for (const waypoint of route.waypoints) {
        if (cancelled) return;
        try {
          await sendLocationPing({
            vehicle_number: route.vehicle_number,
            latitude: waypoint.lat,
            longitude: waypoint.lng,
            speed: waypoint.speed,
            heading: waypoint.heading,
          });
        } catch (error) {
          console.error('Demo simulation could not send a location update:', error);
          return;
        }
        await new Promise(resolve => setTimeout(resolve, 3000));
      }
    };
    runDemo();
    return () => {
      cancelled = true;
    };
  }, [currentView, isStaff, presetRoutes, wsConnected]);

  // 1. Landing Page
  if (!currentUser && currentView === 'landing') {
    return (
      <LandingPage
        onGoToLogin={() => setCurrentView('login')}
        onGoToSignup={() => setCurrentView('signup')}
      />
    );
  }

  // 2. Signup Page View
  if (currentView === 'signup') {
    return (
      <SignupPage
        onGoToLogin={() => setCurrentView('login')}
        onGoToLanding={() => setCurrentView('landing')}
        onAuthSuccess={handleAuthSuccess}
      />
    );
  }

  // 3. Login Page View
  if (currentView === 'login' || !currentUser) {
    return (
      <LoginPage
        notice={authNotice}
        onGoToSignup={() => setCurrentView('signup')}
        onGoToLanding={() => setCurrentView('landing')}
        onAuthSuccess={handleAuthSuccess}
      />
    );
  }

  // 4. Dashboard
  const fullBleed = visibleTab === 'security' && isStaff;
  const footerOrg = currentUser?.organisation_name || siteName || 'Access & Geofence Control';
  return (
    <div className="flex min-h-screen bg-black font-sans text-neutral-100">
      <Sidebar
        role={userRole}
        activeTab={visibleTab}
        setActiveTab={setActiveTab}
        activeIncidents={scopedStats?.active_violations ?? 0}
        siteName={siteName}
        organisationName={currentUser?.organisation_name || ''}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          activeTab={visibleTab}
          setActiveTab={setActiveTab}
          wsConnected={wsConnected}
          stats={scopedStats}
          currentUser={currentUser}
          vehicles={visibleVehicles}
          zones={visibleZones}
          siteOptions={siteOptions}
          selectedSiteId={effectiveSiteId}
          onSiteChange={(id) => {
            setSelectedSiteId(id);
            setFocusTarget(null);
          }}
          siteName={siteName}
          onSearchSelect={(result) => {
            if (result?.item?.organisation != null) {
              setSelectedSiteId(String(result.item.organisation));
            }
            setActiveTab('security');
            setFocusTarget({ ...result, at: Date.now() });
          }}
          onLogout={handleLogout}
        />

        {fullBleed ? (
          <LiveMap
            zones={visibleZones}
            vehicles={visibleVehicles}
            violations={visibleViolations}
            presetRoutes={presetRoutes}
            latestAlert={latestAlert}
            soundEnabled={soundEnabled}
            setSoundEnabled={setSoundEnabled}
            onRefresh={loadAllData}
            focusTarget={focusTarget}
            selectedSiteId={effectiveSiteId}
            selectedSiteName={selectedSiteName}
          />
        ) : (
          <main className="w-full flex-1 p-4 sm:p-6">
            {visibleTab === 'portal' && (
              <UserPortal
                currentUser={currentUser}
                zones={visibleZones}
                driverAlert={driverAlert}
                soundEnabled={soundEnabled}
                setSoundEnabled={setSoundEnabled}
                onLocationSent={handleLocationSent}
              />
            )}

            {visibleTab === 'zones' && isStaff && (
              <ZoneStudio
                zones={visibleZones}
                organisationId={effectiveSiteId}
                organisationName={selectedSiteName}
                onRefreshZones={loadAllData}
              />
            )}

            {visibleTab === 'access' && isStaff && (
              <AccessControl
                currentUser={currentUser}
                selectedOrganisationId={effectiveSiteId}
                selectedOrganisationName={selectedSiteName}
                onRefresh={loadAllData}
              />
            )}

            {visibleTab === 'registry' && isStaff && (
              <Registry vehicles={visibleVehicles} currentUser={currentUser} onChanged={loadAllData} />
            )}

            {visibleTab === 'audit' && isStaff && (
              <AuditTrail
                violations={visibleViolations}
                onRefresh={loadAllData}
                onFocusIncident={(incident) => {
                  setActiveTab('security');
                  const vehicle = vehicles.find(item => item.vehicle_number === incident.vehicle_number);
                  if (incident.organisation_id != null) {
                    setSelectedSiteId(String(incident.organisation_id));
                  }
                  setFocusTarget({
                    type: 'incident',
                    item: {
                      ...incident,
                      current_latitude: vehicle?.current_latitude,
                      current_longitude: vehicle?.current_longitude,
                    },
                    at: Date.now(),
                  });
                }}
              />
            )}

            {visibleTab === 'admin' && currentUser?.role === 'ADMIN' && (
              <AdminPanel
                currentUser={currentUser}
                selectedOrganisationId={effectiveSiteId}
                selectedOrganisationName={selectedSiteName}
              />
            )}
          </main>
        )}

        {!fullBleed && (
          <footer className="border-t border-neutral-800 bg-neutral-950 px-6 py-2.5 text-[11px] text-neutral-500">
            <div className="flex flex-col items-center justify-between gap-2 sm:flex-row">
              <p>GeoGuard · Road-Network-Aware GPS Geofencing · {footerOrg}</p>
            </div>
          </footer>
        )}
      </div>
    </div>
  );
}
