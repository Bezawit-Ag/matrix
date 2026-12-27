import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Boxes,
  CheckCircle2,
  Database,
  FileBarChart2,
  GitCompareArrows,
  HelpCircle,
  RefreshCw,
  ShieldAlert,
  Target,
} from 'lucide-react';
import { ChartCard } from '../components/charts/ChartCard';
import { MetricBarChart } from '../components/charts/MetricBarChart';
import { Badge } from '../components/common/Badge';
import { KpiCard } from '../components/common/KpiCard';
import { PageHeader } from '../components/common/PageHeader';
import { QuestionMetricCard } from '../components/gqm/QuestionMetricCard';
import { getGoalDetails, getGqmSummary } from '../services/gqmService';

export function OverviewPage() {
  const [summary, setSummary] = useState(null);
  const [g1Details, setG1Details] = useState(null);
  const [activeGoalId, setActiveGoalId] = useState('ALL');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);

  const fetchSummaryAndG1 = useCallback(async () => {
    const [summaryRes, g1Res] = await Promise.all([
      getGqmSummary(),
      getGoalDetails('G1'),
    ]);
    return { summaryRes, g1Res };
  }, []);

  const loadData = useCallback(() => {
    setLoading(true);
    setErrorMsg(null);
    fetchSummaryAndG1()
      .then(({ summaryRes, g1Res }) => {
        setSummary(summaryRes);
        setG1Details(g1Res);
      })
      .catch((err) => {
        setErrorMsg(err.message || 'Failed to load GQM summary from backend.');
      })
      .finally(() => {
        setLoading(false);
      });
  }, [fetchSummaryAndG1]);

  useEffect(() => {
    let cancelled = false;
    fetchSummaryAndG1()
      .then(({ summaryRes, g1Res }) => {
        if (cancelled) return;
        setErrorMsg(null);
        setSummary(summaryRes);
        setG1Details(g1Res);
      })
      .catch((err) => {
        if (!cancelled) {
          setErrorMsg(err.message || 'Failed to load GQM summary from backend.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [fetchSummaryAndG1]);

  const versions = useMemo(
    () => summary?.project?.versions || ['v1.14.0', 'v1.15.2'],
    [summary]
  );
  const baseVer = summary?.project?.base_version || versions[0] || 'v1.14.0';
  const targetVer = summary?.project?.target_version || versions[versions.length - 1] || 'v1.15.2';

  const statusChartData = useMemo(() => {
    if (!summary?.goals) return [];
    return summary.goals.map((g) => ({
      goal: g.goal_id,
      measured: g.status_counts?.measured ?? 0,
      proxy: g.status_counts?.proxy ?? 0,
      not_available: g.status_counts?.not_available ?? 0,
    }));
  }, [summary]);

  const topComplexChartData = useMemo(() => {
    const baseMethods =
      g1Details?.by_version?.[baseVer]?.details?.['g1_size.json']?.summary?.top_10_most_complex_methods || [];
    const targetMethods =
      g1Details?.by_version?.[targetVer]?.details?.['g1_size.json']?.summary?.top_10_most_complex_methods || [];

    const byName = new Map();
    for (const item of baseMethods.slice(0, 8)) {
      byName.set(item.name, { name: item.name.split('::').pop(), [baseVer]: item.ccn, [targetVer]: null });
    }
    for (const item of targetMethods.slice(0, 8)) {
      const existing = byName.get(item.name) || {
        name: item.name.split('::').pop(),
        [baseVer]: null,
        [targetVer]: null,
      };
      existing[targetVer] = item.ccn;
      byName.set(item.name, existing);
    }
    return Array.from(byName.values()).slice(0, 8);
  }, [g1Details, baseVer, targetVer]);

  const visibleGoals = useMemo(() => {
    if (!summary?.goals) return [];
    if (activeGoalId === 'ALL') return summary.goals;
    return summary.goals.filter((g) => g.goal_id === activeGoalId);
  }, [summary, activeGoalId]);

  const counts = summary?.status_counts || { total: 0, measured: 0, proxy: 0, not_available: 0 };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Overview & GQM Dashboard"
        description={
          summary?.project?.github_owner
            ? `Goal–Question–Metric comparison for ${summary.project.github_owner}/${summary.project.github_repo} (${baseVer} vs ${targetVer})`
            : 'Goal–Question–Metric comparison powered by FastAPI data/summary.json'
        }
        badge={
          summary && (
            <Badge variant="indigo">
              {baseVer} vs {targetVer}
            </Badge>
          )
        }
        actions={
          <>
            <button
              type="button"
              onClick={loadData}
              disabled={loading}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-medium text-slate-700 shadow-2xs transition-colors hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              Refresh
            </button>
            <Link
              to="/oo"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-medium text-slate-700 shadow-2xs transition-colors hover:bg-slate-50"
            >
              <Boxes className="h-4 w-4 text-slate-500" />
              OO Design (G2)
            </Link>
            <Link
              to="/raw"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 text-xs font-medium text-white shadow-xs transition-colors hover:bg-indigo-700"
            >
              <Database className="h-4 w-4" />
              Raw Outputs
            </Link>
          </>
        }
      />

      {errorMsg && (
        <div className="flex flex-col gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
            <span>{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={loadData}
            className="inline-flex h-8 shrink-0 items-center rounded-lg border border-rose-300 bg-white px-3 text-xs font-medium text-rose-700 hover:bg-rose-100"
          >
            Retry
          </button>
        </div>
      )}

      {/* Summary Coverage KPIs */}
      {loading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 4 }).map((_, idx) => (
            <div
              key={idx}
              className="h-28 animate-pulse rounded-xl border border-slate-200 bg-white p-5"
            />
          ))}
        </div>
      ) : summary ? (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard
              label="Total GQM Metrics"
              value={counts.total}
              subtitle={`${summary.goals?.length || 0} goals (G1–G5) tracked`}
              icon={Target}
            />
            <KpiCard
              label="Measured Directly"
              value={counts.measured}
              subtitle="Direct static / process measurements"
              icon={CheckCircle2}
            />
            <KpiCard
              label="Proxy Metrics"
              value={counts.proxy}
              subtitle="Explicitly labeled proxy approximations"
              icon={HelpCircle}
            />
            <KpiCard
              label="Not Available"
              value={counts.not_available}
              subtitle="Null with stored explanation (never 0)"
              icon={ShieldAlert}
            />
          </div>

          {/* Five GQM Goal Cards */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Five GQM Goals Coverage
                </h2>
                <p className="text-xs text-slate-500">
                  Click any Goal card to filter the question comparison cards below
                </p>
              </div>
              {activeGoalId !== 'ALL' && (
                <button
                  type="button"
                  onClick={() => setActiveGoalId('ALL')}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-indigo-600 hover:bg-slate-50"
                >
                  Show all 5 goals
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
              {summary.goals.map((goal) => {
                const sc = goal.status_counts || {};
                const selected = activeGoalId === goal.goal_id;
                return (
                  <button
                    key={goal.goal_id}
                    type="button"
                    onClick={() =>
                      setActiveGoalId((prev) => (prev === goal.goal_id ? 'ALL' : goal.goal_id))
                    }
                    className={`flex flex-col justify-between rounded-xl border p-4 text-left transition-all ${
                      selected
                        ? 'border-indigo-500 bg-indigo-50/40 ring-2 ring-indigo-500/20'
                        : 'border-slate-200 bg-white shadow-xs hover:border-indigo-300'
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between">
                        <span className="rounded-md bg-indigo-600 px-2 py-0.5 font-mono text-xs font-bold text-white">
                          {goal.goal_id}
                        </span>
                        <span className="text-xs font-medium text-slate-500">
                          {sc.total ?? 0} metrics
                        </span>
                      </div>
                      <h3 className="mt-2.5 text-sm font-semibold text-slate-900">
                        {goal.goal}
                      </h3>
                    </div>

                    <div className="mt-4 space-y-1.5 border-t border-slate-200/80 pt-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="text-slate-600">Measured</span>
                        <Badge variant="success">{sc.measured ?? 0}</Badge>
                      </div>
                      <div className="flex items-center justify-between">
                        <span className="text-slate-600">Proxy</span>
                        <Badge variant="warning">{sc.proxy ?? 0}</Badge>
                      </div>
                      <div className="flex items-center justify-between">
                        <span className="text-slate-600">Not available</span>
                        <Badge variant="neutral">{sc.not_available ?? 0}</Badge>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Exportable Overview Charts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <ChartCard
              title="Metric Availability by GQM Goal"
              subtitle="Counts of measured, proxy, and unavailable metrics across G1–G5"
              exportFilename="gqm_goal_availability"
              isEmpty={!statusChartData.length}
              heightClass="h-72"
            >
              <MetricBarChart
                data={statusChartData}
                xKey="goal"
                bars={[
                  { dataKey: 'measured', name: 'Measured', color: '#10b981', stackId: 'gqm' },
                  { dataKey: 'proxy', name: 'Proxy', color: '#f59e0b', stackId: 'gqm' },
                  { dataKey: 'not_available', name: 'Not Available', color: '#94a3b8', stackId: 'gqm' },
                ]}
              />
            </ChartCard>

            <ChartCard
              title="Top Complex Methods Comparison"
              subtitle={`Highest McCabe Cyclomatic Complexity (CCN) methods in ${baseVer} vs ${targetVer}`}
              exportFilename="top_complex_methods_comparison"
              isEmpty={!topComplexChartData.length}
              heightClass="h-72"
            >
              <MetricBarChart
                data={topComplexChartData}
                xKey="name"
                bars={[
                  { dataKey: baseVer, name: baseVer, color: '#64748b' },
                  { dataKey: targetVer, name: targetVer, color: '#4f46e5' },
                ]}
              />
            </ChartCard>
          </div>

          {/* Per-Goal Question Cards */}
          <section className="space-y-6">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  GQM Questions & Version Comparison ({baseVer} vs {targetVer})
                </h2>
                <p className="text-xs text-slate-500">
                  Click any question card to inspect its exact measurement method, tool, and assumption.
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {['ALL', ...summary.goals.map((g) => g.goal_id)].map((gid) => (
                  <button
                    key={gid}
                    type="button"
                    onClick={() => setActiveGoalId(gid)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                      activeGoalId === gid
                        ? 'bg-indigo-600 text-white'
                        : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    {gid === 'ALL' ? 'All Goals' : gid}
                  </button>
                ))}
              </div>
            </div>

            {visibleGoals.map((goal) => (
              <div key={goal.goal_id} className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="indigo">{goal.goal_id}</Badge>
                    <h3 className="text-sm font-semibold text-slate-900">
                      {goal.goal}
                    </h3>
                  </div>
                  {goal.goal_id === 'G2' && (
                    <Link
                      to="/oo"
                      className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
                    >
                      Open OO Design details & worst-10 tables →
                    </Link>
                  )}
                </div>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
                  {goal.questions.map((question) => (
                    <QuestionMetricCard
                      key={question.question_id}
                      question={question}
                      versions={versions}
                    />
                  ))}
                </div>
              </div>
            ))}
          </section>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600">
            <span>
              Dataset generated at{' '}
              <code className="font-mono text-slate-800">
                {summary.generated_at}
              </code>
            </span>
            <div className="flex items-center gap-4">
              <Link
                to="/comparison"
                className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:text-indigo-700"
              >
                <GitCompareArrows className="h-3.5 w-3.5" />
                Live Analyzer Comparison
              </Link>
              <Link
                to="/reports"
                className="inline-flex items-center gap-1 font-medium text-indigo-600 hover:text-indigo-700"
              >
                <FileBarChart2 className="h-3.5 w-3.5" />
                Reports
              </Link>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
