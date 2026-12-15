import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Building2, KeyRound, Plus, RefreshCw, Shapes, Trash2, Users } from 'lucide-react';
import {
  createAccessRole,
  createAreaType,
  deleteAccessRole,
  deleteAreaType,
  fetchAccessMatrix,
  fetchAccessRoles,
  fetchAreaTypes,
  fetchSiteSettings,
  saveZoneAccess,
  updateSiteSettings,
} from '../api';

const DAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const SET_LABELS = {
  COMMON: 'All organisations',
  ENTERPRISE: 'Enterprise & industrial',
  RESIDENTIAL: 'Residential',
  CUSTOM: 'Custom',
};
const SITE_TYPES = [
  { value: 'UNIVERSAL', label: 'Universal', hint: 'Enable enterprise, residential, and shared roles' },
  { value: 'ENTERPRISE', label: 'Enterprise & industrial', hint: 'Employees, operations, logistics, contractors, visitors, security' },
  { value: 'RESIDENTIAL', label: 'Residential community', hint: 'Residents, domestic staff, maintenance, visitors, security' },
  { value: 'CUSTOM', label: 'Custom roles only', hint: 'Only common roles and roles you define' },
];

function hhmm(value) {
  return value ? String(value).slice(0, 5) : '';
}

function ruleSummary(rule) {
  if (!rule) return { kind: 'deny', text: 'No access', sub: '' };
  const days = rule.days ? rule.days.split('').map(d => DAY_LABELS[Number(d)]).join(' ') : '';
  if (!rule.start_time && !days) return { kind: 'allow', text: 'Allowed', sub: 'any time' };
  const time = rule.start_time ? `${hhmm(rule.start_time)}–${hhmm(rule.end_time)}` : 'all day';
  return { kind: 'time', text: time, sub: days || 'every day' };
}

function RuleEditor({ zone, role, rule, onCancel, onSave, saving }) {
  const [mode, setMode] = useState(!rule ? 'deny' : (rule.start_time || rule.days ? 'scheduled' : 'always'));
  const [start, setStart] = useState(hhmm(rule?.start_time) || '09:00');
  const [end, setEnd] = useState(hhmm(rule?.end_time) || '17:00');
  const [allDay, setAllDay] = useState(rule ? !rule.start_time : false);
  const [days, setDays] = useState(rule?.days ? rule.days.split('') : ['0', '1', '2', '3', '4', '5']);

  const toggleDay = (d) => setDays(prev => (prev.includes(d) ? prev.filter(x => x !== d) : [...prev, d].sort()));

  const submit = () => {
    if (mode === 'deny') return onSave(null);
    if (mode === 'always') return onSave({ role: role.id, start_time: null, end_time: null, days: '' });
    return onSave({
      role: role.id,
      start_time: allDay ? null : start,
      end_time: allDay ? null : end,
      days: days.join(''),
    });
  };

  return (
    <div className="ent-modal-back" role="dialog" aria-modal="true" aria-label="Edit access rule">
      <div className="ent-modal">
        <div className="ent-card-head">
          <div>
            <p className="ent-card-title">Access rule</p>
            <p className="ent-card-sub">{role.name} → {zone.name}</p>
          </div>
        </div>
        <div className="ent-card-body space-y-3" style={{ color: '#13213a', fontSize: 13 }}>
          {[
            ['deny', 'No access', 'Entry raises a violation and alerts security.'],
            ['always', 'Allowed at all times', 'This role may be inside the zone any time.'],
            ['scheduled', 'Allowed on a schedule', 'Outside these days/hours entry is a violation.'],
          ].map(([value, label, hint]) => (
            <label key={value} className="flex cursor-pointer items-start gap-2.5">
              <input type="radio" name="mode" checked={mode === value} onChange={() => setMode(value)} className="mt-1" />
              <span>
                <span className="block font-semibold">{label}</span>
                <span className="block text-[12px] ent-muted">{hint}</span>
              </span>
            </label>
          ))}
          {mode === 'scheduled' && (
            <div className="rounded border p-3" style={{ borderColor: '#e1e6ee', background: '#f7f9fb' }}>
              <p className="ent-label">Days</p>
              <div className="mb-3 flex flex-wrap gap-1">
                {DAY_LABELS.map((label, i) => (
                  <button key={label} type="button" onClick={() => toggleDay(String(i))}
                    className={`ent-btn ent-btn-sm ${days.includes(String(i)) ? 'ent-btn-primary' : ''}`}>{label}</button>
                ))}
              </div>
              <label className="mb-2 flex items-center gap-2 text-[12.5px]">
                <input type="checkbox" checked={allDay} onChange={(e) => setAllDay(e.target.checked)} /> All day on these days
              </label>
              {!allDay && (
                <div className="flex items-end gap-3">
                  <div>
                    <label className="ent-label" htmlFor="rule-start">From</label>
                    <input id="rule-start" type="time" className="ent-input" value={start} onChange={(e) => setStart(e.target.value)} />
                  </div>
                  <div>
                    <label className="ent-label" htmlFor="rule-end">To</label>
                    <input id="rule-end" type="time" className="ent-input" value={end} onChange={(e) => setEnd(e.target.value)} />
                  </div>
                  <p className="pb-2 text-[11.5px] ent-muted">An end time before the start time spans midnight.</p>
                </div>
              )}
            </div>
          )}
        </div>
        <div className="flex justify-end gap-2 border-t px-4 py-3" style={{ borderColor: '#e1e6ee' }}>
          <button type="button" className="ent-btn" onClick={onCancel}>Cancel</button>
          <button type="button" className="ent-btn ent-btn-primary" disabled={saving || (mode === 'scheduled' && days.length === 0)}
            onClick={submit}>{saving ? 'Saving…' : 'Save rule'}</button>
        </div>
      </div>
    </div>
  );
}

function AccessMatrix({ isAdmin, selectedOrganisationId }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [filter, setFilter] = useState('');

  const load = useCallback(() => {
    fetchAccessMatrix(selectedOrganisationId).then(setData).catch(err => setError(err.message));
  }, [selectedOrganisationId]);
  useEffect(() => { load(); }, [load]);

  const ruleMap = useMemo(() => {
    const map = {};
    (data?.rules || []).forEach(r => { map[`${r.zone}:${r.role}`] = r; });
    return map;
  }, [data]);

  if (error) return <div className="ent-error">{error}</div>;
  if (!data) return <p className="ent-muted text-sm">Loading access matrix…</p>;

  const roles = data.roles.filter(r => r.code !== 'admin');
  const zones = data.zones.filter(z => !filter || `${z.name} ${z.zone_type_label}`.toLowerCase().includes(filter.toLowerCase()));

  const saveRule = async (newRule) => {
    const { zone, role } = editing;
    const rules = data.rules
      .filter(r => r.zone === zone.id && r.role !== role.id)
      .map(r => ({ role: r.role, start_time: r.start_time, end_time: r.end_time, days: r.days }));
    if (newRule) rules.push(newRule);
    setSaving(true);
    try {
      await saveZoneAccess(zone.id, rules);
      setEditing(null);
      load();
    } catch (err) {
      setError(err.data?.details ? JSON.stringify(err.data.details) : err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="ent-card">
      <div className="ent-card-head">
        <div>
          <p className="ent-card-title">Zone access matrix</p>
          <p className="ent-card-sub">Rows are zones, columns are roles active for this site. A role without a rule may not enter the zone.
            {!isAdmin && ' Read-only: only administrators can change rules.'}</p>
        </div>
        <div className="flex items-center gap-2">
          <input className="ent-input" placeholder="Filter zones" value={filter} onChange={(e) => setFilter(e.target.value)} />
          <button type="button" className="ent-btn" onClick={() => { setError(''); load(); }}><RefreshCw className="h-3.5 w-3.5" /> Refresh</button>
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="ent-table ent-matrix">
          <thead>
            <tr>
              <th style={{ minWidth: 220 }}>Zone</th>
              {roles.map(role => (
                <th key={role.id} style={{ textAlign: 'center' }}>
                  <span className="inline-flex items-center gap-1.5">
                    <span className="inline-block h-2 w-2 rounded-full" style={{ background: role.color }} />
                    {role.name}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {zones.map(zone => (
              <tr key={zone.id}>
                <td>
                  <p className="font-semibold">{zone.name}</p>
                  <p className="text-[11px] ent-muted">{zone.zone_type_label} · {zone.severity.toLowerCase()}{zone.is_active ? '' : ' · inactive'}</p>
                </td>
                {roles.map(role => {
                  const rule = ruleMap[`${zone.id}:${role.id}`];
                  const s = ruleSummary(rule);
                  return (
                    <td key={role.id} className="cell">
                      <button type="button" disabled={!isAdmin}
                        onClick={() => setEditing({ zone, role, rule })}
                        className={`ent-cell ent-cell-${s.kind}`} title={`${role.name} in ${zone.name}`}>
                        {s.kind === 'deny' ? '—' : s.text}
                        {s.sub && <span className="ent-cell-sub">{s.sub}</span>}
                      </button>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-4 border-t px-4 py-2.5 text-[11.5px] ent-muted" style={{ borderColor: '#e1e6ee' }}>
        <span><span className="ent-badge ent-badge-green">Allowed</span> any time</span>
        <span><span className="ent-badge ent-badge-amber">09:00–17:00</span> allowed only in this window</span>
        <span><span className="ent-badge ent-badge-gray">—</span> no access (violation on entry)</span>
        <span>Administrators may enter every zone.</span>
      </div>
      {editing && (
        <RuleEditor {...editing} saving={saving} onCancel={() => setEditing(null)} onSave={saveRule} />
      )}
    </div>
  );
}

function RolesTab({ isAdmin, siteSets }) {
  const [roles, setRoles] = useState([]);
  const [error, setError] = useState('');
  const [form, setForm] = useState({ name: '', role_set: 'CUSTOM', color: '#334155', description: '' });
  const load = useCallback(() => { fetchAccessRoles().then(setRoles).catch(e => setError(e.message)); }, []);
  useEffect(() => { load(); }, [load]);

  const add = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await createAccessRole({ ...form, code: form.name });
      setForm({ name: '', role_set: 'CUSTOM', color: '#334155', description: '' });
      load();
    } catch (err) {
      setError(err.message);
    }
  };
  const remove = async (role) => {
    if (!window.confirm(`Delete role "${role.name}"?`)) return;
    try { await deleteAccessRole(role.id); load(); } catch (err) { setError(err.message); }
  };

  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
      <div className="ent-card">
        <div className="ent-card-head">
          <div>
            <p className="ent-card-title">Roles</p>
            <p className="ent-card-sub">Universal, enterprise, residential, and custom role sets.</p>
          </div>
        </div>
        {error && <div className="ent-error m-3">{error}</div>}
        <div className="overflow-x-auto">
          <table className="ent-table">
            <thead><tr><th>Role</th><th>Code</th><th>Role set</th><th>Description</th><th>People</th><th>Zones</th><th /></tr></thead>
            <tbody>
              {roles.map(role => (
                <tr key={role.id} style={{ opacity: siteSets.includes(role.role_set) ? 1 : 0.5 }}>
                  <td><span className="inline-flex items-center gap-2 font-semibold"><span className="h-2.5 w-2.5 rounded-full" style={{ background: role.color }} />{role.name}</span></td>
                  <td className="font-mono text-[11.5px]">{role.code}</td>
                  <td>
                    <span className={`ent-badge ${role.role_set === 'CUSTOM' ? 'ent-badge-blue' : 'ent-badge-gray'}`}>{SET_LABELS[role.role_set]}</span>
                    {!siteSets.includes(role.role_set) && <span className="ml-1 text-[11px] ent-muted">inactive for this site</span>}
                  </td>
                  <td className="ent-muted">{role.description}</td>
                  <td className="tabular">{role.subject_count}</td>
                  <td className="tabular">{role.zone_count}</td>
                  <td style={{ textAlign: 'right' }}>
                    {isAdmin && !role.is_builtin && (
                      <button type="button" className="ent-btn ent-btn-sm ent-btn-danger" onClick={() => remove(role)}><Trash2 className="h-3 w-3" /> Delete</button>
                    )}
                    {role.is_builtin && <span className="text-[11px] ent-muted">built-in</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {isAdmin && (
        <form className="ent-card self-start" onSubmit={add}>
          <div className="ent-card-head"><p className="ent-card-title">Add custom role</p></div>
          <div className="ent-card-body space-y-3">
            <div><label className="ent-label" htmlFor="role-name">Name</label>
              <input id="role-name" className="ent-input w-full" required minLength={2} value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Lab assistant" /></div>
            <div><label className="ent-label" htmlFor="role-set">Role set</label>
              <select id="role-set" className="ent-select w-full" value={form.role_set} onChange={(e) => setForm({ ...form, role_set: e.target.value })}>
                {Object.entries(SET_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select></div>
            <div><label className="ent-label" htmlFor="role-desc">Description</label>
              <input id="role-desc" className="ent-input w-full" value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
            <div><label className="ent-label" htmlFor="role-color">Colour on map</label>
              <input id="role-color" type="color" className="h-8 w-16 rounded border" style={{ borderColor: '#cdd5e0' }} value={form.color}
                onChange={(e) => setForm({ ...form, color: e.target.value })} /></div>
            <button type="submit" className="ent-btn ent-btn-primary w-full justify-center"><Plus className="h-3.5 w-3.5" /> Add role</button>
          </div>
        </form>
      )}
    </div>
  );
}

function AreaTypesTab({ isAdmin }) {
  const [types, setTypes] = useState([]);
  const [error, setError] = useState('');
  const [form, setForm] = useState({ name: '', category: 'CUSTOM', description: '' });
  const load = useCallback(() => { fetchAreaTypes().then(setTypes).catch(e => setError(e.message)); }, []);
  useEffect(() => { load(); }, [load]);

  const add = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await createAreaType({ ...form, code: form.name });
      setForm({ name: '', category: 'CUSTOM', description: '' });
      load();
    } catch (err) { setError(err.message); }
  };
  const remove = async (t) => {
    if (!window.confirm(`Delete area type "${t.name}"?`)) return;
    try { await deleteAreaType(t.id); load(); } catch (err) { setError(err.message); }
  };

  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
      <div className="ent-card">
        <div className="ent-card-head">
          <div>
            <p className="ent-card-title">Area types</p>
            <p className="ent-card-sub">Categories used when drawing zones (operations, storage, residential blocks, utilities).</p>
          </div>
        </div>
        {error && <div className="ent-error m-3">{error}</div>}
        <div className="overflow-x-auto">
          <table className="ent-table">
            <thead><tr><th>Area type</th><th>Code</th><th>Category</th><th>Zones</th><th /></tr></thead>
            <tbody>
              {types.map(t => (
                <tr key={t.id}>
                  <td className="font-semibold">{t.name}</td>
                  <td className="font-mono text-[11.5px]">{t.code}</td>
                  <td><span className={`ent-badge ${t.category === 'CUSTOM' ? 'ent-badge-blue' : 'ent-badge-gray'}`}>{SET_LABELS[t.category]}</span></td>
                  <td className="tabular">{t.zone_count}</td>
                  <td style={{ textAlign: 'right' }}>
                    {isAdmin && !t.is_builtin && (
                      <button type="button" className="ent-btn ent-btn-sm ent-btn-danger" onClick={() => remove(t)}><Trash2 className="h-3 w-3" /> Delete</button>
                    )}
                    {t.is_builtin && <span className="text-[11px] ent-muted">built-in</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {isAdmin && (
        <form className="ent-card self-start" onSubmit={add}>
          <div className="ent-card-head"><p className="ent-card-title">Add area type</p></div>
          <div className="ent-card-body space-y-3">
            <div><label className="ent-label" htmlFor="at-name">Name</label>
              <input id="at-name" className="ent-input w-full" required minLength={2} value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Seminar hall" /></div>
            <div><label className="ent-label" htmlFor="at-cat">Category</label>
              <select id="at-cat" className="ent-select w-full" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {Object.entries(SET_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select></div>
            <div><label className="ent-label" htmlFor="at-desc">Description</label>
              <input id="at-desc" className="ent-input w-full" value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
            <button type="submit" className="ent-btn ent-btn-primary w-full justify-center"><Plus className="h-3.5 w-3.5" /> Add area type</button>
          </div>
        </form>
      )}
    </div>
  );
}

function SiteTab({ isAdmin, site, onSaved }) {
  const [form, setForm] = useState({ site_name: site?.site_name || '', site_type: site?.site_type || 'UNIVERSAL' });
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');
  useEffect(() => { if (site) setForm({ site_name: site.site_name, site_type: site.site_type }); }, [site]);

  const save = async (e) => {
    e.preventDefault();
    setMsg(''); setError('');
    try {
      const res = await updateSiteSettings(form);
      onSaved(res);
      setMsg('Organisation settings saved. The access matrix now shows roles for this organisation type.');
    } catch (err) { setError(err.message); }
  };

  return (
    <form className="ent-card max-w-2xl" onSubmit={save}>
      <div className="ent-card-head">
        <div>
          <p className="ent-card-title">Organisation profile</p>
          <p className="ent-card-sub">The organisation type decides which role set is active. Common and custom roles are always available.</p>
        </div>
      </div>
      <div className="ent-card-body space-y-4">
        {msg && <div className="ent-ok">{msg}</div>}
        {error && <div className="ent-error">{error}</div>}
        <div><label className="ent-label" htmlFor="site-name">Organisation name</label>
          <input id="site-name" className="ent-input w-full" disabled={!isAdmin} value={form.site_name}
            onChange={(e) => setForm({ ...form, site_name: e.target.value })} /></div>
        <div>
          <p className="ent-label">Organisation type</p>
          <div className="grid gap-2 sm:grid-cols-2">
            {SITE_TYPES.map(t => (
              <label key={t.value} className="flex cursor-pointer items-start gap-2.5 rounded border p-3"
                style={{ borderColor: form.site_type === t.value ? '#1d5fc4' : '#e1e6ee', background: form.site_type === t.value ? '#f1f6fd' : '#fff' }}>
                <input type="radio" name="site-type" disabled={!isAdmin} checked={form.site_type === t.value}
                  onChange={() => setForm({ ...form, site_type: t.value })} className="mt-1" />
                <span style={{ color: '#13213a' }}>
                  <span className="block text-[13px] font-semibold">{t.label}</span>
                  <span className="block text-[11.5px] ent-muted">{t.hint}</span>
                </span>
              </label>
            ))}
          </div>
        </div>
        <p className="text-[12px] ent-muted">Policy: deny by default. A zone is closed to every role that has no rule for it; administrators are always allowed.</p>
        {isAdmin && <button type="submit" className="ent-btn ent-btn-primary">Save site settings</button>}
      </div>
    </form>
  );
}

export default function AccessControl({
  currentUser,
  selectedOrganisationId = '',
  selectedOrganisationName = '',
  onRefresh = null,
}) {
  const isAdmin = currentUser?.role === 'ADMIN';
  const [tab, setTab] = useState('matrix');
  const [site, setSite] = useState(null);
  const [matrixKey, setMatrixKey] = useState(0);

  useEffect(() => { fetchSiteSettings().then(setSite).catch(() => {}); }, []);
  const siteSets = site?.active_role_sets || ['COMMON', 'CUSTOM', 'ENTERPRISE', 'RESIDENTIAL'];

  const tabs = [
    { id: 'matrix', label: 'Access matrix', icon: KeyRound },
    { id: 'roles', label: 'Roles', icon: Users },
    { id: 'areas', label: 'Area types', icon: Shapes },
    { id: 'site', label: 'Organisation profile', icon: Building2 },
  ];

  return (
    <div className="ent-page">
      <div className="grid gap-3 sm:grid-cols-3">
        <div className="ent-card ent-kpi"><p className="ent-kpi-label">Selected site</p><p className="ent-kpi-value" style={{ fontSize: 16 }}>{selectedOrganisationName || 'All sites'}</p></div>
        <div className="ent-card ent-kpi"><p className="ent-kpi-label">Organisation type</p><p className="ent-kpi-value" style={{ fontSize: 16 }}>{SITE_TYPES.find(t => t.value === site?.site_type)?.label || '—'}</p></div>
        <div className="ent-card ent-kpi"><p className="ent-kpi-label">Default policy</p><p className="ent-kpi-value" style={{ fontSize: 16 }}>Deny unless granted</p></div>
      </div>
      <div className="ent-tabs" role="tablist">
        {tabs.map(t => {
          const Icon = t.icon;
          return (
            <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} className="ent-tab inline-flex items-center gap-1.5"
              onClick={() => setTab(t.id)}><Icon className="h-3.5 w-3.5" />{t.label}</button>
          );
        })}
      </div>
      {tab === 'matrix' && <AccessMatrix key={`${matrixKey}-${selectedOrganisationId || 'all'}`} isAdmin={isAdmin} selectedOrganisationId={selectedOrganisationId} />}
      {tab === 'roles' && <RolesTab isAdmin={isAdmin} siteSets={siteSets} />}
      {tab === 'areas' && <AreaTypesTab isAdmin={isAdmin} />}
      {tab === 'site' && <SiteTab isAdmin={isAdmin} site={site} onSaved={(s) => { setSite(s); setMatrixKey(k => k + 1); onRefresh?.(); }} />}
    </div>
  );
}
