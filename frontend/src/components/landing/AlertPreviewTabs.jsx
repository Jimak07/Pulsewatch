import { useState } from 'react';
import { Bell, Cpu, Hash, MessageSquare, Send } from 'lucide-react';
import { cn } from '../../lib/utils';

const CHANNELS = {
  discord: {
    id: 'discord',
    label: 'Discord',
    icon: MessageSquare,
  },
  slack: {
    id: 'slack',
    label: 'Slack',
    icon: Hash,
  },
  telegram: {
    id: 'telegram',
    label: 'Telegram',
    icon: Send,
  },
};

export function AlertPreviewTabs() {
  const [channel, setChannel] = useState('discord');

  return (
    <div className="space-y-3">
      {/* Mini Channel Tabs */}
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="inline-flex rounded-lg border border-white/10 bg-black/50 p-1">
          {Object.values(CHANNELS).map((item) => {
            const Icon = item.icon;
            const active = channel === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setChannel(item.id)}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium transition-colors',
                  active
                    ? 'bg-zinc-800 text-white shadow-sm'
                    : 'text-zinc-400 hover:text-zinc-100'
                )}
              >
                <Icon className="h-3 w-3" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>
        <span className="inline-flex items-center gap-1 font-mono text-[10px] text-zinc-500">
          <Bell className="h-3 w-3" />
          Monitor-scoped channel
        </span>
      </div>

      {/* Rendered Channel Preview */}
      {channel === 'discord' && (
        <div className="rounded-xl border border-white/10 bg-[#1a1b1e] p-3.5 text-xs space-y-2">
          <div className="flex items-center gap-2">
            <span className="rounded bg-[#5865F2] px-1.5 py-0.5 text-[10px] font-bold text-white">
              APP
            </span>
            <span className="font-semibold text-white">Pulsewatch Alert Bot</span>
            <span className="font-mono text-[10px] text-zinc-500">Today at 14:42</span>
          </div>
          <div className="rounded-r-lg border-l-4 border-rose-500 bg-[#111214] p-3 space-y-2">
            <div className="font-semibold text-rose-400">
              OUTAGE DETECTED: Checkout API (UP → DOWN)
            </div>
            <div className="grid grid-cols-2 gap-2 font-mono text-[11px] text-zinc-300">
              <div>
                <span className="block text-[10px] text-zinc-500">Reason</span>
                Expected HTTP 200, got 503
              </div>
              <div>
                <span className="block text-[10px] text-zinc-500">Scope</span>
                #prod-payments (Pinned)
              </div>
            </div>
            <div className="rounded border border-white/10 bg-black/40 p-2 text-[11px] space-y-1">
              <div className="flex items-center gap-1 font-mono text-[10px] text-emerald-400 uppercase">
                <Cpu className="h-3 w-3" />
                AI Triage &middot; NVIDIA NIM
              </div>
              <p className="text-zinc-200">
                Upstream DB pool saturated after latency climbed 4x before returning 503. Check PgBouncer active connections.
              </p>
            </div>
          </div>
        </div>
      )}

      {channel === 'slack' && (
        <div className="rounded-xl border border-white/10 bg-[#141519] p-3.5 text-xs space-y-2">
          <div className="flex items-center justify-between font-mono text-[10px] text-zinc-500">
            <span>#ops-oncall · Slack Block Kit</span>
            <span>HTTP 204</span>
          </div>
          <div className="border-l-4 border-rose-500 pl-3 space-y-2">
            <div className="font-semibold text-white">
              :rotating_light: Checkout API is DOWN (`503`)
            </div>
            <div className="flex flex-wrap gap-3 font-mono text-[11px] text-zinc-400">
              <span>*Strikes:* 3/3</span>
              <span>*Target:* api.acme-cloud.io</span>
            </div>
            <div className="rounded-md border border-white/10 bg-white/[0.03] p-2.5 text-[11px] text-zinc-300 space-y-1">
              <div className="font-semibold text-emerald-400 font-mono text-[10px]">
                NVIDIA NIM DIAGNOSIS
              </div>
              <div>
                *Root Cause:* Pool exhaustion after 3 abnormal latency spikes. *Next Step:* Inspect `pg_stat_activity`.
              </div>
            </div>
          </div>
        </div>
      )}

      {channel === 'telegram' && (
        <div className="rounded-xl border border-white/10 bg-[#121820] p-3.5 text-xs space-y-2 font-mono">
          <div className="flex items-center justify-between text-[10px] text-sky-400">
            <span>@PulsewatchOpsBot</span>
            <span>MarkdownV2</span>
          </div>
          <div className="rounded-lg bg-[#19232e] p-3 text-[11px] text-zinc-200 space-y-1.5 leading-relaxed">
            <div className="font-bold text-rose-400">
              [DOWN] Checkout API
            </div>
            <div>Reason: Expected HTTP 200, got 503</div>
            <div className="pt-1 border-t border-white/10 text-emerald-300">
              AI Triage (NVIDIA NIM): Pool exhaustion detected after 486ms latency ramp. Run `pg_stat_activity`.
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
