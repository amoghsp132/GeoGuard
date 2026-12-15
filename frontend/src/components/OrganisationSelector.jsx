import React, { useEffect, useRef, useState } from 'react';
import { Building2, Check, PlusCircle, Search } from 'lucide-react';
import { fetchPublicOrganisations } from '../api';

/**
 * Searchable organisation name combobox + optional organisation ID input.
 * Never blocks the user if their organisation is not yet registered or their
 * admin has not provisioned an ID for them yet.
 */
export default function OrganisationSelector({
  organisationName,
  setOrganisationName,
  organisationId,
  setOrganisationId,
}) {
  const [open, setOpen] = useState(false);
  const [options, setOptions] = useState([]);
  const [loading, setLoading] = useState(false);
  const [searchError, setSearchError] = useState('');
  const boxRef = useRef(null);

  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      setLoading(true);
      setSearchError('');
      fetchPublicOrganisations(organisationName.trim())
        .then((res) => {
          if (active) setOptions(Array.isArray(res?.organisations) ? res.organisations : []);
        })
        .catch((error) => {
          if (active) {
            setOptions([]);
            setSearchError(error.message || 'Organisation search is unavailable. You can still enter a name.');
          }
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }, 140);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [organisationName]);

  useEffect(() => {
    const onDocClick = (e) => {
      if (boxRef.current && !boxRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, []);

  const trimmed = organisationName.trim();
  const hasExactMatch = options.some(
    (o) => o.name.toLowerCase() === trimmed.toLowerCase()
  );

  return (
    <div className="space-y-3.5">
      <div className="relative" ref={boxRef}>
        <label
          htmlFor="org-name-search"
          className="text-xs font-bold text-neutral-400 block mb-1.5 uppercase tracking-wider"
        >
          Organisation Name <span className="font-normal lowercase text-neutral-500">(optional)</span>
        </label>
        <div className="relative">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-neutral-500" />
          <input
            id="org-name-search"
            type="text"
            autoComplete="organization"
            placeholder="Search your organisation or type a new one"
            value={organisationName}
            onFocus={() => setOpen(true)}
            onChange={(e) => {
              setOrganisationName(e.target.value);
              setOpen(true);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setOpen(false);
            }}
            className="w-full bg-neutral-900 border border-neutral-800 text-white rounded-2xl pl-10 pr-4 py-3 text-sm font-medium focus:outline-none focus:border-white transition placeholder:text-neutral-600"
          />
        </div>
        <p className="mt-1 text-[11px] text-neutral-500">
          Pick from the list or type any organisation name to continue — even if your admin hasn&apos;t added you yet.
        </p>
        {searchError && <p className="mt-1 text-[11px] text-amber-300" role="status">{searchError}</p>}

        {open && (
          <div className="absolute left-0 right-0 z-30 mt-1 max-h-56 overflow-y-auto rounded-xl border border-neutral-800 bg-neutral-950 p-1.5 shadow-xl">
            {loading && options.length === 0 && (
              <p className="px-3 py-2 text-xs text-neutral-500">Searching organisations…</p>
            )}

            {options.map((org) => {
              const selected = org.name.toLowerCase() === trimmed.toLowerCase();
              return (
                <button
                  key={org.id}
                  type="button"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    setOrganisationName(org.name);
                    setOpen(false);
                  }}
                  className="flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-xs hover:bg-neutral-900"
                >
                  <span className="flex items-center gap-2 min-w-0">
                    <Building2 className="h-3.5 w-3.5 shrink-0 text-lime-300" />
                    <span className="truncate font-semibold text-white">{org.name}</span>
                  </span>
                  {selected && <Check className="h-3.5 w-3.5 shrink-0 text-emerald-400" />}
                </button>
              );
            })}

            {trimmed && !hasExactMatch && (
              <button
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  setOrganisationName(trimmed);
                  setOpen(false);
                }}
                className="flex w-full items-center gap-2 rounded-lg border border-dashed border-lime-300/40 bg-lime-950 px-3 py-2 text-left text-xs text-lime-200 hover:bg-lime-900 mt-1"
              >
                <PlusCircle className="h-3.5 w-3.5 shrink-0 text-lime-300" />
                <span>
                  Not listed yet? Continue with <strong>&ldquo;{trimmed}&rdquo;</strong>
                </span>
              </button>
            )}

            {!loading && options.length === 0 && !trimmed && (
              <p className="px-3 py-2 text-xs text-neutral-500">
                Type your organisation name to search or add it on the fly.
              </p>
            )}
          </div>
        )}
      </div>

      <div>
        <label
          htmlFor="org-id-input"
          className="text-xs font-bold text-neutral-400 block mb-1.5 uppercase tracking-wider"
        >
          Your Organisation ID <span className="font-normal lowercase text-neutral-500">(optional)</span>
        </label>
        <input
          id="org-id-input"
          type="text"
          placeholder="e.g. Employee ID, USN, Flat / Resident No., Badge ID"
          value={organisationId}
          onChange={(e) => setOrganisationId(e.target.value)}
          className="w-full bg-neutral-900 border border-neutral-800 text-white font-mono rounded-2xl px-4 py-3 text-sm font-medium focus:outline-none focus:border-white transition placeholder:text-neutral-600"
        />
        <p className="mt-1 text-[11px] text-neutral-500">
          Identifies you within the organisation (for example, employee ID, USN, or flat number). It is optional.
        </p>
      </div>
    </div>
  );
}
