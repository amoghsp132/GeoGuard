import React from 'react';

/** GeoGuard logo: a geofence outline with a location core. */
export default function BrandMark({ className = 'h-7 w-7' }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="6" fill="#1d5fc4" />
      <path d="M16 6.5 24.5 11v10L16 25.5 7.5 21V11L16 6.5Z" fill="none" stroke="#ffffff" strokeWidth="2.2"
        strokeLinejoin="round" strokeDasharray="3.2 2.4" />
      <circle cx="16" cy="16" r="3.4" fill="#ffffff" />
    </svg>
  );
}
