import React, { useEffect, useMemo, useState } from 'react';
import { Car, Pencil, Plus, ShieldCheck, Trash2, User, X } from 'lucide-react';
import {
  checkSubjectAccess,
  createSubject,
  deleteSubject,
  fetchAccessRoles,
  updateSubject,
} from '../api';

const STATUS = {
  NORMAL: { label: 'Normal', cls: 'ent-badge-green' },
  APPROACHING_WARNING: { label: 'Approaching', cls: 'ent-badge-amber' },
  VIOLATION_INSIDE: { label: 'Violation', cls: 'ent-badge-red' },
};
const VEHICLE_TYPES = [
  ['CAR', 'Car'], ['TRUCK', 'Truck'], ['BUS', 'Bus'], ['BIKE', 'Two-wheeler'],
  ['EMERGENCY', 'Emergency'], ['SECURITY_PATROL', 'Security patrol'],
];

function lastSeen(value) {
  if (!value) return '—';
  const secs = Math.max(0, (Date.now() - new Date(value).getTime()) / 1000);
  if (secs < 60) return 'just now';
  if (secs < 3600) return `${Math.round(secs / 60)} min ago`;
  if (secs < 86400) return `${Math.round(secs / 3600)} h ago`;
  return new Date(value).toLocaleDateString();
}

function SubjectForm({ roles, subject, onClose, onSaved }) {
  const [form, setForm] = useState(() => ({
    subject_type: subject?.subject_type || 'PERSON',
    vehicle_number: subject?.vehicle_number || '',
    driver_name: subject?.driver_name || '',
    access_role: subject?.access_role || '',
    organisation_unit: subject?.organisation_unit || '',
    driver_phone: subject?.driver_phone || '',
    vehicle_type: subject?.vehicle_type || 'CAR',
  }));
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true); setError('');
    const body = { ...form, access_role: form.access_role || null };
    try {
      if (subject) await updateSubject(subject.id, body); else await createSubject(body);
      onSaved();
    } catch (err) {
      const details = err.data && typeof err.data === 'object'
        ? Object.entries(err.data).filter(([k]) => k !== 'error').map(([k, v]) => `${k}: ${[].concat(v).join(' ')}`).join(' · ')
        : '';
      setError(details || err.message);
    } finally { setSaving(false); }
  };

  const isPerson = form.subject_type === 'PERSON';
  return (
    <div className="ent-modal-back" role="dialog" aria-modal="true">
      <form className="ent-modal" onSubmit={submit}>
        <div className="ent-card-head">
          <p className="ent-card-title">{subject ? 'Edit record' : 'Register person or vehicle'}</p>
          <button type="button" className="ent-btn ent-btn-sm" onClick={onClose} aria-label="Close"><X className="h-3.5 w-3.5" /></button>
        </div>
        <div className="ent-card-body grid grid-cols-2 gap-3">
          {error && <div className="ent-error col-span-2">{error}</div>}
          <div className="col-span-2 flex gap-2">
            {[['PERSON', 'Person', User], ['VEHICLE', 'Vehicle', Car]].map(([v, l, Icon]) => (
              <button key={v} type="button" onClick={() => setForm({ ...form, subject_type: v })}
                className={`ent-btn flex-1 justify-center ${form.subject_type === v ? 'ent-btn-primary' : ''}`}>
                <Icon className="h-3.5 w-3.5" /> {l}</button>
            ))}
          </div>
          <div><label className="ent-label" htmlFor="s-id">{isPerson ? 'ID / badge number' : 'Registration number'}</label>
            <input id="s-id" className="ent-input w-full" required value={form.vehicle_number} onChange={set('vehicle_number')}
              placeholder={isPerson ? 'STU-1042' : 'KA-25-AB-1234'} disabled={Boolean(subject)} /></div>
          <div><label className="ent-label" htmlFor="s-name">{isPerson ? 'Full name' : 'Driver / owner'}</label>
            <input id="s-name" className="ent-input w-full" required value={form.driver_name} onChange={set('driver_name')} /></div>
          <div><label className="ent-label" htmlFor="s-role">Access role</label>
            <select id="s-role" className="ent-select w-full" value={form.access_role || ''} onChange={set('access_role')}>
              <option value="">No role (all zones restricted)</option>
              {roles.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select></div>
          <div><label className="ent-label" htmlFor="s-unit">{isPerson ? 'Department / flat' : 'Owner unit'}</label>
            <input id="s-unit" className="ent-input w-full" value={form.organisation_unit} onChange={set('organisation_unit')} /></div>
          <div><label className="ent-label" htmlFor="s-phone">Phone</label>
            <input id="s-phone" className="ent-input w-full" value={form.driver_phone} onChange={set('driver_phone')} /></div>
          {!isPerson && (
            <div><label className="ent-label" htmlFor="s-vtype">Vehicle type</label>
              <select id="s-vtype" className="ent-select w-full" value={form.vehicle_type} onChange={set('vehicle_type')}>
                {VEHICLE_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select></div>
          )}
        </div>
        <div className="flex justify-end gap-2 border-t px-4 py-3" style={{ borderColor: '#e1e6ee' }}>
          <button type="button" className="ent-btn" onClick={onClose}>Cancel</button>
          <button type="submit" className="ent-btn ent-btn-primary" disabled={saving}>{saving ? 'Saving…' : 'Save'}</button>
        </div>
      </form>
    </div>
  );
}

function AccessCheckPanel({ subject, onClose }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    checkSubjectAccess(subject.vehicle_number).then(setData).catch(e => setError(e.message));
  }, [subject]);
  return (
    <div className="ent-modal-back" role="dialog" aria-modal="true">
      <div className="ent-modal" style={{ maxWidth: 560 }}>
        <div className="ent-card-head">
          <div>
            <p className="ent-card-title">Access right now: {subject.driver_name}</p>
            <p className="ent-card-sub">{subject.vehicle_number} · {subject.access_role_name || 'No role'}</p>
          </div>
          <button type="button" className="ent-btn ent-btn-sm" onClick={onClose} aria-label="Close"><X className="h-3.5 w-3.5" /></button>
        </div>
        <div className="max-h-[60vh] overflow-y-auto">
          {error && <div className="ent-error m-3">{error}</div>}
          {!data && !error && <p className="p-4 text-sm ent-muted">Checking…</p>}
          {data && (
            <table className="ent-table">
              <thead><tr><th>Zone</th><th>Decision</th><th>Reason</th></tr></thead>
              <tbody>
                {data.zones.map(z => (
                  <tr key={z.zone}>
                    <td className="font-semibold">{z.zone_name}</td>
                    <td><span className={`ent-badge ${z.allowed ? 'ent-badge-green' : 'ent-badge-red'}`}>{z.allowed ? 'Allowed' : 'Denied'}</span></td>
                    <td className="ent-muted">{z.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}

export default function Registry({ vehicles = [], currentUser, onChanged }) {
  const isStaff = ['ADMIN', 'SECURITY'].includes(currentUser?.role);
  const [roles, setRoles] = useState([]);
  const [typeFilter, setTypeFilter] = useState('ALL');
  const [roleFilter, setRoleFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [query, setQuery] = useState('');
  const [editing, setEditing] = useState(null);
  const [checking, setChecking] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => { fetchAccessRoles(true).then(setRoles).catch(() => {}); }, []);

  const rows = useMemo(() => vehicles
    .filter(v => typeFilter === 'ALL' || (v.subject_type || 'VEHICLE') === typeFilter)
    .filter(v => !roleFilter || String(v.access_role || '') === roleFilter)
    .filter(v => !statusFilter || v.current_status === statusFilter)
    .filter(v => !query || `${v.vehicle_number} ${v.driver_name} ${v.organisation_unit || ''}`.toLowerCase().includes(query.toLowerCase()))
    .sort((a, b) => (a.subject_type || '').localeCompare(b.subject_type || '') || a.vehicle_number.localeCompare(b.vehicle_number)),
  [vehicles, typeFilter, roleFilter, statusFilter, query]);

  const counts = useMemo(() => ({
    people: vehicles.filter(v => v.subject_type === 'PERSON').length,
    vehicles: vehicles.filter(v => (v.subject_type || 'VEHICLE') === 'VEHICLE').length,
    violation: vehicles.filter(v => v.current_status === 'VIOLATION_INSIDE').length,
    unassigned: vehicles.filter(v => !v.access_role).length,
  }), [vehicles]);

  const remove = async (v) => {
    if (!window.confirm(`Remove ${v.driver_name} (${v.vehicle_number}) and their tracking history?`)) return;
    try { await deleteSubject(v.id); onChanged(); } catch (err) { setError(err.message); }
  };

  return (
    <div className="ent-page">
      <div className="grid gap-3 sm:grid-cols-4">
        {[['People', counts.people], ['Vehicles', counts.vehicles], ['In violation now', counts.violation], ['Without a role', counts.unassigned]].map(([l, v]) => (
          <div key={l} className="ent-card ent-kpi"><p className="ent-kpi-label">{l}</p><p className="ent-kpi-value">{v}</p></div>
        ))}
      </div>

      <div className="ent-card">
        <div className="ent-card-head flex-wrap">
          <div>
            <p className="ent-card-title">Tracked people and vehicles</p>
            <p className="ent-card-sub">Each record carries an access role; the role decides which zones it may enter and when.</p>
          </div>
          {isStaff && (
            <button type="button" className="ent-btn ent-btn-primary" onClick={() => setEditing({})}><Plus className="h-3.5 w-3.5" /> Register</button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: '#e1e6ee' }}>
          <input className="ent-input" style={{ width: 240 }} placeholder="Search ID, name, department" value={query} onChange={(e) => setQuery(e.target.value)} />
          <select className="ent-select" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} aria-label="Type">
            <option value="ALL">All types</option><option value="PERSON">People</option><option value="VEHICLE">Vehicles</option>
          </select>
          <select className="ent-select" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)} aria-label="Role">
            <option value="">All roles</option>
            {roles.map(r => <option key={r.id} value={String(r.id)}>{r.name}</option>)}
          </select>
          <select className="ent-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Status">
            <option value="">Any status</option>
            {Object.entries(STATUS).map(([k, s]) => <option key={k} value={k}>{s.label}</option>)}
          </select>
          <span className="ml-auto text-[12px] ent-muted">{rows.length} of {vehicles.length} records</span>
        </div>
        {error && <div className="ent-error m-3">{error}</div>}
        <div className="overflow-x-auto">
          <table className="ent-table">
            <thead>
              <tr><th>Type</th><th>ID</th><th>Name</th><th>Access role</th><th>Department / unit</th><th>Status</th><th>Nearest zone</th><th>Last seen</th><th /></tr>
            </thead>
            <tbody>
              {rows.map(v => {
                const st = STATUS[v.current_status] || STATUS.NORMAL;
                const person = v.subject_type === 'PERSON';
                const role = roles.find(r => r.id === v.access_role);
                return (
                  <tr key={v.id}>
                    <td><span className="inline-flex items-center gap-1.5 ent-muted">{person ? <User className="h-3.5 w-3.5" /> : <Car className="h-3.5 w-3.5" />}{person ? 'Person' : 'Vehicle'}</span></td>
                    <td className="font-mono text-[11.5px] font-semibold">{v.vehicle_number}</td>
                    <td className="font-semibold">{v.driver_name}</td>
                    <td>
                      {v.access_role_name
                        ? <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: role?.color || '#93a0b4' }} />{v.access_role_name}</span>
                        : <span className="ent-badge ent-badge-gray">No role</span>}
                    </td>
                    <td className="ent-muted">{v.organisation_unit || '—'}</td>
                    <td><span className={`ent-badge ${st.cls}`}>{st.label}</span></td>
                    <td className="ent-muted">{v.nearest_zone_name || '—'}{v.distance_to_nearest_zone != null && v.current_status !== 'VIOLATION_INSIDE' ? ` · ${Math.round(v.distance_to_nearest_zone)} m` : ''}</td>
                    <td className="ent-muted whitespace-nowrap">{lastSeen(v.last_ping_time)}</td>
                    <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                      <button type="button" className="ent-btn ent-btn-sm" onClick={() => setChecking(v)} title="Which zones may this record enter now?"><ShieldCheck className="h-3 w-3" /> Access</button>{' '}
                      {isStaff && <button type="button" className="ent-btn ent-btn-sm" onClick={() => setEditing(v)}><Pencil className="h-3 w-3" /> Edit</button>}{' '}
                      {isStaff && <button type="button" className="ent-btn ent-btn-sm ent-btn-danger" onClick={() => remove(v)} aria-label="Delete"><Trash2 className="h-3 w-3" /></button>}
                    </td>
                  </tr>
                );
              })}
              {rows.length === 0 && <tr><td colSpan={9} className="py-6 text-center ent-muted">No records match the filters.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      {editing && (
        <SubjectForm roles={roles} subject={editing.id ? editing : null} onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); onChanged(); }} />
      )}
      {checking && <AccessCheckPanel subject={checking} onClose={() => setChecking(null)} />}
    </div>
  );
}
