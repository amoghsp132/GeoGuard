import React, { useMemo, useRef, useState } from 'react';
import {
  Bell,
  Car,
  FileText,
  LogOut,
  Map as MapIcon,
  MapPin,
  MessageSquare,
  MessageSquareOff,
  Navigation,
  Radio,
  Search,
  Settings,
  Shield,
  UserCheck,
} from 'lucide-react';
import { updateMe } from '../api';
import BrandMark from './BrandMark';

const TABS = [
  { id: 'security', label: 'Live Map', icon: MapIcon, staff: true },
  { id: 'driver', label: 'Driver', icon: Navigation },
  { id: 'zones', label: 'Geofences', icon: MapPin, staff: true },
  { id: 'alerts', label: 'Bystander Alerts', icon: Radio, staff: true },
  { id: 'audit', label: 'Incidents', icon: FileText, staff: true },
  { id: 'admin', label: 'Admin', icon: Settings, admin: true },
];

function initials(name) {
  return String(name || '?').split(/\s+/).filter(Boolean).slice(0, 2).map(p => p[0]).join('').toUpperCase() || '?';
}

export default function Header({
  activeTab,
  setActiveTab,
  wsConnected,
  stats,
  currentUser,
  vehicles = [],
  zones = [],
  onSearchSelect,
  onLogout,
  onUserUpdated,
}) {
  const [savingSms, setSavingSms] = useState(false);
  const [query, setQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const searchRef = useRef(null);
  const role = currentUser?.role;
  const isStaff = role === 'ADMIN' || role === 'SECURITY';
  const smsOn = Boolean(currentUser?.sms_alerts_opt_in);
  const activeIncidents = stats?.active_violations ?? 0;

  const tabs = TABS.filter(t => (t.admin ? role === 'ADMIN' : t.staff ? isStaff : true));

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    const v = vehicles
      .filter(x => `${x.vehicle_number} ${x.driver_name || ''}`.toLowerCase().includes(q))
      .slice(0, 5)
      .map(item => ({ type: 'vehicle', item, label: item.vehicle_number, sub: item.driver_name }));
    const z = zones
      .filter(x => x.name.toLowerCase().includes(q))
      .slice(0, 4)
      .map(item => ({ type: 'zone', item, label: item.name, sub: item.zone_type?.replace('_', ' ').toLowerCase() }));
    return [...v, ...z];
  }, [query, vehicles, zones]);

  const pick = (result) => {
    setQuery('');
    setSearchOpen(false);
    if (onSearchSelect) onSearchSelect(result);
  };

  const toggleSmsAlerts = async () => {
    if (!currentUser) return;
    if (!smsOn && !currentUser.phone) {
      window.alert('Add a phone number to your account before enabling SMS alerts.');
      return;
    }
    setSavingSms(true);
    try {
      const res = await updateMe({ sms_alerts_opt_in: !smsOn });
      if (onUserUpdated) onUserUpdated(res.user);
    } catch (err) {
      window.alert(err.message || 'Could not update SMS alert preference.');
    } finally {
      setSavingSms(false);
    }
  };

  const RoleIcon = role === 'ADMIN' ? UserCheck : role === 'DRIVER' ? Car : Shield;

  return (
    <header className="sticky top-0 z-[1100] border-b border-white/[0.06] bg-black/85 backdrop-blur-xl">
      <div className="flex h-14 items-center gap-3 px-3 sm:px-5">
        <button type="button" onClick={() => setActiveTab(isStaff ? 'security' : 'driver')}
          className="flex shrink-0 items-center gap-2 rounded-lg pr-2" aria-label="GeoGuard home">
          <BrandMark className="h-7 w-7" />
          <span className="hidden text-[15px] font-semibold tracking-tight text-white sm:block">GeoGuard</span>
        </button>

        {/* Tabs (desktop) */}
        <nav className="hidden min-w-0 items-center gap-0.5 rounded-xl border border-white/[0.06] bg-neutral-950/80 p-1 lg:flex" aria-label="Main">
          {tabs.map(tab => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button key={tab.id} type="button" onClick={() => setActiveTab(tab.id)}
                aria-current={active ? 'page' : undefined}
                className={`flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-[12.5px] font-medium transition ${
                  active ? 'bg-neutral-800 text-white shadow-[inset_0_0_0_1px_rgba(235,236,238,0.08)]' : 'text-neutral-400 hover:text-white'
                }`}>
                <Icon className={`h-3.5 w-3.5 ${active ? 'text-lime-300' : ''}`} />
                {tab.label}
                {tab.id === 'audit' && activeIncidents > 0 && (
                  <span className="ml-0.5 rounded-full bg-red-500 px-1.5 text-[10px] font-bold leading-4 text-white tabular">{activeIncidents}</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="ml-auto flex items-center gap-2">
          {/* Search */}
          {isStaff && (
            <div className="relative hidden md:block" ref={searchRef}>
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-neutral-500" />
              <input
                value={query}
                onChange={(e) => { setQuery(e.target.value); setSearchOpen(true); }}
                onFocus={() => setSearchOpen(true)}
                onBlur={() => setTimeout(() => setSearchOpen(false), 150)}
                onKeyDown={(e) => { if (e.key === 'Enter' && results[0]) pick(results[0]); if (e.key === 'Escape') setSearchOpen(false); }}
                placeholder="Search vehicle, driver, zone"
                aria-label="Search vehicles and zones"
                className="h-9 w-64 rounded-xl border border-white/[0.07] bg-neutral-950 pl-8 pr-3 text-[12.5px] text-white placeholder:text-neutral-500 focus:border-lime-300/50 focus:outline-none xl:w-72"
              />
              {searchOpen && query && (
                <div className="gg-panel absolute right-0 top-11 w-80 overflow-hidden p-1.5">
                  {results.length === 0 ? (
                    <p className="px-3 py-2.5 text-xs text-neutral-400">No vehicle or zone matches "{query}".</p>
                  ) : results.map((r) => (
                    <button key={`${r.type}-${r.item.id}`} type="button" onMouseDown={() => pick(r)}
                      className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left hover:bg-white/[0.05]">
                      <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-neutral-800 text-neutral-300">
                        {r.type === 'vehicle' ? <Car className="h-3.5 w-3.5" /> : <MapPin className="h-3.5 w-3.5" />}
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate text-xs font-semibold text-white">{r.label}</span>
                        <span className="block truncate text-[11px] capitalize text-neutral-400">{r.type} · {r.sub}</span>
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Live status */}
          <span className={`flex h-9 items-center gap-1.5 rounded-xl border px-2.5 text-[11px] font-semibold tracking-wide ${
            wsConnected ? 'border-lime-300/25 bg-lime-300/[0.07] text-lime-300' : 'border-white/[0.07] text-neutral-400'
          }`} role="status">
            <span className={`h-1.5 w-1.5 rounded-full ${wsConnected ? 'bg-lime-300 pulsing-lime' : 'bg-neutral-500'}`} />
            {wsConnected ? 'Live' : 'Connecting'}
          </span>

          {isStaff && (
            <button type="button" onClick={() => setActiveTab('audit')} title={`${activeIncidents} active incident(s)`}
              className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-white/[0.07] text-neutral-300 hover:text-white">
              <Bell className="h-4 w-4" />
              {activeIncidents > 0 && <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-red-500 ring-2 ring-black" />}
            </button>
          )}

          {/* Account */}
          <div className="relative">
            <button type="button" onClick={() => setMenuOpen(o => !o)} aria-expanded={menuOpen}
              className="flex h-9 items-center gap-2 rounded-xl border border-white/[0.07] pl-1 pr-2.5 hover:border-white/[0.14]">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-lime-300 text-[11px] font-bold text-black">
                {initials(currentUser?.full_name || currentUser?.username)}
              </span>
              <span className="hidden text-left leading-tight sm:block">
                <span className="block max-w-[120px] truncate text-[12px] font-semibold text-white">{currentUser?.full_name || currentUser?.username}</span>
                <span className="flex items-center gap-1 text-[10px] text-neutral-400"><RoleIcon className="h-2.5 w-2.5" />{role?.toLowerCase()}</span>
              </span>
            </button>
            {menuOpen && (
              <div className="gg-panel absolute right-0 top-11 w-64 p-1.5" onMouseLeave={() => setMenuOpen(false)}>
                <div className="px-3 py-2">
                  <p className="text-xs font-semibold text-white">{currentUser?.full_name || currentUser?.username}</p>
                  <p className="text-[11px] text-neutral-400">@{currentUser?.username} · {currentUser?.phone || 'no phone'}</p>
                </div>
                <button type="button" onClick={toggleSmsAlerts} disabled={savingSms}
                  className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs text-neutral-200 hover:bg-white/[0.05] disabled:opacity-50">
                  {smsOn ? <MessageSquare className="h-3.5 w-3.5 text-lime-300" /> : <MessageSquareOff className="h-3.5 w-3.5 text-neutral-500" />}
                  SMS safety alerts: <span className={smsOn ? 'font-semibold text-lime-300' : 'text-neutral-400'}>{smsOn ? 'On' : 'Off'}</span>
                </button>
                <button type="button" onClick={onLogout}
                  className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs text-neutral-200 hover:bg-white/[0.05]">
                  <LogOut className="h-3.5 w-3.5" /> Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Tabs (mobile / tablet) */}
      <nav className="flex gap-1 overflow-x-auto border-t border-white/[0.05] px-3 py-1.5 lg:hidden" aria-label="Main">
        {tabs.map(tab => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button key={tab.id} type="button" onClick={() => setActiveTab(tab.id)}
              className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                active ? 'bg-neutral-800 text-white' : 'text-neutral-400'
              }`}>
              <Icon className={`h-3.5 w-3.5 ${active ? 'text-lime-300' : ''}`} />
              {tab.label}
            </button>
          );
        })}
      </nav>
    </header>
  );
}
