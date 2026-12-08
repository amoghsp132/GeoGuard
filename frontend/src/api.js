// Same origin everywhere: in development Vite proxies /api, /ws and /alert to
// Django (see vite.config.js); in production Django serves the built app.
export const API_BASE = import.meta.env.VITE_API_BASE || `${window.location.origin}/api`;
const websocketProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
export const WS_BASE = import.meta.env.VITE_WS_BASE || `${websocketProtocol}//${window.location.host}/ws`;
export const SERVER_ORIGIN = API_BASE.replace(/\/api\/?$/, '');
export const ALERT_PAGE_URL = `${SERVER_ORIGIN}/alert/`;

// ── Session token ─────────────────────────────────────────────────────────────

const TOKEN_KEY = 'geoguard_token';
const USER_KEY = 'restricted_zone_user';

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

function setSession(token, user) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    if (user) localStorage.setItem(USER_KEY, JSON.stringify(user));
  } catch {
    // Storage can be unavailable (private mode); the session then lasts for this page only.
  }
}

export function clearSession() {
  try {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  } catch {
    // ignore
  }
}

export function getStoredUser() {
  if (!getToken()) return null;
  try {
    const saved = localStorage.getItem(USER_KEY);
    return saved ? JSON.parse(saved) : null;
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

/**
 * fetch() wrapper: adds the bearer token, parses JSON and throws ApiError
 * with the server's `error` message on any non-2xx response. A 401 on an
 * authenticated request fires `geoguard:auth-expired` so the app signs out.
 */
export async function apiFetch(path, { method = 'GET', body, auth = true, signal } = {}) {
  const headers = { Accept: 'application/json' };
  const token = auth ? getToken() : '';
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  let response;
  try {
    response = await fetch(path.startsWith('http') ? path : `${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (networkError) {
    if (networkError?.name === 'AbortError') throw networkError;
    throw new ApiError('Cannot reach the GeoGuard server. Check that the backend is running.', 0, null);
  }

  let data = null;
  const text = await response.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { error: text.slice(0, 200) };
    }
  }

  if (!response.ok) {
    if (response.status === 401 && token) {
      clearSession();
      window.dispatchEvent(new CustomEvent('geoguard:auth-expired'));
    }
    const message = data?.error || data?.detail || `Request failed (HTTP ${response.status})`;
    throw new ApiError(message, response.status, data);
  }
  return data;
}

// ── Auth ─────────────────────────────────────────────────────────────────────

export async function loginUser(username, password, latitude, longitude) {
  const payload = { username, password };
  if (latitude != null && longitude != null) {
    payload.latitude = latitude;
    payload.longitude = longitude;
  }
  const data = await apiFetch('/auth/login/', { method: 'POST', body: payload, auth: false });
  setSession(data.token, data.user);
  return data;
}

export async function registerUser(userData) {
  const data = await apiFetch('/auth/register/', { method: 'POST', body: userData, auth: false });
  if (data.token) setSession(data.token, data.user);
  return data;
}

export async function logoutUser() {
  try {
    if (getToken()) await apiFetch('/auth/logout/', { method: 'POST' });
  } catch {
    // Signing out locally is what matters.
  } finally {
    clearSession();
  }
}

export async function fetchMe() {
  return apiFetch('/auth/me/');
}

export async function updateMe(changes) {
  const data = await apiFetch('/auth/me/', { method: 'PATCH', body: changes });
  if (data?.user) setSession(null, data.user);
  return data;
}

// ── Monitoring data ──────────────────────────────────────────────────────────

export const fetchStats = () => apiFetch('/dashboard/stats/');
export const fetchDashboardAnalytics = () => apiFetch('/dashboard/analytics/');
export const fetchZones = () => apiFetch('/zones/');
export const fetchPublicZones = () => apiFetch('/public/zones/', { auth: false });
export const createZone = (zoneData) => apiFetch('/zones/', { method: 'POST', body: zoneData });
export const deleteZone = async (id) => {
  await apiFetch(`/zones/${id}/`, { method: 'DELETE' });
  return true;
};
export const toggleZoneActive = (zoneId, isActive) =>
  apiFetch(`/zones/${zoneId}/`, { method: 'PATCH', body: { is_active: isActive } });
export const fetchVehicles = () => apiFetch('/vehicles/');
export const fetchViolations = (status = '') =>
  apiFetch(status ? `/violations/?status=${encodeURIComponent(status)}` : '/violations/');

export const acknowledgeViolation = (id, notes = 'Acknowledged by security desk') =>
  apiFetch(`/violations/${id}/`, { method: 'PATCH', body: { status: 'ACKNOWLEDGED', security_notes: notes } });

export const resolveViolation = (id, notes = 'Resolved and vehicle escorted out') =>
  apiFetch(`/violations/${id}/`, { method: 'PATCH', body: { status: 'RESOLVED', security_notes: notes } });

export const sendLocationPing = (locationData) =>
  apiFetch('/vehicles/location/', { method: 'POST', body: locationData });

export const fetchPresetRoutes = () => apiFetch('/simulation/routes/');
export const seedDemoData = () => apiFetch('/seed-demo-data/', { method: 'POST' });

export const updateUserLocation = (latitude, longitude) =>
  apiFetch('/user/location/', { method: 'POST', body: { latitude, longitude } });

export const subscribePushNotifications = (subscription) =>
  apiFetch('/user/push-subscribe/', { method: 'POST', body: { subscription } });

export const notifyNearbyDrivers = (zoneId) =>
  apiFetch('/notify/nearby-drivers/', { method: 'POST', body: { zone_id: zoneId } });

// ── Bystander alerts ─────────────────────────────────────────────────────────

export const fetchAlertCapabilities = () => apiFetch('/alerts/capabilities/');
export const fetchBroadcasts = () => apiFetch('/broadcasts/');
export const fetchBroadcastDetail = (id) => apiFetch(`/broadcasts/${id}/`);
export const startBroadcast = (payload) => apiFetch('/broadcasts/', { method: 'POST', body: payload });
export const endBroadcast = (id) => apiFetch(`/broadcasts/${id}/end/`, { method: 'POST' });
export const fetchPublicActiveBroadcasts = () => apiFetch('/public/broadcasts/active/', { auth: false });

export const fetchBeaconNodes = () => apiFetch('/beacon-nodes/');
export const createBeaconNode = (payload) => apiFetch('/beacon-nodes/', { method: 'POST', body: payload });
export const updateBeaconNode = (id, payload) => apiFetch(`/beacon-nodes/${id}/`, { method: 'PATCH', body: payload });
export const deleteBeaconNode = (id) => apiFetch(`/beacon-nodes/${id}/`, { method: 'DELETE' });
export const rotateBeaconNodeKey = (id) => apiFetch(`/beacon-nodes/${id}/rotate-key/`, { method: 'POST' });

// ── WebSockets ───────────────────────────────────────────────────────────────

function openSocket(url, onMessage, onOpen, onError, onClose) {
  let socket = null;
  try {
    socket = new WebSocket(url);
    socket.onopen = () => {
      if (onOpen) onOpen();
    };
    socket.onmessage = (event) => {
      let data;
      try {
        data = JSON.parse(event.data);
      } catch (e) {
        console.error('Error parsing WebSocket message', e);
        return;
      }
      if (onMessage) onMessage(data);
    };
    socket.onerror = (e) => {
      if (onError) onError(e);
    };
    socket.onclose = (e) => {
      if (onClose) onClose(e);
    };
  } catch (err) {
    console.error('Failed to open WebSocket', err);
  }
  return socket;
}

export function createSecurityWebSocket(onMessage, onOpen, onError, onClose) {
  const token = encodeURIComponent(getToken());
  return openSocket(`${WS_BASE}/security/?token=${token}`, onMessage, onOpen, onError, onClose);
}

export function createDriverWebSocket(vehicleNumber, onMessage, onOpen, onError, onClose) {
  const token = encodeURIComponent(getToken());
  const safeNum = encodeURIComponent(vehicleNumber);
  return openSocket(`${WS_BASE}/driver/${safeNum}/?token=${token}`, onMessage, onOpen, onError, onClose);
}

export function createPublicAlertWebSocket(onMessage, onOpen, onError, onClose) {
  return openSocket(`${WS_BASE}/public/`, onMessage, onOpen, onError, onClose);
}

// ── Audio ────────────────────────────────────────────────────────────────────

// Built-in Web Audio alert sound (warning beep or violation siren)
export function playAlertTone(type = 'warning') {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();

    if (type === 'violation') {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sawtooth';
      osc.frequency.setValueAtTime(880, ctx.currentTime);
      osc.frequency.linearRampToValueAtTime(440, ctx.currentTime + 0.3);
      osc.frequency.linearRampToValueAtTime(880, ctx.currentTime + 0.6);
      gain.gain.setValueAtTime(0.3, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.6);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.6);
    } else {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(587.33, ctx.currentTime);
      osc.frequency.setValueAtTime(880, ctx.currentTime + 0.15);
      gain.gain.setValueAtTime(0.25, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.35);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.35);
    }
    setTimeout(() => ctx.close().catch(() => {}), 1500);
  } catch (e) {
    console.debug('Audio playback note:', e);
  }
}

// ── Admin ────────────────────────────────────────────────────────────────────

export const fetchAdminUsers = () => apiFetch('/admin/users/');
export const createAdminUser = (payload) => apiFetch('/admin/users/', { method: 'POST', body: payload });
export const updateAdminUser = (userId, data) => apiFetch(`/admin/users/${userId}/`, { method: 'PATCH', body: data });
export const deleteAdminUser = async (userId) => {
  await apiFetch(`/admin/users/${userId}/`, { method: 'DELETE' });
  return true;
};
export const fetchAdminAuditLogs = (statusFilter = '', limit = 50, offset = 0) => {
  let url = `/admin/audit-logs/?limit=${limit}&offset=${offset}`;
  if (statusFilter) url += `&status=${encodeURIComponent(statusFilter)}`;
  return apiFetch(url);
};
export const fetchAdminMetrics = () => apiFetch('/admin/metrics/');

// Access control (roles, area types, zone rules)
export const fetchSiteSettings = () => apiFetch('/access/site/');
export const updateSiteSettings = (data) => apiFetch('/access/site/', { method: 'PUT', body: data });
export const fetchAccessRoles = (activeOnly = false) => apiFetch(`/access/roles/${activeOnly ? '?active=1' : ''}`);
export const createAccessRole = (data) => apiFetch('/access/roles/', { method: 'POST', body: data });
export const updateAccessRole = (id, data) => apiFetch(`/access/roles/${id}/`, { method: 'PATCH', body: data });
export const deleteAccessRole = (id) => apiFetch(`/access/roles/${id}/`, { method: 'DELETE' });
export const fetchAreaTypes = () => apiFetch('/access/area-types/');
export const createAreaType = (data) => apiFetch('/access/area-types/', { method: 'POST', body: data });
export const deleteAreaType = (id) => apiFetch(`/access/area-types/${id}/`, { method: 'DELETE' });
export const fetchAccessMatrix = () => apiFetch('/access/matrix/');
export const saveZoneAccess = (zone, rules) => apiFetch('/access/matrix/', { method: 'PUT', body: { zone, rules } });
export const checkSubjectAccess = (subject) => apiFetch(`/access/check/?subject=${encodeURIComponent(subject)}`);
export const createSubject = (data) => apiFetch('/vehicles/', { method: 'POST', body: data });
export const updateSubject = (id, data) => apiFetch(`/vehicles/${id}/`, { method: 'PATCH', body: data });
export const deleteSubject = (id) => apiFetch(`/vehicles/${id}/`, { method: 'DELETE' });
export const fetchPublicAccessRoles = () => apiFetch('/public/access-roles/');
