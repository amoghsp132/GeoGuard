import React, { useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  AlertCircle,
  Loader2
} from 'lucide-react';
import { loginUser } from '../api';

export default function LoginPage({ onGoToSignup, onGoToLanding, onAuthSuccess }) {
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
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      {/* Top Nav */}
      <div className="max-w-xl mx-auto w-full flex items-center justify-between px-4 sm:px-6 pt-5 pb-3">
        <button
          onClick={onGoToLanding}
          className="flex items-center space-x-2 text-xs font-semibold text-neutral-400 hover:text-white transition py-2"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to GeoGuard</span>
        </button>
        <span className="text-xl font-black tracking-tighter text-white">GeoGuard</span>
      </div>

      {/* Main Form */}
      <div className="flex-1 flex flex-col justify-center px-4 sm:px-6 pb-8">
        <div className="max-w-md w-full mx-auto space-y-6">

          <div>
            <h1 className="text-3xl sm:text-4xl font-black tracking-tight text-white">
              What's your account?
            </h1>
            <p className="text-sm text-neutral-400 mt-2">
              Sign in to access your GeoGuard dashboard.
            </p>
          </div>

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
                placeholder="e.g. admin or driver"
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
                placeholder="••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full bg-neutral-900 border border-neutral-800 text-white rounded-2xl px-4 py-3 text-sm font-medium focus:outline-none focus:border-white transition placeholder:text-neutral-600"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-white hover:bg-neutral-200 disabled:opacity-60 text-black font-bold text-sm py-4 rounded-full transition shadow flex items-center justify-center gap-2 mt-2"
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
  );
}
