import React from 'react';
import {
  Building2,
  FileText,
  KeyRound,
  Map as MapIcon,
  MapPin,
  Settings,
  Shield,
  Users,
} from 'lucide-react';
import BrandMark from './BrandMark';

export const NAV_SECTIONS = [
  {
    title: 'Monitoring',
    items: [
      { id: 'security', label: 'Live operations', icon: MapIcon, staff: true },
      { id: 'audit', label: 'Incidents', icon: FileText, staff: true, badge: 'incidents' },
    ],
  },
  {
    title: 'Configuration',
    items: [
      { id: 'zones', label: 'Zones & geofences', icon: MapPin, staff: true },
      { id: 'access', label: 'Access control', icon: KeyRound, staff: true },
      { id: 'registry', label: 'People & vehicles', icon: Users, staff: true },
    ],
  },
  {
    title: 'My Access',
    items: [
      { id: 'portal', label: 'My Geofence Portal', icon: Shield, driverOnly: true },
    ],
  },
  {
    title: 'Administration',
    items: [
      { id: 'admin', label: 'Users & audit log', icon: Settings, admin: true },
    ],
  },
];

export function allowedNav(role) {
  const isStaff = role === 'ADMIN' || role === 'SECURITY';
  return NAV_SECTIONS
    .map(section => ({
      ...section,
      items: section.items.filter(item => {
        if (item.admin) return role === 'ADMIN';
        if (item.staff) return isStaff;
        if (item.driverOnly) return !isStaff;
        return true;
      }),
    }))
    .filter(section => section.items.length > 0);
}

export default function Sidebar({
  role,
  activeTab,
  setActiveTab,
  activeIncidents = 0,
  siteName = '',
  organisationName = '',
}) {
  const sections = allowedNav(role);
  const orgLabel = organisationName || siteName || 'GeoGuard Organization';
  return (
    <aside className="sticky top-0 hidden h-screen w-[232px] shrink-0 flex-col bg-[#0f1f3a] text-[#c9d3e3] lg:flex">
      <div className="flex h-14 items-center gap-2.5 border-b border-[#1c2f52] px-4">
        <BrandMark className="h-7 w-7" />
        <div className="leading-tight">
          <p className="text-[14px] font-semibold tracking-tight text-[#ffffff]" style={{ color: '#ffffff' }}>GeoGuard</p>
          <p className="text-[10.5px] text-[#8fa3c4]">Access &amp; Geofence Control</p>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-2 py-3" aria-label="Main">
        {sections.map(section => (
          <div key={section.title} className="mb-3">
            <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#7086a8]">{section.title}</p>
            {section.items.map(item => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button key={item.id} type="button" onClick={() => setActiveTab(item.id)}
                  aria-current={active ? 'page' : undefined}
                  className={`mb-px flex w-full items-center gap-2.5 border-l-2 px-2.5 py-[7px] text-left text-[13px] transition ${
                    active
                      ? 'border-[#4d8ef0] bg-[#1a3260] font-medium text-[#ffffff]'
                      : 'border-transparent hover:bg-[#162a4d] hover:text-[#ffffff]'
                  }`}
                  style={active ? { color: '#ffffff' } : undefined}>
                  <Icon className="h-4 w-4 shrink-0 opacity-90" />
                  <span className="flex-1 truncate">{item.label}</span>
                  {item.badge === 'incidents' && activeIncidents > 0 && (
                    <span className="rounded-sm bg-[#c22a2a] px-1.5 text-[10px] font-bold leading-4 tabular" style={{ color: '#ffffff' }}>
                      {activeIncidents}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        ))}
      </nav>

      <div className="border-t border-[#1c2f52] px-4 py-3">
        <div className="flex items-center gap-2 text-[11px] text-[#8fa3c4]">
          <Building2 className="h-3.5 w-3.5 shrink-0" />
          <span className="truncate" title={orgLabel}>{orgLabel}</span>
        </div>
        <p className="mt-1 text-[10px] text-[#5d7397]">Road-Network Geofencing · v2.0</p>
      </div>
    </aside>
  );
}
