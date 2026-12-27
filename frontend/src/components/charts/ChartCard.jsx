import { useRef, useState } from 'react';
import { Download } from 'lucide-react';
import { EmptyState } from '../common/EmptyState';
import { exportChartContainerToPng } from '../../utils/chartExport';

export function ChartCard({
  title,
  subtitle,
  actions,
  exportFilename,
  loading = false,
  isEmpty = false,
  heightClass = 'h-72',
  children,
}) {
  const chartWrapRef = useRef(null);
  const [exporting, setExporting] = useState(false);

  const handleExportPng = async () => {
    if (!chartWrapRef.current || exporting) return;
    setExporting(true);
    try {
      await exportChartContainerToPng(chartWrapRef.current, exportFilename || title);
    } finally {
      setExporting(false);
    }
  };

  const canExport = Boolean(exportFilename) && !loading && !isEmpty;

  return (
    <section className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
          {subtitle && (
            <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>
          )}
        </div>
        {(actions || canExport) && (
          <div className="flex flex-wrap items-center gap-2">
            {actions}
            {canExport && (
              <button
                type="button"
                onClick={handleExportPng}
                disabled={exporting}
                title="Download chart as PNG"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
              >
                <Download className="h-3.5 w-3.5 text-slate-500" />
                {exporting ? 'Exporting...' : 'PNG'}
              </button>
            )}
          </div>
        )}
      </div>

      {loading ? (
        <div
          className={`${heightClass} w-full animate-pulse rounded-lg bg-slate-100`}
        />
      ) : isEmpty ? (
        <EmptyState />
      ) : (
        <div ref={chartWrapRef} className={`${heightClass} w-full min-w-0`}>
          {children}
        </div>
      )}
    </section>
  );
}
