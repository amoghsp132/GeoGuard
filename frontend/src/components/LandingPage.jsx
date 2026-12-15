import React from 'react';
import {
  ArrowRight,
  Building2,
  KeyRound,
  MapPin,
  Navigation,
  Shield,
  ShieldAlert,
  UserCheck,
  Users,
} from 'lucide-react';
import BrandMark from './BrandMark';

const CAPABILITIES = [
  {
    icon: Navigation,
    title: 'Road-network-aware distance & ETA',
    description:
      'Computes real OSRM driving distances and ETA along the road network — avoiding false alarms from straight-line proximity across barriers.',
  },
  {
    icon: ShieldAlert,
    title: 'Early warnings & instant violation detection',
    description:
      'Triggers approaching warnings before entry and logs timestamped breaches in real time over WebSockets as vehicles or people cross restricted polygons.',
  },
  {
    icon: Building2,
    title: 'Organisation-to-individual interaction',
    description:
      'Built for every organisation — enterprises, residential societies, industrial facilities, logistics hubs, and institutions — connecting admins, security, and individuals.',
  },
  {
    icon: KeyRound,
    title: 'Clean role-based access control',
    description:
      'Deny-by-default zone × role × schedule matrix. Each member or vehicle receives tailored permissions, while admins and security govern operations.',
  },
];

const RBAC_ROLES = [
  {
    icon: UserCheck,
    name: 'Organisation Administrator',
    scope: 'Full governance',
    detail: 'Configure restricted geofences, manage the zone × role access matrix, onboard users, and review system audit logs.',
  },
  {
    icon: Shield,
    name: 'Security Operator',
    scope: 'Live monitoring & response',
    detail: 'Monitor real-time vehicle and member feeds on the operations map, acknowledge/resolve breaches, and simulate routes.',
  },
  {
    icon: Users,
    name: 'Member / Vehicle Driver',
    scope: 'Individual portal',
    detail: 'Join your organisation seamlessly, inspect your permitted zones and schedules, share live GPS, and receive instant boundary warnings.',
  },
];

export default function LandingPage({ onGoToLogin, onGoToSignup }) {
  return (
    <div className="min-h-screen bg-black text-white font-sans flex flex-col">
      {/* Top Bar */}
      <header className="border-b border-neutral-800 bg-neutral-950">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-2.5">
            <BrandMark className="h-8 w-8" />
            <div>
              <span className="text-base font-semibold tracking-tight text-white">GeoGuard</span>
              <span className="hidden sm:inline text-xs text-neutral-400 ml-2.5">
                Road-Network-Aware GPS Geofencing
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onGoToLogin}
              className="rounded-[4px] border border-neutral-700 bg-neutral-950 px-4 py-2 text-xs font-semibold text-white hover:bg-neutral-900 transition"
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={onGoToSignup}
              className="rounded-[4px] bg-lime-300 px-4 py-2 text-xs font-semibold text-black hover:bg-lime-200 transition flex items-center gap-1.5"
            >
              <span>Create account</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="bg-[#0f1f3a] border-b border-[#1c2f52]">
        <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6 lg:py-20 grid gap-10 lg:grid-cols-[1.25fr_0.95fr] items-center">
          <div>
            <span className="inline-flex items-center gap-2 rounded-[4px] border border-[#2b4573] bg-[#162a4d] px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.08em]" style={{ color: '#9bb6e3' }}>
              <MapPin className="h-3.5 w-3.5" />
              Universal Geofencing &amp; Access Platform
            </span>
            <h1 className="mt-4 text-3xl sm:text-4xl lg:text-[40px] font-semibold leading-tight tracking-tight" style={{ color: '#ffffff' }}>
              A Road-Network-Aware GPS Geofencing System for Restricted-Area Vehicle Warning and Violation Detection
            </h1>
            <p className="mt-4 max-w-2xl text-sm sm:text-base leading-relaxed" style={{ color: '#c4d2e8' }}>
              Designed for seamless <strong>organisation-to-individual interaction</strong> across any environment —
              enterprises, residential societies, industrial plants, logistics hubs, or secure facilities — backed by
              clean role-based access control.
            </p>
            <div className="mt-7 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onGoToLogin}
                className="rounded-[4px] bg-[#4d8ef0] hover:bg-[#3b7de0] px-6 py-3 text-sm font-semibold transition flex items-center gap-2"
                style={{ color: '#ffffff' }}
              >
                <span>Sign in to your organisation</span>
                <ArrowRight className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={onGoToSignup}
                className="rounded-[4px] border border-[#3a598e] bg-[#162a4d] hover:bg-[#1d3663] px-6 py-3 text-sm font-semibold transition"
                style={{ color: '#ffffff' }}
              >
                New user? Join an organisation
              </button>
            </div>
          </div>

          {/* Right Summary Card */}
          <div className="rounded-[6px] border border-[#28426f] bg-[#132647] p-6 space-y-4">
            <p className="text-[11px] font-semibold uppercase tracking-[0.08em]" style={{ color: '#8fa3c4' }}>
              How it works
            </p>
            {[
              ['1. Search or enter your organisation', 'Find your organisation instantly — or type a new one to continue even if an admin hasn’t added you yet.'],
              ['2. Optional Organisation ID', 'Provide an Employee ID, Flat/Resident ID, or Badge No. without ever getting blocked.'],
              ['3. Road-aware geofence enforcement', 'Approaching vehicles receive OSRM road-distance warnings; unauthorized entries trigger live security incidents.'],
            ].map(([step, desc]) => (
              <div key={step} className="border-b border-[#223961] pb-3 last:border-b-0 last:pb-0">
                <p className="text-sm font-semibold" style={{ color: '#ffffff' }}>{step}</p>
                <p className="mt-1 text-xs leading-relaxed" style={{ color: '#b4c2d9' }}>{desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Capabilities */}
      <section className="mx-auto max-w-6xl w-full px-4 py-12 sm:px-6 space-y-10 flex-1">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-white">Core System Capabilities</h2>
          <p className="mt-1 text-sm text-neutral-400">
            Built to serve any organisation and individual with zero domain lock-in.
          </p>
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            {CAPABILITIES.map((cap) => {
              const Icon = cap.icon;
              return (
                <div key={cap.title} className="ent-card p-5 flex gap-4">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[4px] bg-lime-950 text-lime-300 border border-lime-800">
                    <Icon className="h-5 w-5" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold text-white">{cap.title}</h3>
                    <p className="mt-1 text-xs leading-relaxed text-neutral-400">{cap.description}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Clean RBAC */}
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-white">Role-Based Access Control (RBAC)</h2>
          <p className="mt-1 text-sm text-neutral-400">
            Clear separation of duties between administrators, security operators, and individual members or drivers.
          </p>
          <div className="mt-5 grid gap-4 md:grid-cols-3">
            {RBAC_ROLES.map((r) => {
              const Icon = r.icon;
              return (
                <div key={r.name} className="ent-card p-5 space-y-2">
                  <div className="flex items-center justify-between">
                    <Icon className="h-5 w-5 text-lime-300" />
                    <span className="ent-badge ent-badge-blue">{r.scope}</span>
                  </div>
                  <h3 className="text-sm font-semibold text-white pt-1">{r.name}</h3>
                  <p className="text-xs leading-relaxed text-neutral-400">{r.detail}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <footer className="border-t border-neutral-800 bg-neutral-950 px-6 py-4 text-center text-xs text-neutral-500">
        GeoGuard · Road-Network-Aware GPS Geofencing System for Restricted-Area Vehicle Warning and Violation Detection
      </footer>
    </div>
  );
}
