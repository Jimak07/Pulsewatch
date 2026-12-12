import { useState } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Flame,
  Sparkles,
  TrendingUp,
} from 'lucide-react';
import { cn } from '../../lib/utils';

const TELEMETRY_PROFILES = {
  spike: {
    label: 'Sudden Latency Spike',
    modelInfo: 'IsolationForest(n_estimators=50, contamination=0.05)',
    thresholdMs: 185,
    data: [
      { time: '14:00', ms: 112, score: 0.098, is_anomaly: false },
      { time: '14:05', ms: 118, score: 0.091, is_anomaly: false },
      { time: '14:10', ms: 109, score: 0.104, is_anomaly: false },
      { time: '14:15', ms: 121, score: 0.087, is_anomaly: false },
      { time: '14:20', ms: 116, score: 0.095, is_anomaly: false },
      { time: '14:25', ms: 124, score: 0.082, is_anomaly: false },
      { time: '14:30', ms: 119, score: 0.091, is_anomaly: false },
      { time: '14:35', ms: 128, score: 0.071, is_anomaly: false },
      { time: '14:40', ms: 465, score: -0.158, is_anomaly: true },
      { time: '14:45', ms: 540, score: -0.184, is_anomaly: true },
      { time: '14:50', ms: 618, score: -0.211, is_anomaly: true },
      { time: '14:55', ms: 132, score: 0.064, is_anomaly: false },
    ],
  },
  drift: {
    label: 'Memory-Leak Drift',
    modelInfo: 'Features: [ms, hour_sin, hour_cos, rolling_delta]',
    thresholdMs: 195,
    data: [
      { time: '14:00', ms: 108, score: 0.102, is_anomaly: false },
      { time: '14:05', ms: 115, score: 0.096, is_anomaly: false },
      { time: '14:10', ms: 126, score: 0.084, is_anomaly: false },
      { time: '14:15', ms: 141, score: 0.061, is_anomaly: false },
      { time: '14:20', ms: 162, score: 0.024, is_anomaly: false },
      { time: '14:25', ms: 248, score: -0.092, is_anomaly: true },
      { time: '14:30', ms: 312, score: -0.134, is_anomaly: true },
      { time: '14:35', ms: 394, score: -0.171, is_anomaly: true },
      { time: '14:40', ms: 446, score: -0.193, is_anomaly: true },
      { time: '14:45', ms: 488, score: -0.206, is_anomaly: true },
      { time: '14:50', ms: 512, score: -0.219, is_anomaly: true },
      { time: '14:55', ms: 534, score: -0.228, is_anomaly: true },
    ],
  },
};

const INCIDENT_EXAMPLES = {
  active: {
    id: 'inc-active',
    status: 'Active',
    monitor: 'Billing Webhook Worker',
    target: 'https://hooks.acme-cloud.io/stripe',
    startedAt: 'Triggered 2m ago · Strike 3/3',
    reason: 'Expected HTTP 200, got 503',
    concurrent: '2 monitors down in 60s',
    latencyTrail: '119ms -> 124ms -> 480ms -> 503 x3',
    rootCause:
      'Billing worker began returning HTTP 503 alongside a second edge service within 42 seconds, pointing to a shared upstream queue or Redis lock failure rather than an isolated host crash.',
    nextStep:
      'Verify Redis cluster health and inspect ingress 503 rate-limit counters on `edge-us-east`.',
  },
  resolved: {
    id: 'inc-resolved',
    status: 'Resolved',
    monitor: 'Auth Token Service',
    target: 'https://auth.acme-cloud.io/.well-known/jwks.json',
    startedAt: 'Recovered after 4m 12s',
    reason: 'ConnectTimeout: TLS handshake > 8000ms',
    concurrent: 'Isolated single-service failure',
    latencyTrail: '92ms -> 101ms -> timeout x3 -> 95ms',
    rootCause:
      'Auth edge timed out during TLS negotiation across 3 consecutive checks while peer services remained healthy, matching a localized ingress pod saturation event.',
    nextStep:
      'Review ingress pod CPU throttling and TLS session resumption metrics during the 13:14 UTC window.',
  },
};

function renderCustomAnomalyDot(props) {
  const { cx, cy, payload, index } = props;
  if (!payload?.is_anomaly || cx == null || cy == null) return null;
  return (
    <g key={`landing-dot-${payload.time}-${index}`}>
      <circle
        cx={cx}
        cy={cy}
        r={9}
        fill="none"
        stroke="#f59e0b"
        strokeOpacity={0.45}
        strokeWidth={1.5}
      />
      <circle
        cx={cx}
        cy={cy}
        r={4.5}
        fill="#f59e0b"
        stroke="#0F0F12"
        strokeWidth={2}
      />
    </g>
  );
}

function LandingChartTooltip({ active, payload }) {
  if (!active || !payload || !payload.length) return null;
  const point = payload[0]?.payload;
  if (!point) return null;

  return (
    <div className="rounded-lg border border-white/15 bg-zinc-950/95 p-3 text-xs shadow-2xl backdrop-blur-md space-y-1.5 min-w-[185px]">
      <div className="font-mono text-[11px] text-zinc-400">{point.time} UTC · HTTP 200</div>
      <div className="flex items-center justify-between gap-4 font-mono">
        <span className="font-sans text-zinc-400">Response Time</span>
        <span className="font-semibold text-white">{point.ms} ms</span>
      </div>
      {point.is_anomaly ? (
        <div className="pt-1.5 mt-1.5 border-t border-white/10 space-y-0.5">
          <div className="flex items-center gap-1.5 font-semibold text-amber-400">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
            <span>AI Anomaly Detected</span>
          </div>
          <div className="font-mono text-[11px] text-zinc-400">
            Score: {point.score.toFixed(4)}
          </div>
        </div>
      ) : (
        <div className="pt-1 border-t border-white/10 font-mono text-[10px] text-emerald-400">
          Normal · Score +{point.score.toFixed(4)}
        </div>
      )}
    </div>
  );
}

export function AiEngineSection() {
  const [profileKey, setProfileKey] = useState('spike');
  const [incidentKey, setIncidentKey] = useState('active');

  const profile = TELEMETRY_PROFILES[profileKey];
  const incident = INCIDENT_EXAMPLES[incidentKey];

  return (
    <section id="ai-engine" className="relative py-20 sm:py-28 border-t border-white/10">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
        <div className="max-w-3xl space-y-3">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-3 py-1 font-mono text-[11px] font-medium text-emerald-300">
            <Sparkles className="h-3.5 w-3.5" />
            <span>THE PULSEWATCH AI ENGINE</span>
          </div>
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
            Two production AI layers built directly into the telemetry loop.
          </h2>
          <p className="text-base text-zinc-400 leading-relaxed">
            Legacy uptime tools only react after HTTP <code className="font-mono text-zinc-200">5xx</code> errors drop traffic.
            Pulsewatch scores healthy latency telemetry with unsupervised ML and automates root-cause triage the instant an outage is confirmed.
          </p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
          {/* Card 1: Isolation Forest */}
          <div className="rounded-2xl border border-white/10 bg-[#0F0F12] p-6 sm:p-7 flex flex-col justify-between space-y-6 shadow-xl">
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 font-mono text-[11px] font-semibold text-amber-300">
                  <TrendingUp className="h-3.5 w-3.5" />
                  SILENT DEGRADATION · ISOLATION FOREST
                </span>
                <span className="font-mono text-[11px] text-zinc-500">30-sample cold start</span>
              </div>

              <div className="space-y-2">
                <h3 className="text-xl font-semibold text-white tracking-tight">
                  Catch latency drift while endpoints still return 200 OK
                </h3>
                <p className="text-sm text-zinc-400 leading-relaxed">
                  Pulsewatch fits a lightweight per-monitor <code className="font-mono text-zinc-200">scikit-learn IsolationForest</code> on{' '}
                  <code className="font-mono text-zinc-200">[ms, hour_sin, hour_cos, rolling_delta]</code>, caching weights in memory and gating alerts behind a 3-strike anomaly debounce and 30m cooldown.
                </p>
              </div>

              {/* Interactive profile switcher */}
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="inline-flex rounded-lg border border-white/10 bg-black/50 p-1">
                  {Object.entries(TELEMETRY_PROFILES).map(([key, item]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setProfileKey(key)}
                      className={cn(
                        'rounded-md px-3 py-1 text-xs font-medium transition-colors',
                        profileKey === key
                          ? 'bg-zinc-800 text-white'
                          : 'text-zinc-400 hover:text-zinc-200'
                      )}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
                <span className="font-mono text-[11px] text-zinc-500">Hover points to inspect score</span>
              </div>
            </div>

            {/* Recharts Telemetry Graph */}
            <div className="rounded-xl border border-white/10 bg-black/50 p-4 space-y-3">
              <div className="flex items-center justify-between text-[11px] font-mono">
                <span className="text-zinc-400">{profile.modelInfo}</span>
                <span className="flex items-center gap-1.5 text-amber-400">
                  <span className="h-2 w-2 rounded-full bg-amber-400" />
                  Flagged anomaly
                </span>
              </div>

              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={profile.data} margin={{ top: 10, right: 8, left: -18, bottom: 0 }}>
                    <defs>
                      <linearGradient id="landingLatencyFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.22} />
                        <stop offset="95%" stopColor="#10b981" stopOpacity={0.0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="#1f1f24" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="time"
                      stroke="#71717a"
                      fontSize={11}
                      tickLine={false}
                      axisLine={false}
                    />
                    <YAxis
                      stroke="#71717a"
                      fontSize={11}
                      tickLine={false}
                      axisLine={false}
                      unit="ms"
                    />
                    <ReferenceLine
                      y={profile.thresholdMs}
                      stroke="#27272a"
                      strokeDasharray="4 4"
                    />
                    <Tooltip content={<LandingChartTooltip />} />
                    <Area
                      type="monotone"
                      dataKey="ms"
                      stroke="#fafafa"
                      strokeWidth={2}
                      fill="url(#landingLatencyFill)"
                      dot={renderCustomAnomalyDot}
                      activeDot={{ r: 5, fill: '#fafafa', stroke: '#09090b', strokeWidth: 2 }}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Card 2: NVIDIA NIM Incident Triage */}
          <div className="rounded-2xl border border-white/10 bg-[#0F0F12] p-6 sm:p-7 flex flex-col justify-between space-y-6 shadow-xl">
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 font-mono text-[11px] font-semibold text-emerald-300">
                  <Cpu className="h-3.5 w-3.5" />
                  AUTOMATED TRIAGE · NVIDIA NIM
                </span>
                <span className="font-mono text-[11px] text-zinc-500">Strict 8s fail-safe</span>
              </div>

              <div className="space-y-2">
                <h3 className="text-xl font-semibold text-white tracking-tight">
                  Instant root-cause diagnosis attached to every outage alert
                </h3>
                <p className="text-sm text-zinc-400 leading-relaxed">
                  Only on confirmed <code className="font-mono text-zinc-200">UP → DOWN</code> transitions, Pulsewatch packages status codes, error traces, the last 10 readings, and concurrent fleet failures—querying NVIDIA NIM for a concise diagnosis and first debugging action without ever delaying alerts.
                </p>
              </div>

              {/* Interactive Incident State Switcher */}
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="inline-flex rounded-lg border border-white/10 bg-black/50 p-1">
                  <button
                    type="button"
                    onClick={() => setIncidentKey('active')}
                    className={cn(
                      'rounded-md px-3 py-1 text-xs font-medium transition-colors',
                      incidentKey === 'active'
                        ? 'bg-zinc-800 text-white'
                        : 'text-zinc-400 hover:text-zinc-200'
                    )}
                  >
                    Active Outage
                  </button>
                  <button
                    type="button"
                    onClick={() => setIncidentKey('resolved')}
                    className={cn(
                      'rounded-md px-3 py-1 text-xs font-medium transition-colors',
                      incidentKey === 'resolved'
                        ? 'bg-zinc-800 text-white'
                        : 'text-zinc-400 hover:text-zinc-200'
                    )}
                  >
                    Resolved Incident
                  </button>
                </div>
                <span className="font-mono text-[11px] text-zinc-500">Zero hallucinated logs</span>
              </div>
            </div>

            {/* Incident & Alert History Preview Card */}
            <div className="rounded-xl border border-white/10 bg-black/55 p-4 sm:p-5 space-y-4">
              <div className="flex items-start justify-between gap-3">
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span
                      className={cn(
                        'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold',
                        incident.status === 'Active'
                          ? 'border-rose-500/35 bg-rose-500/15 text-rose-300'
                          : 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300'
                      )}
                    >
                      {incident.status === 'Active' ? (
                        <Flame className="h-3 w-3" />
                      ) : (
                        <CheckCircle2 className="h-3 w-3" />
                      )}
                      {incident.status}
                    </span>
                    <span className="text-sm font-semibold text-white">{incident.monitor}</span>
                  </div>
                  <div className="font-mono text-[11px] text-zinc-500 truncate">
                    {incident.target}
                  </div>
                </div>
                <span className="font-mono text-[11px] text-zinc-400 shrink-0">
                  {incident.startedAt}
                </span>
              </div>

              {/* Telemetry Context Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px] font-mono">
                <div className="rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2">
                  <span className="text-zinc-500 block">Failure Signal</span>
                  <span className="text-rose-300">{incident.reason}</span>
                </div>
                <div className="rounded-lg border border-white/10 bg-white/[0.02] px-3 py-2">
                  <span className="text-zinc-500 block">Fleet Correlation (60s)</span>
                  <span className="text-zinc-200">{incident.concurrent}</span>
                </div>
              </div>

              {/* Real Pulsewatch AI Triage Callout Replica */}
              <div className="rounded-xl border border-emerald-500/20 bg-zinc-900/80 p-3.5 space-y-2">
                <div className="flex items-center justify-between gap-2 text-[10px] font-mono font-semibold uppercase tracking-wider text-zinc-400">
                  <span className="inline-flex items-center gap-1.5 text-emerald-400">
                    <Cpu className="h-3 w-3" />
                    AI Triage &middot; NVIDIA NIM
                  </span>
                  <span className="text-zinc-500">{incident.latencyTrail}</span>
                </div>
                <p className="text-xs text-zinc-100 leading-relaxed">
                  <span className="font-semibold text-white">Root Cause: </span>
                  {incident.rootCause}
                </p>
                <p className="text-xs text-zinc-400 leading-relaxed">
                  <span className="font-semibold text-zinc-200">Next Step: </span>
                  {incident.nextStep}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
