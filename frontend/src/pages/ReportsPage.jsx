import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  Download,
  FileBarChart2,
  FileCode2,
  FileText,
  Plus,
  Printer,
} from 'lucide-react';
import { Badge } from '../components/common/Badge';
import { EmptyState } from '../components/common/EmptyState';
import { PageHeader } from '../components/common/PageHeader';
import { SelectFilter } from '../components/common/SelectFilter';
import { useRepository } from '../context/useRepository';
import { generateReport, getReports } from '../services/reportsService';

export function ReportsPage() {
  const {
    repositories,
    selectedRepo,
    selectedRepoId,
    versions,
    selectedVersionId,
  } = useRepository();

  const [repoFilter, setRepoFilter] = useState('all');
  const [reports, setReports] = useState([]);
  const [selectedReportId, setSelectedReportId] = useState('');
  const [loading, setLoading] = useState(true);

  const [showCreate, setShowCreate] = useState(false);
  const [newReportTitle, setNewReportTitle] = useState('');
  const [targetVersion, setTargetVersion] = useState('');
  const [compareVersion, setCompareVersion] = useState('');
  const [generating, setGenerating] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const analyzedVersions = versions.filter((v) => v.analyzed);
  const effectiveTargetVersion = analyzedVersions.some((v) => v.id === targetVersion)
    ? targetVersion
    : analyzedVersions.some((v) => v.id === selectedVersionId)
    ? selectedVersionId
    : analyzedVersions[0]?.id || '';

  useEffect(() => {
    let cancelled = false;

    async function loadReports() {
      setLoading(true);
      setErrorMsg(null);
      try {
        const list = await getReports(repoFilter);
        if (cancelled) return;
        setReports(list);
        setSelectedReportId((prev) =>
          list.some((r) => r.id === prev) ? prev : list[0]?.id || ''
        );
      } catch (err) {
        if (!cancelled) setErrorMsg(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    loadReports();
    return () => {
      cancelled = true;
    };
  }, [repoFilter]);

  const selectedReport = useMemo(
    () => reports.find((r) => r.id === selectedReportId) || null,
    [reports, selectedReportId]
  );

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!selectedRepoId) return;
    setGenerating(true);
    setErrorMsg(null);
    try {
      const created = await generateReport({
        repositoryId: selectedRepoId,
        version: effectiveTargetVersion || null,
        compareToVersion: compareVersion || null,
        title: newReportTitle.trim() || null,
        format: 'json',
      });
      const refreshed = await getReports(repoFilter);
      setReports(refreshed);
      setSelectedReportId(created.id);
      setNewReportTitle('');
      setShowCreate(false);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setGenerating(false);
    }
  };

  const downloadFile = (content, filename, mimeType) => {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  };

  const repoOptions = [
    { value: 'all', label: 'All Repositories' },
    ...repositories.map((r) => ({
      value: r.id,
      label: `${r.owner}/${r.name}`,
    })),
  ];

  const json = selectedReport?.contentJson || {};
  const insights = json.insights || {};
  const gqmGoals = json.gqm_evaluation || [];
  const loc = json.loc_summary || {};
  const recs = insights.recommendations || {};

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analytics Reports & Recommendations"
        description="Generate complete assignment-ready Markdown and JSON reports from real repository analyses, GQM benchmarks, and version comparisons."
        actions={
          selectedRepoId && (
            <button
              type="button"
              onClick={() => setShowCreate((prev) => !prev)}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 text-xs font-medium text-white shadow-xs transition-colors hover:bg-indigo-700"
            >
              <Plus className="h-4 w-4" />
              Generate Report
            </button>
          )
        }
      />

      {errorMsg && (
        <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{errorMsg}</span>
        </div>
      )}

      {showCreate && selectedRepo && (
        <form
          onSubmit={handleGenerate}
          className="rounded-xl border border-indigo-200 bg-white p-5 shadow-xs"
        >
          <h2 className="text-sm font-semibold text-slate-900">
            Generate Report for {selectedRepo.owner}/{selectedRepo.name}
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Select an analyzed version and optionally compare it against a baseline version.
          </p>

          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Report Title (Optional)
              </label>
              <input
                type="text"
                placeholder="e.g. Assignment Release Audit"
                value={newReportTitle}
                onChange={(e) => setNewReportTitle(e.target.value)}
                className="mt-1 h-9 w-full rounded-lg border border-slate-200 px-3 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700">
                Target Analyzed Version
              </label>
              <select
                value={effectiveTargetVersion}
                onChange={(e) => setTargetVersion(e.target.value)}
                className="mt-1 h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm focus:border-indigo-500 focus:outline-none"
              >
                {analyzedVersions.length === 0 ? (
                  <option value="">No analyzed versions yet</option>
                ) : (
                  analyzedVersions.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.id}
                    </option>
                  ))
                )}
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700">
                Compare Against Baseline (Optional)
              </label>
              <select
                value={compareVersion}
                onChange={(e) => setCompareVersion(e.target.value)}
                className="mt-1 h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm focus:border-indigo-500 focus:outline-none"
              >
                <option value="">None (Single-version report)</option>
                {analyzedVersions.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.id}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="mt-4 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="h-9 rounded-lg border border-slate-200 px-3 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={generating || analyzedVersions.length === 0}
              className="h-9 rounded-lg bg-indigo-600 px-4 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {generating ? 'Generating...' : 'Create Report'}
            </button>
          </div>
        </form>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs">
        <SelectFilter
          id="reports-repo-filter"
          label="Filter by Repository"
          value={repoFilter}
          onChange={setRepoFilter}
          options={repoOptions}
          className="w-full sm:w-64"
        />
        <p className="text-xs text-slate-500">
          Showing <span className="font-semibold text-slate-800">{reports.length}</span>{' '}
          saved report(s)
        </p>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="h-64 animate-pulse rounded-xl border border-slate-200 bg-white lg:col-span-4" />
          <div className="h-64 animate-pulse rounded-xl border border-slate-200 bg-white lg:col-span-8" />
        </div>
      ) : reports.length === 0 ? (
        <EmptyState
          title="No generated reports yet"
          description="Run analysis on at least one repository version in Repository & Tags, then click Generate Report."
          icon={FileBarChart2}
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
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-4">
            {reports.map((report) => {
              const isSelected = report.id === selectedReportId;
              return (
                <button
                  key={report.id}
                  type="button"
                  onClick={() => setSelectedReportId(report.id)}
                  className={`w-full rounded-xl border p-4 text-left transition-all ${
                    isSelected
                      ? 'border-indigo-500 bg-indigo-50/30 ring-1 ring-indigo-500/30'
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-start gap-2.5">
                    <FileText className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-slate-900">
                        {report.title}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-500">
                        {report.version}
                        {report.compareToVersion
                          ? ` vs ${report.compareToVersion}`
                          : ''}
                      </p>
                      <p className="mt-1 text-[11px] text-slate-400">
                        {new Date(report.createdAt).toLocaleString()}
                      </p>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="lg:col-span-8">
            {selectedReport && (
              <div className="space-y-6 rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
                <div className="flex flex-col gap-3 border-b border-slate-100 pb-4 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="indigo">{selectedReport.version}</Badge>
                      {selectedReport.compareToVersion && (
                        <Badge variant="neutral">
                          Compared to {selectedReport.compareToVersion}
                        </Badge>
                      )}
                    </div>
                    <h2 className="mt-2 text-lg font-semibold text-slate-900">
                      {selectedReport.title}
                    </h2>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Commit: <code>{json.commit_sha?.slice(0, 7) || 'N/A'}</code> •{' '}
                      {loc.files_analyzed ?? 0} files •{' '}
                      {Number(loc.total_sloc || 0).toLocaleString()} SLOC
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {selectedReport.contentMarkdown && (
                      <button
                        type="button"
                        onClick={() =>
                          downloadFile(
                            selectedReport.contentMarkdown,
                            `${selectedReport.id}.md`,
                            'text/markdown'
                          )
                        }
                        className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-indigo-600 px-3 text-xs font-medium text-white hover:bg-indigo-700"
                      >
                        <Download className="h-3.5 w-3.5" />
                        Download Markdown
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        downloadFile(
                          JSON.stringify(selectedReport.contentJson, null, 2),
                          `${selectedReport.id}.json`,
                          'application/json'
                        )
                      }
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <FileCode2 className="h-3.5 w-3.5" />
                      JSON
                    </button>
                    <button
                      type="button"
                      onClick={() => window.print()}
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Printer className="h-3.5 w-3.5" />
                      Print
                    </button>
                  </div>
                </div>

                {/* Strengths & Weaknesses */}
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-4">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-emerald-900">
                      Identified Strengths
                    </h3>
                    <ul className="mt-2 space-y-1.5 text-xs text-emerald-800">
                      {(insights.strengths || []).length > 0 ? (
                        insights.strengths.map((s, idx) => (
                          <li key={idx}>• {s}</li>
                        ))
                      ) : (
                        <li>• No benchmark-verified strengths yet.</li>
                      )}
                    </ul>
                  </div>

                  <div className="rounded-lg border border-amber-200 bg-amber-50/50 p-4">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-900">
                      Identified Weaknesses
                    </h3>
                    <ul className="mt-2 space-y-1.5 text-xs text-amber-800">
                      {(insights.weaknesses || []).length > 0 ? (
                        insights.weaknesses.map((w, idx) => (
                          <li key={idx}>• {w}</li>
                        ))
                      ) : (
                        <li>• No benchmark violations detected.</li>
                      )}
                    </ul>
                  </div>
                </div>

                {/* Recommendations */}
                <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50/60 p-4">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Actionable Recommendations
                  </h3>
                  <div className="space-y-2 text-xs text-slate-700">
                    <div>
                      <span className="font-semibold text-slate-900">
                        Refactoring Strategies:
                      </span>
                      <ul className="mt-1 space-y-1 pl-3">
                        {(recs.refactoring || []).map((item, i) => (
                          <li key={i}>• {item}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <span className="font-semibold text-slate-900">
                        Process Improvements:
                      </span>
                      <ul className="mt-1 space-y-1 pl-3">
                        {(recs.process_improvements || []).map((item, i) => (
                          <li key={i}>• {item}</li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <span className="font-semibold text-slate-900">
                        Code Review Policy Changes:
                      </span>
                      <ul className="mt-1 space-y-1 pl-3">
                        {(recs.code_review_policy || []).map((item, i) => (
                          <li key={i}>• {item}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>

                {/* GQM Table Summary */}
                {gqmGoals.length > 0 && (
                  <div>
                    <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      GQM & Benchmark Summary ({gqmGoals.length} Goals)
                    </h3>
                    <div className="space-y-2">
                      {gqmGoals.map((goal) => (
                        <div
                          key={goal.goal_id}
                          className="rounded-lg border border-slate-200 p-3 text-xs"
                        >
                          <p className="font-semibold text-slate-800">
                            {goal.goal_id}: {goal.goal}
                          </p>
                          <div className="mt-2 flex flex-wrap gap-2">
                            {goal.questions.flatMap((q) => q.metrics).map((m) => (
                              <span
                                key={m.metric_key}
                                className="rounded-md bg-slate-100 px-2 py-1 text-[11px] text-slate-700"
                              >
                                <span className="font-medium">{m.label}:</span>{' '}
                                {m.value !== null && m.value !== undefined
                                  ? `${m.value} ${m.unit}`
                                  : 'Unavailable'}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
