import { useEffect, useState } from 'react';
import { Globe, Server, Radio, Mail, Terminal, Activity, Zap, X, ShieldAlert } from 'lucide-react';
import { Button } from './components/ui/button';
import { Input } from './components/ui/input';
import { Badge } from './components/ui/badge';
import { Switch } from './components/ui/switch';

const PROTOCOLS = [
  { id: 'http', label: 'HTTP(S)', icon: Globe },
  { id: 'head', label: 'HEAD', icon: Globe },
  { id: 'tcp', label: 'TCP Port', icon: Server },
  { id: 'dns', label: 'DNS Record', icon: Radio },
  { id: 'smtp', label: 'SMTP Mail', icon: Mail },
  { id: 'ssh', label: 'SSH Server', icon: Terminal },
  { id: 'ping', label: 'ICMP Ping', icon: Activity },
  { id: 'push', label: 'Heartbeat Push', icon: Zap },
];

const targetLabels = {
  http: 'Target URL',
  head: 'Target URL',
  tcp: 'Hostname or IP Address',
  dns: 'Domain Name',
  smtp: 'Hostname or IP Address',
  ssh: 'Hostname or IP Address',
  ping: 'Hostname or IP Address',
};

export default function AddMonitorModal({
  apiBase,
  authFetch,
  onClose,
  onCreated,
  onUpdated,
  initialMonitor = null,
}) {
  const isEditing = Boolean(initialMonitor);
  const initialType = (initialMonitor?.monitor_type || 'http').toLowerCase();

  const [type, setType] = useState(initialType);
  const [hostname, setHostname] = useState(initialMonitor?.hostname || '');
  const [serverRole, setServerRole] = useState(initialMonitor?.server_role || '');
  const [target, setTarget] = useState(
    initialMonitor && initialType !== 'push' ? initialMonitor.target_address || '' : ''
  );
  const [port, setPort] = useState(
    initialMonitor?.port != null ? String(initialMonitor.port) : ''
  );
  const [expectedStatusCode, setExpectedStatusCode] = useState(
    initialMonitor?.expected_status_code ?? 200
  );
  const [recordType, setRecordType] = useState(initialMonitor?.dns_record_type || 'A');
  const [heartbeatInterval, setHeartbeatInterval] = useState(
    initialMonitor?.heartbeat_interval_seconds ?? 300
  );
  const [anomalyAlertsEnabled, setAnomalyAlertsEnabled] = useState(
    initialMonitor?.anomaly_alerts_enabled !== undefined
      ? Boolean(initialMonitor.anomaly_alerts_enabled)
      : true
  );
  const [channels, setChannels] = useState([]);
  const [selectedChannelIds, setSelectedChannelIds] = useState(
    () => (initialMonitor?.notification_channel_ids || []).map((id) => Number(id))
  );
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isEditing) return;
    let active = true;
    authFetch(`${apiBase}/notification-channels`)
      .then((res) => res.json())
      .then((data) => {
        if (active && Array.isArray(data)) {
          setChannels(data);
        }
      })
      .catch((err) => console.error(err));
    return () => {
      active = false;
    };
  }, [isEditing, apiBase, authFetch]);

  const handleTypeChange = (nextType) => {
    setType(nextType);
    if (nextType === 'ssh') setPort('22');
    else if (nextType === 'smtp') setPort('587');
    else if (!['tcp', 'ssh', 'smtp'].includes(nextType)) setPort('');
  };

  const togglePinnedChannel = (channelId) => {
    setSelectedChannelIds((prev) =>
      prev.includes(channelId) ? prev.filter((id) => id !== channelId) : [...prev, channelId]
    );
  };

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    setSaving(true);
    const payload = {
      hostname: hostname.trim(),
      server_role: serverRole.trim() || `${type.toUpperCase()} monitor`,
      type,
      anomaly_alerts_enabled: anomalyAlertsEnabled,
      ...(type !== 'push' ? { target_address: target.trim() } : { target_address: 'push' }),
      ...(['tcp', 'ssh', 'smtp'].includes(type) ? { port: Number(port) } : {}),
      ...(['http', 'head'].includes(type) ? { expected_status_code: Number(expectedStatusCode) } : {}),
      ...(type === 'dns' ? { record_type: recordType } : {}),
      ...(type === 'push' ? { heartbeat_interval_seconds: Number(heartbeatInterval) } : {}),
      ...(isEditing ? { notification_channel_ids: selectedChannelIds } : {}),
    };
    try {
      const url = isEditing
        ? `${apiBase}/servers/${initialMonitor.server_id}`
        : `${apiBase}/servers`;
      const response = await authFetch(url, {
        method: isEditing ? 'PATCH' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || (isEditing ? 'Unable to update monitor' : 'Unable to create monitor'));
      }
      if (isEditing && onUpdated) onUpdated(data);
      if (!isEditing && onCreated) onCreated(data);
      onClose();
    } catch (err) {
      setError(err.message || (isEditing ? 'Unable to update monitor' : 'Unable to create monitor'));
    } finally {
      setSaving(false);
    }
  };

  const needsPort = ['tcp', 'ssh', 'smtp'].includes(type);
  const needsTarget = type !== 'push';
  const needsExpected = ['http', 'head'].includes(type);

  const globalChannels = channels.filter((ch) => ch.server_id === null || ch.server_id === undefined);
  const scopedChannels = channels.filter((ch) => ch.server_id !== null && ch.server_id !== undefined);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4 overflow-y-auto"
      role="dialog"
      aria-modal="true"
      aria-labelledby="monitor-modal-title"
    >
      <div className="relative w-full max-w-2xl rounded-2xl border border-neutral-200 bg-white text-neutral-950 shadow-2xl dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-50 overflow-hidden my-8">
        <div className="flex items-center justify-between border-b border-neutral-200 px-6 py-4 dark:border-neutral-800">
          <div>
            <h2 id="monitor-modal-title" className="text-lg font-bold tracking-tight">
              {isEditing ? 'Edit Monitor' : 'Create New Monitor'}
            </h2>
            <p className="text-xs text-neutral-500 dark:text-neutral-400">
              {isEditing
                ? 'Update monitor configuration without losing historical telemetry or uptime records.'
                : 'Configure automated health checks, heartbeat thresholds, and alert triggers.'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-neutral-400 hover:bg-neutral-100 hover:text-neutral-900 dark:hover:bg-neutral-900 dark:hover:text-neutral-50 transition-colors"
            aria-label="Close"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={submit} className="p-6 space-y-6 max-h-[80vh] overflow-y-auto">
          <div className="space-y-2">
            <label className="text-xs font-semibold uppercase tracking-wider text-neutral-500 dark:text-neutral-400">
              Monitoring Protocol
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2" role="tablist" aria-label="Monitor protocol">
              {PROTOCOLS.map((protocol) => {
                const Icon = protocol.icon;
                const isSelected = type === protocol.id;
                return (
                  <button
                    key={protocol.id}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    onClick={() => handleTypeChange(protocol.id)}
                    className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium transition-all ${
                      isSelected
                        ? 'border-neutral-900 bg-neutral-900 text-white dark:border-neutral-50 dark:bg-neutral-50 dark:text-neutral-950 shadow-sm'
                        : 'border-neutral-200 bg-transparent text-neutral-600 hover:border-neutral-300 hover:text-neutral-950 dark:border-neutral-800 dark:text-neutral-400 dark:hover:border-neutral-700 dark:hover:text-neutral-50'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{protocol.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-neutral-700 dark:text-neutral-300">
                Friendly Monitor Name
              </label>
              <Input
                value={hostname}
                onChange={(e) => setHostname(e.target.value)}
                required
                placeholder="e.g. Production API Gateway"
              />
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium text-neutral-700 dark:text-neutral-300">
                Role or Environment <span className="text-neutral-400">(Optional)</span>
              </label>
              <Input
                value={serverRole}
                onChange={(e) => setServerRole(e.target.value)}
                placeholder="e.g. Primary Edge Router"
              />
            </div>

            {needsTarget && (
              <div className="space-y-1.5 sm:col-span-2">
                <label className="text-xs font-medium text-neutral-700 dark:text-neutral-300">
                  {targetLabels[type]}
                </label>
                <Input
                  value={target}
                  onChange={(e) => setTarget(e.target.value)}
                  required
                  placeholder={
                    type === 'dns'
                      ? 'api.company.com'
                      : type === 'ping'
                      ? '198.51.100.1'
                      : 'https://api.company.com/health'
                  }
                />
              </div>
            )}

            {needsPort && (
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-neutral-700 dark:text-neutral-300">
                  TCP Port
                </label>
                <Input
                  type="number"
                  min="1"
                  max="65535"
                  value={port}
                  onChange={(e) => setPort(e.target.value)}
                  required
                />
              </div>
            )}

            {needsExpected && (
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-neutral-700 dark:text-neutral-300">
                  Expected Status Code
                </label>
                <Input
                  type="number"
                  min="100"
                  max="599"
                  value={expectedStatusCode}
                  onChange={(e) => setExpectedStatusCode(e.target.value)}
                />
              </div>
            )}

            {type === 'dns' && (
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-neutral-700 dark:text-neutral-300">
                  DNS Record Type
                </label>
                <select
                  value={recordType}
                  onChange={(e) => setRecordType(e.target.value)}
                  className="flex h-9 w-full rounded-md border border-neutral-200 bg-transparent px-3 py-1 text-sm shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-neutral-950 dark:border-neutral-800 dark:focus-visible:ring-neutral-300"
                >
                  <option value="A">A (IPv4 Address)</option>
                  <option value="AAAA">AAAA (IPv6 Address)</option>
                  <option value="CNAME">CNAME (Alias)</option>
                  <option value="MX">MX (Mail Exchange)</option>
                </select>
              </div>
            )}

            {type === 'push' && (
              <div className="sm:col-span-2 space-y-2">
                <label className="text-xs font-medium text-neutral-700 dark:text-neutral-300">
                  Expected Heartbeat Interval (Seconds)
                </label>
                <Input
                  type="number"
                  min="5"
                  value={heartbeatInterval}
                  onChange={(e) => setHeartbeatInterval(e.target.value)}
                  required
                />
                {!isEditing && (
                  <p className="text-xs text-neutral-500 dark:text-neutral-400 bg-neutral-100 dark:bg-neutral-900 p-3 rounded-lg border border-neutral-200 dark:border-neutral-800">
                    A unique Push Token and Webhook endpoint will be provisioned immediately upon creation. Your application or cron job can POST to it periodically.
                  </p>
                )}
              </div>
            )}
          </div>

          <div className="flex items-center justify-between rounded-xl border border-neutral-200 dark:border-neutral-800 bg-neutral-50/60 dark:bg-neutral-900/40 px-4 py-3">
            <div>
              <div className="text-xs font-semibold text-neutral-900 dark:text-neutral-100">
                AI Anomaly Alerts
              </div>
              <div className="text-[11px] text-neutral-500 dark:text-neutral-400">
                Dispatch warnings after 3 consecutive Isolation Forest latency anomalies.
              </div>
            </div>
            <Switch
              checked={anomalyAlertsEnabled}
              onCheckedChange={setAnomalyAlertsEnabled}
              aria-label="Toggle AI anomaly alerts"
            />
          </div>

          {isEditing && channels.length > 0 && (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold uppercase tracking-wider text-neutral-500 dark:text-neutral-400">
                  Notification Routes
                </label>
                <span className="text-[11px] text-neutral-400">
                  Global channels always receive alerts
                </span>
              </div>
              <div className="divide-y divide-neutral-200 dark:divide-neutral-800 rounded-xl border border-neutral-200 dark:border-neutral-800 overflow-hidden">
                {globalChannels.map((ch) => (
                  <div
                    key={ch.id}
                    className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs bg-neutral-50/40 dark:bg-neutral-900/20"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <Badge variant="outline" className="font-mono uppercase text-[10px]">
                        {ch.channel_type}
                      </Badge>
                      <span className="font-mono text-neutral-600 dark:text-neutral-400 truncate">
                        {ch.destination_url}
                      </span>
                    </div>
                    <Badge variant="secondary" className="text-[10px] shrink-0">
                      Global · Active
                    </Badge>
                  </div>
                ))}
                {scopedChannels.map((ch) => {
                  const isAssigned = selectedChannelIds.includes(ch.id);
                  return (
                    <label
                      key={ch.id}
                      className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs cursor-pointer hover:bg-neutral-50 dark:hover:bg-neutral-900/40 transition-colors"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <input
                          type="checkbox"
                          checked={isAssigned}
                          onChange={() => togglePinnedChannel(ch.id)}
                          className="h-3.5 w-3.5 rounded border-neutral-300 dark:border-neutral-700 accent-neutral-900 dark:accent-neutral-100"
                        />
                        <Badge variant="outline" className="font-mono uppercase text-[10px]">
                          {ch.channel_type}
                        </Badge>
                        <span className="font-mono text-neutral-600 dark:text-neutral-400 truncate">
                          {ch.destination_url}
                        </span>
                      </div>
                      <Badge variant={isAssigned ? 'default' : 'outline'} className="text-[10px] shrink-0">
                        {isAssigned ? 'Pinned' : 'Other Monitor'}
                      </Badge>
                    </label>
                  );
                })}
              </div>
            </div>
          )}

          {error && (
            <div className="flex items-center gap-2 rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-xs font-medium text-red-600 dark:text-red-400">
              <ShieldAlert className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex items-center justify-end gap-3 pt-4 border-t border-neutral-200 dark:border-neutral-800">
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              {saving
                ? isEditing
                  ? 'Saving Changes...'
                  : 'Creating Monitor...'
                : isEditing
                ? 'Save Changes'
                : 'Create Monitor'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
