import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeftRight, ArrowRight, GitCompareArrows, Play } from 'lucide-react';
import { ChartCard } from '../components/charts/ChartCard';
import { MetricBarChart } from '../components/charts/MetricBarChart';
import { Badge } from '../components/common/Badge';
import { DataTable } from '../components/common/DataTable';
import { EmptyState } from '../components/common/EmptyState';
import { PageHeader } from '../components/common/PageHeader';
import { SelectFilter } from '../components/common/SelectFilter';
import { useRepository } from '../context/useRepository';
import { compareRepositoryVersions } from '../services/comparisonService';
import { triggerRepositoryAnalysis } from '../services/repositoryService';
import { getStatusBadgeVariant } from '../utils/statusVariant';

export function VersionComparisonPage() {
  const { selectedRepoId, selectedRepo, versions, refreshVersions } = useRepository();
  const [selectedBase, setSelectedBase] = useState('');
  const [selectedTarget, setSelectedTarget] = useState('');
  const [comparison, setComparison] = useState(null);
  const [loading, setLoading] = useState(false);
  const [analyzingMissing, setAnalyzingMissing] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const analyzedVersions = versions.filter((v) => v.analyzed);

  const targetVersion = versions.some((v) => v.id === selectedTarget)
    ? selectedTarget
    : analyzedVersions[0]?.id || versions[0]?.id || '';
  const baseVersion = versions.some((v) => v.id === selectedBase)
    ? selectedBase
    : analyzedVersions[1]?.id ||
      versions.find((v) => v.id !== targetVersion)?.id ||
      versions[0]?.id ||
      '';

  const loadComparison = useCallback(async () => {
    if (!selectedRepoId || !baseVersion || !targetVersion) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await compareRepositoryVersions(
        selectedRepoId,
        baseVersion,
        targetVersion
      );
      setComparison(res);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedRepoId, baseVersion, targetVersion]);

  useEffect(() => {
    if (!selectedRepoId || !baseVersion || !targetVersion) return;
    let cancelled = false;

    compareRepositoryVersions(selectedRepoId, baseVersion, targetVersion)
      .then((res) => {
        if (!cancelled) {
          setErrorMsg(null);
          setComparison(res);
        }
      })
      .catch((err) => {
        if (!cancelled) setErrorMsg(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedRepoId, baseVersion, targetVersion]);

  const effectiveComparison =
    selectedRepoId && baseVersion && targetVersion ? comparison : null;

  const handleSwap = () => {
    setSelectedBase(targetVersion);
    setSelectedTarget(baseVersion);
  };

  const handleAnalyzeMissing = async () => {
    if (!selectedRepoId) return;
    setAnalyzingMissing(true);
    setErrorMsg(null);
    try {
      const baseAnalyzed = versions.find((v) => v.id === baseVersion)?.analyzed;
      const targetAnalyzed = versions.find((v) => v.id === targetVersion)?.analyzed;
      if (!baseAnalyzed && baseVersion) {
        await triggerRepositoryAnalysis(selectedRepoId, baseVersion);
      }
      if (!targetAnalyzed && targetVersion && targetVersion !== baseVersion) {
        await triggerRepositoryAnalysis(selectedRepoId, targetVersion);
      }
      await refreshVersions(selectedRepoId);
      await loadComparison();
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setAnalyzingMissing(false);
    }
  };

  const versionOptions = versions.map((v) => ({
    value: v.id,
    label: v.label,
  }));

  const fileColumns = [
    {
      key: 'file_path',
      header: 'File Path',
      sortable: true,
      render: (r) => (
        <span className="font-mono text-xs font-medium text-slate-800">
          {r.file_path}
        </span>
      ),
    },
    {
      key: 'change_type',
      header: 'Change',
      sortable: true,
      render: (r) => (
        <Badge
          variant={
            r.change_type === 'added'
              ? 'success'
              : r.change_type === 'removed'
              ? 'danger'
              : 'indigo'
          }
        >
          {r.change_type}
        </Badge>
      ),
    },
    {
      key: 'base_sloc',
      header: `SLOC (${baseVersion})`,
      align: 'right',
      sortable: true,
    },
    {
      key: 'target_sloc',
      header: `SLOC (${targetVersion})`,
      align: 'right',
      sortable: true,
    },
    {
      key: 'sloc_delta',
      header: 'SLOC Delta',
      align: 'right',
      sortable: true,
      render: (r) => (
        <span
          className={`font-mono text-xs font-semibold ${
            r.sloc_delta > 0
              ? 'text-emerald-700'
              : r.sloc_delta < 0
              ? 'text-rose-600'
              : 'text-slate-600'
          }`}
        >
          {r.sloc_delta > 0 ? `+${r.sloc_delta}` : r.sloc_delta}
        </span>
      ),
    },
  ];

  const chartDeltas = (effectiveComparison?.summary_deltas || [])
    .filter((d) =>
      [
        'average_cyclomatic_complexity',
        'maintainability_index',
        'avg_wmc',
        'avg_cbo',
        'duplication_percentage',
        'traceability_coverage_pct',
      ].includes(d.metric_key)
    )
    .map((d) => ({
      metric: d.label,
      base: d.base_value,
      target: d.target_value,
    }));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Version Comparison"
        description={
          selectedRepo
            ? `Compare measured metrics and file-level SLOC diffs across versions of ${selectedRepo.name}`
            : 'Compare software metrics across repository versions'
        }
        badge={
          baseVersion &&
          targetVersion && (
            <Badge variant="indigo">
              {baseVersion} → {targetVersion}
            </Badge>
          )
        }
      />

      {errorMsg && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {errorMsg}
        </div>
      )}

      {!selectedRepoId || versions.length === 0 ? (
        <EmptyState
          title="No versions available to compare"
          description="Register a repository and analyze at least two versions/tags in Repository & Tags."
          icon={GitCompareArrows}
          action={
            <Link
              to="/repositories"
              className="inline-flex h-9 items-center rounded-lg bg-indigo-600 px-4 text-xs font-medium text-white hover:bg-indigo-700"
            >
              Go to Repository & Tags
            </Link>
          }
        />
      ) : (
        <>
          <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs sm:flex-row sm:items-end">
            <SelectFilter
              id="compare-base-version"
              label="Baseline Version"
              value={baseVersion}
              onChange={setSelectedBase}
              options={versionOptions}
              className="flex-1"
            />

            <button
              type="button"
              onClick={handleSwap}
              className="inline-flex h-9 items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs font-medium text-slate-700 hover:bg-slate-100"
              title="Swap versions"
            >
              <ArrowLeftRight className="h-3.5 w-3.5" />
              Swap
            </button>

            <SelectFilter
              id="compare-target-version"
              label="Target Version"
              value={targetVersion}
              onChange={setSelectedTarget}
              options={versionOptions}
              className="flex-1"
            />
          </div>

          {loading ? (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {Array.from({ length: 4 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-28 animate-pulse rounded-xl border border-slate-200 bg-white p-5"
                />
              ))}
            </div>
          ) : effectiveComparison && !effectiveComparison.available ? (
            <EmptyState
              title="Selected version(s) need analysis first"
              description={effectiveComparison.message}
              icon={GitCompareArrows}
              action={
                <button
                  type="button"
                  onClick={handleAnalyzeMissing}
                  disabled={analyzingMissing}
                  className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-indigo-600 px-4 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  {analyzingMissing
                    ? 'Analyzing Missing Version...'
                    : 'Analyze Missing Version & Compare'}
                </button>
              }
            />
          ) : effectiveComparison?.available ? (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {effectiveComparison.summary_deltas.map((item) => (
                  <div
                    key={item.metric_key}
                    className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
                  >
                    <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                      {item.label}
                    </p>
                    <div className="mt-2 flex items-center gap-2 text-lg font-semibold text-slate-900 tabular-nums">
                      <span className="text-sm font-normal text-slate-400">
                        {item.base_value.toLocaleString()}
                      </span>
                      <ArrowRight className="h-3.5 w-3.5 text-slate-400" />
                      <span>{item.target_value.toLocaleString()}</span>
                    </div>
                    <p className="mt-2 text-xs font-medium text-slate-600 tabular-nums">
                      Delta: {item.delta > 0 ? `+${item.delta}` : item.delta}
                      {item.percent_change !== null
                        ? ` (${item.percent_change > 0 ? '+' : ''}${item.percent_change}%)`
                        : ''}
                    </p>
                  </div>
                ))}
              </div>

              <ChartCard
                title="Normalized Quality & Complexity Shift"
                subtitle={`${baseVersion} vs. ${targetVersion}`}
                exportFilename={`version_comparison_${baseVersion}_vs_${targetVersion}`}
                isEmpty={!chartDeltas.length}
                heightClass="h-80"
              >
                <MetricBarChart
                  data={chartDeltas}
                  xKey="metric"
                  bars={[
                    { dataKey: 'base', name: baseVersion, color: '#94a3b8' },
                    { dataKey: 'target', name: targetVersion, color: '#4f46e5' },
                  ]}
                />
              </ChartCard>

              <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
                <div className="mb-4 flex items-center justify-between">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">
                      File-Level SLOC Diff ({effectiveComparison.changed_files.length} changed files)
                    </h2>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Files added, removed, or modified in SLOC between {baseVersion} and {targetVersion}
                    </p>
                  </div>
                  <Badge variant={getStatusBadgeVariant('completed')}>
                    Real Git Diff
                  </Badge>
                </div>

                <DataTable
                  columns={fileColumns}
                  data={effectiveComparison.changed_files}
                  searchable
                  searchPlaceholder="Filter changed files..."
                />
              </section>
            </>
          ) : null}
        </>
      )}
    </div>
  );
}
