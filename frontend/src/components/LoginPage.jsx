import React, { useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  AlertCircle,
  Loader2
} from 'lucide-react';
import { loginUser } from '../api';
import BrandMark from './BrandMark';

export default function LoginPage({ notice = '', onGoToSignup, onGoToLanding, onAuthSuccess }) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      const res = await loginUser(username, password);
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
        <button
          onClick={onGoToLanding}
          className="flex items-center space-x-2 text-xs font-semibold text-neutral-400 hover:text-white transition py-2"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to GeoGuard</span>
        </button>
        <span className="flex items-center gap-2 text-base font-semibold tracking-tight text-white"><BrandMark className="h-7 w-7" />GeoGuard</span>
      </div>

      {/* Main Form */}
      <div className="flex-1 flex flex-col justify-center px-4 sm:px-6 pb-8">
        <div className="max-w-md w-full mx-auto space-y-6">

          <div>
            <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-white">
              Sign in
            </h1>
            <p className="text-sm text-neutral-400 mt-2">
              Security, administrator and driver accounts.
            </p>
          </div>

          {notice && !error && (
            <div className="p-3.5 rounded-2xl bg-neutral-900 border border-amber-700 text-amber-300 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{notice}</span>
            </div>
          )}

          {/* Error notification */}
          {error && (
            <div className="p-3.5 rounded-2xl bg-neutral-900 border border-red-800 text-red-400 text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Uber-style Input Fields */}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="text-xs font-bold text-neutral-400 block mb-1.5 uppercase tracking-wider">
                Username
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
                Password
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
              className="w-full bg-lime-300 hover:bg-lime-200 disabled:opacity-60 text-black font-bold text-sm py-4 rounded-full transition shadow flex items-center justify-center gap-2 mt-2"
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

          {/* Switch to Signup */}
          <div className="pt-2 text-center">
            <p className="text-xs text-neutral-400">
              Don't have an account?{' '}
              <button
                onClick={onGoToSignup}
                className="text-white font-bold underline underline-offset-4 ml-1"
              >
                Sign up
              </button>
            </p>
          </div>

        </div>
      </div>

      {/* Footer */}
      <div className="text-center text-[11px] text-neutral-600 py-3">
        SDMCET Dharwad • CSE Major Project
      </div>
     </div>

      <aside className="relative hidden overflow-hidden border-l border-white/[0.06] bg-neutral-950 lg:block">
        <div className="absolute inset-0 gg-grid-bg" />
        <div className="absolute -right-24 top-1/4 h-96 w-96 rounded-full bg-lime-300/10 blur-3xl" />
        <div className="relative flex h-full flex-col justify-between p-12">
          <span className="inline-flex w-fit items-center gap-2 rounded-full border border-lime-300/25 bg-lime-300/[0.07] px-3 py-1 text-[12px] text-lime-300">
            <span className="h-1.5 w-1.5 rounded-full bg-lime-300 pulsing-lime" /> Operations console
          </span>
          <div>
            <h2 className="max-w-md text-3xl font-semibold leading-tight tracking-tight text-white">
              Every vehicle, every perimeter, every alert on one live map.
            </h2>
            <ul className="mt-8 space-y-4 text-sm text-neutral-300">
              {[
                ['Road-aware warnings', 'Distance and ETA measured along real roads.'],
                ['Breaches in under a second', 'Live incidents with acknowledge and resolve.'],
                ['Warn everyone nearby', 'Alert page, push, SMS, Wi-Fi and BLE beacons.'],
              ].map(([title, text]) => (
                <li key={title} className="flex gap-3">
                  <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-lime-300" />
                  <span><span className="font-semibold text-white">{title}.</span> <span className="text-neutral-400">{text}</span></span>
                </li>
              ))}
            </ul>
          </div>
          <p className="text-[12px] text-neutral-500">SDM College of Engineering and Technology, Dharwad · Department of CSE</p>
        </div>
      </aside>
    </div>
  );
}
