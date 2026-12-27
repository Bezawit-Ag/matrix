import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, Boxes, Database, Info, RefreshCw } from 'lucide-react';
import { ChartCard } from '../components/charts/ChartCard';
import { MetricBarChart } from '../components/charts/MetricBarChart';
import { Badge } from '../components/common/Badge';
import { DataTable } from '../components/common/DataTable';
import { EmptyState } from '../components/common/EmptyState';
import { PageHeader } from '../components/common/PageHeader';
import { QuestionMetricCard } from '../components/gqm/QuestionMetricCard';
import { getGoalDetails } from '../services/gqmService';

const CK_METRICS = ['WMC', 'DIT', 'NOC', 'CBO', 'RFC', 'LCOM'];

export function OoDesignPage() {
  const [goalData, setGoalData] = useState(null);
  const [selectedMetric, setSelectedMetric] = useState('WMC');
  const [selectedVersion, setSelectedVersion] = useState('v1.15.2');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);

  const applyOoResult = useCallback((res) => {
    setGoalData(res);
    const verList = res?.project?.versions || Object.keys(res?.by_version || {});
    if (verList.length > 0) {
      setSelectedVersion((prev) =>
        verList.includes(prev) ? prev : verList[verList.length - 1]
      );
    }
  }, []);

  const loadOo = useCallback(() => {
    setLoading(true);
    setErrorMsg(null);
    getGoalDetails('G2')
      .then(applyOoResult)
      .catch((err) => {
        setErrorMsg(err.message || 'Failed to load Goal G2 OO metrics.');
      })
      .finally(() => {
        setLoading(false);
      });
  }, [applyOoResult]);

  useEffect(() => {
    let cancelled = false;
    getGoalDetails('G2')
      .then((res) => {
        if (!cancelled) {
          setErrorMsg(null);
          applyOoResult(res);
        }
      })
      .catch((err) => {
        if (!cancelled) setErrorMsg(err.message || 'Failed to load Goal G2 OO metrics.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [applyOoResult]);

  const versions = useMemo(
    () => goalData?.project?.versions || Object.keys(goalData?.by_version || {}),
    [goalData]
  );

  const ooByVersion = useMemo(() => {
    const out = {};
    for (const ver of versions) {
      out[ver] = goalData?.by_version?.[ver]?.details?.['g2_oo.json'] || null;
    }
    return out;
  }, [goalData, versions]);

  // Distribution summary chart data per version (mean, median, p90, max) when numeric values exist.
  const versionDistributions = useMemo(() => {
    const out = {};
    for (const ver of versions) {
      const stats = ooByVersion[ver]?.statistics || {};
      const rows = CK_METRICS.map((key) => {
        const s = stats[key] || {};
        return {
          metric: key,
          mean: typeof s.mean === 'number' ? s.mean : null,
          median: typeof s.median === 'number' ? s.median : null,
          p90: typeof s.p90 === 'number' ? s.p90 : null,
          max: typeof s.max === 'number' ? s.max : null,
        };
      }).filter((r) => r.mean !== null || r.median !== null || r.p90 !== null || r.max !== null);
      out[ver] = rows;
    }
    return out;
  }, [ooByVersion, versions]);

  const activeVersionOo = ooByVersion[selectedVersion];
  const activeStats = useMemo(
    () => activeVersionOo?.statistics?.[selectedMetric] || {},
    [activeVersionOo, selectedMetric]
  );
  const worst10Rows = useMemo(
    () =>
      (activeStats.worst_10 || []).map((item, idx) => ({
        id: `${selectedVersion}-${selectedMetric}-${idx}`,
        rank: idx + 1,
        class_name: item.class_name || item.class || item.name || '—',
        value: item.value ?? 'not available',
      })),
    [activeStats, selectedMetric, selectedVersion]
  );

  const firstReason = useMemo(() => {
    const metrics = goalData?.by_version?.[selectedVersion]?.metrics || [];
    const matching = metrics.find(
      (m) => m.metric === selectedMetric && m.reason
    );
    return (
      matching?.reason ||
      metrics.find((m) => m.reason)?.reason ||
      null
    );
  }, [goalData, selectedMetric, selectedVersion]);

  const columns = [
    { key: 'rank', header: '#', align: 'right', sortable: true },
    {
      key: 'class_name',
      header: 'Class Name',
      sortable: true,
      render: (row) => (
        <span className="font-mono text-xs font-semibold text-slate-900">
          {row.class_name}
        </span>
      ),
    },
    {
      key: 'value',
      header: `${selectedMetric} (${selectedVersion})`,
      align: 'right',
      sortable: true,
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Object-Oriented Design Metrics (G2 — CK Suite)"
        description="WMC, DIT, NOC, CBO, RFC, and LCOM distribution per version and Top 10 worst classes from CKJM-extended."
        badge={<Badge variant="indigo">Goal G2 • Q2.1–Q2.6</Badge>}
        actions={
          <>
            <button
              type="button"
              onClick={loadOo}
              disabled={loading}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
            <Link
              to="/raw"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <Database className="h-4 w-4 text-slate-500" />
              Raw CKJM Logs
            </Link>
          </>
        }
      />

      {errorMsg && (
        <div className="flex items-center justify-between rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-rose-600" />
            <span>{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={loadOo}
            className="rounded-lg border border-rose-300 bg-white px-3 py-1 text-xs font-medium text-rose-700"
          >
            Retry
          </button>
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              className="h-52 animate-pulse rounded-xl border border-slate-200 bg-white p-5"
            />
          ))}
        </div>
      ) : goalData ? (
        <>
          {firstReason && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/80 p-4 text-xs text-amber-900">
              <div className="flex items-center gap-2 font-semibold">
                <Info className="h-4 w-4 text-amber-600" />
                Why OO Metrics Are Currently &ldquo;not available&rdquo; (Zero Fabricated Numbers)
              </div>
              <p className="mt-1.5 leading-relaxed text-amber-800">{firstReason}</p>
            </div>
          )}

          {/* Q2.1 - Q2.6 Cards */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {goalData.questions.map((question) => (
              <QuestionMetricCard
                key={question.question_id}
                question={question}
                versions={versions}
              />
            ))}
          </div>

          {/* Distribution Charts per Version */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {versions.map((ver) => {
              const distRows = versionDistributions[ver] || [];
              return (
                <ChartCard
                  key={ver}
                  title={`CK Metric Distribution — ${ver}`}
                  subtitle="Mean, Median, 90th Percentile, and Max across compiled project classes"
                  exportFilename={`oo_distribution_${ver}`}
                  isEmpty={distRows.length === 0}
                  heightClass="h-72"
                >
                  <MetricBarChart
                    data={distRows}
                    xKey="metric"
                    bars={[
                      { dataKey: 'mean', name: 'Mean', color: '#4f46e5' },
                      { dataKey: 'median', name: 'Median', color: '#0ea5e9' },
                      { dataKey: 'p90', name: '90th Pct', color: '#10b981' },
                      { dataKey: 'max', name: 'Max', color: '#f59e0b' },
                    ]}
                  />
                </ChartCard>
              );
            })}
          </div>

          {/* Top 10 Worst Classes per Metric */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Top 10 Worst Classes per CK Metric
                </h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  Classes ranked highest for the selected metric and version tag
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="flex rounded-lg border border-slate-200 bg-slate-50 p-0.5">
                  {versions.map((ver) => (
                    <button
                      key={ver}
                      type="button"
                      onClick={() => setSelectedVersion(ver)}
                      className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                        selectedVersion === ver
                          ? 'bg-white text-indigo-700 shadow-2xs'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {ver}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="mb-4 flex flex-wrap gap-1.5">
              {CK_METRICS.map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setSelectedMetric(m)}
                  className={`rounded-lg px-3 py-1.5 font-mono text-xs font-semibold transition-colors ${
                    selectedMetric === m
                      ? 'bg-indigo-600 text-white'
                      : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>

            {/* Summary statistics row for selected metric/version */}
            <div className="mb-4 grid grid-cols-2 gap-3 rounded-lg bg-slate-50 p-3 text-xs sm:grid-cols-4">
              {['mean', 'median', 'p90', 'max'].map((statKey) => {
                const v = activeStats[statKey];
                return (
                  <div key={statKey}>
                    <span className="uppercase tracking-wider text-slate-500">
                      {statKey}
                    </span>
                    <span className="mt-0.5 block font-semibold text-slate-900">
                      {v !== null && v !== undefined ? v : 'not available'}
                    </span>
                  </div>
                );
              })}
            </div>

            {worst10Rows.length > 0 ? (
              <DataTable
                columns={columns}
                data={worst10Rows}
                searchable
                searchPlaceholder={`Filter ${selectedMetric} worst classes...`}
              />
            ) : (
              <EmptyState
                icon={Boxes}
                title={`${selectedMetric} worst-10 classes not available for ${selectedVersion}`}
                description={
                  firstReason ||
                  'Run Step 5 with JDK 17 and ckjm_ext.jar to populate compiled class distributions and Top-10 tables.'
                }
              />
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
