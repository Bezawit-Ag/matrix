import { NavLink, useLocation } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Briefcase,
  Boxes,
  Database,
  FileBarChart2,
  FolderGit2,
  GitCompareArrows,
  LayoutDashboard,
  ShieldCheck,
  Wrench,
  X,
} from 'lucide-react';

const PRIMARY_NAV = [
  { to: '/', label: 'Overview & GQM', icon: LayoutDashboard, end: true },
  { to: '/oo', label: 'OO Design (G2)', icon: Boxes },
  { to: '/raw', label: 'Raw Outputs', icon: Database },
  { to: '/repositories', label: 'Repository & Tags', icon: FolderGit2 },
  { to: '/comparison', label: 'Version Comparison', icon: GitCompareArrows },
  { to: '/tools', label: 'Tools & Aggregator', icon: Wrench },
  { to: '/reports', label: 'Reports & Insights', icon: FileBarChart2 },
];

const METRIC_NAV = [
  { to: '/metrics/complexity', label: 'Size & Complexity', icon: Activity },
  { to: '/oo', label: 'OO Design (CK)', icon: Boxes },
  { to: '/metrics/quality', label: 'Quality & Testing', icon: ShieldCheck },
  { to: '/metrics/governance', label: 'Change, Effort & Cost', icon: Briefcase },
];

function NavItem({ to, label, icon: Icon, end = false, onNavigate }) {
  return (
    <NavLink
      to={to}
      end={end}
      onClick={onNavigate}
      className={({ isActive }) =>
        `group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
          isActive
            ? 'bg-indigo-600 text-white shadow-xs'
            : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
        }`
      }
    >
      <Icon className="h-4 w-4 shrink-0 opacity-90" />
      <span className="truncate">{label}</span>
    </NavLink>
  );
}

export function Sidebar({ isOpen, onClose }) {
  const location = useLocation();
  const isMetricsActive = location.pathname.startsWith('/metrics');

  const content = (
    <div className="flex h-full flex-col bg-slate-900 text-slate-100">
      <div className="flex h-16 items-center justify-between border-b border-slate-800 px-5">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm">
            <BarChart3 className="h-4 w-4" />
          </div>
          <div>
            <span className="block text-sm font-semibold tracking-tight text-white">
              SoftwareMetrics
            </span>
            <span className="block text-[11px] text-slate-400">
              FastAPI + GQM Analytics
            </span>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          aria-label="Close sidebar"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5">
        <div>
          <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Dashboard
          </p>
          <div className="space-y-1">
            {PRIMARY_NAV.slice(0, 3).map((item) => (
              <NavItem key={item.to} {...item} onNavigate={onClose} />
            ))}
          </div>
        </div>

        <div>
          <div className="mb-2 flex items-center justify-between px-3">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Metric Collectors
            </p>
            {isMetricsActive && (
              <span className="h-1.5 w-1.5 rounded-full bg-indigo-400" />
            )}
          </div>
          <div className="space-y-1">
            {METRIC_NAV.map((item) => (
              <NavItem key={item.to} {...item} onNavigate={onClose} />
            ))}
          </div>
        </div>

        <div>
          <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
            Workflow & Reports
          </p>
          <div className="space-y-1">
            {PRIMARY_NAV.slice(3).map((item) => (
              <NavItem key={item.to} {...item} onNavigate={onClose} />
            ))}
          </div>
        </div>
      </nav>

      <div className="border-t border-slate-800 p-4">
        <div className="rounded-lg bg-slate-800/70 p-3 ring-1 ring-slate-700/60">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-200">
              Backend Mode
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              Live FastAPI
            </span>
          </div>
          <p className="mt-1.5 text-[11px] leading-relaxed text-slate-400">
            Connected to <code className="text-slate-300">/api/v1</code>. No metrics are fabricated.
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:block lg:w-64">
        {content}
      </aside>

      {isOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/60 backdrop-blur-xs"
            onClick={onClose}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[80vw] flex-1">
            {content}
          </aside>
        </div>
      )}
    </>
  );
}
