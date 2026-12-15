import React, { useState } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  AlertCircle,
  Car,
  Shield,
  UserCheck,
  Loader2,
  MapPin,
  CheckCircle2,
  Users,
} from 'lucide-react';
import { registerUser } from '../api';
import BrandMark from './BrandMark';
import OrganisationSelector from './OrganisationSelector';

const ROLES = [
  {
    id: 'MEMBER',
    label: 'Individual / Organisation Member',
    description: 'New to the organisation? Get starter access right away; your admin can assign a specialized role later.',
    icon: Users,
  },
  {
    id: 'DRIVER',
    label: 'Vehicle Driver / Fleet Operator',
    description: 'Drive with real-time road-network proximity warnings and zone alerts for your vehicle.',
    icon: Car,
  },
  {
    id: 'SECURITY',
    label: 'Security Operator',
    description: 'Monitor live movements, manage alerts and incident logs (requires admin approval).',
    icon: Shield,
  },
  {
    id: 'ADMIN',
    label: 'Organisation Administrator',
    description: 'Configure restricted zones, access matrix, roles and users (requires admin approval).',
    icon: UserCheck,
  },
];

const STEP_HEADINGS = {
  MEMBER: 'Create a member account',
  SECURITY: 'Create your Security account',
  DRIVER: 'Create your Driver account',
  ADMIN: 'Create Admin account',
};

export default function SignupPage({ onGoToLogin, onGoToLanding, onAuthSuccess }) {
  const [step, setStep] = useState(1);
  const [role, setRole] = useState('');

  // Form fields
  const [organisationName, setOrganisationName] = useState('');
  const [organisationId, setOrganisationId] = useState('');
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [vehicleNumber, setVehicleNumber] = useState('');
  const [pendingMessage, setPendingMessage] = useState('');
  const isMember = role === 'MEMBER';

  // Location capture state
  const [locationStatus, setLocationStatus] = useState('idle'); // idle | loading | success | error
  const [capturedLocation, setCapturedLocation] = useState(null);
  const [locationError, setLocationError] = useState('');

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleContinue = () => {
    if (!role) return;
    setStep(2);
  };

  const handleBack = () => {
    if (step === 2) {
      setStep(1);
      setError('');
    } else {
      onGoToLanding();
    }
  };

  const captureLocation = () => {
    if (!navigator.geolocation) {
      setLocationError('Geolocation is not supported by your browser.');
      setLocationStatus('error');
      return;
    }

    setLocationStatus('loading');
    setLocationError('');

    navigator.geolocation.getCurrentPosition(
      (position) => {
        setCapturedLocation({
          lat: position.coords.latitude,
          lng: position.coords.longitude,
          accuracy: position.coords.accuracy,
        });
        setLocationStatus('success');
      },
      (locationRequestError) => {
        setLocationError(locationRequestError.message || 'Location access denied.');
        setLocationStatus('error');
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
    );
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    const phoneDigits = phone.replace(/\D/g, '');
    if (!isMember && (phoneDigits.length < 7 || phoneDigits.length > 15)) {
      setError('Enter a phone number containing 7 to 15 digits.');
      return;
    }

    setLoading(true);

    try {
      const payload = {
        username,
        password,
        full_name: fullName,
        email,
        phone,
        role,
        vehicle_number: role === 'DRIVER' ? vehicleNumber : '',
        organisation_name: organisationName.trim(),
        organisation_id: organisationId.trim(),
      };

      if (capturedLocation) {
        payload.latitude = capturedLocation.lat;
        payload.longitude = capturedLocation.lng;
      }

      const res = await registerUser(payload);
      if (res.pending_approval) {
        setPendingMessage(res.message);
      } else {
        onAuthSuccess(res.user);
      }
    } catch (err) {
      setError(err.message || 'Registration failed. Please check your inputs.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-black text-white flex flex-col font-sans">
      {/* Header */}
      <div className="max-w-xl mx-auto w-full flex items-center justify-between px-4 sm:px-6 pt-5 pb-3">
        <button
          type="button"
          onClick={handleBack}
          className="flex items-center space-x-2 text-xs font-semibold text-neutral-400 hover:text-white transition py-2"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back</span>
        </button>
        <span className="flex items-center gap-2 text-base font-semibold tracking-tight text-white">
          <BrandMark className="h-7 w-7" />GeoGuard
        </span>
      </div>

      {/* Content */}
      <div className="flex-1 flex flex-col justify-center px-4 sm:px-6 pb-8">
        <div className="max-w-md w-full mx-auto space-y-6">

          {/* Step 1: Role Selection */}
          {step === 1 && (
            <>
              <div>
                <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-white">
                  Join as...
                </h1>
                <p className="text-sm text-neutral-400 mt-2">
                  Select your role to get started with GeoGuard.
                </p>
              </div>

              <div className="flex flex-col gap-3">
                {ROLES.map((r) => {
                  const isSelected = role === r.id;
                  const Icon = r.icon;
                  return (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => setRole(r.id)}
                      className={`bg-neutral-900 border rounded-2xl p-4 sm:p-5 flex items-center gap-4 cursor-pointer transition text-left ${
                        isSelected
                          ? 'border-white bg-neutral-800'
                          : 'border-neutral-800 hover:border-neutral-600'
                      }`}
                    >
                      <div className={`p-3 rounded-xl shrink-0 transition ${
                        isSelected ? 'bg-white text-black' : 'bg-neutral-800 text-neutral-300'
                      }`}>
                        <Icon className="w-5 h-5" />
                      </div>
                      <div>
                        <p className="text-sm font-bold text-white">{r.label}</p>
                        <p className="text-xs text-neutral-400 mt-0.5">{r.description}</p>
                      </div>
                      {isSelected && (
                        <div className="ml-auto w-4 h-4 rounded-full bg-white shrink-0" />
                      )}
                    </button>
                  );
                })}
              </div>

              <button
                type="button"
                disabled={!role}
                onClick={handleContinue}
                className="w-full bg-lime-300 hover:bg-lime-200 disabled:opacity-40 disabled:cursor-not-allowed text-black font-bold text-sm py-3 rounded-[4px] transition flex items-center justify-center gap-2"
              >
                <span>Continue</span>
                <ArrowRight className="w-4 h-4" />
              </button>

              <div className="text-center">
                <p className="text-xs text-neutral-400">
                  Already have an account?{' '}
                  <button
                    type="button"
                    onClick={onGoToLogin}
                    className="text-white font-bold underline underline-offset-4 ml-1"
                  >
                    Sign in
                  </button>
                </p>
              </div>
            </>
          )}

          {pendingMessage && (
            <div className="space-y-4">
              <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-white">Request sent</h1>
              <div className="p-4 rounded-2xl bg-neutral-900 border border-amber-700 text-amber-200 text-sm">
                {pendingMessage}
              </div>
              <button
                type="button"
                onClick={onGoToLogin}
                className="w-full bg-lime-300 hover:bg-lime-200 text-black font-bold text-sm py-3 rounded-[4px] transition"
              >
                Go to sign in
              </button>
            </div>
          )}

          {/* Step 2: Details Form */}
          {step === 2 && !pendingMessage && (
            <>
              <div>
                <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-white">
                  {STEP_HEADINGS[role]}
                </h1>
                <p className="text-sm text-neutral-400 mt-2">
                  Fill in your details below to create your account.
                </p>
              </div>

              {error && (
                <div className="p-3.5 rounded-2xl bg-neutral-900 border border-red-800 text-red-400 text-xs flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-3.5">
                {isMember && (
                  <div className="rounded-[4px] border px-3 py-2.5 text-[12px] leading-snug" style={{ borderColor: '#cfe0f8', background: '#f1f6fd', color: '#134a9e' }}>
                    You will get the <b>Basic user</b> role with starter access. Your organisation administrator
                    can assign a more specific access role later.
                  </div>
                )}

                <OrganisationSelector
                  organisationName={organisationName}
                  setOrganisationName={setOrganisationName}
                  organisationId={organisationId}
                  setOrganisationId={setOrganisationId}
                />

                {/* Full Name */}
                <div>
                  <label className="text-xs font-bold text-neutral-400 block mb-1 uppercase tracking-wider">
                    Full Name{isMember ? ' *' : ''}
                  </label>
                  <input
                    type="text"
                    required={isMember}
                    placeholder="e.g. Priya Nair"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full bg-neutral-900 border border-neutral-800 text-white rounded-2xl px-4 py-3 text-sm focus:outline-none focus:border-white transition placeholder:text-neutral-600"
                  />
                </div>

                {/* Username */}
                <div>
                  <label className="text-xs font-bold text-neutral-400 block mb-1 uppercase tracking-wider">
                    Username *
                  </label>
                  <input
                    type="text"
                    required
                    placeholder={isMember ? 'e.g. priya.nair' : 'e.g. driver_ravi'}
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full bg-neutral-900 border border-neutral-800 text-white rounded-2xl px-4 py-3 text-sm focus:outline-none focus:border-white transition placeholder:text-neutral-600"
                  />
                </div>

                {/* Email */}
                {!isMember && (
                  <div>
                    <label className="text-xs font-bold text-neutral-400 block mb-1 uppercase tracking-wider">
                      Email
                    </label>
                    <input
                      type="email"
                      placeholder="you@example.com"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="w-full bg-neutral-900 border border-neutral-800 text-white rounded-2xl px-4 py-3 text-sm focus:outline-none focus:border-white transition placeholder:text-neutral-600"
                    />
                  </div>
                )}

                {/* Phone Number */}
                {!isMember && (
                  <div>
                    <label className="text-xs font-bold text-neutral-400 block mb-1 uppercase tracking-wider">
                      Phone Number *
                    </label>
                    <input
                      type="tel"
                      required
                      inputMode="tel"
                      autoComplete="tel"
                      minLength={7}
                      maxLength={20}
                      placeholder="+91 98765 43210"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      className="w-full bg-neutral-900 border border-neutral-800 text-white rounded-2xl px-4 py-3 text-sm focus:outline-none focus:border-white transition placeholder:text-neutral-600"
                    />
                  </div>
                )}

                {/* Optional Location Capture */}
                <div>
                  <label className="text-xs font-bold text-neutral-400 block mb-1.5 uppercase tracking-wider">
                    Initial GPS Position (optional)
                  </label>
                  <button
                    type="button"
                    onClick={captureLocation}
                    disabled={locationStatus === 'loading'}
                    className={`w-full p-3.5 rounded-2xl border text-left transition flex items-center justify-between ${
                      locationStatus === 'success'
                        ? 'bg-emerald-950/30 border-emerald-600/50 text-emerald-400'
                        : locationStatus === 'error'
                        ? 'bg-red-950/30 border-red-600/50 text-red-400'
                        : 'bg-neutral-900 border-neutral-800 text-neutral-300 hover:border-neutral-700'
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      {locationStatus === 'loading' ? (
                        <Loader2 className="w-5 h-5 animate-spin text-white" />
                      ) : locationStatus === 'success' ? (
                        <CheckCircle2 className="w-5 h-5 text-emerald-400" />
                      ) : (
                        <MapPin className="w-5 h-5" />
                      )}
                      <div>
                        <p className="text-xs font-bold">
                          {locationStatus === 'success'
                            ? 'Location Captured'
                            : locationStatus === 'loading'
                            ? 'Acquiring GPS fix...'
                            : 'Share Current Location'}
                        </p>
                        <p className="text-[10px] opacity-70 mt-0.5">
                          {locationStatus === 'success' && capturedLocation
                            ? `${capturedLocation.lat.toFixed(5)}, ${capturedLocation.lng.toFixed(5)} (±${capturedLocation.accuracy?.toFixed(0)}m)`
                            : locationStatus === 'error'
                            ? locationError
                            : 'Optional: share your starting coordinates for proximity checks.'}
                        </p>
                      </div>
                    </div>
                    {locationStatus !== 'loading' && locationStatus !== 'success' && (
                      <MapPin className="w-4 h-4 text-neutral-500" />
                    )}
                  </button>
                </div>

                {/* Password */}
                <div>
                  <label className="text-xs font-bold text-neutral-400 block mb-1 uppercase tracking-wider">
                    Password *
                  </label>
                  <input
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    placeholder="At least 8 characters, not too common"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full bg-neutral-900 border border-neutral-800 text-white rounded-2xl px-4 py-3 text-sm focus:outline-none focus:border-white transition placeholder:text-neutral-600"
                  />
                </div>

                {/* Vehicle Number — only for DRIVER */}
                {role === 'DRIVER' && (
                  <div>
                    <label className="text-xs font-bold text-neutral-400 block mb-1 uppercase tracking-wider">
                      Vehicle Number *
                    </label>
                    <input
                      type="text"
                      required
                      placeholder="KA-25-AB-1234"
                      value={vehicleNumber}
                      onChange={(e) => setVehicleNumber(e.target.value)}
                      className="w-full bg-neutral-900 border border-neutral-800 text-amber-300 font-mono rounded-2xl px-4 py-3 text-sm focus:outline-none focus:border-white transition placeholder:text-amber-900"
                    />
                  </div>
                )}

                {/* Submit */}
                <button
                  type="submit"
                  disabled={loading || locationStatus === 'loading'}
                  className="w-full bg-lime-300 hover:bg-lime-200 disabled:opacity-60 text-black font-bold text-sm py-3 rounded-[4px] transition flex items-center justify-center gap-2 mt-2"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      <span>Creating Account...</span>
                    </>
                  ) : (
                    <>
                      <span>Create Account</span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>
              </form>

              <div className="pt-2 text-center">
                <p className="text-xs text-neutral-400">
                  Already have an account?{' '}
                  <button
                    type="button"
                    onClick={onGoToLogin}
                    className="text-white font-bold underline underline-offset-4 ml-1"
                  >
                    Sign in
                  </button>
                </p>
              </div>
            </>
          )}

        </div>
      </div>

      {/* Footer */}
      <div className="text-center text-[11px] text-neutral-500 py-3">
        GeoGuard · Road-Network-Aware GPS Geofencing System
      </div>
    </div>
  );
}
