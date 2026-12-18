import { useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Lock,
  ShieldAlert,
  Sparkles,
  XCircle,
} from 'lucide-react';
import { cn } from '../../lib/utils';

const SIMULATOR_STATES = {
  operational: {
    id: 'operational',
    tabLabel: 'Online',
    tabCode: '200 OK',
    dotClass: 'bg-emerald-500',
    statusLabel: 'Online',
    statusTextClass: 'text-emerald-400',
    httpBadge: '200 OK',
    httpBadgeClass:
      'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    latency: '118 ms',
    latencyDelta: 'Normal speed',
    uptime: '100.0%',
    tlsDays: '74d left',
    tlsClass: 'text-emerald-400 border-emerald-500/25 bg-emerald-500/10',
    anomalyBadge: null,
    bars: Array.from({ length: 32 }, (_, idx) => ({
      id: idx,
      status: 'up',
      latency: 112 + ((idx * 7) % 15),
      score: '+0.0942',
      code: 200,
      time: `${32 - idx}m ago`,
    })),
    footer: {
      type: 'operational',
      summary:
        'Everything looks normal. Pages are loading at steady speed with zero slowdowns.',
    },
  },
  degraded: {
    id: 'degraded',
    tabLabel: 'Running Slow',
    tabCode: 'Early Warning',
    dotClass: 'bg-amber-500',
    statusLabel: 'Online · Running Slow',
    statusTextClass: 'text-amber-400',
    httpBadge: '200 OK',
    httpBadgeClass:
      'border-amber-500/30 bg-amber-500/10 text-amber-300',
    latency: '486 ms',
    latencyDelta: '4x slower than normal (118 ms)',
    uptime: '100.0%',
    tlsDays: '74d left',
    tlsClass: 'text-emerald-400 border-emerald-500/25 bg-emerald-500/10',
    anomalyBadge: 'Slowdown Detected',
    bars: Array.from({ length: 32 }, (_, idx) => {
      const isDegradedBar = idx >= 27;
      const isWarmup = idx === 25 || idx === 26;
      return {
        id: idx,
        status: isDegradedBar ? 'anomaly' : 'up',
        latency: isDegradedBar ? 415 + (idx - 27) * 19 : isWarmup ? 195 : 114 + ((idx * 5) % 14),
        score: isDegradedBar ? (-0.152 - (idx - 27) * 0.008).toFixed(4) : '+0.0815',
        code: 200,
        time: `${32 - idx}m ago`,
      };
    }),
    footer: {
      type: 'anomaly',
      score: '-0.1842',
      streak: '3 slow checks in a row',
      summary:
        'Your site is still loading (HTTP 200), but it suddenly got 4x slower. Pulsewatch sends an early warning before visitors start seeing errors.',
    },
  },
  outage: {
    id: 'outage',
    tabLabel: 'Down',
    tabCode: '500 Error',
    dotClass: 'bg-rose-500',
    statusLabel: 'Down · 3 checks failed',
    statusTextClass: 'text-rose-400',
    httpBadge: '500 Server Error',
    httpBadgeClass:
      'border-rose-500/30 bg-rose-500/10 text-rose-300',
    latency: 'Timed out (8000 ms)',
    latencyDelta: 'Confirmed after 3 failed checks',
    uptime: '90.6%',
    tlsDays: '74d left',
    tlsClass: 'text-emerald-400 border-emerald-500/25 bg-emerald-500/10',
    anomalyBadge: 'Site Went Down',
    bars: Array.from({ length: 32 }, (_, idx) => {
      const isDown = idx >= 29;
      const isPreAnomaly = idx >= 26 && idx < 29;
      return {
        id: idx,
        status: isDown ? 'down' : isPreAnomaly ? 'anomaly' : 'up',
        latency: isDown ? null : isPreAnomaly ? 462 + (idx - 26) * 24 : 116 + ((idx * 6) % 12),
        score: isPreAnomaly ? '-0.1794' : isDown ? 'N/A' : '+0.0910',
        code: isDown ? 500 : 200,
        time: `${32 - idx}m ago`,
      };
    }),
    footer: {
      type: 'triage',
      rootCause:
        'Your Checkout page started returning HTTP 500 errors across 3 checks right after response time jumped from 118 ms to 510 ms—a strong sign the database connection pool ran out of room.',
      nextStep:
        'Check active database connections on db-primary-01 and see if the connection limit is full.',
      channels: 'Sent to #prod-alerts (Discord) & #ops-oncall (Slack)',
    },
  },
};

export function HeroSimulator() {
  const [activeKey, setActiveKey] = useState('degraded');
  const [hoveredBarIndex, setHoveredBarIndex] = useState(null);

  const state = SIMULATOR_STATES[activeKey];
  const defaultFocusIndex =
    activeKey === 'degraded' ? 30 : activeKey === 'outage' ? 31 : null;

  return (
    <div className="w-full max-w-4xl mx-auto space-y-4">
      {/* Interactive 3-state simulator switcher */}
      <div
        role="tablist"
        aria-label="Try different monitor states"
        className="inline-flex flex-wrap items-center justify-center gap-1.5 rounded-xl border border-white/10 bg-[#0F0F12]/90 p-1.5 backdrop-blur-md shadow-lg"
      >
        {Object.values(SIMULATOR_STATES).map((item) => {
          const isSelected = activeKey === item.id;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={isSelected}
              onClick={() => {
                setActiveKey(item.id);
                setHoveredBarIndex(null);
              }}
              className={cn(
                'flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-all',
                isSelected
                  ? 'bg-zinc-900 text-white border border-white/15 shadow-sm'
                  : 'text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.04] border border-transparent'
              )}
            >
              <span
                className={cn(
                  'h-2 w-2 rounded-full',
                  item.dotClass,
                  isSelected && item.id === 'operational' && 'animate-pulse'
                )}
              />
              <span>{item.tabLabel}</span>
              <span className="hidden sm:inline font-mono text-[10px] text-zinc-500">
                {item.tabCode}
              </span>
            </button>
          );
        })}
      </div>

      {/* Product Window Mockup */}
      <div className="relative rounded-2xl border border-white/10 bg-[#0F0F12] shadow-[0_25px_80px_-20px_rgba(0,0,0,0.85)] overflow-hidden text-left">
        <div
          className={cn(
            'h-[2px] w-full transition-colors duration-300',
            activeKey === 'operational' && 'bg-gradient-to-r from-emerald-500/40 via-emerald-400 to-emerald-500/40',
            activeKey === 'degraded' && 'bg-gradient-to-r from-amber-500/40 via-amber-400 to-amber-500/40',
            activeKey === 'outage' && 'bg-gradient-to-r from-rose-500/40 via-rose-500 to-rose-500/40'
          )}
        />

        {/* Window Chrome */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-black/40 px-4 sm:px-6 py-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="flex items-center gap-1.5 shrink-0">
              <span className="h-2.5 w-2.5 rounded-full bg-zinc-700" />
              <span className="h-2.5 w-2.5 rounded-full bg-zinc-700" />
              <span className="h-2.5 w-2.5 rounded-full bg-zinc-700" />
            </div>
            <div className="h-4 w-px bg-white/10 hidden sm:block" />
            <div className="flex items-center gap-2 min-w-0">
              <Activity className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
              <span className="font-mono text-xs font-semibold text-zinc-200 truncate">
                Pulsewatch / Your Monitors / Checkout Page
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={cn(
                'inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 font-mono text-[11px] font-medium',
                state.tlsClass
              )}
            >
              <Lock className="h-3 w-3" />
              SSL {state.tlsDays}
            </span>
            <span className="rounded-md border border-white/10 bg-white/[0.03] px-2 py-0.5 font-mono text-[11px] text-zinc-400">
              Checked every 30s
            </span>
          </div>
        </div>

        {/* Monitor Card Body */}
        <div className="p-5 sm:p-6 space-y-5">
          {/* Top Metrics Row */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded border border-white/15 bg-white/[0.04] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-zinc-300">
                  Website
                </span>
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold">
                  <span
                    className={cn(
                      'h-2 w-2 rounded-full',
                      state.dotClass,
                      activeKey === 'operational' && 'animate-pulse'
                    )}
                  />
                  <span className={state.statusTextClass}>{state.statusLabel}</span>
                </span>
                {state.anomalyBadge && (
                  <span
                    className={cn(
                      'inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-mono text-[10px] font-semibold',
                      activeKey === 'degraded'
                        ? 'border-amber-500/35 bg-amber-500/15 text-amber-300'
                        : 'border-rose-500/35 bg-rose-500/15 text-rose-300'
                    )}
                  >
                    {activeKey === 'degraded' ? (
                      <Sparkles className="h-3 w-3" />
                    ) : (
                      <ShieldAlert className="h-3 w-3" />
                    )}
                    {state.anomalyBadge}
                  </span>
                )}
              </div>

              <div className="flex flex-wrap items-baseline gap-2.5">
                <h3 className="text-base sm:text-lg font-semibold tracking-tight text-white">
                  Main Checkout API
                </h3>
                <span className="font-mono text-xs text-zinc-500">
                  https://api.acme-cloud.io/v1/checkout
                </span>
              </div>
            </div>

            <div className="flex items-center gap-5 sm:text-right shrink-0">
              <div>
                <div className="text-[10px] uppercase tracking-wider font-mono text-zinc-500">
                  Page Status
                </div>
                <div
                  className={cn(
                    'mt-0.5 inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-xs font-semibold',
                    state.httpBadgeClass
                  )}
                >
                  {state.httpBadge}
                </div>
              </div>
              <div>
                <div className="text-[10px] uppercase tracking-wider font-mono text-zinc-500">
                  Response Time
                </div>
                <div className="mt-0.5 font-mono text-base sm:text-lg font-bold text-white">
                  {state.latency}
                </div>
                <div className="font-mono text-[10px] text-zinc-500">{state.latencyDelta}</div>
              </div>
            </div>
          </div>

          {/* 32-Bar Interactive Heartbeat Uptime Strip */}
          <div className="space-y-2">
            <div className="relative flex items-center gap-[3px] sm:gap-1 h-8">
              {state.bars.map((bar, idx) => {
                const isHovered = hoveredBarIndex === idx;
                const showPinnedTooltip = hoveredBarIndex === null && defaultFocusIndex === idx;
                const barClass =
                  bar.status === 'down'
                    ? 'bg-rose-500 hover:bg-rose-400'
                    : bar.status === 'anomaly'
                    ? 'bg-amber-400 hover:bg-amber-300'
                    : 'bg-emerald-500 hover:bg-emerald-400';

                return (
                  <button
                    key={bar.id}
                    type="button"
                    aria-label={`Check ${bar.time}: HTTP ${bar.code}`}
                    onMouseEnter={() => setHoveredBarIndex(idx)}
                    onMouseLeave={() => setHoveredBarIndex(null)}
                    onFocus={() => setHoveredBarIndex(idx)}
                    onBlur={() => setHoveredBarIndex(null)}
                    className={cn(
                      'relative flex-1 h-7 rounded-[3px] transition-all duration-150 focus:outline-none',
                      barClass,
                      (isHovered || showPinnedTooltip) && 'scale-y-125 brightness-110 z-10'
                    )}
                  >
                    {(isHovered || showPinnedTooltip) && (
                      <div className="pointer-events-none absolute bottom-full right-0 sm:left-1/2 sm:right-auto sm:-translate-x-1/2 mb-2.5 z-30 whitespace-nowrap rounded-lg border border-white/15 bg-zinc-950/95 px-3 py-2 text-left shadow-2xl backdrop-blur-md">
                        <div className="flex items-center gap-1.5 text-[11px] font-semibold text-white">
                          <span
                            className={cn(
                              'h-1.5 w-1.5 rounded-full',
                              bar.status === 'down'
                                ? 'bg-rose-500'
                                : bar.status === 'anomaly'
                                ? 'bg-amber-400'
                                : 'bg-emerald-500'
                            )}
                          />
                          <span>
                            {bar.status === 'anomaly'
                              ? 'Unusual Slowdown'
                              : bar.status === 'down'
                              ? 'HTTP 500 · Down'
                              : 'HTTP 200 · Online'}
                          </span>
                        </div>
                        <div className="mt-1 flex items-center gap-3 font-mono text-[10px] text-zinc-400">
                          <span>{bar.latency ? `${bar.latency} ms` : 'Timed out'}</span>
                          <span>Score: {bar.score}</span>
                          <span>{bar.time}</span>
                        </div>
                      </div>
                    )}
                  </button>
                );
              })}
            </div>

            <div className="flex items-center justify-between text-[11px] font-mono text-zinc-500">
              <span>32 checks ago</span>
              <span className="text-zinc-300">{state.uptime} uptime</span>
              <span>Now</span>
            </div>
          </div>

          {/* Reactive Footer Panel per State */}
          {state.footer.type === 'operational' && (
            <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/[0.04] px-4 py-3 flex items-start gap-3">
              <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
              <div className="space-y-0.5 text-xs">
                <div className="font-medium text-emerald-300">
                  Online · Speed Looks Normal
                </div>
                <p className="text-zinc-400 font-mono text-[11px] leading-relaxed">
                  {state.footer.summary}
                </p>
              </div>
            </div>
          )}

          {state.footer.type === 'anomaly' && (
            <div className="rounded-xl border border-amber-500/30 bg-amber-500/[0.06] px-4 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-start gap-3">
                <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                <div className="space-y-1 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-amber-300">
                      EARLY SLOWDOWN WARNING
                    </span>
                    <span className="rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">
                      score {state.footer.score}
                    </span>
                    <span className="rounded border border-white/10 bg-black/40 px-1.5 py-0.5 font-mono text-[10px] text-zinc-300">
                      {state.footer.streak}
                    </span>
                  </div>
                  <p className="text-zinc-300 leading-relaxed">{state.footer.summary}</p>
                </div>
              </div>
            </div>
          )}

          {state.footer.type === 'triage' && (
            <div className="rounded-xl border border-rose-500/25 bg-gradient-to-br from-rose-500/[0.07] via-[#121216] to-emerald-500/[0.05] p-4 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-[11px] font-mono font-semibold uppercase tracking-wider text-emerald-400">
                  <Cpu className="h-3.5 w-3.5" />
                  <span>What Went Wrong &middot; NVIDIA NIM</span>
                </div>
                <span className="inline-flex items-center gap-1 rounded border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 font-mono text-[10px] text-rose-300">
                  <XCircle className="h-3 w-3" />
                  3 Checks Failed
                </span>
              </div>

              <p className="text-xs sm:text-[13px] text-zinc-100 leading-relaxed">
                <span className="font-semibold text-white">Likely Cause: </span>
                {state.footer.rootCause}
              </p>

              <p className="text-xs text-zinc-300 leading-relaxed">
                <span className="font-semibold text-emerald-300">What to Check First: </span>
                {state.footer.nextStep}
              </p>

              <div className="pt-1 border-t border-white/10 font-mono text-[11px] text-zinc-400">
                {state.footer.channels}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
