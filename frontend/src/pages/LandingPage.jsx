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
  { label: 'AI Tools', href: '#ai-engine' },
  { label: 'Alerts', href: '#alerting' },
  { label: 'Roadmap', href: '#roadmap' },
  { label: 'Pricing', href: '#pricing' },
];

const INTEGRATIONS = [
  { label: 'Websites (HTTP/S)', icon: Globe },
  { label: 'SSL Certificates', icon: Lock },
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
    title: 'Add Your Sites',
    description:
      'Enter any website URL, server port, or scheduled task link and pick where you want alerts sent.',
    meta: 'Takes 30 seconds',
  },
  {
    step: '02',
    title: 'Watch & Double-Check',
    description:
      'Pulsewatch tracks response time and SSL expiry, spots unusual slowdowns early, and double-checks failures 3 times before paging you.',
    meta: '3 checks before alerting',
  },
  {
    step: '03',
    title: 'Explain & Alert',
    description:
      'When a site goes down, NVIDIA NIM writes a quick plain-English summary and sends it straight to Discord, Slack, Telegram, or Email.',
    meta: 'Instant alerts · Clear next step',
  },
];

const ROADMAP_PHASES = [
  {
    badge: 'Live Today',
    badgeClass: 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300',
    dotClass: 'bg-emerald-400',
    title: 'AI Slowdown Alerts & Outage Summaries',
    description:
      'Every monitor learns its normal speed with Isolation Forest AI and gets an automatic NVIDIA NIM summary whenever it goes down.',
    bullets: [
      'Early slowdown warnings before crashes',
      '3 checks before alerting to stop false alarms',
      'AI summaries sent to Discord, Slack, Telegram & Email',
    ],
  },
  {
    badge: 'Coming Soon',
    badgeClass: 'border-amber-500/35 bg-amber-500/10 text-amber-300',
    dotClass: 'bg-amber-400',
    title: 'Smart Outage Grouping',
    description:
      'Automatically group related outages together (using DBSCAN clustering) so one shared provider issue sends one clear alert instead of ten.',
    bullets: [
      'Detects when multiple monitors drop together',
      'One clean incident report instead of alert floods',
      'Multi-region confirmation checks',
    ],
  },
  {
    badge: 'Scaling Up',
    badgeClass: 'border-cyan-500/35 bg-cyan-500/10 text-cyan-300',
    dotClass: 'bg-cyan-400',
    title: 'GPU-Powered Speed & Forecasting',
    description:
      'Use NVIDIA RAPIDS (cuML) on GPUs to analyze millions of speed checks in seconds and score 24-hour outage risk before trouble starts.',
    bullets: [
      'GPU-accelerated trend analysis with NVIDIA RAPIDS',
      '24-hour stability & risk predictions',
      'Instant charts across massive monitor fleets',
    ],
  },
];

const PRICING_TIERS = [
  {
    name: 'Free',
    tagline: 'Great for personal sites, side projects, and early apps.',
    monthlyPrice: '$0',
    annualPrice: '$0',
    periodLabel: 'forever',
    ctaLabel: 'Start Free',
    ctaTo: '/login',
    featured: false,
    features: [
      'Up to 10 website, server & SSL monitors',
      '60-second checks around the clock',
      'Early slowdown alerts (Isolation Forest)',
      'AI outage summaries (NVIDIA NIM)',
      'Discord, Slack, Telegram & Webhook alerts',
    ],
  },
  {
    name: 'Pro',
    tagline: 'Built for growing teams running customer-facing apps.',
    monthlyPrice: '$29',
    annualPrice: '$23',
    periodLabel: '/ month',
    ctaLabel: 'Open Workspace',
    ctaTo: '/dashboard',
    featured: true,
    features: [
      'Up to 100 monitors',
      'Faster 30-second checks',
      'Priority AI model updates',
      'AI outage summaries with fleet context',
      'Per-monitor alert channels + Email & 2FA',
    ],
  },
  {
    name: 'Enterprise',
    tagline: 'For larger teams needing custom limits and dedicated support.',
    monthlyPrice: 'Custom',
    annualPrice: 'Custom',
    periodLabel: 'custom plan',
    ctaLabel: 'Talk to Us',
    ctaTo: null,
    featured: false,
    features: [
      'Unlimited monitors & 10-second checks',
      'Dedicated NVIDIA NIM capacity',
      'Long-term speed & uptime history exports',
      'Multi-region checks & custom webhooks',
      'Hands-on setup & priority support',
    ],
  },
];

const FAQ_ITEMS = [
  {
    value: 'faq-1',
    question: 'How do early slowdown alerts work without spamming me?',
    answer:
      'Pulsewatch watches at least 30 normal checks first to learn how fast your site usually responds at different times of day. Using Isolation Forest AI, it only warns you if your site slows down noticeably 3 times in a row—and pauses repeat warnings for 30 minutes.',
  },
  {
    value: 'faq-2',
    question: 'What does NVIDIA NIM actually do when my site goes down?',
    answer:
      'Once 3 failed checks confirm your site is down, Pulsewatch hands NVIDIA NIM the error message, the last 10 speed readings, and any other monitors that went down at the same time. NVIDIA NIM turns that into a short, plain-English summary explaining what likely broke and what to check first.',
  },
  {
    value: 'faq-3',
    question: 'What if the AI service is slow or unreachable—will my alert be delayed?',
    answer:
      'No. Pulsewatch waits at most 8 seconds for the AI summary. If the AI service times out or is unavailable, we still send your regular outage alert right away so you never miss a real emergency.',
  },
  {
    value: 'faq-4',
    question: 'How does Pulsewatch stop false alarms from tiny network hiccups?',
    answer:
      'Brief internet blips happen all the time. Pulsewatch waits for 3 failed checks in a row before marking a monitor as Down and sending alerts, so a single dropped check will never wake you up.',
  },
  {
    value: 'faq-5',
    question: 'Where can Pulsewatch send alerts?',
    answer:
      'You can send alerts to Discord, Slack, Telegram, Email, or any custom webhook URL. Each alert channel can watch All Monitors or just one specific website or server.',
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
                Pulsewatch
              </span>
              <span
                title="Monitoring Online"
                className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse"
              />
            </div>
          </a>

          <nav
            aria-label="Main navigation"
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
              <span>{isAuthenticated ? 'Open Monitors' : 'Start Free'}</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </AppLink>
          </div>

          <button
            type="button"
            aria-label={mobileMenuOpen ? 'Close menu' : 'Open menu'}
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
                <span>{isAuthenticated ? 'Open Monitors' : 'Start Free'}</span>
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
                <span>Smart Website &amp; Server Monitoring &middot; Powered by Isolation Forest &amp; NVIDIA NIM</span>
              </div>

              <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-white leading-[1.08]">
                Catch silent slowdowns before your site goes down.
              </h1>

              <p className="max-w-2xl mx-auto text-base sm:text-lg text-zinc-400 leading-relaxed">
                Pulsewatch checks your websites and servers 24/7, spots unusual slowdowns early with AI, and sends plain-English answers straight to Discord, Slack, Telegram, or Email.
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
                  <span>See How the AI Works</span>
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
              Works with the tools your team already uses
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

        {/* 4. Flagship Section: Built-In AI Tools */}
        <AiEngineSection />

        {/* 5. Bento Grid: Core Features */}
        <section id="features" className="py-20 sm:py-28 border-t border-white/10">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-12">
            <div className="max-w-2xl space-y-3">
              <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] px-3 py-1 font-mono text-[11px] font-medium text-zinc-300">
                <Layers className="h-3.5 w-3.5 text-zinc-400" />
                <span>EVERYTHING YOU NEED</span>
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                Reliable monitoring with zero noisy alerts.
              </h2>
              <p className="text-base text-zinc-400 leading-relaxed">
                Keep an eye on uptime, response times, and SSL certificates from one clean dashboard—with alerts only when something truly breaks.
              </p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-6 gap-5">
              {/* Card 1: Checks Before Alerting */}
              <div className="lg:col-span-2 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-6 hover:border-white/20 transition-colors">
                <div className="space-y-3">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <ShieldCheck className="h-4 w-4 text-emerald-400" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    3 Checks Before Alerting
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    Brief network hiccups never wake you up at 3 AM. Pulsewatch waits for 3 failed checks in a row before sending an alert.
                  </p>
                </div>

                <div className="space-y-2 rounded-xl border border-white/10 bg-black/50 p-3.5 font-mono text-[11px]">
                  <div className="flex items-center justify-between text-zinc-400">
                    <span>Check 1 · Missed reply</span>
                    <span className="text-amber-400">Wait</span>
                  </div>
                  <div className="flex items-center justify-between text-zinc-400">
                    <span>Check 2 · Still unreachable</span>
                    <span className="text-amber-400">Wait</span>
                  </div>
                  <div className="flex items-center justify-between border-t border-white/10 pt-2 text-zinc-100 font-semibold">
                    <span>Check 3 · Confirmed down</span>
                    <span className="text-rose-400">Send Alert</span>
                  </div>
                </div>
              </div>

              {/* Card 2: Alert Channels */}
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
                        Send Alerts Where Your Team Works
                      </h3>
                      <p className="text-sm text-zinc-400">
                        Send live site alerts to Slack or Discord and test site alerts to Telegram or Email—with an AI summary included.
                      </p>
                    </div>
                  </div>
                </div>

                <AlertPreviewTabs />
              </div>

              {/* Card 3: SSL Certificate Monitoring */}
              <div className="lg:col-span-3 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-5 hover:border-white/20 transition-colors">
                <div className="space-y-2.5">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <Lock className="h-4 w-4 text-emerald-400" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    SSL Certificate Expiry Checks
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    See how many days are left on every SSL certificate and catch expiring certificates before visitors see browser warnings.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 font-mono text-xs">
                  <div className="flex items-center justify-between rounded-xl border border-emerald-500/25 bg-emerald-500/[0.05] px-3.5 py-2.5">
                    <span className="text-zinc-300 truncate">api.acme.io</span>
                    <span className="font-semibold text-emerald-400 shrink-0">75d left</span>
                  </div>
                  <div className="flex items-center justify-between rounded-xl border border-amber-500/30 bg-amber-500/[0.06] px-3.5 py-2.5">
                    <span className="text-zinc-300 truncate">edge-eu.acme.io</span>
                    <span className="font-semibold text-amber-400 shrink-0">20d warning</span>
                  </div>
                </div>
              </div>

              {/* Card 4: Speed & Uptime History */}
              <div className="lg:col-span-3 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-5 hover:border-white/20 transition-colors">
                <div className="space-y-2.5">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <Terminal className="h-4 w-4 text-zinc-200" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    Speed &amp; Uptime History
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    Browse check-by-check uptime bars, response time graphs, and a full log of every past outage and when it recovered.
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
                    <span>99.94% 30-day uptime</span>
                    <span className="text-emerald-400">Fixed in 4m</span>
                  </div>
                </div>
              </div>

              {/* Card 5: Address Safety Checks */}
              <div className="lg:col-span-2 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-5 hover:border-white/20 transition-colors">
                <div className="space-y-2.5">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <Globe className="h-4 w-4 text-zinc-200" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    Built-In Address Checks
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    Catches typos and unsafe internal addresses automatically before a monitor is saved.
                  </p>
                </div>
                <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2 font-mono text-[11px] text-zinc-400">
                  <span className="text-emerald-400">PASS</span> Public address verified
                </div>
              </div>

              {/* Card 6: Fast & Lightweight */}
              <div className="lg:col-span-4 rounded-2xl border border-white/10 bg-[#0F0F12] p-6 flex flex-col justify-between space-y-5 hover:border-white/20 transition-colors">
                <div className="space-y-2.5">
                  <div className="h-9 w-9 rounded-lg border border-white/10 bg-white/[0.04] flex items-center justify-center">
                    <Zap className="h-4 w-4 text-emerald-400" />
                  </div>
                  <h3 className="text-lg font-semibold text-white">
                    Fast &amp; Built to Scale
                  </h3>
                  <p className="text-sm text-zinc-400 leading-relaxed">
                    Runs on a fast Python backend, live dashboard updates, and PostgreSQL storage so checks stay snappy even as you add more monitors.
                  </p>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 font-mono text-[11px]">
                  <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2">
                    <span className="block text-zinc-500">Backend</span>
                    <span className="text-zinc-200">FastAPI Async</span>
                  </div>
                  <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2">
                    <span className="block text-zinc-500">AI Scoring</span>
                    <span className="text-zinc-200">Non-blocking</span>
                  </div>
                  <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2">
                    <span className="block text-zinc-500">Database</span>
                    <span className="text-zinc-200">PostgreSQL</span>
                  </div>
                  <div className="rounded-lg border border-white/10 bg-black/50 px-3 py-2">
                    <span className="block text-zinc-500">Live Refresh</span>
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
                <span>HOW IT WORKS</span>
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                Up and running in three simple steps.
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
                <span>PRODUCT ROADMAP</span>
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                What&apos;s live today—and what we&apos;re building next.
              </h2>
              <p className="text-base text-zinc-400 leading-relaxed">
                A clear look at the AI tools live in Pulsewatch right now and our roadmap for faster GPU-powered monitoring.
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
                  <span>SIMPLE PRICING</span>
                </div>
                <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                  Simple plans with AI features included.
                </h2>
                <p className="text-base text-zinc-400">
                  Start for free. Only upgrade when you need more monitors or faster checks.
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
                  <span>Yearly</span>
                  <span
                    className={cn(
                      'rounded px-1.5 py-0.5 font-mono text-[10px]',
                      annualBilling
                        ? 'bg-emerald-500/15 text-emerald-700'
                        : 'bg-emerald-500/15 text-emerald-400'
                    )}
                  >
                    Save 20%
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
                        href={`mailto:${CONTACT_EMAIL}?subject=Pulsewatch%20Enterprise%20Plan`}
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
                <span>QUESTIONS &amp; ANSWERS</span>
              </div>
              <h2 className="text-3xl sm:text-4xl font-bold tracking-tight text-white">
                Common questions about Pulsewatch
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
                Add your first monitor in under two minutes and get clear AI alerts whenever something slows down or breaks.
              </p>
              <div className="relative flex flex-wrap items-center justify-center gap-3 pt-2">
                <AppLink
                  to="/dashboard"
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-white px-7 text-sm font-semibold text-black shadow-lg transition-all hover:bg-zinc-200"
                >
                  <span>Open Pulsewatch</span>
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
                Pulsewatch
              </span>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Simple website and server monitoring with early AI slowdown detection and plain-English outage summaries.
            </p>
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/25 bg-emerald-500/[0.06] px-3 py-1 font-mono text-[11px] text-emerald-300">
              <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
              <span>All Systems Online</span>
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
