import React, { useState, useEffect, useCallback, useRef } from 'react';
import LandingPage from './components/LandingPage';
import SignupPage from './components/SignupPage';
import LoginPage from './components/LoginPage';
import Header from './components/Header';
import LiveMap from './components/LiveMap';
import DriverHUD from './components/DriverHUD';
import ZoneStudio from './components/ZoneStudio';
import AuditTrail from './components/AuditTrail';
import AdminPanel from './components/AdminPanel';
import BroadcastConsole from './components/BroadcastConsole';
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
  playAlertTone,
  sendLocationPing,
  getStoredUser,
  logoutUser,
  fetchMe,
  fetchSiteSettings,
} from './api';

// ?demo=1 (used by start_system.bat) only auto-runs the campus simulation.
// It never signs anyone in: the operator must log in with a real account first.
const DEMO_MODE = new URLSearchParams(window.location.search).get('demo') === '1';
const STAFF_ROLES = ['ADMIN', 'SECURITY'];
const DEFAULT_SIM_VEHICLE = 'STU-1021';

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
    return 'login';
  });
  const [authNotice, setAuthNotice] = useState('');

  const userRole = currentUser?.role || '';
  const userName = currentUser?.username || '';
  const assignedVehicle = currentUser?.assigned_vehicle_number || '';
  const isStaff = STAFF_ROLES.includes(userRole);
  const [activeTab, setActiveTab] = useState(() => (getStoredUser()?.role === 'DRIVER' ? 'driver' : 'security'));
  const [stats, setStats] = useState(null);
  const [zones, setZones] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [violations, setViolations] = useState([]);
  const [presetRoutes, setPresetRoutes] = useState([]);
  const [wsConnected, setWsConnected] = useState(false);
  const [latestAlert, setLatestAlert] = useState(null);
  const [driverAlert, setDriverAlert] = useState(null);
  const [broadcastEvent, setBroadcastEvent] = useState(null);
  const [focusTarget, setFocusTarget] = useState(null);
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [siteName, setSiteName] = useState('');
  const soundRef = useRef(soundEnabled);
  const demoStartedRef = useRef(false);

  useEffect(() => { soundRef.current = soundEnabled; }, [soundEnabled]);

  const handleAuthSuccess = (user) => {
    setAuthNotice('');
    setCurrentUser(user);
    setActiveTab(user?.role === 'DRIVER' ? 'driver' : 'security');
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
    const [sData, zData, vData, violData, rData] = await Promise.all([
      staff ? fetchStats().catch(() => null) : Promise.resolve(null),
      fetchZones().catch(() => null),
      fetchVehicles().catch(() => null),
      staff ? fetchViolations().catch(() => null) : Promise.resolve(null),
      fetchPresetRoutes().catch(() => null),
    ]);
    if (sData) setStats(sData);
    if (Array.isArray(zData)) setZones(zData);
    if (Array.isArray(vData)) setVehicles(vData);
    if (Array.isArray(violData)) setViolations(violData);
    if (Array.isArray(rData)) setPresetRoutes(rData);
  }, [userName, userRole]);

  useEffect(() => {
    if (currentView === 'dashboard') {
      loadAllData();
    }
  }, [currentView, loadAllData]);

  // RBAC: the visible tab is always one the role may see
  let visibleTab = activeTab;
  if (userRole === 'DRIVER') visibleTab = 'driver';
  else if (userRole !== 'ADMIN' && activeTab === 'admin') visibleTab = 'security';

  // Security room stream (staff only)
  useEffect(() => {
    if (currentView !== 'dashboard' || !userName || !STAFF_ROLES.includes(userRole)) return undefined;

    const handleMessage = (msg) => {
      if (msg.type === 'CONNECTION_ESTABLISHED') {
        setWsConnected(true);
      } else if (msg.type === 'BROADCAST_UPDATE') {
        setBroadcastEvent({ ...msg.data, receivedAt: Date.now() });
      } else if (msg.type === 'VEHICLE_UPDATE') {
        const update = msg.data;
        setVehicles(prev => {
          const index = prev.findIndex(v => v.id === update.vehicle_id || v.vehicle_number === update.vehicle_number);
          const updatedVehicle = {
            id: update.vehicle_id,
            vehicle_number: update.vehicle_number,
            driver_name: update.driver_name,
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
          if (soundRef.current) {
            playAlertTone(update.status === 'VIOLATION_INSIDE' ? 'violation' : 'warning');
          }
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

  // Driver companion stream (drivers: own vehicle; staff: simulator vehicle)
  const hudVehicle = assignedVehicle || DEFAULT_SIM_VEHICLE;
  useEffect(() => {
    if (currentView !== 'dashboard' || !userName) return undefined;
    if (userRole === 'DRIVER' && !assignedVehicle) return undefined;
    return keepSocketOpen(
      (onOpen, onError, onClose) => createDriverWebSocket(
        hudVehicle,
        (msg) => {
          if (msg.type === 'DRIVER_CONNECTED' && userRole === 'DRIVER') setWsConnected(true);
          if (msg.type === 'HUD_ALERT') setDriverAlert(msg.data);
        },
        onOpen, onError, onClose,
      ),
      { onDown: () => userRole === 'DRIVER' && setWsConnected(false) },
    );
  }, [currentView, userName, userRole, assignedVehicle, hudVehicle]);

  // start_system.bat opens ?demo=1: run the campus-boundary simulation once after a staff login.
  useEffect(() => {
    if (!DEMO_MODE || demoStartedRef.current) return;
    if (currentView !== 'dashboard' || !isStaff || !wsConnected || !presetRoutes.length) return;

    const route = presetRoutes.find(item => item.id === 'campus_boundary_breach');
    if (!route) {
      console.error('Campus boundary demo route is not available.');
      return;
    }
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
            heading: waypoint.heading
          });
        } catch (error) {
          console.error('Campus boundary demo could not send a location update:', error);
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

  // 1. Landing Page View
  if (currentView === 'landing') {
    return (
      <LandingPage
        onGoToSignup={() => setCurrentView('signup')}
        onGoToLogin={() => setCurrentView('login')}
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
        onGoToLanding={() => { setAuthNotice(''); setCurrentView('landing'); }}
        onAuthSuccess={handleAuthSuccess}
      />
    );
  }

  // 4. Dashboard
  const fullBleed = visibleTab === 'security' && isStaff;
  return (
    <div className="flex min-h-screen bg-black font-sans text-neutral-100">
      <Sidebar
        role={userRole}
        activeTab={visibleTab}
        setActiveTab={setActiveTab}
        activeIncidents={stats?.active_violations ?? 0}
        siteName={siteName}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header
          activeTab={visibleTab}
          setActiveTab={setActiveTab}
          wsConnected={wsConnected}
          stats={stats}
          currentUser={currentUser}
          vehicles={vehicles}
          zones={zones}
          siteName={siteName}
          onSearchSelect={(result) => {
            setActiveTab('security');
            setFocusTarget({ ...result, at: Date.now() });
          }}
          onUserUpdated={(user) => setCurrentUser(prev => ({ ...prev, ...user }))}
          onLogout={handleLogout}
        />

        {fullBleed ? (
          <LiveMap
            zones={zones}
            vehicles={vehicles}
            violations={violations}
            latestAlert={latestAlert}
            soundEnabled={soundEnabled}
            setSoundEnabled={setSoundEnabled}
            onRefresh={loadAllData}
            focusTarget={focusTarget}
            broadcastEvent={broadcastEvent}
          />
        ) : (
          <main className="w-full flex-1 p-4 sm:p-6">
            {visibleTab === 'driver' && (
              <DriverHUD
                presetRoutes={presetRoutes}
                zones={zones}
                selectedVehicleNumber={hudVehicle}
                driverAlert={driverAlert}
                soundEnabled={soundEnabled}
                setSoundEnabled={setSoundEnabled}
                canSimulateOthers={isStaff}
                onLocationSent={(res) => {
                  if (res && res.status !== 'NORMAL') {
                    setLatestAlert(res);
                  }
                  loadAllData();
                }}
              />
            )}

            {visibleTab === 'zones' && isStaff && (
              <ZoneStudio zones={zones} onRefreshZones={loadAllData} />
            )}

            {visibleTab === 'access' && isStaff && (
              <AccessControl currentUser={currentUser} />
            )}

            {visibleTab === 'registry' && isStaff && (
              <Registry vehicles={vehicles} currentUser={currentUser} onChanged={loadAllData} />
            )}

            {visibleTab === 'alerts' && isStaff && (
              <BroadcastConsole currentUser={currentUser} zones={zones} broadcastEvent={broadcastEvent} />
            )}

            {visibleTab === 'audit' && isStaff && (
              <AuditTrail violations={violations} onRefresh={loadAllData} />
            )}

            {visibleTab === 'admin' && currentUser?.role === 'ADMIN' && (
              <AdminPanel currentUser={currentUser} />
            )}
          </main>
        )}

        {!fullBleed && (
          <footer className="border-t border-neutral-800 bg-neutral-950 px-6 py-2.5 text-[11px] text-neutral-500">
            <div className="flex flex-col items-center justify-between gap-2 sm:flex-row">
              <p>GeoGuard · Role-based geofence access control · {siteName || 'SDMCET Dharwad'}</p>
              <button type="button" onClick={() => setCurrentView('landing')} className="underline underline-offset-2 hover:text-white">
                Public information page
              </button>
            </div>
          </footer>
        )}
      </div>
    </div>
  );
}
