import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Bell,
  Bluetooth,
  CheckCircle2,
  Clock,
  Copy,
  ExternalLink,
  Globe,
  KeyRound,
  Loader2,
  MessageSquare,
  Plus,
  Power,
  Radio,
  RefreshCw,
  Send,
  Smartphone,
  Square,
  Trash2,
  Wifi,
  XCircle,
} from 'lucide-react';
import {
  ALERT_PAGE_URL,
  createBeaconNode,
  deleteBeaconNode,
  endBroadcast,
  fetchAlertCapabilities,
  fetchBeaconNodes,
  fetchBroadcasts,
  rotateBeaconNodeKey,
  startBroadcast,
  updateBeaconNode,
} from '../api';

const CHANNELS = [
  { id: 'web', label: 'Live alert page', icon: Globe, hint: 'Phones/PCs with the alert page open (Wi-Fi, LAN or internet). Always on.' },
  { id: 'push', label: 'Push notifications', icon: Bell, hint: 'Phones that tapped "Get alerts" on the alert page once. Works with the page closed (HTTPS).' },
  { id: 'sms', label: 'SMS', icon: MessageSquare, hint: 'Registered users who opted in to SMS alerts.' },
  { id: 'wifi', label: 'Wi-Fi name beacon', icon: Wifi, hint: 'On-site agent renames its hotspot to the warning. Shows in every nearby phone\'s Wi-Fi list. No app or GPS.' },
  { id: 'ble', label: 'Bluetooth LE beacon', icon: Bluetooth, hint: 'On-site agent advertises a BLE beacon for receiver apps.' },
];

const LEVELS = ['INFO', 'WARNING', 'CRITICAL'];
const LEVEL_STYLE = {
  CRITICAL: 'bg-red-950/70 border-red-700 text-red-200',
  WARNING: 'bg-amber-950/60 border-amber-700 text-amber-100',
  INFO: 'bg-sky-950/60 border-sky-700 text-sky-100',
};
const LEVEL_BADGE = {
  CRITICAL: 'bg-red-600 text-[#ffffff]',
  WARNING: 'bg-amber-400 text-black',
  INFO: 'bg-sky-500 text-black',
};
const DURATIONS = [
  { value: '', label: 'Until I end it' },
  { value: '15', label: '15 minutes' },
  { value: '30', label: '30 minutes' },
  { value: '60', label: '1 hour' },
  { value: '120', label: '2 hours' },
  { value: '480', label: '8 hours' },
];
const ZONE_HINTS = {
  CANTONMENT: 'Military / defence area',
  DISASTER_AREA: 'Disaster or hazard area',
  VIP_CORRIDOR: 'Reserved convoy corridor',
  CAMPUS_RESTRICTED: 'Restricted campus area',
  GENERAL: 'Restricted area',
};

// Mirrors the server: ASCII only, max 32 bytes (Wi-Fi SSID limit).
function sanitizeSsid(text) {
  return String(text || '')
    .replace(/[^A-Za-z0-9 \-_.,:!()/+&#@'*]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 32)
    .trim();
}

// Mirrors the server's default_ssid(): whole words only, max 32 characters.
function defaultSsid(zone, level) {
  const fallback = 'RESTRICTED ZONE AHEAD - KEEP OUT';
  const name = sanitizeSsid(zone.name);
  const prefixes = level === 'CRITICAL' ? ['NO ENTRY - ', 'KEEP OUT: '] : ['RESTRICTED: ', 'KEEP OUT: '];
  for (const prefix of prefixes) {
    if (name && (prefix + name).length <= 32) return prefix + name;
  }
  let text = 'KEEP OUT:';
  for (const word of name.split(' ')) {
    if (`${text} ${word}`.length > 32) break;
    text = `${text} ${word}`;
  }
  return text.length >= 16 ? text : fallback;
}

function levelForZone(zone) {
  if (!zone) return 'WARNING';
  if (zone.severity === 'CRITICAL') return 'CRITICAL';
  if (zone.severity === 'LOW') return 'INFO';
  return 'WARNING';
}

function defaultsForZone(zone) {
  const level = levelForZone(zone);
  if (!zone) {
    return {
      level,
      title: 'Restricted area alert',
      message: 'The restricted area is closed to unauthorised people and vehicles. Do not enter. Follow posted signs and instructions from security staff.',
      ssid: 'RESTRICTED ZONE AHEAD - KEEP OUT',
    };
  }
  return {
    level,
    title: `Keep out: ${zone.name}`.slice(0, 80),
    message: `${ZONE_HINTS[zone.zone_type] || 'Restricted area'}: ${zone.name} is closed to unauthorised people and vehicles. Do not enter. Follow posted signs and instructions from security staff.`.slice(0, 320),
    ssid: defaultSsid(zone, level),
  };
}

function smsSegments(text) {
  const length = text.length;
  if (length <= 160) return 1;
  return Math.ceil(length / 153);
}

function formatTime(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleString([], { dateStyle: 'short', timeStyle: 'short' });
  } catch {
    return iso;
  }
}

function timeAgo(iso) {
  if (!iso) return 'never';
  const seconds = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`;
  return `${Math.round(seconds / 3600)} h ago`;
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    window.prompt('Copy this:', text);
    return false;
  }
}

function Pill({ ok, children }) {
  return (
    <span className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full border ${
      ok ? 'bg-emerald-950 border-emerald-800 text-emerald-300' : 'bg-neutral-900 border-neutral-700 text-neutral-400'
    }`}>
      {ok ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
      {children}
    </span>
  );
}

function ChannelResult({ channel, result, agents }) {
  if (channel === 'web') {
    return <span>published</span>;
  }
  if (!result) return <span className="text-neutral-500">—</span>;
  if (channel === 'sms') {
    if (result.state === 'no_recipients') return <span>no opted-in recipients</span>;
    return (
      <span>
        {result.sent || 0} sent · {result.failed || 0} failed
        {result.queued != null && ` · ${result.queued} queued`}
        {result.over_limit ? ` · ${result.over_limit} over limit` : ''}
        {result.state === 'sending' && ' · sending…'}
      </span>
    );
  }
  if (channel === 'push') {
    if (result.state === 'not_configured') return <span className="text-amber-300">not configured</span>;
    if (result.state === 'no_subscribers') return <span>no subscribed phones</span>;
    return <span>{result.sent || 0} delivered · {result.failed || 0} failed{result.state === 'sending' && ' · sending…'}</span>;
  }
  if (channel === 'wifi' || channel === 'ble') {
    const applied = (agents || []).filter(a => a.applied && a.radio_state?.[channel]?.state === 'on');
    const errors = (agents || []).filter(a => a.applied && a.radio_state?.[channel]?.state === 'error');
    if (!agents?.length) return <span className="text-amber-300">no beacon agent covers this zone</span>;
    return (
      <span>
        {applied.length}/{agents.length} agent(s) on air
        {errors.length > 0 && <span className="text-red-300"> · {errors[0].radio_state[channel].detail}</span>}
      </span>
    );
  }
  return null;
}

function ActiveBroadcastCard({ broadcast, onEnd, ending }) {
  return (
    <div className={`rounded-2xl border p-4 ${LEVEL_STYLE[broadcast.level] || LEVEL_STYLE.WARNING}`}>
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`text-[10px] font-black px-2 py-0.5 rounded-full ${LEVEL_BADGE[broadcast.level]}`}>{broadcast.level}</span>
            <span className="text-[11px] font-semibold opacity-80">{broadcast.zone_name || 'All zones'}</span>
            {broadcast.trigger === 'AUTO_VIOLATION' && (
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-black/40 border border-white/20">AUTO · zone breach</span>
            )}
          </div>
          <h3 className="mt-1.5 text-base font-black text-white">{broadcast.title}</h3>
          <p className="text-sm opacity-90 mt-0.5">{broadcast.message}</p>
          <p className="text-[11px] opacity-70 mt-2 flex items-center gap-1.5">
            <Clock className="w-3 h-3" />
            Started {formatTime(broadcast.started_at)}
            {broadcast.created_by ? ` by ${broadcast.created_by}` : ' automatically'}
            {broadcast.expires_at ? ` · ends ${formatTime(broadcast.expires_at)}` : ' · runs until ended'}
          </p>
        </div>
        <button
          type="button"
          onClick={() => onEnd(broadcast)}
          disabled={ending}
          className="shrink-0 inline-flex items-center gap-2 bg-lime-300 text-black hover:bg-lime-200 disabled:opacity-60 text-xs font-bold px-4 py-2.5 rounded-xl"
        >
          {ending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Square className="w-3.5 h-3.5" />}
          End alert
        </button>
      </div>
      <div className="mt-3 grid sm:grid-cols-2 gap-1.5">
        {broadcast.channels.map((channel) => {
          const meta = CHANNELS.find(c => c.id === channel);
          const Icon = meta?.icon || Radio;
          return (
            <div key={channel} className="flex items-center gap-2 text-[11px] bg-black/30 rounded-lg px-2.5 py-1.5">
              <Icon className="w-3.5 h-3.5 shrink-0 opacity-80" />
              <span className="font-bold">{meta?.label || channel}:</span>
              <span className="opacity-90 truncate">
                <ChannelResult channel={channel} result={broadcast.results?.[channel]} agents={broadcast.agents} />
              </span>
            </div>
          );
        })}
      </div>
      {broadcast.channels.includes('wifi') && broadcast.ssid && (
        <p className="mt-2 text-[11px] opacity-80">
          Wi-Fi name on air: <span className="font-mono font-bold">{broadcast.ssid}</span>
        </p>
      )}
    </div>
  );
}

function BeaconAgents({ zones, isAdmin }) {
  const [nodes, setNodes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [newKey, setNewKey] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ name: '', zone_ids: [], wifi_enabled: true, ble_enabled: true, hotspot_passphrase: '' });
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!isAdmin) return;
    try {
      const data = await fetchBeaconNodes();
      setNodes(data.nodes || []);
      setError('');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, [load]);

  if (!isAdmin) {
    return (
      <p className="text-xs text-neutral-400">
        Beacon agents are managed by administrators.
      </p>
    );
  }

  const configFor = (key) => JSON.stringify({
    server_url: window.location.origin.includes(':5173') ? 'http://127.0.0.1:8000' : window.location.origin,
    agent_key: key,
    poll_seconds: 3,
    wifi: { enabled: true },
    ble: { enabled: true },
  }, null, 2);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const res = await createBeaconNode(form);
      setNewKey({ name: res.node.name, key: res.agent_key });
      setForm({ name: '', zone_ids: [], wifi_enabled: true, ble_enabled: true, hotspot_passphrase: '' });
      setShowForm(false);
      load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const act = async (fn) => {
    setError('');
    try {
      await fn();
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-3">
      {error && <p className="text-xs text-red-300">{error}</p>}

      {newKey && (
        <div className="rounded-xl border border-emerald-700 bg-emerald-950/50 p-3 space-y-2">
          <p className="text-xs font-bold text-emerald-200 flex items-center gap-2">
            <KeyRound className="w-4 h-4" /> Key for "{newKey.name}" — shown only once
          </p>
          <p className="text-[11px] text-emerald-100/80">
            Save this as <span className="font-mono">beacon_agent/agent_config.json</span> on the beacon computer, then run
            <span className="font-mono"> run_agent.bat</span>.
          </p>
          <pre className="text-[11px] bg-black/50 rounded-lg p-2 overflow-x-auto text-emerald-100">{configFor(newKey.key)}</pre>
          <div className="flex gap-2">
            <button type="button" onClick={() => copyText(configFor(newKey.key))}
              className="text-xs font-bold bg-white text-black px-3 py-1.5 rounded-lg inline-flex items-center gap-1.5">
              <Copy className="w-3.5 h-3.5" /> Copy config
            </button>
            <button type="button" onClick={() => setNewKey(null)} className="text-xs font-bold text-emerald-200 px-3 py-1.5">
              Done
            </button>
          </div>
        </div>
      )}

      {loading ? (
        <p className="text-xs text-neutral-400 flex items-center gap-2"><Loader2 className="w-3.5 h-3.5 animate-spin" /> Loading agents…</p>
      ) : nodes.length === 0 ? (
        <p className="text-xs text-neutral-400">
          No beacon agents yet. Add one for each computer near a restricted zone that should broadcast Wi-Fi/BLE warnings.
        </p>
      ) : (
        <div className="space-y-2">
          {nodes.map((node) => {
            const wifiCap = node.capabilities?.wifi;
            const bleCap = node.capabilities?.ble;
            return (
              <div key={node.id} className="rounded-xl border border-neutral-800 bg-neutral-900/70 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className={`w-2.5 h-2.5 rounded-full ${node.online ? 'bg-emerald-400' : 'bg-neutral-600'}`} />
                    <span className="text-sm font-bold text-white truncate">{node.name}</span>
                    {!node.is_enabled && <span className="text-[10px] text-neutral-400 border border-neutral-700 px-1.5 rounded">disabled</span>}
                  </div>
                  <div className="flex items-center gap-1">
                    <button type="button" title={node.is_enabled ? 'Disable' : 'Enable'}
                      onClick={() => act(() => updateBeaconNode(node.id, { is_enabled: !node.is_enabled }))}
                      className="p-1.5 rounded-lg text-neutral-400 hover:text-white hover:bg-neutral-800">
                      <Power className="w-3.5 h-3.5" />
                    </button>
                    <button type="button" title="Issue a new key"
                      onClick={() => act(async () => {
                        if (!window.confirm(`Issue a new key for "${node.name}"? The old key stops working immediately.`)) return;
                        const res = await rotateBeaconNodeKey(node.id);
                        setNewKey({ name: node.name, key: res.agent_key });
                      })}
                      className="p-1.5 rounded-lg text-neutral-400 hover:text-white hover:bg-neutral-800">
                      <KeyRound className="w-3.5 h-3.5" />
                    </button>
                    <button type="button" title="Delete"
                      onClick={() => act(async () => {
                        if (!window.confirm(`Delete beacon agent "${node.name}"?`)) return;
                        await deleteBeaconNode(node.id);
                      })}
                      className="p-1.5 rounded-lg text-neutral-400 hover:text-red-300 hover:bg-neutral-800">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
                <p className="text-[11px] text-neutral-400 mt-1">
                  {node.online ? 'Online' : 'Offline'} · last seen {timeAgo(node.last_seen_at)}
                  {node.hostname ? ` · ${node.hostname}` : ''}{node.agent_version ? ` · v${node.agent_version}` : ''}
                </p>
                <p className="text-[11px] text-neutral-400">
                  Covers: {node.zone_names.length ? node.zone_names.join(', ') : 'all zones'}
                  {node.has_hotspot_passphrase ? ' · hotspot password set' : ''}
                </p>
                <div className="flex flex-wrap gap-1.5 mt-2">
                  <Pill ok={node.wifi_enabled && wifiCap?.available}>Wi-Fi {node.radio_state?.wifi?.state ? `· ${node.radio_state.wifi.state}` : ''}</Pill>
                  <Pill ok={node.ble_enabled && bleCap?.available}>BLE {node.radio_state?.ble?.state ? `· ${node.radio_state.ble.state}` : ''}</Pill>
                </div>
                {(wifiCap && !wifiCap.available && node.wifi_enabled) && (
                  <p className="text-[10px] text-amber-300/90 mt-1.5">Wi-Fi: {wifiCap.detail}</p>
                )}
                {(bleCap && !bleCap.available && node.ble_enabled) && (
                  <p className="text-[10px] text-amber-300/90 mt-1">BLE: {bleCap.detail}</p>
                )}
              </div>
            );
          })}
        </div>
      )}

      {showForm ? (
        <form onSubmit={submit} className="rounded-xl border border-neutral-700 bg-neutral-900 p-3 space-y-2.5">
          <input required minLength={2} maxLength={80} value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            placeholder="Name, e.g. Main gate laptop"
            className="w-full bg-black border border-neutral-700 rounded-lg px-3 py-2 text-xs text-white" />
          <div>
            <p className="text-[10px] font-bold uppercase tracking-wider text-neutral-400 mb-1">Zones covered (none = all)</p>
            <div className="flex flex-wrap gap-1.5">
              {zones.map((zone) => {
                const on = form.zone_ids.includes(zone.id);
                return (
                  <button type="button" key={zone.id}
                    onClick={() => setForm({ ...form, zone_ids: on ? form.zone_ids.filter(id => id !== zone.id) : [...form.zone_ids, zone.id] })}
                    className={`text-[11px] px-2 py-1 rounded-lg border ${on ? 'bg-white text-black border-white' : 'border-neutral-700 text-neutral-300'}`}>
                    {zone.name}
                  </button>
                );
              })}
            </div>
          </div>
          <div className="flex gap-4 text-xs text-neutral-300">
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.wifi_enabled}
              onChange={(e) => setForm({ ...form, wifi_enabled: e.target.checked })} /> Wi-Fi beacon</label>
            <label className="flex items-center gap-1.5"><input type="checkbox" checked={form.ble_enabled}
              onChange={(e) => setForm({ ...form, ble_enabled: e.target.checked })} /> BLE beacon</label>
          </div>
          <input value={form.hotspot_passphrase} maxLength={63}
            onChange={(e) => setForm({ ...form, hotspot_passphrase: e.target.value })}
            placeholder="Optional hotspot password (8-63 chars) so people can join and open the alert page"
            className="w-full bg-black border border-neutral-700 rounded-lg px-3 py-2 text-xs text-white" />
          <div className="flex gap-2">
            <button type="submit" disabled={busy}
              className="text-xs font-bold bg-white text-black px-3 py-2 rounded-lg inline-flex items-center gap-1.5 disabled:opacity-60">
              {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />} Create agent key
            </button>
            <button type="button" onClick={() => setShowForm(false)} className="text-xs text-neutral-400 px-3">Cancel</button>
          </div>
        </form>
      ) : (
        <button type="button" onClick={() => setShowForm(true)}
          className="text-xs font-bold border border-neutral-700 text-white hover:border-neutral-500 px-3 py-2 rounded-lg inline-flex items-center gap-1.5">
          <Plus className="w-3.5 h-3.5" /> Add beacon agent
        </button>
      )}
    </div>
  );
}

export default function BroadcastConsole({ currentUser, zones = [], broadcastEvent }) {
  const isAdmin = currentUser?.role === 'ADMIN';
  const [capabilities, setCapabilities] = useState(null);
  const [active, setActive] = useState([]);
  const [recent, setRecent] = useState([]);
  const [loadError, setLoadError] = useState('');
  const [endingId, setEndingId] = useState(null);
  const [sending, setSending] = useState(false);
  const [formError, setFormError] = useState('');
  const [notice, setNotice] = useState('');

  const activeZones = useMemo(() => zones.filter(z => z.is_active), [zones]);
  // null = not chosen yet (use the first zone); '' = all zones (site-wide)
  const [pickedZoneId, setPickedZoneId] = useState(null);
  const zoneId = pickedZoneId ?? (activeZones.length ? String(activeZones[0].id) : '');
  const selectedZone = activeZones.find(z => String(z.id) === String(zoneId)) || null;
  // Text fields left as null follow the selected zone's defaults until edited.
  const [draft, setDraft] = useState({
    level: null,
    title: null,
    message: null,
    ssid: null,
    channels: ['web', 'push'],
    duration: '60',
    sms_audience: 'NEARBY',
    sms_radius_meters: 2000,
  });
  const defaults = defaultsForZone(selectedZone);
  const form = {
    ...draft,
    level: draft.level ?? defaults.level,
    title: draft.title ?? defaults.title,
    message: draft.message ?? defaults.message,
    ssid: draft.ssid ?? defaults.ssid,
  };
  const setForm = (next) => setDraft(prev => ({ ...prev, ...next }));
  const chooseZone = (id) => {
    setPickedZoneId(id);
    setDraft(prev => ({ ...prev, level: null, title: null, message: null, ssid: null }));
  };

  const load = useCallback(async () => {
    try {
      const [caps, broadcasts] = await Promise.all([fetchAlertCapabilities(), fetchBroadcasts()]);
      setCapabilities(caps);
      setActive(broadcasts.active || []);
      setRecent(broadcasts.recent || []);
      setLoadError('');
    } catch (err) {
      setLoadError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 8000);
    return () => clearInterval(timer);
  }, [load]);

  // Live updates from the security WebSocket
  useEffect(() => {
    if (broadcastEvent) load();
  }, [broadcastEvent, load]);

  const channelInfo = capabilities?.channels || {};
  const ssid = sanitizeSsid(form.ssid);
  const toggleChannel = (id) => {
    if (id === 'web') return;
    setDraft(prev => ({
      ...prev,
      channels: prev.channels.includes(id) ? prev.channels.filter(c => c !== id) : [...prev.channels, id],
    }));
  };

  const handleStart = async (e) => {
    e.preventDefault();
    setFormError('');
    setNotice('');
    if (form.channels.includes('wifi') && !ssid) {
      setFormError('Enter a Wi-Fi name with letters or numbers.');
      return;
    }
    const smsInfo = channelInfo.sms;
    const lines = [
      `Send "${form.title}" to people near ${selectedZone ? selectedZone.name : 'all zones'}?`,
      '',
      `Channels: ${form.channels.map(c => CHANNELS.find(x => x.id === c)?.label || c).join(', ')}`,
    ];
    if (form.channels.includes('sms')) {
      lines.push(`SMS: up to ${form.sms_audience === 'ALL' ? smsInfo?.opted_in_users ?? '?' : 'nearby'} opted-in user(s) via ${smsInfo?.provider || 'provider'} — cannot be recalled once sent.`);
    }
    if (active.some(b => String(b.zone_id || '') === String(zoneId || ''))) {
      lines.push('', 'This replaces the alert currently active for this zone.');
    }
    if (!window.confirm(lines.join('\n'))) return;

    setSending(true);
    try {
      await startBroadcast({
        zone_id: zoneId || null,
        level: form.level,
        title: form.title,
        message: form.message,
        channels: form.channels,
        ssid: form.channels.includes('wifi') ? ssid : '',
        duration_minutes: form.duration ? Number(form.duration) : null,
        sms_audience: form.sms_audience,
        sms_radius_meters: Number(form.sms_radius_meters) || 2000,
      });
      setNotice('Alert is live.');
      load();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSending(false);
    }
  };

  const handleEnd = async (broadcast) => {
    if (!window.confirm(`End "${broadcast.title}"? Bystander pages show "all clear" and beacons stop.`)) return;
    setEndingId(broadcast.id);
    try {
      await endBroadcast(broadcast.id);
      load();
    } catch (err) {
      setLoadError(err.message);
    } finally {
      setEndingId(null);
    }
  };

  const alertUrls = capabilities?.alert_page;
  const shareUrls = [
    alertUrls?.public_url && { label: 'Public (internet)', url: alertUrls.public_url },
    { label: 'This computer', url: ALERT_PAGE_URL },
    ...((alertUrls?.lan_mode ? alertUrls?.lan_urls : []) || []).map(url => ({ label: 'Phones on this network / hotspot', url })),
  ].filter(Boolean);

  return (
    <div className="space-y-4 font-sans">
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-3">
        <div>
          <h2 className="text-xl font-black text-white flex items-center gap-2"><Radio className="w-5 h-5" /> Bystander Alerts</h2>
          <p className="text-xs text-neutral-400 mt-1 max-w-2xl">
            Warn everyone near a restricted zone at once: the live alert page, push notifications, SMS to opted-in users,
            and on-site Wi-Fi/BLE beacons. No GPS is needed from people receiving the alert.
          </p>
        </div>
        <div className="flex gap-2">
          <a href={ALERT_PAGE_URL} target="_blank" rel="noreferrer"
            className="text-xs font-bold border border-neutral-700 text-white hover:border-neutral-500 px-3 py-2 rounded-xl inline-flex items-center gap-1.5">
            <ExternalLink className="w-3.5 h-3.5" /> Open alert page
          </a>
          <button type="button" onClick={load}
            className="text-xs font-bold border border-neutral-700 text-white hover:border-neutral-500 px-3 py-2 rounded-xl inline-flex items-center gap-1.5">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        </div>
      </div>

      {loadError && (
        <div className="p-3 rounded-xl border border-red-800 bg-red-950/40 text-red-300 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" /> {loadError}
        </div>
      )}

      {/* Live alerts */}
      <section className="space-y-2">
        <h3 className="text-xs font-bold uppercase tracking-wider text-neutral-400">Live now</h3>
        {active.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-neutral-800 p-4 text-sm text-neutral-400">
            No active bystander alert. {capabilities?.auto_on_violation_channels?.length
              ? `Zone breaches automatically alert via: ${capabilities.auto_on_violation_channels.join(', ')}.`
              : 'Automatic alerts on zone breaches are turned off.'}
          </div>
        ) : (
          active.map(b => (
            <ActiveBroadcastCard key={b.id} broadcast={b} onEnd={handleEnd} ending={endingId === b.id} />
          ))
        )}
      </section>

      <div className="grid lg:grid-cols-5 gap-4">
        {/* Compose */}
        <form onSubmit={handleStart} className="lg:col-span-3 rounded-2xl border border-neutral-800 bg-neutral-950 p-4 space-y-3.5">
          <h3 className="text-sm font-black text-white flex items-center gap-2"><Send className="w-4 h-4" /> New alert</h3>

          <div className="grid sm:grid-cols-2 gap-3">
            <label className="block">
              <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-400">Zone</span>
              <select value={zoneId} onChange={(e) => chooseZone(e.target.value)}
                className="mt-1 w-full bg-black border border-neutral-700 rounded-xl px-3 py-2 text-xs text-white">
                {activeZones.map(z => <option key={z.id} value={z.id}>{z.name}</option>)}
                <option value="">All zones (site-wide)</option>
              </select>
            </label>
            <label className="block">
              <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-400">Level</span>
              <select value={form.level} onChange={(e) => setForm({ ...form, level: e.target.value })}
                className="mt-1 w-full bg-black border border-neutral-700 rounded-xl px-3 py-2 text-xs text-white">
                {LEVELS.map(l => <option key={l} value={l}>{l}</option>)}
              </select>
            </label>
          </div>

          <label className="block">
            <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-400">Title</span>
            <input required minLength={3} maxLength={80} value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              className="mt-1 w-full bg-black border border-neutral-700 rounded-xl px-3 py-2 text-sm text-white" />
          </label>

          <label className="block">
            <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-400 flex justify-between">
              <span>Message</span>
              <span className="normal-case font-normal">{form.message.length}/320</span>
            </span>
            <textarea required minLength={10} maxLength={320} rows={3} value={form.message}
              onChange={(e) => setForm({ ...form, message: e.target.value })}
              className="mt-1 w-full bg-black border border-neutral-700 rounded-xl px-3 py-2 text-sm text-white" />
          </label>

          <div>
            <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-400">Channels</span>
            <div className="mt-1.5 grid sm:grid-cols-2 gap-2">
              {CHANNELS.map((channel) => {
                const Icon = channel.icon;
                const checked = form.channels.includes(channel.id);
                const info = channelInfo[channel.id];
                const ready = info ? info.available : channel.id === 'web';
                return (
                  <label key={channel.id}
                    className={`flex items-start gap-2.5 rounded-xl border p-2.5 cursor-pointer transition ${
                      checked ? 'border-white bg-neutral-900' : 'border-neutral-800 hover:border-neutral-600'
                    } ${channel.id === 'web' ? 'cursor-default' : ''}`}>
                    <input type="checkbox" className="mt-0.5" checked={checked} disabled={channel.id === 'web'}
                      onChange={() => toggleChannel(channel.id)} />
                    <div className="min-w-0">
                      <p className="text-xs font-bold text-white flex items-center gap-1.5">
                        <Icon className="w-3.5 h-3.5" /> {channel.label}
                        <span className={`w-1.5 h-1.5 rounded-full ${ready ? 'bg-emerald-400' : 'bg-amber-400'}`} />
                      </p>
                      <p className="text-[10px] text-neutral-400 leading-snug mt-0.5">{channel.hint}</p>
                      {info?.detail && channel.id !== 'web' && (
                        <p className={`text-[10px] mt-0.5 ${ready ? 'text-emerald-300/80' : 'text-amber-300/90'}`}>{info.detail}</p>
                      )}
                    </div>
                  </label>
                );
              })}
            </div>
          </div>

          {form.channels.includes('wifi') && (
            <div className="rounded-xl border border-neutral-800 p-3 space-y-2">
              <label className="block">
                <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-400 flex justify-between">
                  <span>Wi-Fi name shown on phones</span><span className="normal-case font-normal">{ssid.length}/32</span>
                </span>
                <input value={form.ssid} maxLength={40} onChange={(e) => setForm({ ...form, ssid: e.target.value })}
                  className="mt-1 w-full bg-black border border-neutral-700 rounded-xl px-3 py-2 text-sm font-mono text-white" />
              </label>
              <div className="rounded-lg bg-white text-black px-3 py-2 flex items-center gap-2 text-sm">
                <Wifi className="w-4 h-4" /> <span className="font-medium truncate">{ssid || '—'}</span>
                <span className="ml-auto text-[10px] text-neutral-500">phone Wi-Fi list preview</span>
              </div>
            </div>
          )}

          {form.channels.includes('sms') && (
            <div className="rounded-xl border border-neutral-800 p-3 grid sm:grid-cols-2 gap-3">
              <label className="block">
                <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-400">SMS recipients</span>
                <select value={form.sms_audience} onChange={(e) => setForm({ ...form, sms_audience: e.target.value })}
                  className="mt-1 w-full bg-black border border-neutral-700 rounded-xl px-3 py-2 text-xs text-white">
                  <option value="NEARBY">Opted-in users last seen near the zone</option>
                  <option value="ALL">All opted-in users</option>
                </select>
              </label>
              {form.sms_audience === 'NEARBY' && (
                <label className="block">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-400">Radius (metres)</span>
                  <input type="number" min={50} max={50000} step={50} value={form.sms_radius_meters}
                    onChange={(e) => setForm({ ...form, sms_radius_meters: e.target.value })}
                    className="mt-1 w-full bg-black border border-neutral-700 rounded-xl px-3 py-2 text-xs text-white" />
                </label>
              )}
              <p className="sm:col-span-2 text-[10px] text-neutral-400">
                {channelInfo.sms?.opted_in_users ?? 0} user(s) opted in ({channelInfo.sms?.opted_in_with_location ?? 0} with a known location).
                About {smsSegments(`${form.title}. ${form.message}`)} SMS segment(s) per person.
              </p>
            </div>
          )}

          <label className="block">
            <span className="text-[10px] font-bold uppercase tracking-wider text-neutral-400">Duration</span>
            <select value={form.duration} onChange={(e) => setForm({ ...form, duration: e.target.value })}
              className="mt-1 w-full bg-black border border-neutral-700 rounded-xl px-3 py-2 text-xs text-white">
              {DURATIONS.map(d => <option key={d.value} value={d.value}>{d.label}</option>)}
            </select>
          </label>

          {formError && <p className="text-xs text-red-300 flex items-center gap-1.5"><AlertTriangle className="w-3.5 h-3.5" /> {formError}</p>}
          {notice && <p className="text-xs text-emerald-300 flex items-center gap-1.5"><CheckCircle2 className="w-3.5 h-3.5" /> {notice}</p>}

          <button type="submit" disabled={sending}
            className="w-full bg-red-600 hover:bg-red-500 disabled:opacity-60 text-[#ffffff] font-black text-sm py-3 rounded-xl inline-flex items-center justify-center gap-2">
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Radio className="w-4 h-4" />}
            Broadcast alert
          </button>
        </form>

        {/* Readiness + sharing */}
        <div className="lg:col-span-2 space-y-4">
          <section className="rounded-2xl border border-neutral-800 bg-neutral-950 p-4 space-y-2.5">
            <h3 className="text-sm font-black text-white flex items-center gap-2"><Smartphone className="w-4 h-4" /> Reach right now</h3>
            <ul className="text-xs text-neutral-300 space-y-1.5">
              <li className="flex justify-between gap-2"><span>Alert pages open</span><span className="font-bold">{channelInfo.web?.listeners ?? 0}</span></li>
              <li className="flex justify-between gap-2"><span>Phones subscribed to push</span><span className="font-bold">{channelInfo.push?.subscribers ?? (channelInfo.push?.configured ? 0 : '—')}</span></li>
              <li className="flex justify-between gap-2"><span>SMS opted-in users</span><span className="font-bold">{channelInfo.sms?.opted_in_users ?? 0}</span></li>
              <li className="flex justify-between gap-2"><span>Beacon agents online</span><span className="font-bold">{capabilities?.agents ? `${capabilities.agents.online}/${capabilities.agents.total}` : '—'}</span></li>
            </ul>
          </section>

          <section className="rounded-2xl border border-neutral-800 bg-neutral-950 p-4 space-y-2.5">
            <h3 className="text-sm font-black text-white flex items-center gap-2"><Globe className="w-4 h-4" /> Share the alert page</h3>
            <p className="text-[11px] text-neutral-400">
              Put this link (or a QR code of it) on signs at the gate. Visitors open it once and can turn on push alerts.
            </p>
            {shareUrls.map(({ label, url }) => (
              <div key={url} className="flex items-center gap-2">
                <div className="min-w-0 flex-1">
                  <p className="text-[10px] uppercase font-bold tracking-wider text-neutral-500">{label}</p>
                  <p className="text-xs font-mono text-white truncate">{url}</p>
                </div>
                <button type="button" onClick={() => copyText(url)} title="Copy"
                  className="p-2 rounded-lg border border-neutral-800 text-neutral-300 hover:text-white">
                  <Copy className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
            {!alertUrls?.lan_mode && (
              <p className="text-[10px] text-neutral-500">
                To reach phones on the same Wi-Fi or on the beacon hotspot without internet, start GeoGuard with
                <span className="font-mono"> start_system.bat lan</span>.
              </p>
            )}
          </section>

          <section className="rounded-2xl border border-neutral-800 bg-neutral-950 p-4 space-y-2.5">
            <h3 className="text-sm font-black text-white flex items-center gap-2"><Wifi className="w-4 h-4" /> Beacon agents</h3>
            <BeaconAgents zones={activeZones} isAdmin={isAdmin} />
          </section>
        </div>
      </div>

      {/* History */}
      <section className="rounded-2xl border border-neutral-800 bg-neutral-950 p-4">
        <h3 className="text-sm font-black text-white mb-2">Recent alerts</h3>
        {recent.length === 0 ? (
          <p className="text-xs text-neutral-400">Nothing sent yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="text-neutral-500 text-left">
                <tr>
                  <th className="py-1.5 pr-3 font-semibold">Started</th>
                  <th className="py-1.5 pr-3 font-semibold">Zone</th>
                  <th className="py-1.5 pr-3 font-semibold">Title</th>
                  <th className="py-1.5 pr-3 font-semibold">Channels</th>
                  <th className="py-1.5 pr-3 font-semibold">Status</th>
                  <th className="py-1.5 font-semibold">By</th>
                </tr>
              </thead>
              <tbody className="text-neutral-300">
                {recent.map(b => (
                  <tr key={b.id} className="border-t border-neutral-900">
                    <td className="py-1.5 pr-3 whitespace-nowrap">{formatTime(b.started_at)}</td>
                    <td className="py-1.5 pr-3">{b.zone_name || 'All zones'}</td>
                    <td className="py-1.5 pr-3">{b.title}</td>
                    <td className="py-1.5 pr-3">{b.channels.join(', ')}</td>
                    <td className="py-1.5 pr-3">
                      <span className={b.status === 'ACTIVE' ? 'text-red-300 font-bold' : 'text-neutral-400'}>{b.status}</span>
                    </td>
                    <td className="py-1.5">{b.created_by || (b.trigger === 'AUTO_VIOLATION' ? 'auto' : '—')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
