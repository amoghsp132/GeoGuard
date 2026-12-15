import React, { useState, useEffect } from 'react';
import {
  Users,
  UserCheck,
  AlertTriangle,
  Lock,
  Trash2,
  RefreshCw,
  Download,
  MapPin,
  Car,
  Loader2,
  ChevronDown,
  ClipboardList,
  BarChart3,
  Map
} from 'lucide-react';
import {
  apiFetch,
  createAdminUser,
  fetchAccessRoles,
  deleteAdminUser,
  deleteZone,
  fetchAdminMetrics,
  fetchAdminUsers,
  fetchVehicles,
  fetchZones,
  toggleZoneActive,
  updateAdminUser,
} from '../api';


// ── Shared loading spinner ──────────────────────────────────────────────────
function Spinner() {
  return (
    <div className="flex items-center justify-center py-16">
      <div className="w-8 h-8 border-2 border-neutral-700 border-t-white rounded-full animate-spin" />
    </div>
  );
}

// ── Role badge ──────────────────────────────────────────────────────────────
function RoleBadge({ role }) {
  const cls =
    role === 'ADMIN'
      ? 'bg-white text-black'
      : role === 'SECURITY'
      ? 'bg-emerald-900 text-emerald-300 border border-emerald-700'
      : 'bg-amber-900 text-amber-300 border border-amber-700';
  return (
    <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${cls}`}>
      {role === 'DRIVER' ? 'FIELD USER' : role}
    </span>
  );
}

// ── Users Sub-Tab ────────────────────────────────────────────────────────────
function UsersTab({ selectedOrganisationId = '', selectedOrganisationName = '' }) {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadUsers = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await fetchAdminUsers();
      const allUsers = Array.isArray(data) ? data : data.users || data.results || [];
      setUsers(selectedOrganisationName
        ? allUsers.filter((user) => !user.organisation_name || user.organisation_name === selectedOrganisationName)
        : allUsers);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadUsers(); }, [selectedOrganisationName]);

  const handleRoleChange = async (userId, newRole) => {
    try {
      await updateAdminUser(userId, { role: newRole });
      loadUsers();
    } catch (err) {
      alert('Failed to update role: ' + err.message);
      loadUsers();
    }
  };

  const handleToggleActive = async (userId, current) => {
    try {
      await updateAdminUser(userId, { is_active: !current });
      loadUsers();
    } catch (err) {
      alert('Failed to toggle status: ' + err.message);
    }
  };

  const [showCreate, setShowCreate] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState('');
  const [issued, setIssued] = useState(null);
  const [accessRoles, setAccessRoles] = useState([]);
  const EMPTY_USER = { username: '', full_name: '', password: '', role: 'MEMBER', access_role: '', phone: '',
    assigned_vehicle_number: '', organisation_unit: '', generate_password: true };
  const [newUser, setNewUser] = useState(EMPTY_USER);

  useEffect(() => {
    fetchAccessRoles(true).then((r) => setAccessRoles(Array.isArray(r) ? r : [])).catch(() => {});
  }, []);

  const suggestUsername = (name) => name.toLowerCase().replace(/[^a-z0-9 ]/g, '').trim().split(/\s+/).filter(Boolean).slice(0, 2).join('.');

  const handleCreate = async (e) => {
    e.preventDefault();
    setCreating(true);
    setCreateError('');
    try {
      const body = { ...newUser };
      if (selectedOrganisationName) body.organisation_name = selectedOrganisationName;
      if (selectedOrganisationId) body.organisation_id = selectedOrganisationId;
      if (body.generate_password) delete body.password;
      if (body.role !== 'MEMBER') delete body.access_role;
      const res = await createAdminUser(body);
      setIssued({
        full_name: res.user?.full_name, username: res.user?.username,
        password: res.generated_password || newUser.password, generated: Boolean(res.generated_password),
        role: res.user?.role, access_role_name: res.user?.access_role_name, id: res.user?.assigned_vehicle_number,
      });
      setNewUser(EMPTY_USER);
      setShowCreate(false);
      loadUsers();
    } catch (err) {
      setCreateError(err.message);
    } finally {
      setCreating(false);
    }
  };

  const copyCredentials = () => {
    if (!issued) return;
    const text = `GeoGuard login\nURL: ${window.location.origin}\nUsername: ${issued.username}\nPassword: ${issued.password}`
      + (issued.id ? `\nID: ${issued.id}` : '');
    navigator.clipboard?.writeText(text).catch(() => {});
  };

  const handleResetPassword = async (userId, username) => {
    const suggestion = Array.from(crypto.getRandomValues(new Uint8Array(9)), b => 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789'[b % 56]).join('') + '#7';
    const password = window.prompt(`New password for "${username}" (a generated one is filled in; copy it before you press OK):`, suggestion);
    if (!password) return;
    try {
      await updateAdminUser(userId, { password });
      alert(`Password updated. ${username} has been signed out everywhere.`);
    } catch (err) {
      alert('Failed to reset password: ' + err.message);
    }
  };

  const handleDelete = async (userId, username) => {
    if (!window.confirm(`Delete user "${username}"? This cannot be undone.`)) return;
    try {
      await deleteAdminUser(userId);
      loadUsers();
    } catch (err) {
      alert('Failed to delete user: ' + err.message);
    }
  };

  return (
    <div className="space-y-4">
      {/* Summary badge */}
      <div className="flex items-center justify-between">
        {!loading && !error && (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 bg-emerald-950 border border-emerald-800 text-emerald-400 text-xs font-bold rounded-full">
            <span className="w-1.5 h-1.5 bg-emerald-400 rounded-full" />
            {users.length} users registered
          </span>
        )}
        <button
          onClick={loadUsers}
          className="ml-auto flex items-center gap-1.5 text-xs text-neutral-400 hover:text-white transition"
        >
          <RefreshCw className="w-3 h-3" />
          Refresh
        </button>
      </div>

      {issued && (
        <div className="ent-ok flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-semibold">Credentials created for {issued.full_name || issued.username}
              {issued.access_role_name ? ` · ${issued.access_role_name}` : ''}{issued.id ? ` · ${issued.id}` : ''}</p>
            <p className="mt-1 font-mono text-[13px]">Username: {issued.username} &nbsp;·&nbsp; Password: {issued.password}</p>
            <p className="mt-1 text-[11.5px]">{issued.generated ? 'Generated password. ' : ''}Shown only now; share it with the person and ask them to change it after first sign-in.</p>
          </div>
          <div className="flex gap-2">
            <button type="button" className="ent-btn ent-btn-sm" onClick={copyCredentials}>Copy</button>
            <button type="button" className="ent-btn ent-btn-sm" onClick={() => setIssued(null)}>Dismiss</button>
          </div>
        </div>
      )}

      {showCreate ? (
        <form onSubmit={handleCreate} className="ent-card">
          <div className="ent-card-head">
            <div>
              <p className="ent-card-title">Create credentials</p>
              <p className="ent-card-sub">Give a person a login and decide what they may do. Individual members can share GPS updates with their access role.</p>
            </div>
          </div>
          <div className="ent-card-body grid gap-3 sm:grid-cols-3">
            <div>
              <label className="ent-label" htmlFor="nu-type">Account type</label>
              <select id="nu-type" className="ent-select w-full" value={newUser.role}
                onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
                <option value="MEMBER">Individual member</option>
                <option value="SECURITY">Security operator</option>
                <option value="ADMIN">Administrator</option>
                <option value="DRIVER">Vehicle driver</option>
              </select>
            </div>
            {newUser.role === 'MEMBER' && (
              <div>
                <label className="ent-label" htmlFor="nu-role">Access role</label>
                <select id="nu-role" required className="ent-select w-full" value={newUser.access_role}
                  onChange={(e) => setNewUser({ ...newUser, access_role: e.target.value })}>
                  <option value="">Select role</option>
                  {accessRoles.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}
                </select>
              </div>
            )}
            <div>
              <label className="ent-label" htmlFor="nu-name">Full name</label>
              <input id="nu-name" required={newUser.role === 'MEMBER'} className="ent-input w-full" value={newUser.full_name}
                onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value,
                  username: newUser.username && newUser.username !== suggestUsername(newUser.full_name) ? newUser.username : suggestUsername(e.target.value) })} />
            </div>
            <div>
              <label className="ent-label" htmlFor="nu-user">Username</label>
              <input id="nu-user" required autoComplete="off" className="ent-input w-full font-mono" value={newUser.username}
                onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} />
            </div>
            <div>
              <label className="ent-label" htmlFor="nu-pass">Password</label>
              <label className="mb-1 flex items-center gap-2 text-[12px]" style={{ color: '#3a4a63' }}>
                <input type="checkbox" checked={newUser.generate_password}
                  onChange={(e) => setNewUser({ ...newUser, generate_password: e.target.checked })} /> Generate a strong password
              </label>
              {!newUser.generate_password && (
                <input id="nu-pass" required type="password" minLength={8} autoComplete="new-password" className="ent-input w-full"
                  value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} />
              )}
            </div>
            {(newUser.role === 'MEMBER' || newUser.role === 'DRIVER') && (
              <div>
                <label className="ent-label" htmlFor="nu-id">{newUser.role === 'MEMBER' ? 'Tracking ID (optional)' : 'Vehicle number'}</label>
                <input id="nu-id" className="ent-input w-full font-mono" value={newUser.assigned_vehicle_number}
                  placeholder={newUser.role === 'MEMBER' ? 'Leave blank to generate an ID' : 'e.g. KA-25-AB-1234'}
                  onChange={(e) => setNewUser({ ...newUser, assigned_vehicle_number: e.target.value })} />
              </div>
            )}
            {newUser.role === 'MEMBER' && (
              <div>
                <label className="ent-label" htmlFor="nu-unit">Department / unit</label>
                <input id="nu-unit" className="ent-input w-full" value={newUser.organisation_unit}
                  onChange={(e) => setNewUser({ ...newUser, organisation_unit: e.target.value })} />
              </div>
            )}
            <div>
              <label className="ent-label" htmlFor="nu-phone">Phone (optional)</label>
              <input id="nu-phone" className="ent-input w-full" value={newUser.phone}
                onChange={(e) => setNewUser({ ...newUser, phone: e.target.value })} />
            </div>
            {createError && <div className="ent-error sm:col-span-3">{createError}</div>}
          </div>
          <div className="flex gap-2 border-t px-4 py-3" style={{ borderColor: '#e1e6ee' }}>
            <button type="submit" disabled={creating} className="ent-btn ent-btn-primary">{creating ? 'Creating…' : 'Create credentials'}</button>
            <button type="button" onClick={() => setShowCreate(false)} className="ent-btn">Cancel</button>
          </div>
        </form>
      ) : (
        <button type="button" onClick={() => { setShowCreate(true); setIssued(null); }} className="ent-btn ent-btn-primary">
          + Create credentials for a user
        </button>
      )}

      {users.some(u => !u.is_active) && !loading && (
        <p className="text-[11px] text-amber-300">
          Inactive accounts include sign-ups waiting for approval (members, security operators, and administrators). Check the role, then click Activate to approve.
        </p>
      )}

      {loading && <Spinner />}
      {error && (
        <div className="p-4 rounded-2xl bg-neutral-900 border border-red-800 text-red-400 text-xs">
          {error}
        </div>
      )}

      {!loading && !error && (
        <div className="overflow-x-auto rounded-2xl border border-neutral-800">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-neutral-950 text-neutral-400 font-bold uppercase text-[10px] tracking-wider">
                <th className="px-4 py-3 text-left">Name</th>
                <th className="px-4 py-3 text-left">Username</th>
                <th className="px-4 py-3 text-left">Role</th>
                <th className="px-4 py-3 text-left">Phone</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-left">Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr
                  key={u.id}
                  className="bg-neutral-900 border-b border-neutral-800/60 hover:bg-neutral-800/30 transition"
                >
                  <td className="px-4 py-3 text-white font-medium">{u.full_name || '—'}</td>
                  <td className="px-4 py-3 text-neutral-300 font-mono">{u.username}</td>
                  <td className="px-4 py-3">
                    <RoleBadge role={u.role} />
                    {u.access_role_name && (
                      <div className="mt-1 text-[10.5px] text-neutral-400">{u.access_role_name} · {u.assigned_vehicle_number}</div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-neutral-400 font-mono">{u.phone || '—'}</td>
                  <td className="px-4 py-3">
                    <span className={`flex items-center gap-1.5 font-bold ${u.is_active ? 'text-emerald-400' : 'text-red-400'}`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${u.is_active ? 'bg-emerald-400' : 'bg-red-400'}`} />
                      {u.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      {/* Role dropdown */}
                      <div className="relative">
                        <select
                          value={u.role}
                          onChange={(e) => handleRoleChange(u.id, e.target.value)}
                          className="appearance-none bg-neutral-800 border border-neutral-700 text-white text-[10px] font-bold rounded-lg px-2 py-1 pr-5 focus:outline-none focus:border-neutral-500 cursor-pointer"
                        >
                          <option value="ADMIN">ADMIN</option>
                          <option value="SECURITY">SECURITY</option>
                          <option value="DRIVER">FIELD USER</option>
                        </select>
                        <ChevronDown className="w-3 h-3 text-neutral-400 absolute right-1.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                      </div>

                      {/* Toggle active */}
                      <button
                        onClick={() => handleToggleActive(u.id, u.is_active)}
                        className={`text-[10px] font-bold px-2 py-1 rounded-lg border transition ${
                          u.is_active
                            ? 'border-red-800 text-red-400 hover:bg-red-950'
                            : 'border-emerald-800 text-emerald-400 hover:bg-emerald-950'
                        }`}
                      >
                        {u.is_active ? 'Deactivate' : 'Activate'}
                      </button>

                      {/* Reset password */}
                      <button
                        onClick={() => handleResetPassword(u.id, u.username)}
                        className="text-[10px] font-bold px-2 py-1 rounded-lg border border-neutral-700 text-neutral-300 hover:bg-neutral-800 transition"
                        title="Set a new password"
                      >
                        Reset password
                      </button>

                      {/* Delete */}
                      <button
                        onClick={() => handleDelete(u.id, u.username)}
                        className="p-1 text-red-500 hover:text-red-300 hover:bg-red-950 rounded-lg transition"
                        title="Delete user"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {users.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-neutral-500 text-xs bg-neutral-900">
                    No users found.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ── Audit Logs Sub-Tab ───────────────────────────────────────────────────────
function AuditLogsTab() {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [filter, setFilter] = useState('');
  const [offset, setOffset] = useState(0);
  const LIMIT = 50;

  const loadLogs = async (newOffset = 0, newFilter = filter) => {
    setLoading(true);
    setError('');
    try {
      let url = `/admin/audit-logs/?limit=${LIMIT}&offset=${newOffset}`;
      if (newFilter) url += `&status=${encodeURIComponent(newFilter)}`;
      const data = await apiFetch(url);
      const results = Array.isArray(data) ? data : data.logs || data.results || [];
      if (newOffset === 0) {
        setLogs(results);
      } else {
        setLogs((prev) => [...prev, ...results]);
      }
      setOffset(newOffset + LIMIT);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setOffset(0);
    loadLogs(0, filter);
  }, [filter]);

  const handleExportCSV = () => {
    const headers = ['Username', 'IP Address', 'Platform', 'Status', 'Timestamp'];
    const rows = logs.map((l) => [
      l.username || '',
      l.ip_address || '',
      l.platform || '',
      l.status || '',
      l.timestamp || l.created_at || '',
    ]);
    const csv = [headers, ...rows].map((r) => r.join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'audit-logs.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const filterOptions = [
    { value: '', label: 'All' },
    { value: 'SUCCESS', label: 'Success' },
    { value: 'FAILED', label: 'Failed' },
  ];

  return (
    <div className="space-y-4">
      {/* Filter row + Export */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex gap-1.5">
          {filterOptions.map((opt) => (
            <button
              key={opt.value}
              onClick={() => setFilter(opt.value)}
              className={`px-3 py-1.5 rounded-full text-xs font-bold transition ${
                filter === opt.value
                  ? 'bg-white text-black'
                  : 'bg-neutral-900 border border-neutral-800 text-neutral-400 hover:text-white'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
        <button
          onClick={handleExportCSV}
          className="flex items-center gap-1.5 text-xs font-bold text-neutral-400 hover:text-white bg-neutral-900 border border-neutral-800 px-3 py-1.5 rounded-full transition"
        >
          <Download className="w-3 h-3" />
          Export CSV
        </button>
      </div>

      {loading && logs.length === 0 && <Spinner />}
      {error && (
        <div className="p-4 rounded-2xl bg-neutral-900 border border-red-800 text-red-400 text-xs">
          {error}
        </div>
      )}

      {!error && (
        <>
          <div className="overflow-x-auto rounded-2xl border border-neutral-800">
            <table className="w-full text-xs">
              <thead>
                <tr className="bg-neutral-950 text-neutral-400 font-bold uppercase text-[10px] tracking-wider">
                  <th className="px-4 py-3 text-left">Username</th>
                  <th className="px-4 py-3 text-left">IP Address</th>
                  <th className="px-4 py-3 text-left">Platform</th>
                  <th className="px-4 py-3 text-left">Status</th>
                  <th className="px-4 py-3 text-left">Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((l, idx) => (
                  <tr
                    key={idx}
                    className="bg-neutral-900 border-b border-neutral-800/60 hover:bg-neutral-800/30 transition"
                  >
                    <td className="px-4 py-3 text-white font-mono">{l.username || '—'}</td>
                    <td className="px-4 py-3 text-neutral-400 font-mono">{l.ip_address || '—'}</td>
                    <td className="px-4 py-3 text-neutral-400">{l.platform || '—'}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          l.status === 'SUCCESS'
                            ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                            : 'bg-red-950 text-red-400 border border-red-800'
                        }`}
                      >
                        {l.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-neutral-400 font-mono text-[10px]">
                      {l.timestamp || l.created_at || '—'}
                    </td>
                  </tr>
                ))}
                {logs.length === 0 && !loading && (
                  <tr>
                    <td colSpan={5} className="px-4 py-10 text-center text-neutral-500 text-xs bg-neutral-900">
                      No audit logs found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {/* Load More */}
          <button
            onClick={() => loadLogs(offset)}
            disabled={loading}
            className="w-full py-3 text-xs font-bold text-neutral-400 hover:text-white bg-neutral-900 border border-neutral-800 rounded-2xl transition flex items-center justify-center gap-2 disabled:opacity-50"
          >
            {loading ? <Loader2 className="w-3 h-3 animate-spin" /> : null}
            Load More
          </button>
        </>
      )}
    </div>
  );
}

// ── Metrics Sub-Tab ──────────────────────────────────────────────────────────
function MetricsTab() {
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadMetrics = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await fetchAdminMetrics();
      setMetrics(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadMetrics(); }, []);

  const metricCards = metrics
    ? [
        {
          label: 'Total Users',
          value: metrics.total_users ?? '—',
          icon: Users,
          color: 'text-blue-400',
          bg: 'bg-blue-950 border-blue-800',
        },
        {
          label: 'Active Users',
          value: metrics.active_users ?? '—',
          icon: UserCheck,
          color: 'text-emerald-400',
          bg: 'bg-emerald-950 border-emerald-800',
        },
        {
          label: 'Failed Logins Today',
          value: metrics.failed_logins_today ?? '—',
          icon: AlertTriangle,
          color: 'text-red-400',
          bg: 'bg-red-950 border-red-800',
        },
        {
          label: 'Active Lockouts',
          value: metrics.active_lockouts ?? '—',
          icon: Lock,
          color: 'text-orange-400',
          bg: 'bg-orange-950 border-orange-800',
        },
      ]
    : [];

  const totalLogins =
    (metrics?.logins_today?.success ?? 0) + (metrics?.logins_today?.failed ?? 0) || 1;

  return (
    <div className="space-y-6">
      {/* Refresh button */}
      <div className="flex justify-end">
        <button
          onClick={loadMetrics}
          className="flex items-center gap-1.5 text-xs text-neutral-400 hover:text-white transition"
        >
          <RefreshCw className="w-3 h-3" />
          Refresh
        </button>
      </div>

      {loading && <Spinner />}
      {error && (
        <div className="p-4 rounded-2xl bg-neutral-900 border border-red-800 text-red-400 text-xs">
          {error}
        </div>
      )}

      {!loading && !error && metrics && (
        <>
          {/* Top Metric Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {metricCards.map((card) => {
              const Icon = card.icon;
              return (
                <div
                  key={card.label}
                  className={`bg-neutral-900 border border-neutral-800 rounded-2xl p-5 space-y-2`}
                >
                  <div className={`inline-flex p-2 rounded-xl border ${card.bg}`}>
                    <Icon className={`w-4 h-4 ${card.color}`} />
                  </div>
                  <p className="text-2xl font-black text-white">{card.value}</p>
                  <p className="text-xs text-neutral-400 font-medium">{card.label}</p>
                </div>
              );
            })}
          </div>

          {/* Role Breakdown */}
          <div>
            <h3 className="text-white font-black text-lg tracking-tight mb-3">Role Breakdown</h3>
            <div className="grid grid-cols-3 gap-3">
              {[
                { label: 'Admin', value: metrics.role_breakdown?.ADMIN ?? 0, color: 'text-white' },
                { label: 'Security', value: metrics.role_breakdown?.SECURITY ?? 0, color: 'text-emerald-400' },
                { label: 'Driver', value: metrics.role_breakdown?.DRIVER ?? 0, color: 'text-amber-400' },
              ].map((r) => (
                <div key={r.label} className="bg-neutral-900 border border-neutral-800 rounded-2xl p-5">
                  <p className={`text-2xl font-black ${r.color}`}>{r.value}</p>
                  <p className="text-xs text-neutral-400 mt-1">{r.label}</p>
                </div>
              ))}
            </div>
          </div>

          {/* Login Stats Today */}
          <div>
            <h3 className="text-white font-black text-lg tracking-tight mb-3">Login Stats Today</h3>
            <div className="bg-neutral-900 border border-neutral-800 rounded-2xl p-5 space-y-4">
              {/* Success bar */}
              <div>
                <div className="flex justify-between text-xs mb-1.5">
                  <span className="text-neutral-400 font-bold">Successful Logins</span>
                  <span className="text-emerald-400 font-bold">{metrics.logins_today?.success ?? 0}</span>
                </div>
                <div className="h-2 bg-neutral-800 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-emerald-400 rounded-full transition-all"
                    style={{ width: `${((metrics.logins_today?.success ?? 0) / totalLogins) * 100}%` }}
                  />
                </div>
              </div>
              {/* Failed bar */}
              <div>
                <div className="flex justify-between text-xs mb-1.5">
                  <span className="text-neutral-400 font-bold">Failed Logins</span>
                  <span className="text-red-400 font-bold">{metrics.logins_today?.failed ?? 0}</span>
                </div>
                <div className="h-2 bg-neutral-800 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-red-400 rounded-full transition-all"
                    style={{ width: `${((metrics.logins_today?.failed ?? 0) / totalLogins) * 100}%` }}
                  />
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

// ── Zone Admin Sub-Tab ───────────────────────────────────────────────────────
function ZoneAdminTab() {
  const [zones, setZones] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const [z, v] = await Promise.all([
        fetchZones().catch(() => []),
        fetchVehicles().catch(() => []),
      ]);
      setZones(Array.isArray(z) ? z : []);
      setVehicles(Array.isArray(v) ? v : []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadData(); }, []);

  const handleToggleZoneActive = async (zoneId, isActive) => {
    try {
      await toggleZoneActive(zoneId, !isActive);
      loadData();
    } catch (err) {
      alert('Failed to toggle zone: ' + err.message);
    }
  };

  const handleDeleteZone = async (zoneId, zoneName) => {
    if (!window.confirm(`Delete zone "${zoneName}"?`)) return;
    try {
      await deleteZone(zoneId);
      loadData();
    } catch (err) {
      alert('Failed to delete zone: ' + err.message);
    }
  };

  const severityColor = (s) => {
    if (s === 'HIGH' || s === 'CRITICAL') return 'text-red-400';
    if (s === 'MEDIUM') return 'text-amber-400';
    return 'text-emerald-400';
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-end">
        <button
          onClick={loadData}
          className="flex items-center gap-1.5 text-xs text-neutral-400 hover:text-white transition"
        >
          <RefreshCw className="w-3 h-3" />
          Refresh
        </button>
      </div>

      {loading && <Spinner />}
      {error && (
        <div className="p-4 rounded-2xl bg-neutral-900 border border-red-800 text-red-400 text-xs">
          {error}
        </div>
      )}

      {!loading && !error && (
        <>
          {/* Zones Table */}
          <div>
            <h3 className="text-white font-black text-lg tracking-tight mb-3">
              <MapPin className="inline w-4 h-4 mr-1 text-neutral-400" />
              Zones ({zones.length})
            </h3>
            <div className="overflow-x-auto rounded-2xl border border-neutral-800">
              <table className="w-full text-xs">
                <thead>
                  <tr className="bg-neutral-950 text-neutral-400 font-bold uppercase text-[10px] tracking-wider">
                    <th className="px-4 py-3 text-left">Name</th>
                    <th className="px-4 py-3 text-left">Type</th>
                    <th className="px-4 py-3 text-left">Severity</th>
                    <th className="px-4 py-3 text-left">Active</th>
                    <th className="px-4 py-3 text-left">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {zones.map((z) => (
                    <tr key={z.id} className="bg-neutral-900 border-b border-neutral-800/60 hover:bg-neutral-800/30 transition">
                      <td className="px-4 py-3 text-white font-medium">{z.name}</td>
                      <td className="px-4 py-3 text-neutral-400">{z.zone_type || z.type || '—'}</td>
                      <td className={`px-4 py-3 font-bold ${severityColor(z.severity)}`}>{z.severity || '—'}</td>
                      <td className="px-4 py-3">
                        <span className={`flex items-center gap-1.5 font-bold ${z.is_active ? 'text-emerald-400' : 'text-neutral-500'}`}>
                          <span className={`w-1.5 h-1.5 rounded-full ${z.is_active ? 'bg-emerald-400' : 'bg-neutral-600'}`} />
                          {z.is_active ? 'Yes' : 'No'}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => handleToggleZoneActive(z.id, z.is_active)}
                            className={`text-[10px] font-bold px-2 py-1 rounded-lg border transition ${
                              z.is_active
                                ? 'border-neutral-700 text-neutral-400 hover:bg-neutral-800'
                                : 'border-emerald-800 text-emerald-400 hover:bg-emerald-950'
                            }`}
                          >
                            {z.is_active ? 'Deactivate' : 'Activate'}
                          </button>
                          <button
                            onClick={() => handleDeleteZone(z.id, z.name)}
                            className="p-1 text-red-500 hover:text-red-300 hover:bg-red-950 rounded-lg transition"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                  {zones.length === 0 && (
                    <tr>
                      <td colSpan={5} className="px-4 py-10 text-center text-neutral-500 bg-neutral-900">
                        No zones found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Vehicles Table */}
          <div>
            <h3 className="text-white font-black text-lg tracking-tight mb-3">
              <Car className="inline w-4 h-4 mr-1 text-neutral-400" />
              Vehicles ({vehicles.length})
            </h3>
            <div className="overflow-x-auto rounded-2xl border border-neutral-800">
              <table className="w-full text-xs">
                <thead>
                  <tr className="bg-neutral-950 text-neutral-400 font-bold uppercase text-[10px] tracking-wider">
                    <th className="px-4 py-3 text-left">Vehicle No.</th>
                    <th className="px-4 py-3 text-left">Driver</th>
                    <th className="px-4 py-3 text-left">Type</th>
                    <th className="px-4 py-3 text-left">Status</th>
                    <th className="px-4 py-3 text-left">Last Ping</th>
                  </tr>
                </thead>
                <tbody>
                  {vehicles.map((v) => (
                    <tr key={v.id} className="bg-neutral-900 border-b border-neutral-800/60 hover:bg-neutral-800/30 transition">
                      <td className="px-4 py-3 text-amber-300 font-mono font-bold">{v.vehicle_number}</td>
                      <td className="px-4 py-3 text-white">{v.driver_name || '—'}</td>
                      <td className="px-4 py-3 text-neutral-400">{v.vehicle_type || '—'}</td>
                      <td className="px-4 py-3">
                        <span className={`font-bold ${
                          v.current_status === 'VIOLATION_INSIDE'
                            ? 'text-red-400'
                            : v.current_status === 'APPROACHING_WARNING'
                            ? 'text-amber-400'
                            : 'text-emerald-400'
                        }`}>
                          {v.current_status || 'NORMAL'}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-neutral-400 font-mono text-[10px]">
                        {v.last_ping_time || '—'}
                      </td>
                    </tr>
                  ))}
                  {vehicles.length === 0 && (
                    <tr>
                      <td colSpan={5} className="px-4 py-10 text-center text-neutral-500 bg-neutral-900">
                        No vehicles found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

// ── Main AdminPanel Component ────────────────────────────────────────────────
const SUBTABS = [
  { id: 'users', label: 'Users', icon: Users },
  { id: 'audit', label: 'Audit Logs', icon: ClipboardList },
  { id: 'metrics', label: 'Metrics', icon: BarChart3 },
  { id: 'zones', label: 'Zone Admin', icon: Map },
];

export default function AdminPanel({
  currentUser,
  selectedOrganisationId = '',
  selectedOrganisationName = '',
}) {
  const [activeSubTab, setActiveSubTab] = useState('users');

  return (
    <div className="space-y-5">
      {/* Panel heading */}
      <div>
        <h2 className="text-white font-black text-2xl tracking-tight">Admin Panel</h2>
        <p className="text-xs text-neutral-400 mt-1">
          Logged in as <span className="text-white font-bold">{currentUser?.full_name || currentUser?.username}</span>
        </p>
      </div>

      {/* Sub-tab navigation */}
      <div className="flex gap-1.5 overflow-x-auto scrollbar-none pb-1">
        {SUBTABS.map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveSubTab(tab.id)}
              className={`flex-shrink-0 flex items-center gap-2 px-4 py-2 rounded-full text-xs font-bold transition ${
                activeSubTab === tab.id
                  ? 'bg-white text-black'
                  : 'text-neutral-400 hover:text-white hover:bg-neutral-900 border border-neutral-800'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* Sub-tab content */}
      <div>
        {activeSubTab === 'users' && (
          <UsersTab
            selectedOrganisationId={selectedOrganisationId}
            selectedOrganisationName={selectedOrganisationName}
          />
        )}
        {activeSubTab === 'audit' && <AuditLogsTab />}
        {activeSubTab === 'metrics' && <MetricsTab />}
        {activeSubTab === 'zones' && <ZoneAdminTab />}
      </div>
    </div>
  );
}
