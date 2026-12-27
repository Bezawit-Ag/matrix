import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react';

const DELTA_STYLES = {
  positive: 'bg-emerald-50 text-emerald-700',
  negative: 'bg-rose-50 text-rose-700',
  neutral: 'bg-slate-100 text-slate-600',
};

export function KpiCard({
  label,
  value,
  delta,
  deltaType = 'neutral',
  subtitle,
  icon: Icon,
}) {
  const deltaClass = DELTA_STYLES[deltaType] || DELTA_STYLES.neutral;

  const DeltaIcon =
    deltaType === 'positive'
      ? ArrowUpRight
      : deltaType === 'negative'
      ? ArrowDownRight
      : Minus;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs transition-shadow hover:shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
            {label}
          </p>
          <p className="mt-2 text-2xl font-semibold tracking-tight text-slate-900 tabular-nums">
            {value}
          </p>
        </div>

        {Icon && (
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
            <Icon className="h-5 w-5" />
          </div>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        {delta ? (
          <span
            className={`inline-flex items-center gap-0.5 rounded-md px-2 py-0.5 text-xs font-medium tabular-nums ${deltaClass}`}
          >
            <DeltaIcon className="h-3.5 w-3.5" />
            {delta}
          </span>
        ) : (
          <span />
        )}
        {subtitle && (
          <span className="text-xs text-slate-500 truncate">{subtitle}</span>
        )}
      </div>
    </div>
  );
}
