import { useEffect, useMemo, useState } from 'react';
import { Link, NavLink, useParams } from 'react-router-dom';
import { Activity, Briefcase, Boxes, Info, ShieldCheck } from 'lucide-react';
import { ChartCard } from '../components/charts/ChartCard';
import { MetricBarChart } from '../components/charts/MetricBarChart';
import { Badge } from '../components/common/Badge';
import { DataTable } from '../components/common/DataTable';
import { EmptyState } from '../components/common/EmptyState';
import { KpiCard } from '../components/common/KpiCard';
import { PageHeader } from '../components/common/PageHeader';
import { useRepository } from '../context/useRepository';
import { getMetricCategoryDetails } from '../services/metricsService';
import { getStatusBadgeVariant } from '../utils/statusVariant';

const METRIC_CATEGORIES = [
  { key: 'complexity', label: 'Size & Complexity', icon: Activity },
  { key: 'oo', label: 'OO Design (CK)', icon: Boxes },
  { key: 'quality', label: 'Quality & Testing', icon: ShieldCheck },
  { key: 'governance', label: 'Change, Effort & Cost', icon: Briefcase },
];

export function MetricsPage() {
  const { category = 'complexity' } = useParams();
  const activeCategory = METRIC_CATEGORIES.some((c) => c.key === category)
    ? category
    : 'complexity';

  const { selectedRepoId, selectedRepo, selectedVersionId } = useRepository();
  const [details, setDetails] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  useEffect(() => {
    if (!selectedRepoId) return;
    let cancelled = false;

    async function loadDetails() {
      setLoading(true);
      setErrorMsg(null);
      try {
        const res = await getMetricCategoryDetails(
          selectedRepoId,
          activeCategory,
          selectedVersionId
        );
        if (!cancelled) setDetails(res);
      } catch (err) {
        if (!cancelled) setErrorMsg(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadDetails();
    return () => {
      cancelled = true;
    };
  }, [selectedRepoId, activeCategory, selectedVersionId]);

  const effectiveDetails = selectedRepoId ? details : null;

  const columns = useMemo(() => {
    if (activeCategory === 'complexity') {
      return [
        {
          key: 'name',
          header: 'Function',
          sortable: true,
          render: (r) => (
            <span className="font-mono text-xs font-semibold text-slate-900">
              {r.name}
            </span>
          ),
        },
        {
          key: 'file',
          header: 'File Path',
          sortable: true,
          render: (r) => (
            <span className="font-mono text-xs text-slate-500">{r.file}</span>
          ),
        },
        { key: 'cyclomatic', header: 'Cyclomatic', align: 'right', sortable: true },
        { key: 'loc', header: 'LOC', align: 'right', sortable: true },
        {
          key: 'status',
          header: 'Tier',
          sortable: true,
          render: (r) => (
            <Badge variant={getStatusBadgeVariant(r.status)}>{r.status}</Badge>
          ),
        },
      ];
    }

    if (activeCategory === 'oo') {
      return [
        {
          key: 'name',
          header: 'Class',
          sortable: true,
          render: (r) => (
            <span className="font-mono text-xs font-semibold text-slate-900">
              {r.name}
            </span>
          ),
        },
        {
          key: 'file',
          header: 'File Path',
          sortable: true,
          render: (r) => (
            <span className="font-mono text-xs text-slate-500">{r.file}</span>
          ),
        },
        { key: 'wmc', header: 'WMC', align: 'right', sortable: true },
        { key: 'dit', header: 'DIT', align: 'right', sortable: true },
        { key: 'noc', header: 'NOC', align: 'right', sortable: true },
        { key: 'cbo', header: 'CBO', align: 'right', sortable: true },
        { key: 'rfc', header: 'RFC', align: 'right', sortable: true },
        { key: 'lcom', header: 'LCOM4', align: 'right', sortable: true },
        {
          key: 'status',
          header: 'Risk',
          sortable: true,
          render: (r) => (
            <Badge variant={getStatusBadgeVariant(r.status)}>{r.status}</Badge>
          ),
        },
      ];
    }

    if (activeCategory === 'quality') {
      return [
        {
          key: 'name',
          header: 'File',
          sortable: true,
          render: (r) => (
            <span className="font-mono text-xs font-semibold text-slate-900">
              {r.name}
            </span>
          ),
        },
        {
          key: 'file',
          header: 'Path',
          sortable: true,
          render: (r) => (
            <span className="font-mono text-xs text-slate-500">{r.file}</span>
          ),
        },
        { key: 'language', header: 'Language', sortable: true },
        { key: 'sloc', header: 'SLOC', align: 'right', sortable: true },
        { key: 'comments', header: 'Comments', align: 'right', sortable: true },
        { key: 'blanks', header: 'Blank', align: 'right', sortable: true },
      ];
    }

    return [
      {
        key: 'name',
        header: 'High-Churn File',
        sortable: true,
        render: (r) => (
          <span className="font-mono text-xs font-semibold text-slate-900">
            {r.name}
          </span>
        ),
      },
      {
        key: 'file',
        header: 'Path',
        sortable: true,
        render: (r) => (
          <span className="font-mono text-xs text-slate-500">{r.file}</span>
        ),
      },
      { key: 'commits', header: 'Commits', align: 'right', sortable: true },
      {
        key: 'added',
        header: '+Insertions',
        align: 'right',
        sortable: true,
        render: (r) => <span className="text-emerald-700">+{r.added}</span>,
      },
      {
        key: 'deleted',
        header: '-Deletions',
        align: 'right',
        sortable: true,
        render: (r) => <span className="text-rose-600">-{r.deleted}</span>,
      },
      {
        key: 'status',
        header: 'Churn',
        sortable: true,
        render: (r) => (
          <Badge variant={getStatusBadgeVariant(r.status)}>{r.status}</Badge>
        ),
      },
    ];
  }, [activeCategory]);

  const activeCategoryMeta = METRIC_CATEGORIES.find(
    (c) => c.key === activeCategory
  );
  const unavailableEntries = Object.entries(effectiveDetails?.unavailableReasons || {});

  return (
    <div className="space-y-6">
      <PageHeader
        title={effectiveDetails?.title || activeCategoryMeta?.label || 'Metric Explorer'}
        description={
          effectiveDetails?.description ||
          'Measured software engineering metrics from the FastAPI collectors'
        }
        badge={
          selectedRepo && (
            <Badge variant="neutral">
              {selectedRepo.name} • {effectiveDetails?.versionRef || selectedVersionId || selectedRepo.defaultBranch}
            </Badge>
          )
        }
      />

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {METRIC_CATEGORIES.map((cat) => {
          const Icon = cat.icon;
          return (
            <NavLink
              key={cat.key}
              to={`/metrics/${cat.key}`}
              className={({ isActive }) =>
                `inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-medium transition-colors ${
                  isActive
                    ? 'bg-indigo-600 text-white shadow-xs'
                    : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                }`
              }
            >
              <Icon className="h-3.5 w-3.5" />
              {cat.label}
            </NavLink>
          );
        })}
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          {errorMsg}
        </div>
      )}

      {!selectedRepoId || (effectiveDetails && !effectiveDetails.analyzed) ? (
        <EmptyState
          title="No analyzed metrics for this selection"
          description={
            effectiveDetails?.message ||
            'Register a repository and run analysis in Repository & Tags first.'
          }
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
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {loading || !effectiveDetails
              ? Array.from({ length: 4 }).map((_, idx) => (
                  <div
                    key={idx}
                    className="h-32 animate-pulse rounded-xl border border-slate-200 bg-white p-5"
                  />
                ))
              : effectiveDetails.summaryCards.map((card) => (
                  <KpiCard
                    key={card.label}
                    label={card.label}
                    value={card.value}
                    subtitle={card.subtitle}
                    icon={activeCategoryMeta?.icon}
                  />
                ))}
          </div>

          {unavailableEntries.length > 0 && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-4">
              <div className="flex items-center gap-2 text-xs font-semibold text-amber-900">
                <Info className="h-4 w-4 text-amber-600" />
                Unavailable Metrics & Explanations (Non-Fabricated)
              </div>
              <ul className="mt-2 space-y-1 text-xs text-amber-800">
                {unavailableEntries.map(([key, reason]) => (
                  <li key={key}>
                    <code className="font-semibold">{key}</code>: {reason}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <ChartCard
            title="Measured Component Comparison"
            subtitle="Top analyzed items for this metric category"
            exportFilename={`metrics_${activeCategory}`}
            loading={loading}
            isEmpty={!effectiveDetails?.chartData?.length}
            heightClass="h-72"
          >
            <MetricBarChart
              data={effectiveDetails?.chartData || []}
              xKey="name"
              bars={effectiveDetails?.chartBars || []}
            />
          </ChartCard>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="mb-4">
              <h2 className="text-sm font-semibold text-slate-900">
                Detailed Breakdown
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Real measured entities from the checked-out repository version
              </p>
            </div>

            <DataTable
              columns={columns}
              data={effectiveDetails?.rows || []}
              searchable
              searchPlaceholder="Filter rows..."
            />
          </section>
        </>
      )}
    </div>
  );
}
