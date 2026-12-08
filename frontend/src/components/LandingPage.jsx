import React, { useEffect, useState } from 'react';
import { MapContainer, Polygon, Tooltip } from 'react-leaflet';
import L from 'leaflet';
import {
  ArrowRight,
  BarChart3,
  Bell,
  ExternalLink,
  Lock,
  MapPin,
  Navigation,
  Radio,
  Route,
  ShieldAlert,
  Smartphone,
  Wifi,
} from 'lucide-react';
import NearbyWarningDemo from './NearbyWarningDemo';
import LiveBroadcastBanner from './LiveBroadcastBanner';
import BrandMark from './BrandMark';
import BaseLayers from './map/BaseLayers';
import { ALERT_PAGE_URL, fetchPublicZones } from '../api';

const FEATURES = [
  { icon: Route, title: 'Road-aware early warning', text: 'Distance and ETA to the zone boundary are measured along the road network (OSRM), so drivers are warned before the turn, not after it.' },
  { icon: ShieldAlert, title: 'Instant breach detection', text: 'Every GPS ping is checked against the zone polygons. A breach opens an incident and reaches the security desk over WebSockets.' },
  { icon: MapPin, title: 'Live operations map', text: 'Vehicles, geofences, a risk queue, live feed and 24-hour activity in one map-centred workspace.' },
  { icon: Radio, title: 'Bystander broadcast', text: 'Warn everyone nearby at once: live alert page, push notifications and Wi-Fi/BLE beacons from an ordinary laptop. No GPS needed from them.' },
  { icon: BarChart3, title: 'Audit and analytics', text: 'Every warning, breach and response is logged and exportable, with response-time and compliance metrics.' },
  { icon: Lock, title: 'Secure by design', text: 'Token sessions, role-based access, approval for staff accounts, lockout on repeated failures.' },
];

const STEPS = [
  { n: '01', title: 'Draw the zone', text: 'Mark the restricted perimeter on the map and set a warning distance.' },
  { n: '02', title: 'Track vehicles', text: 'Drivers\' phones or telematics send GPS pings. No new hardware.' },
  { n: '03', title: 'Warn before entry', text: 'Inside the warning distance the driver gets an in-cab alert with distance and ETA.' },
  { n: '04', title: 'Respond to breaches', text: 'Security sees the breach live, people nearby are warned, the incident is logged.' },
];

function PreviewMap() {
  const [zones, setZones] = useState([]);
  useEffect(() => {
    fetchPublicZones().then(z => setZones(Array.isArray(z) ? z.filter(x => x.coordinates?.length >= 3) : [])).catch(() => {});
  }, []);
  const pts = zones.flatMap(z => z.coordinates);
  const bounds = pts.length ? L.latLngBounds(pts) : null;
  return (
    <MapContainer key={bounds ? 'fit' : 'default'}
      {...(bounds ? { bounds, boundsOptions: { paddingTopLeft: [40, 120], paddingBottomRight: [40, 90] } } : { center: [15.437, 75.015], zoom: 13 })}
      zoomControl={false} scrollWheelZoom={false} dragging={false} doubleClickZoom={false} attributionControl
      className="h-full w-full gg-map-satellite">
      <BaseLayers mode="satellite" />
      {zones.map(z => (
        <Polygon key={z.id} positions={z.coordinates}
          pathOptions={{ color: z.color || '#d4ee55', weight: 2, dashArray: '6 6', fillColor: z.color || '#d4ee55', fillOpacity: 0.18 }}>
          <Tooltip permanent direction="center" className="gg-zone-label">{z.name}</Tooltip>
        </Polygon>
      ))}
    </MapContainer>
  );
}

export default function LandingPage({ onGoToSignup, onGoToLogin }) {
  return (
    <div className="min-h-screen bg-black text-neutral-100 selection:bg-lime-300 selection:text-black">
      <LiveBroadcastBanner />

      <header className="sticky top-0 z-[1100] border-b border-white/[0.06] bg-black/80 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-6 px-4 sm:px-6">
          <span className="flex items-center gap-2">
            <BrandMark className="h-8 w-8" />
            <span className="text-base font-semibold tracking-tight text-white">GeoGuard</span>
          </span>
          <nav className="hidden items-center gap-5 text-[13px] text-neutral-400 md:flex">
            <a href="#features" className="hover:text-white">Features</a>
            <a href="#how" className="hover:text-white">How it works</a>
            <a href="#try" className="hover:text-white">Try on your phone</a>
            <a href={ALERT_PAGE_URL} className="hover:text-white">Live alerts</a>
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <button type="button" onClick={onGoToLogin} className="rounded-xl px-3.5 py-2 text-[13px] font-medium text-neutral-200 hover:text-white">
              Log in
            </button>
            <button type="button" onClick={onGoToSignup}
              className="rounded-xl bg-lime-300 px-4 py-2 text-[13px] font-semibold text-black hover:bg-lime-200">
              Get started
            </button>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden">
        <div className="pointer-events-none absolute inset-0 gg-grid-bg [mask-image:radial-gradient(ellipse_at_top,black_30%,transparent_75%)]" />
        <div className="relative mx-auto grid max-w-7xl items-center gap-10 px-4 pb-16 pt-14 sm:px-6 lg:grid-cols-[1fr_1.15fr] lg:pt-20">
          <div className="gg-fade-up">
            <span className="inline-flex items-center gap-2 rounded-full border border-lime-300/25 bg-lime-300/[0.07] px-3 py-1 text-[12px] font-medium text-lime-300">
              <span className="h-1.5 w-1.5 rounded-full bg-lime-300 pulsing-lime" /> Restricted-area safety platform
            </span>
            <h1 className="mt-5 text-4xl font-semibold leading-[1.05] tracking-tight text-white sm:text-[56px]">
              Keep vehicles and people out of restricted zones.
            </h1>
            <p className="mt-5 max-w-xl text-[15px] leading-relaxed text-neutral-400">
              GeoGuard turns the GPS already in every phone and vehicle into a virtual perimeter. Drivers are warned
              along the road before they reach a zone, security sees every breach the moment it happens, and everyone
              nearby can be alerted at once.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <button type="button" onClick={onGoToLogin}
                className="inline-flex items-center gap-2 rounded-xl bg-lime-300 px-5 py-3 text-sm font-semibold text-black hover:bg-lime-200">
                Open the operations console <ArrowRight className="h-4 w-4" />
              </button>
              <a href={ALERT_PAGE_URL}
                className="inline-flex items-center gap-2 rounded-xl border border-white/10 px-5 py-3 text-sm font-medium text-white hover:border-white/25">
                Live alert page <ExternalLink className="h-4 w-4" />
              </a>
            </div>
            <dl className="mt-10 grid max-w-lg grid-cols-3 gap-6 border-t border-white/[0.06] pt-6">
              {[['0', 'new hardware'], ['5', 'alert channels'], ['24/7', 'live monitoring']].map(([v, l]) => (
                <div key={l}>
                  <dt className="text-2xl font-semibold text-white tabular">{v}</dt>
                  <dd className="mt-0.5 text-[12px] text-neutral-500">{l}</dd>
                </div>
              ))}
            </dl>
          </div>

          {/* Product preview */}
          <div className="relative h-[460px] overflow-hidden rounded-[22px] border border-white/[0.08] shadow-[0_40px_120px_-30px_rgba(212,238,85,0.18)] gg-fade-up">
            <PreviewMap />
            <div className="pointer-events-none absolute inset-0 z-[500]">
              <div className="gg-panel absolute left-4 top-4 w-56 p-3">
                <p className="text-[10.5px] text-neutral-400">Open incidents</p>
                <p className="text-xl font-semibold text-white tabular">1<span className="text-sm text-neutral-500">/3</span></p>
                <div className="mt-2 flex h-7 items-end gap-[2px]">
                  {[2, 3, 1, 4, 2, 6, 3, 5, 8, 4, 6, 9].map((h, i) => (
                    <span key={i} className="flex-1 rounded-sm bg-lime-300" style={{ height: `${h * 10}%` }} />
                  ))}
                </div>
              </div>
              <div className="gg-panel absolute right-4 top-4 w-60 p-3">
                <p className="flex items-center gap-1.5 text-[11px] font-semibold text-white"><Bell className="h-3 w-3 text-lime-300" />Live feed</p>
                <div className="mt-2 flex gap-2">
                  <span className="mt-0.5 flex h-6 w-6 items-center justify-center rounded-md bg-amber-400/10 text-amber-300"><Navigation className="h-3 w-3" /></span>
                  <p className="text-[11px] leading-snug text-neutral-200">Visitor VIS-0457 approaching<br /><span className="text-neutral-500">Examination Cell · 22 m · no access</span></p>
                </div>
                <div className="mt-2 flex gap-2">
                  <span className="mt-0.5 flex h-6 w-6 items-center justify-center rounded-md bg-red-500/10 text-red-400"><ShieldAlert className="h-3 w-3" /></span>
                  <p className="text-[11px] leading-snug text-neutral-200">Breach: campus perimeter<br /><span className="text-neutral-500">Incident logged · security notified</span></p>
                </div>
              </div>
              <div className="gg-panel absolute bottom-4 left-4 right-4 flex items-center gap-3 p-3 sm:right-auto sm:w-80">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-lime-300 text-black"><Wifi className="h-4 w-4" /></span>
                <div>
                  <p className="text-[11px] font-semibold text-white">Bystander alert on air</p>
                  <p className="text-[10.5px] text-neutral-400">Wi-Fi name: KEEP OUT: Campus Restricted Area</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="border-t border-white/[0.06] bg-neutral-950/60">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
          <p className="text-[12px] font-medium uppercase tracking-[0.14em] text-lime-300">Platform</p>
          <h2 className="mt-2 max-w-2xl text-3xl font-semibold tracking-tight text-white">Everything a property needs to protect a perimeter, in software.</h2>
          <div className="mt-10 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, text }) => (
              <article key={title} className="gg-card p-5 transition hover:border-white/15">
                <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-lime-300/10 text-lime-300"><Icon className="h-4.5 w-4.5" /></span>
                <h3 className="mt-4 text-[15px] font-semibold text-white">{title}</h3>
                <p className="mt-1.5 text-[13px] leading-relaxed text-neutral-400">{text}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section id="how" className="border-t border-white/[0.06]">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
          <p className="text-[12px] font-medium uppercase tracking-[0.14em] text-lime-300">How it works</p>
          <h2 className="mt-2 text-3xl font-semibold tracking-tight text-white">From GPS ping to response in under a second.</h2>
          <ol className="mt-10 grid gap-3 md:grid-cols-4">
            {STEPS.map(s => (
              <li key={s.n} className="gg-card p-5">
                <span className="font-mono text-[12px] text-lime-300">{s.n}</span>
                <h3 className="mt-3 text-[15px] font-semibold text-white">{s.title}</h3>
                <p className="mt-1.5 text-[13px] leading-relaxed text-neutral-400">{s.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <div id="try" className="border-t border-white/[0.06] pt-10">
        <NearbyWarningDemo />
      </div>

      <section className="border-t border-white/[0.06]">
        <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-6 px-4 py-14 sm:px-6 md:flex-row md:items-center">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight text-white">Near a restricted site right now?</h2>
            <p className="mt-1.5 flex items-center gap-2 text-[14px] text-neutral-400"><Smartphone className="h-4 w-4" />Open the live alert page on your phone. No account or location needed.</p>
          </div>
          <a href={ALERT_PAGE_URL} className="inline-flex items-center gap-2 rounded-xl bg-lime-300 px-5 py-3 text-sm font-semibold text-black hover:bg-lime-200">
            Open live alerts <ArrowRight className="h-4 w-4" />
          </a>
        </div>
      </section>

      <footer className="border-t border-white/[0.06] py-8 text-[12px] text-neutral-500">
        <div className="mx-auto flex max-w-7xl flex-col justify-between gap-2 px-4 sm:flex-row sm:px-6">
          <span className="flex items-center gap-2"><BrandMark className="h-5 w-5" /> GeoGuard · GPS-based restricted-area warning and bystander alerting</span>
          <span>Dept. of CSE, SDM College of Engineering and Technology, Dharwad</span>
        </div>
      </footer>
    </div>
  );
}
