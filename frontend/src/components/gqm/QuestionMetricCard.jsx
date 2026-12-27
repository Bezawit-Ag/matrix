import { useRef, useState } from 'react';
import {
  ArrowDownRight,
  ArrowUpRight,
  ChevronDown,
  ChevronUp,
  Download,
  Minus,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Badge } from '../common/Badge';
import { exportChartContainerToPng } from '../../utils/chartExport';

const STATUS_META = {
  measured: { label: 'measured', variant: 'success' },
  proxy: { label: 'proxy', variant: 'warning' },
  not_available: { label: 'not available', variant: 'neutral' },
};

function formatMetricValue(val) {
  if (val === null || val === undefined) return null;
  if (typeof val === 'number') {
    if (Math.abs(val) >= 10000) return Math.round(val).toLocaleString();
    if (Math.abs(val) >= 100) return Number(val.toFixed(2)).toLocaleString();
    return Number(val.toFixed(3)).toLocaleString();
  }
  return String(val);
}

/**
 * Compact GQM Question & Metric comparison card comparing v1.14.0 vs v1.15.2.
 * Displays side-by-side values, percent change with arrow, mini chart, PNG export,
 * and click-to-expand provenance (method, tool, assumption, and reason if null).
 */
export function QuestionMetricCard({ question, versions = ['v1.14.0', 'v1.15.2'] }) {
  const [expanded, setExpanded] = useState(false);
  const [exporting, setExporting] = useState(false);
  const miniChartRef = useRef(null);

  const metric = question.metrics?.[0];
  if (!metric) return null;

  const baseVer = versions[0] || 'v1.14.0';
  const targetVer = versions[versions.length - 1] || 'v1.15.2';
  const baseVal = metric.values?.[baseVer];
  const targetVal = metric.values?.[targetVer];

  const statusInfo = STATUS_META[metric.status] || STATUS_META.not_available;
  const pct = metric.percent_change;
  const isAvailable = baseVal !== null && baseVal !== undefined && targetVal !== null && targetVal !== undefined;

  const reasonText =
    (metric.reasons && (metric.reasons[targetVer] || metric.reasons[baseVer])) ||
    null;

  const chartData = [
    { version: baseVer, value: typeof baseVal === 'number' ? baseVal : null, fill: '#64748b' },
    { version: targetVer, value: typeof targetVal === 'number' ? targetVal : null, fill: '#4f46e5' },
  ].filter((d) => d.value !== null);

  const handleExportChart = async (e) => {
    e.stopPropagation();
    if (!miniChartRef.current || exporting || chartData.length === 0) return;
    setExporting(true);
    try {
      await exportChartContainerToPng(
        miniChartRef.current,
        `${question.question_id}_${metric.metric}`
      );
    } finally {
      setExporting(false);
    }
  };

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => setExpanded((prev) => !prev)}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          setExpanded((prev) => !prev);
        }
      }}
      className="group flex cursor-pointer flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 text-left shadow-xs transition-all hover:border-indigo-300 hover:shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500/40"
    >
      <div>
        {/* Header: Question ID + Status Badge + Expand Chevron */}
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-700">
              {question.question_id}
            </span>
            <Badge variant={statusInfo.variant}>{statusInfo.label}</Badge>
          </div>
          <span className="text-slate-400 group-hover:text-indigo-600">
            {expanded ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </span>
        </div>

        {/* Question text & Metric name */}
        <p className="mt-2.5 text-xs font-medium leading-snug text-slate-500">
          {question.question}
        </p>
        <div className="mt-1 flex items-baseline justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">{metric.metric}</h3>
          {metric.unit && (
            <span className="shrink-0 text-[11px] font-medium text-slate-400">
              {metric.unit}
            </span>
          )}
        </div>

        {/* Side-by-side comparison + Percent Change */}
        <div className="mt-4 grid grid-cols-3 gap-2 rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200/70">
          <div>
            <span className="block text-[11px] font-medium text-slate-500">
              {baseVer}
            </span>
            {baseVal !== null && baseVal !== undefined ? (
              <span className="mt-0.5 block text-sm font-bold text-slate-800 tabular-nums">
                {formatMetricValue(baseVal)}
              </span>
            ) : (
              <span className="mt-0.5 block text-xs font-medium text-slate-400 italic">
                not available
              </span>
            )}
          </div>

          <div>
            <span className="block text-[11px] font-medium text-slate-500">
              {targetVer}
            </span>
            {targetVal !== null && targetVal !== undefined ? (
              <span className="mt-0.5 block text-sm font-bold text-indigo-700 tabular-nums">
                {formatMetricValue(targetVal)}
              </span>
            ) : (
              <span className="mt-0.5 block text-xs font-medium text-slate-400 italic">
                not available
              </span>
            )}
          </div>

          <div className="flex flex-col items-end justify-center">
            <span className="block text-[11px] font-medium text-slate-500">
              Change
            </span>
            {pct !== null && pct !== undefined ? (
              <span
                className={`mt-0.5 inline-flex items-center gap-0.5 text-xs font-bold tabular-nums ${
                  pct > 0
                    ? 'text-indigo-600'
                    : pct < 0
                    ? 'text-emerald-600'
                    : 'text-slate-600'
                }`}
              >
                {pct > 0 ? (
                  <ArrowUpRight className="h-3.5 w-3.5" />
                ) : pct < 0 ? (
                  <ArrowDownRight className="h-3.5 w-3.5" />
                ) : (
                  <Minus className="h-3.5 w-3.5" />
                )}
                {pct > 0 ? `+${pct}%` : `${pct}%`}
              </span>
            ) : (
              <span className="mt-0.5 text-xs text-slate-400">—</span>
            )}
          </div>
        </div>

        {/* Mini Chart or Not Available Reason */}
        {isAvailable && chartData.length > 0 ? (
          <div className="mt-3">
            <div className="mb-1 flex items-center justify-between">
              <span className="text-[10px] font-medium uppercase tracking-wider text-slate-400">
                Version Comparison
              </span>
              <button
                type="button"
                onClick={handleExportChart}
                disabled={exporting}
                className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] font-medium text-slate-600 hover:bg-slate-50"
              >
                <Download className="h-2.5 w-2.5" />
                {exporting ? '...' : 'PNG'}
              </button>
            </div>
            <div ref={miniChartRef} className="h-20 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={chartData}
                  layout="vertical"
                  margin={{ top: 2, right: 10, left: 4, bottom: 2 }}
                >
                  <XAxis type="number" hide />
                  <YAxis
                    type="category"
                    dataKey="version"
                    width={54}
                    tick={{ fontSize: 11, fill: '#475569' }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    formatter={(val) => [`${val} ${metric.unit || ''}`, metric.metric]}
                    contentStyle={{
                      fontSize: '11px',
                      borderRadius: '8px',
                      borderColor: '#e2e8f0',
                    }}
                  />
                  <Bar dataKey="value" radius={[0, 4, 4, 0]} barSize={14}>
                    {chartData.map((entry) => (
                      <Cell key={entry.version} fill={entry.fill} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        ) : (
          <div className="mt-3 rounded-lg border border-dashed border-slate-200 bg-slate-50/70 p-2.5">
            <p className="text-[11px] font-semibold text-slate-600">
              Status: not available
            </p>
            <p className="mt-0.5 text-[11px] leading-relaxed text-slate-500">
              {reasonText || 'Required tool output or baseline is unavailable for these tags.'}
            </p>
          </div>
        )}
      </div>

      {/* Expandable Provenance Panel */}
      {expanded && (
        <div
          onClick={(e) => e.stopPropagation()}
          className="mt-4 space-y-2 border-t border-slate-200 pt-3 text-xs text-slate-600"
        >
          <div>
            <span className="font-semibold text-slate-800">Tool: </span>
            <span>
              {metric.tools?.[targetVer] || metric.tools?.[baseVer] || 'N/A'}
            </span>
          </div>
          <div>
            <span className="font-semibold text-slate-800">Method: </span>
            <span>
              {metric.methods?.[targetVer] || metric.methods?.[baseVer] || 'N/A'}
            </span>
          </div>
          {(metric.assumptions?.[targetVer] || metric.assumptions?.[baseVer]) && (
            <div>
              <span className="font-semibold text-slate-800">Assumption: </span>
              <span>
                {metric.assumptions?.[targetVer] || metric.assumptions?.[baseVer]}
              </span>
            </div>
          )}
          {(metric.notes?.[baseVer] || metric.notes?.[targetVer]) && (
            <div className="rounded bg-slate-50 p-2 font-mono text-[11px] text-slate-600">
              {baseVer}: {metric.notes?.[baseVer] || '—'}
              <br />
              {targetVer}: {metric.notes?.[targetVer] || '—'}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
