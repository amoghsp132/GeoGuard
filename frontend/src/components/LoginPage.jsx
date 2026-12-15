import React, { useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  AlertCircle,
  Loader2,
} from 'lucide-react';
import { loginUser } from '../api';
import BrandMark from './BrandMark';
import OrganisationSelector from './OrganisationSelector';

export default function LoginPage({ notice = '', onGoToSignup, onGoToLanding, onAuthSuccess }) {
  const [organisationName, setOrganisationName] = useState('');
  const [organisationId, setOrganisationId] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const res = await loginUser(username, password, null, null, {
        organisation_name: organisationName.trim(),
        organisation_id: organisationId.trim(),
      });
      onAuthSuccess(res.user);
    } catch (err) {
      setError(err.message || 'Invalid credentials. Please verify username and password.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-black text-white font-sans grid lg:grid-cols-[1fr_1.05fr]">
      <div className="flex flex-col">
        {/* Top Nav */}
        <div className="max-w-xl mx-auto w-full flex items-center justify-between px-4 sm:px-6 pt-5 pb-3">
          {onGoToLanding ? (
            <button
              type="button"
              onClick={onGoToLanding}
              className="flex items-center gap-1.5 text-xs font-semibold text-neutral-400 hover:text-white transition py-2"
            >
              <ArrowLeft className="w-4 h-4" />
              <span>Home</span>
            </button>
          ) : <span />}
          <span className="flex items-center gap-2 text-base font-semibold tracking-tight text-white">
            <BrandMark className="h-7 w-7" />GeoGuard
          </span>
        </div>

        {/* Main Form */}
        <div className="flex-1 flex flex-col justify-center px-4 sm:px-6 pb-8">
          <div className="max-w-md w-full mx-auto space-y-5">

            <div>
              <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-white">
                Sign in
              </h1>
              <p className="text-sm text-neutral-400 mt-2">
                Select or enter your organisation and sign in with your credentials.
              </p>
            </div>

            {notice && !error && (
              <div className="p-3.5 rounded-2xl bg-neutral-900 border border-amber-700 text-amber-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{notice}</span>
              </div>
            )}

            {error && (
              <div className="p-3.5 rounded-2xl bg-neutral-900 border border-red-800 text-red-400 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <OrganisationSelector
                organisationName={organisationName}
                setOrganisationName={setOrganisationName}
                organisationId={organisationId}
                setOrganisationId={setOrganisationId}
              />

              <div>
                <label className="text-xs font-bold text-neutral-400 block mb-1.5 uppercase tracking-wider">
                  Username *
                </label>
                <input
                  type="text"
                  required
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  placeholder="Enter your username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full bg-neutral-900 border border-neutral-800 text-white rounded-2xl px-4 py-3 text-sm font-medium focus:outline-none focus:border-white transition placeholder:text-neutral-600"
                />
              </div>

              <div>
                <label className="text-xs font-bold text-neutral-400 block mb-1.5 uppercase tracking-wider">
                  Password *
                </label>
                <input
                  type="password"
                  required
                  autoComplete="current-password"
                  placeholder="••••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full bg-neutral-900 border border-neutral-800 text-white rounded-2xl px-4 py-3 text-sm font-medium focus:outline-none focus:border-white transition placeholder:text-neutral-600"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full bg-lime-300 hover:bg-lime-200 disabled:opacity-60 text-black font-bold text-sm py-3 rounded-[4px] transition flex items-center justify-center gap-2 mt-2"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Signing in...</span>
                  </>
                ) : (
                  <>
                    <span>Continue</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>

            <div className="pt-2 text-center">
              <p className="text-xs text-neutral-400">
                Don&apos;t have an account?{' '}
                <button
                  type="button"
                  onClick={onGoToSignup}
                  className="text-white font-bold underline underline-offset-4 ml-1"
                >
                  Sign up
                </button>
              </p>
            </div>

          </div>
        </div>

        <div className="text-center text-[11px] text-neutral-500 py-3">
          GeoGuard · Road-Network-Aware GPS Geofencing System
        </div>
      </div>

      <aside className="relative hidden overflow-hidden lg:block" style={{ background: '#0f1f3a' }}>
        <div className="relative flex h-full flex-col justify-between p-12">
          <span className="inline-flex w-fit items-center gap-2 text-[12px] font-semibold uppercase tracking-[0.08em]" style={{ color: '#8fa3c4' }}>
            GeoGuard · Organisation-to-Individual Geofencing
          </span>
          <div>
            <h2 className="max-w-lg text-2xl xl:text-3xl font-semibold leading-tight tracking-tight" style={{ color: '#ffffff' }}>
              A Road-Network-Aware GPS Geofencing System for Restricted-Area Vehicle Warning and Violation Detection.
            </h2>
            <ul className="mt-8 space-y-4 text-sm">
              {[
                ['Organisation-to-user interaction', 'Works for any enterprise, residential society, industrial facility, or institution — never locked to one domain.'],
                ['Clean role-based access control', 'Admins configure zones and schedules; security monitors live feeds; individuals see tailored zone rights and warnings.'],
                ['Road-network proximity warnings', 'OSRM driving distance and ETA warn approaching vehicles before they reach restricted boundaries.'],
                ['Zero-friction onboarding', 'Search your organisation or continue with a new one even if your administrator hasn’t provisioned your Org ID yet.'],
              ].map(([title, text]) => (
                <li key={title} className="flex gap-3">
                  <span className="mt-1.5 h-2 w-2 shrink-0 rounded-[1px]" style={{ background: '#4d8ef0' }} />
                  <span>
                    <span className="font-semibold" style={{ color: '#ffffff' }}>{title}.</span>{' '}
                    <span style={{ color: '#b4c2d9' }}>{text}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <p className="text-[12px]" style={{ color: '#7086a8' }}>
            Road-Network-Aware GPS Geofencing · Role-Based Access Control
          </p>
        </div>
      </aside>
    </div>
  );
}
