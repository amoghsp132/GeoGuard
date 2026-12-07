import React from 'react';

/** GeoGuard logo: a geofence outline with a location core. */
export default function BrandMark({ className = 'h-7 w-7' }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="9" fill="#d4ee55" />
      <path d="M16 6.5 24.5 11v10L16 25.5 7.5 21V11L16 6.5Z" fill="none" stroke="#030404" strokeWidth="2.2"
        strokeLinejoin="round" strokeDasharray="3.2 2.4" />
      <circle cx="16" cy="16" r="3.4" fill="#030404" />
    </svg>
  );
}
