import { useState } from 'react';
import {
  Activity,
  ArrowRight,
  Bell,
  Check,
  Cpu,
  Database,
  Globe,
  Hash,
  Layers,
  Lock,
  Mail,
  Menu,
  MessageSquare,
  Radio,
  Send,
  ShieldCheck,
  Sparkles,
  Terminal,
  Webhook,
  Workflow,
  X,
  Zap,
} from 'lucide-react';
import { CONTACT_EMAIL } from '../config/site';
import { cn } from '../lib/utils';
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '../components/ui/accordion';
import { AppLink } from '../components/landing/AppLink';
import { HeroSimulator } from '../components/landing/HeroSimulator';
import { AiEngineSection } from '../components/landing/AiEngineSection';
import { AlertPreviewTabs } from '../components/landing/AlertPreviewTabs';

const NAV_LINKS = [
  { label: 'Features', href: '#features' },
  { label: 'AI Engine', href: '#ai-engine' },
  { label: 'Alerting', href: '#alerting' },
  { label: 'Roadmap', href: '#roadmap' },
  { label: 'Pricing', href: '#pricing' },
];

const INTEGRATIONS = [
  { label: 'HTTP / HTTPS', icon: Globe },
  { label: 'TLS / SSL', icon: Lock },
  { label: 'Discord', icon: MessageSquare },
  { label: 'Slack', icon: Hash },
  { label: 'Telegram', icon: Send },
  { label: 'Email', icon: Mail },
  { label: 'Webhooks', icon: Webhook },
  { label: 'NVIDIA NIM', icon: Cpu, highlight: true },
];

const PIPELINE_STEPS = [
  {
    step: '01',
    title: 'Connect Endpoints',
    description:
      'Add your HTTP/HTTPS services, TCP ports, or heartbeat URLs and bind per-monitor notification channels in seconds.',
    meta: 'POST /servers · Scoped routing',
  },
  {
    step: '02',
    title: 'Detect & Debounce',
    description:
      'Async workers measure latency and TLS expiry, running Isolation Forest anomaly scoring on 2xx pings and 3-strike validation on failures.',
    meta: '30-sample baseline · State lock',
  },
  {
    step: '03',
    title: 'Diagnose & Resolve',
    description:
      'Confirmed outages trigger NVIDIA NIM root-cause triage and dispatch actionable alerts straight to Discord, Slack, Telegram, or Email.',
    meta: 'JSON triage · 8s fail-safe',
  },
];

const ROADMAP_PHASES = [
  {
    badge: 'Live Today',
    badgeClass: 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300',
    dotClass: 'bg-emerald-400',
    title: 'Production ML & LLM Triage',
    description:
      'Per-monitor Isolation Forest anomaly detection on rolling telemetry paired with NVIDIA NIM automated root-cause summaries on confirmed outages.',
    bullets: [
      'Cached scikit-learn IsolationForest per monitor',
      '3-strike anomaly & failure debouncing',
      'NVIDIA NIM triage attached to all alert channels',
    ],
  },
  {
    badge: 'In Progress',
    badgeClass: 'border-amber-500/35 bg-amber-500/10 text-amber-300',
    dotClass: 'bg-amber-400',
    title: 'Cross-Monitor Incident Clustering',
    description:
      'Density-based clustering (DBSCAN / HDBSCAN) to correlate simultaneous regional slowdowns and group cascading failures into one root incident.',
    bullets: [
      'Temporal failure correlation across fleets',
      'Deduplicated blast-radius incident timelines',
      'Multi-region probe consensus scoring',
    ],
  },
  {
    badge: 'Scale Phase',
    badgeClass: 'border-cyan-500/35 bg-cyan-500/10 text-cyan-300',
    dotClass: 'bg-cyan-400',
    title: 'GPU-Accelerated Telemetry',
    description:
      'High-throughput GPU analytics powered by NVIDIA RAPIDS (cuML) for fleet-wide pattern mining and predictive 24-hour outage stability scoring.',
    bullets: [
      'NVIDIA RAPIDS cuML batch anomaly training',
      '24-hour predictive instability risk index',
      'Sub-second multi-tenant telemetry aggregation',
    ],
  },
];

const PRICING_TIERS = [
  {
    name: 'Starter',
    tagline: 'For side projects, indie APIs, and early prototypes.',
    monthlyPrice: '$0',
    annualPrice: '$0',
    periodLabel: 'forever',
    ctaLabel: 'Start Monitoring Free',
    ctaTo: '/login',
    featured: false,
    features: [
      'Up to 10 HTTP/HTTPS & TLS monitors',
      '60-second global check interval',
      'Isolation Forest anomaly detection',
      'NVIDIA NIM incident triage',
      'Discord, Slack, Telegram & Webhook alerts',
    ],
  },
  {
    name: 'Pro',
    tagline: 'For growing engineering teams running production workloads.',
    monthlyPrice: '$29',
    annualPrice: '$23',
    periodLabel: '/ month',
    ctaLabel: 'Launch Pro Workspace',
    ctaTo: '/dashboard',
    featured: true,
    features: [
      'Up to 100 monitors with custom headers',
      '30-second high-frequency check interval',
      'Priority Isolation Forest model refresh',
      'NVIDIA NIM triage with cascade context',
      'Per-monitor scoped routing + Email & 2FA',
    ],
  },
  {
    name: 'Enterprise',
    tagline: 'For multi-service fleets needing custom SLA & scale.',
    monthlyPrice: 'Custom',
    annualPrice: 'Custom',
    periodLabel: 'volume billing',
    ctaLabel: 'Contact Engineering',
    ctaTo: null,
    featured: false,
    features: [
      'Unlimited monitors & 10-second intervals',
      'Dedicated NVIDIA NIM endpoint & model tuning',
      'Long-term telemetry retention & audit export',
      'Cross-region clusters & custom webhook signing',
      'Priority onboarding & architecture support',
    ],
  },
];

const FAQ_ITEMS = [
  {
    value: 'faq-1',
    question: 'How does Isolation Forest anomaly detection work without false alarms?',
    answer:
      'Pulsewatch requires a cold-start baseline of at least 30 successful 200 OK checks before scoring a monitor. It fits a per-monitor Isolation Forest on response latency, cyclic time-of-day features (hour_sin, hour_cos), and rolling mean deltas—and only dispatches a warning after 3 consecutive anomalous checks, gated by a 30-minute cooldown lock.',
  },
  {
    value: 'faq-2',
    question: 'How does Pulsewatch use NVIDIA NIM during an outage?',
    answer:
      'When a monitor transitions from UP to DOWN after passing the 3-strike debounce, the backend packages the HTTP status code, exact exception message, last 10 telemetry readings, and any peer monitors that went down within the last 60 seconds. It queries NVIDIA NIM for a strict JSON response containing a concise root-cause summary and one concrete next debugging step.',
  },
  {
    value: 'faq-3',
    question: 'What happens if the AI service times out—will my outage alert be delayed?',
    answer:
      'Never. The NVIDIA NIM triage call is wrapped in an aggressive timeout (default 8 seconds) and graceful exception handling. If NVIDIA_API_KEY is unset, rate-limited, or times out, Pulsewatch falls back cleanly (ai_summary = null) and immediately dispatches your core outage alert across all configured channels.',
  },
  {
    value: 'faq-4',
    question: 'How does 3-strike debouncing prevent alert spam?',
    answer:
      'Transient internet routing blips happen. Pulsewatch requires 3 consecutive failed checks before transitioning a monitor from UP to DOWN, protected by an atomic state-transition lock so concurrent workers can never fire duplicate outage alerts.',
  },
  {
    value: 'faq-5',
    question: 'Which notification channels are supported?',
    answer:
      'Pulsewatch supports Discord embeds, Slack webhooks, Telegram bots, SMTP Email, and signed generic JSON Webhooks. Every channel can be configured globally for your entire fleet or scoped strictly to a single production monitor.',
  },
];

export default function LandingPage({ isAuthenticated = false }) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [annualBilling, setAnnualBilling] = useState(true);

  return (
    <div className="min-h-screen bg-[#050505] text-[#FAFAFA] font-sans antialiased selection:bg-white selection:text-black">
      {/* Subtle radial obsidian backdrop */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 overflow-hidden"
      >
        <div
          className="absolute inset-0 opacity-[0.22]"
          style={{
            backgroundImage:
              'radial-gradient(rgba(255,255,255,0.14) 1px, transparent 1px)',
            backgroundSize: '28px 28px',
          }}
        />
        <div className="absolute -top-40 left-1/2 -translate-x-1/2 h-[480px] w-[860px] rounded-full bg-emerald-500/[0.06] blur-[140px]" />
      </div>

      {/* 1. Sticky Glassmorphic Navbar */}
      <header className="sticky top-0 z-50 border-b border-white/10 bg-[#050505]/80 backdrop-blur-xl">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <a href="#top" className="flex items-center gap-2.5 group shrink-0">
            <div className="h-8 w-8 rounded-lg border border-white/15 bg-zinc-900 flex items-center justify-center shadow-inner">
              <Activity className="h-4 w-4 text-emerald-400" />
            </div>
            <div className="flex items-center gap-2">
              <span className="font-mono font-bold tracking-wider text-sm sm:text-base text-white">
                PULSEWATCH
              </span>
              <span
                title="Telemetry Engine Online"
                className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse"
              />
            </div>
          </a>

          <nav
            aria-label="Primary navigation"
            className="hidden md:flex items-center gap-7 text-sm font-medium text-zinc-400"
          >
            {NAV_LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="transition-colors hover:text-white"
              >
                {link.label}
              </a>
            ))}
          </nav>

          <div className="hidden md:flex items-center gap-3 shrink-0">
            {!isAuthenticated && (
              <AppLink
                to="/login"
                className="inline-flex h-9 items-center justify-center rounded-lg px-3.5 text-sm font-medium text-zinc-300 transition-colors hover:bg-white/[0.06] hover:text-white"
              >
                Sign In
              </AppLink>
            )}
            <AppLink
              to="/dashboard"
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-white px-4 text-sm font-semibold text-black shadow-sm transition-all hover:bg-zinc-200"
            >
              <span>{isAuthenticated ? 'Open Dashboard' : 'Launch App'}</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </AppLink>
          </div>

          <button
            type="button"
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileMenuOpen}
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            className="md:hidden inline-flex h-9 w-9 items-center justify-center rounded-lg border border-white/10 bg-white/[0.04] text-zinc-200 hover:bg-white/[0.08]"
          >
            {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>

        {/* Mobile Drawer */}
        {mobileMenuOpen && (
          <div className="md:hidden border-t border-white/10 bg-[#09090B]/95 backdrop-blur-xl px-4 py-5 space-y-4">
            <nav className="flex flex-col space-y-2">
              {NAV_LINKS.map((link) => (
                <a
                  key={link.href}
                  href={link.href}
                  onClick={() => setMobileMenuOpen(false)}
                  className="rounded-lg px-3 py-2 text-sm font-medium text-zinc-300 hover:bg-white/[0.05] hover:text-white"
                >
                  {link.label}
                </a>
              ))}
            </nav>
            <div className="pt-3 border-t border-white/10 flex flex-col gap-2.5">
              {!isAuthenticated && (
                <AppLink
                  to="/login"
                  onClick={() => setMobileMenuOpen(false)}
                  className="inline-flex h-10 items-center justify-center rounded-lg border border-white/15 bg-white/[0.03] text-sm font-medium text-white hover:bg-white/[0.08]"
                >
                  Sign In
                </AppLink>
              )}
              <AppLink
                to="/dashboard"
                onClick={() => setMobileMenuOpen(false)}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-white text-sm font-semibold text-black hover:bg-zinc-200"
              >
                <span>{isAuthenticated ? 'Open Dashboard' : 'Start Monitoring'}</span>
                <ArrowRight className="h-4 w-4" />
              </AppLink>
            </div>
          </div>
        )}
      </header>

      <main id="top" className="relative z-10">
        {/* 2. Hero Section + Interactive Live Simulator */}
        <section className="pt-16 pb-20 sm:pt-24 sm:pb-28">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center space-y-10">
            <div className="max-w-4xl mx-auto space-y-6">
              <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-[#0F0F12]/90 px-3.5 py-1.5 text-xs font-medium text-zinc-200 shadow-sm">
                <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                <span>AI-Native Observability &middot; Powered by Isolation Forest &amp; NVIDIA NIM</span>
              </div>

              <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-white leading-[1.08]">
                Catch silent slowdowns before they become outages.
              </h1>

              <p className="max-w-2xl mx-auto text-base sm:text-lg text-zinc-400 leading-relaxed">
                Pulsewatch monitors your servers and APIs in real time, flags hidden latency anomalies with machine learning, and delivers instant NVIDIA NIM root-cause diagnoses straight to Discord, Slack, and Telegram.
              </p>

              <div className="flex flex-wrap items-center justify-center gap-3.5 pt-2">
                <AppLink
                  to="/dashboard"
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-white px-6 text-sm font-semibold text-black shadow-[0_0_30px_-5px_rgba(255,255,255,0.35)] transition-all hover:bg-zinc-200"
                >
                  <span>Start Monitoring Free</span>
                  <ArrowRight className="h-4 w-4" />
                </AppLink>
                <a
                  href="#ai-engine"
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-lg border border-white/15 bg-[#0F0F12] px-6 text-sm font-medium text-zinc-200 transition-colors hover:border-white/30 hover:bg-zinc-900 hover:text-white"
                >
                  <span>See AI Engine in Action</span>
                </a>
              </div>
            </div>

            {/* Interactive Hero Product Mockup */}
            <HeroSimulator />
          </div>
        </section>

        {/* 3. Tech & Integration Strip */}
        <section className="border-y border-white/10 bg-[#09090B]/80 py-10">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-6">
            <p className="text-center font-mono text-xs uppercase tracking-[0.2em] text-zinc-500">
              Built for modern stacks &amp; instant alerting
            </p>
            <div className="flex flex-wrap items-center justify-center gap-3 sm:gap-4">
              {INTEGRATIONS.map((item) => {
                const Icon = item.icon;
                return (
                  <div
                    key={item.label}
                    className={cn(
                      'inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-medium transition-colors',
                      item.highlight
                        ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                        : 'border-white/10 bg-[#0F0F12] text-zinc-300 hover:border-white/20 hover:text-white'
                    )}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" />
                    <span>{item.label}</span>
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* 4. Flagship Section: The Pulsewatch AI Engine */}
        <AiEngineSection />

        {/* 5. Bento Grid: Core Observability Features */}
        <section id="features" className="py-20 sm:py-28 border-t border-white/10">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
            <div className="max-w-2xl space-y-3">
              <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] px-3 py-1 font-mono text-[11px] font-medium text-zinc-300">
                <Layers className="h-3.5 w-3.5 text-zinc-400" />
                <span>CORE OBSERVABILITY PLATFORM</span>
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                Production parity with zero alert fatigue.
              </h2>
              <p className="text-base text-zinc-400 leading-relaxed">
                Every primitive needed for reliable uptime monitoring, certificate hygiene, and precision alert routing—engineered for minimalist speed.
              </p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-6 gap-5">
              {/* Card 1: Zero-Spam 3-Strike Debouncing */}
              <div className="lg:col-span-2 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-6 hover:border-white/20 transition-colors">
                <div className="space-y-3">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <ShieldCheck className="h-4 w-4 text-emerald-400" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    Zero-Spam 3-Strike Debouncing
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    State-transition locks ensure transient single-ping network blips never wake you up at 3 AM.
                  </p>
                </div>

                <div className="space-y-2 rounded-xl border border-white/10 bg-black/50 p-3.5 font-mono text-[11px]">
                  <div className="flex items-center justify-between text-zinc-400">
                    <span>Strike 1 · Packet drop</span>
                    <span className="text-amber-400">Hold</span>
                  </div>
                  <div className="flex items-center justify-between text-zinc-400">
                    <span>Strike 2 · Verify retry</span>
                    <span className="text-amber-400">Hold</span>
                  </div>
                  <div className="flex items-center justify-between border-t border-white/10 pt-2 text-zinc-100 font-semibold">
                    <span>Strike 3 · Lock acquired</span>
                    <span className="text-rose-400">Dispatch UP→DOWN</span>
                  </div>
                </div>
              </div>

              {/* Card 2: Per-Monitor Multi-Channel Routing */}
              <div
                id="alerting"
                className="lg:col-span-4 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-5 hover:border-white/20 transition-colors"
              >
                <div className="space-y-2">
                  <div className="flex items-center gap-2.5">
                    <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                      <Bell className="h-4 w-4 text-zinc-200" />
                    </div>
                    <div>
                      <h3 className="text-lg font-semibold text-white">
                        Per-Monitor Multi-Channel Routing
                      </h3>
                      <p className="text-sm text-zinc-400">
                        Route production APIs to Slack or Discord and staging services to Telegram or Email—with NVIDIA NIM triage embedded.
                      </p>
                    </div>
                  </div>
                </div>

                <AlertPreviewTabs />
              </div>

              {/* Card 3: TLS/SSL Certificate Monitoring */}
              <div className="lg:col-span-3 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-5 hover:border-white/20 transition-colors">
                <div className="space-y-2.5">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <Lock className="h-4 w-4 text-emerald-400" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    TLS / SSL Certificate Monitoring
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    Automatic handshake expiry countdowns catch expiring certificates weeks before browsers block production users.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 font-mono text-xs">
                  <div className="flex items-center justify-between rounded-xl border border-emerald-500/25 bg-emerald-500/[0.05] px-3.5 py-2.5">
                    <span className="text-zinc-300 truncate">api.acme.io</span>
                    <span className="font-semibold text-emerald-400 shrink-0">75d valid</span>
                  </div>
                  <div className="flex items-center justify-between rounded-xl border border-amber-500/30 bg-amber-500/[0.06] px-3.5 py-2.5">
                    <span className="text-zinc-300 truncate">edge-eu.acme.io</span>
                    <span className="font-semibold text-amber-400 shrink-0">20d warn</span>
                  </div>
                </div>
              </div>

              {/* Card 4: High-Contrast Telemetry & Incident Logbook */}
              <div className="lg:col-span-3 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-5 hover:border-white/20 transition-colors">
                <div className="space-y-2.5">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <Terminal className="h-4 w-4 text-zinc-200" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    High-Contrast Telemetry &amp; Incident Logbook
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    Historical heartbeat strips, zoomable latency timelines, and permanent Active vs. Resolved incident audit logs.
                  </p>
                </div>

                <div className="rounded-xl border border-white/10 bg-black/50 p-3.5 space-y-2.5">
                  <div className="flex items-center gap-1 h-4">
                    {Array.from({ length: 24 }, (_, idx) => (
                      <span
                        key={idx}
                        className={cn(
                          'flex-1 h-full rounded-[2px]',
                          idx === 17 || idx === 18
                            ? 'bg-rose-500'
                            : idx === 15 || idx === 16
                            ? 'bg-amber-400'
                            : 'bg-emerald-500'
                        )}
                      />
                    ))}
                  </div>
                  <div className="flex items-center justify-between font-mono text-[11px] text-zinc-400">
                    <span>99.94% 30d availability</span>
                    <span className="text-emerald-400">Resolved in 4m</span>
                  </div>
                </div>
              </div>

              {/* Card 5: Live DNS & Endpoint Validation */}
              <div className="lg:col-span-2 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-5 hover:border-white/20 transition-colors">
                <div className="space-y-2.5">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <Globe className="h-4 w-4 text-zinc-200" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    Live DNS &amp; Endpoint Validation
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    Validates public DNS resolution and pins target IPs against SSRF before bad targets pollute your fleet.
                  </p>
                </div>
                <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2 font-mono text-[11px] text-zinc-400">
                  <span className="text-emerald-400">PASS</span> Public IPv4 pinned · Private CIDR blocked
                </div>
              </div>

              {/* Card 6: Lightweight & Built for Speed */}
              <div className="lg:col-span-4 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-5 hover:border-white/20 transition-colors">
                <div className="space-y-2.5">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <Zap className="h-4 w-4 text-emerald-400" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    Lightweight &amp; Built for Speed
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    Powered by asynchronous FastAPI <code className="font-mono text-zinc-200">httpx</code> workers, non-blocking ML threads, WebSocket live updates, and indexed PostgreSQL telemetry storage.
                  </p>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 font-mono text-[11px]">
                  <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2">
                    <span className="block text-zinc-500">Runtime</span>
                    <span className="text-zinc-200">FastAPI Async</span>
                  </div>
                  <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2">
                    <span className="block text-zinc-500">ML Inference</span>
                    <span className="text-zinc-200">asyncio.to_thread</span>
                  </div>
                  <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2">
                    <span className="block text-zinc-500">Storage</span>
                    <span className="text-zinc-200">PostgreSQL</span>
                  </div>
                  <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2">
                    <span className="block text-zinc-500">Live UI</span>
                    <span className="text-zinc-200">WebSockets</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 6. How It Works (3-Step Pipeline) */}
        <section className="py-20 sm:py-24 border-t border-white/10 bg-[#08080A]">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
            <div className="max-w-2xl space-y-3">
              <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] px-3 py-1 font-mono text-[11px] font-medium text-zinc-300">
                <Workflow className="h-3.5 w-3.5 text-zinc-400" />
                <span>3-STEP TELEMETRY PIPELINE</span>
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                From raw probe to root-cause alert in seconds.
              </h2>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 relative">
              {PIPELINE_STEPS.map((item) => (
                <div
                  key={item.step}
                  className="rounded-2xl border border-white/10 bg-[#0F0F12] p-6 space-y-4 flex flex-col justify-between"
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-xs font-bold text-emerald-400 border border-emerald-500/30 bg-emerald-500/10 rounded-md px-2 py-0.5">
                        STEP {item.step}
                      </span>
                      <Radio className="h-4 w-4 text-zinc-600" />
                    </div>
                    <h3 className="text-lg font-semibold text-white">{item.title}</h3>
                    <p className="text-sm text-zinc-400 leading-relaxed">{item.description}</p>
                  </div>
                  <div className="pt-3 border-t border-white/10 font-mono text-[11px] text-zinc-500">
                    {item.meta}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 7. AI & GPU Engineering Roadmap */}
        <section id="roadmap" className="py-20 sm:py-28 border-t border-white/10">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
            <div className="max-w-3xl space-y-3">
              <div className="inline-flex items-center gap-2 rounded-full border border-cyan-500/25 bg-cyan-500/10 px-3 py-1 font-mono text-[11px] font-medium text-cyan-300">
                <Database className="h-3.5 w-3.5" />
                <span>AI &amp; GPU ENGINEERING ROADMAP</span>
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                Built on production ML today. Architected for GPU scale.
              </h2>
              <p className="text-base text-zinc-400 leading-relaxed">
                A transparent engineering roadmap separating shipped capabilities from our next wave of distributed clustering and NVIDIA RAPIDS acceleration.
              </p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {ROADMAP_PHASES.map((phase) => (
                <div
                  key={phase.badge}
                  className="rounded-2xl border border-white/10 bg-[#0F0F12] p-6 sm:p-7 flex flex-col justify-between space-y-6"
                >
                  <div className="space-y-4">
                    <div className="flex items-center justify-between">
                      <span
                        className={cn(
                          'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-semibold',
                          phase.badgeClass
                        )}
                      >
                        <span className={cn('h-1.5 w-1.5 rounded-full', phase.dotClass)} />
                        {phase.badge}
                      </span>
                    </div>
                    <h3 className="text-xl font-semibold text-white">{phase.title}</h3>
                    <p className="text-sm text-zinc-400 leading-relaxed">{phase.description}</p>
                  </div>

                  <ul className="space-y-2.5 pt-4 border-t border-white/10 text-xs text-zinc-300">
                    {phase.bullets.map((bullet) => (
                      <li key={bullet} className="flex items-start gap-2">
                        <Check className="h-3.5 w-3.5 text-emerald-400 shrink-0 mt-0.5" />
                        <span>{bullet}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 8. Transparent Pricing Section */}
        <section id="pricing" className="py-20 sm:py-28 border-t border-white/10 bg-[#08080A]">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-6">
              <div className="max-w-2xl space-y-3">
                <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] px-3 py-1 font-mono text-[11px] font-medium text-zinc-300">
                  <Sparkles className="h-3.5 w-3.5 text-emerald-400" />
                  <span>TRANSPARENT PRICING</span>
                </div>
                <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                  Predictable plans with AI triage included.
                </h2>
                <p className="text-base text-zinc-400">
                  Start free on production infrastructure. Upgrade only when your fleet or check frequency scales.
                </p>
              </div>

              {/* Monthly / Annual Visual Toggle */}
              <div className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-[#0F0F12] p-1 self-start">
                <button
                  type="button"
                  onClick={() => setAnnualBilling(false)}
                  className={cn(
                    'rounded-lg px-3.5 py-1.5 text-xs font-medium transition-colors',
                    !annualBilling ? 'bg-white text-black font-semibold' : 'text-zinc-400 hover:text-white'
                  )}
                >
                  Monthly
                </button>
                <button
                  type="button"
                  onClick={() => setAnnualBilling(true)}
                  className={cn(
                    'inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-medium transition-colors',
                    annualBilling ? 'bg-white text-black font-semibold' : 'text-zinc-400 hover:text-white'
                  )}
                >
                  <span>Annual</span>
                  <span
                    className={cn(
                      'rounded px-1.5 py-0.5 font-mono text-[10px]',
                      annualBilling
                        ? 'bg-emerald-500/15 text-emerald-700'
                        : 'bg-emerald-500/15 text-emerald-400'
                    )}
                  >
                    -20%
                  </span>
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-stretch">
              {PRICING_TIERS.map((tier) => {
                const displayPrice = annualBilling ? tier.annualPrice : tier.monthlyPrice;
                return (
                  <div
                    key={tier.name}
                    className={cn(
                      'rounded-2xl border p-6 sm:p-8 flex flex-col justify-between space-y-8 transition-colors',
                      tier.featured
                        ? 'border-white/30 bg-gradient-to-b from-zinc-900/90 to-[#0F0F12] shadow-[0_20px_60px_-25px_rgba(16,185,129,0.25)]'
                        : 'border-white/10 bg-[#0F0F12]'
                    )}
                  >
                    <div className="space-y-5">
                      <div className="flex items-center justify-between">
                        <h3 className="text-lg font-semibold text-white">{tier.name}</h3>
                        {tier.featured && (
                          <span className="rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-emerald-300">
                            MOST POPULAR
                          </span>
                        )}
                      </div>

                      <div className="flex items-baseline gap-2">
                        <span className="font-mono text-4xl font-bold tracking-tight text-white">
                          {displayPrice}
                        </span>
                        <span className="text-xs font-mono text-zinc-400">{tier.periodLabel}</span>
                      </div>

                      <p className="text-sm text-zinc-400 leading-relaxed">{tier.tagline}</p>

                      <ul className="space-y-3 pt-4 border-t border-white/10 text-sm text-zinc-300">
                        {tier.features.map((feat) => (
                          <li key={feat} className="flex items-start gap-2.5">
                            <Check className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                            <span>{feat}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    {tier.ctaTo ? (
                      <AppLink
                        to={tier.ctaTo}
                        className={cn(
                          'inline-flex h-10 w-full items-center justify-center gap-2 rounded-lg text-sm font-semibold transition-all',
                          tier.featured
                            ? 'bg-white text-black hover:bg-zinc-200'
                            : 'border border-white/15 bg-white/[0.04] text-white hover:bg-white/[0.09]'
                        )}
                      >
                        <span>{tier.ctaLabel}</span>
                        <ArrowRight className="h-4 w-4" />
                      </AppLink>
                    ) : (
                      <a
                        href={`mailto:${CONTACT_EMAIL}?subject=Pulsewatch%20Enterprise%20Inquiry`}
                        className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-lg border border-white/15 bg-white/[0.04] text-sm font-semibold text-white transition-all hover:bg-white/[0.09]"
                      >
                        <span>{tier.ctaLabel}</span>
                        <ArrowRight className="h-4 w-4" />
                      </a>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* 9. Technical FAQ Accordion */}
        <section id="faq" className="py-20 sm:py-28 border-t border-white/10">
          <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 space-y-10">
            <div className="space-y-3 text-center">
              <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] px-3 py-1 font-mono text-[11px] font-medium text-zinc-300">
                <span>TECHNICAL FAQ</span>
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                How Pulsewatch works under the hood
              </h2>
            </div>

            <div className="rounded-2xl border border-white/10 bg-[#0F0F12] px-6 sm:px-8">
              <Accordion type="single" collapsible defaultValue="faq-1">
                {FAQ_ITEMS.map((item) => (
                  <AccordionItem key={item.value} value={item.value}>
                    <AccordionTrigger>{item.question}</AccordionTrigger>
                    <AccordionContent>{item.answer}</AccordionContent>
                  </AccordionItem>
                ))}
              </Accordion>
            </div>
          </div>
        </section>

        {/* 10. Final CTA Banner */}
        <section className="py-20 sm:py-24 border-t border-white/10">
          <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="relative overflow-hidden rounded-3xl border border-white/15 bg-gradient-to-b from-[#121216] to-[#09090B] px-6 py-14 sm:px-12 sm:py-16 text-center space-y-6 shadow-2xl">
              <div
                aria-hidden="true"
                className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 h-56 w-96 rounded-full bg-emerald-500/10 blur-[90px]"
              />
              <h2 className="relative text-3xl sm:text-5xl font-bold tracking-tight text-white max-w-2xl mx-auto leading-tight">
                Stop finding out your site is down from your users.
              </h2>
              <p className="relative text-sm sm:text-base text-zinc-400 max-w-xl mx-auto">
                Deploy endpoint checks, ML anomaly scoring, and NVIDIA NIM outage triage in under two minutes.
              </p>
              <div className="relative flex flex-wrap items-center justify-center gap-3 pt-2">
                <AppLink
                  to="/dashboard"
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-white px-7 text-sm font-semibold text-black shadow-lg transition-all hover:bg-zinc-200"
                >
                  <span>Launch Pulsewatch</span>
                  <ArrowRight className="h-4 w-4" />
                </AppLink>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="relative z-10 border-t border-white/10 bg-[#050505] py-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-8">
          <div className="space-y-3 max-w-sm">
            <div className="flex items-center gap-2.5">
              <div className="h-7 w-7 rounded-md border border-white/15 bg-zinc-900 flex items-center justify-center">
                <Activity className="h-3.5 w-3.5 text-emerald-400" />
              </div>
              <span className="font-mono font-bold tracking-wider text-sm text-white">
                PULSEWATCH
              </span>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed">
              AI-native infrastructure observability combining per-monitor Isolation Forest anomaly detection with NVIDIA NIM automated incident triage.
            </p>
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/25 bg-emerald-500/[0.06] px-3 py-1 font-mono text-[11px] text-emerald-300">
              <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
              <span>All Systems Operational</span>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center gap-6 sm:gap-10 text-xs text-zinc-400">
            <nav className="flex flex-wrap items-center gap-5">
              {NAV_LINKS.map((link) => (
                <a key={link.href} href={link.href} className="hover:text-white transition-colors">
                  {link.label}
                </a>
              ))}
              <AppLink to="/login" className="hover:text-white transition-colors">
                Sign In
              </AppLink>
            </nav>

            <div className="flex flex-col sm:items-end gap-1 font-mono text-[11px]">
              <a
                href={`mailto:${CONTACT_EMAIL}`}
                className="text-zinc-300 hover:text-white transition-colors"
              >
                {CONTACT_EMAIL}
              </a>
              <span className="text-zinc-500">&copy; 2026 Pulsewatch</span>
            </div>
          </div>
        </div>
      </footer>
    </div>
  );
}
