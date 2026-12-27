import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  FolderGit2,
  GitBranch,
  KeyRound,
  Play,
  Plus,
  RefreshCw,
  Save,
  SlidersHorizontal,
  Tag,
} from 'lucide-react';
import { Badge } from '../components/common/Badge';
import { PageHeader } from '../components/common/PageHeader';
import { useRepository } from '../context/useRepository';
import {
  getStoredGitHubToken,
  setStoredGitHubToken,
} from '../services/apiClient';
import {
  createRepository,
  getRepositoryAnalyses,
  getRepositoryTags,
  selectRepositoryVersion,
  triggerRepositoryAnalysis,
  updateRepositoryConfig,
  validateRepositorySource,
} from '../services/repositoryService';
import { getStatusBadgeVariant } from '../utils/statusVariant';

function RepositorySettingsPanel({ repo, onRefresh, onNotice, onError }) {
  const [defaultBranch, setDefaultBranch] = useState(repo.defaultBranch || 'main');
  const [includePathsText, setIncludePathsText] = useState(
    (repo.config?.includePaths || ['**/*']).join(', ')
  );
  const [excludePathsText, setExcludePathsText] = useState(
    (repo.config?.excludePaths || []).join(', ')
  );
  const [branchPatternsText, setBranchPatternsText] = useState(
    (repo.config?.branchPatterns || ['main']).join(', ')
  );
  const [savingConfig, setSavingConfig] = useState(false);

  const [tags, setTags] = useState([]);
  const [loadingTags, setLoadingTags] = useState(false);
  const [analyses, setAnalyses] = useState([]);
  const [customRef, setCustomRef] = useState(repo.defaultBranch || 'main');
  const [analyzingRef, setAnalyzingRef] = useState(null);

  const [showBaselines, setShowBaselines] = useState(false);
  const [baselines, setBaselines] = useState({
    test_coverage_pct: '',
    test_pass_rate_pct: '',
    planned_duration_days: '',
    actual_duration_days: '',
    planned_cost: '',
    actual_cost: '',
    function_points: '',
  });

  useEffect(() => {
    let cancelled = false;
    async function loadDetails() {
      setLoadingTags(true);
      try {
        const [tagList, runList] = await Promise.all([
          getRepositoryTags(repo.id).catch(() => []),
          getRepositoryAnalyses(repo.id).catch(() => []),
        ]);
        if (cancelled) return;
        setTags(tagList);
        setAnalyses(runList);
      } finally {
        if (!cancelled) setLoadingTags(false);
      }
    }
    loadDetails();
    return () => {
      cancelled = true;
    };
  }, [repo.id]);

  const handleFetchTags = async () => {
    setLoadingTags(true);
    try {
      const list = await getRepositoryTags(repo.id);
      setTags(list);
      onNotice(`Retrieved ${list.length} Git tag(s) for ${repo.name}.`);
    } catch (err) {
      onError(err.message);
    } finally {
      setLoadingTags(false);
    }
  };

  const buildBaselinesPayload = () => {
    const out = {};
    for (const [k, v] of Object.entries(baselines)) {
      if (v !== '' && !Number.isNaN(Number(v))) {
        out[k] = Number(v);
      }
    }
    return Object.keys(out).length > 0 ? out : null;
  };

  const handleRunAnalysis = async (refName, refType = 'tag', commitSha = null) => {
    setAnalyzingRef(refName);
    try {
      await selectRepositoryVersion(repo.id, {
        refName,
        refType,
        commitSha,
      }).catch(() => null);
      const run = await triggerRepositoryAnalysis(
        repo.id,
        refName,
        buildBaselinesPayload()
      );
      const runList = await getRepositoryAnalyses(repo.id);
      setAnalyses(runList);
      await onRefresh(repo.id);
      onNotice(
        `Analysis completed for ${repo.name} @ ${run.version_ref} (${run.files_scanned} files scanned).`
      );
    } catch (err) {
      onError(err.message);
    } finally {
      setAnalyzingRef(null);
    }
  };

  const handleSaveConfig = async (e) => {
    e.preventDefault();
    setSavingConfig(true);
    try {
      await updateRepositoryConfig(repo.id, {
        defaultBranch,
        branchPatterns: branchPatternsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        includePaths: includePathsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        excludePaths: excludePathsText
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
      });
      await onRefresh(repo.id);
      onNotice(`Saved configuration for ${repo.name}.`);
    } catch (err) {
      onError(err.message);
    } finally {
      setSavingConfig(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Tags & Analysis Runner */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Versions, Git Tags & Live Analysis — {repo.name}
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">{repo.remoteUrl}</p>
          </div>
          <button
            type="button"
            onClick={handleFetchTags}
            disabled={loadingTags}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loadingTags ? 'animate-spin' : ''}`} />
            Refresh Tags
          </button>
        </div>

        {/* Quick analyze any branch/tag/commit */}
        <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label className="block text-xs font-medium text-slate-700">
              Analyze Branch, Tag, or Commit SHA
            </label>
            <input
              type="text"
              value={customRef}
              onChange={(e) => setCustomRef(e.target.value)}
              placeholder="e.g. main or v1.0.0"
              className="mt-1 h-9 w-full rounded-lg border border-slate-200 px-3 font-mono text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <button
            type="button"
            disabled={!customRef.trim() || analyzingRef !== null}
            onClick={() => handleRunAnalysis(customRef.trim(), 'branch')}
            className="inline-flex h-9 items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 text-xs font-medium text-white shadow-xs hover:bg-indigo-700 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {analyzingRef === customRef.trim() ? 'Analyzing...' : 'Run Analysis'}
          </button>
        </div>

        {/* Optional Baselines */}
        <div className="mt-3">
          <button
            type="button"
            onClick={() => setShowBaselines((p) => !p)}
            className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
          >
            {showBaselines ? '− Hide Optional Project Baselines' : '+ Provide Optional Baselines (Coverage, Schedule, Cost, FP)'}
          </button>
          {showBaselines && (
            <div className="mt-3 grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:grid-cols-3">
              <div>
                <label className="block text-[11px] font-medium text-slate-600">
                  Test Coverage (%)
                </label>
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  max="100"
                  value={baselines.test_coverage_pct}
                  onChange={(e) => setBaselines((p) => ({ ...p, test_coverage_pct: e.target.value }))}
                  placeholder="Optional"
                  className="mt-1 h-8 w-full rounded-md border border-slate-200 bg-white px-2.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-600">
                  Test Pass Rate (%)
                </label>
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  max="100"
                  value={baselines.test_pass_rate_pct}
                  onChange={(e) => setBaselines((p) => ({ ...p, test_pass_rate_pct: e.target.value }))}
                  placeholder="Optional"
                  className="mt-1 h-8 w-full rounded-md border border-slate-200 bg-white px-2.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-600">
                  Function Points (UFP)
                </label>
                <input
                  type="number"
                  min="0"
                  value={baselines.function_points}
                  onChange={(e) => setBaselines((p) => ({ ...p, function_points: e.target.value }))}
                  placeholder="Auto-proxy if blank"
                  className="mt-1 h-8 w-full rounded-md border border-slate-200 bg-white px-2.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-600">
                  Planned Duration (Days)
                </label>
                <input
                  type="number"
                  min="1"
                  value={baselines.planned_duration_days}
                  onChange={(e) => setBaselines((p) => ({ ...p, planned_duration_days: e.target.value }))}
                  placeholder="Optional"
                  className="mt-1 h-8 w-full rounded-md border border-slate-200 bg-white px-2.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-slate-600">
                  Actual Duration (Days)
                </label>
                <input
                  type="number"
                  min="0"
                  value={baselines.actual_duration_days}
                  onChange={(e) => setBaselines((p) => ({ ...p, actual_duration_days: e.target.value }))}
                  placeholder="Optional"
                  className="mt-1 h-8 w-full rounded-md border border-slate-200 bg-white px-2.5 text-xs"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] font-medium text-slate-600">
                    Plan Cost
                  </label>
                  <input
                    type="number"
                    min="1"
                    value={baselines.planned_cost}
                    onChange={(e) => setBaselines((p) => ({ ...p, planned_cost: e.target.value }))}
                    placeholder="$"
                    className="mt-1 h-8 w-full rounded-md border border-slate-200 bg-white px-2 text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-600">
                    Actual Cost
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={baselines.actual_cost}
                    onChange={(e) => setBaselines((p) => ({ ...p, actual_cost: e.target.value }))}
                    placeholder="$"
                    className="mt-1 h-8 w-full rounded-md border border-slate-200 bg-white px-2 text-xs"
                  />
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Discovered Git Tags */}
        <div className="mt-5">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Git Tags ({tags.length})
          </p>
          {tags.length === 0 ? (
            <p className="mt-2 rounded-lg border border-dashed border-slate-200 p-3 text-xs text-slate-500">
              No Git tags returned for this repository. You can still analyze any branch or commit SHA above.
            </p>
          ) : (
            <div className="mt-2 max-h-56 space-y-1.5 overflow-y-auto pr-1">
              {tags.slice(0, 25).map((tag) => {
                const isAnalyzed = analyses.some(
                  (a) => a.version_ref === tag.name && a.status === 'completed'
                );
                return (
                  <div
                    key={tag.name}
                    className="flex items-center justify-between gap-2 rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <Tag className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <span className="truncate font-mono text-xs font-semibold text-slate-800">
                        {tag.name}
                      </span>
                      {tag.commit_sha && (
                        <span className="hidden font-mono text-[11px] text-slate-400 sm:inline">
                          {tag.commit_sha.slice(0, 7)}
                        </span>
                      )}
                      {isAnalyzed && <Badge variant="success">Analyzed</Badge>}
                    </div>
                    <button
                      type="button"
                      disabled={analyzingRef !== null}
                      onClick={() =>
                        handleRunAnalysis(tag.name, 'tag', tag.commit_sha)
                      }
                      className="inline-flex h-7 items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
                    >
                      <Play className="h-3 w-3" />
                      {analyzingRef === tag.name ? 'Analyzing...' : 'Analyze Tag'}
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Analysis History */}
        {analyses.length > 0 && (
          <div className="mt-5 border-t border-slate-100 pt-4">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Completed & Recent Analysis Runs ({analyses.length})
              </p>
              <Link
                to="/reports"
                className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
              >
                Generate Report →
              </Link>
            </div>
            <div className="mt-2 space-y-1.5">
              {analyses.slice(0, 5).map((run) => (
                <div
                  key={run.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-100 px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <Badge variant={getStatusBadgeVariant(run.status)}>
                      {run.status}
                    </Badge>
                    <span className="font-mono font-semibold text-slate-800">
                      {run.version_ref}
                    </span>
                    <span className="text-slate-500">
                      {run.files_scanned} files scanned
                    </span>
                  </div>
                  <span className="text-slate-400">
                    {new Date(run.started_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Path & Branch Configuration Form */}
      <form
        onSubmit={handleSaveConfig}
        className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs"
      >
        <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
          <SlidersHorizontal className="h-4 w-4 text-indigo-600" />
          <h2 className="text-sm font-semibold text-slate-900">
            Scan Scope & Path Exclusions
          </h2>
        </div>

        <div className="mt-4 space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Default Branch
              </label>
              <input
                type="text"
                value={defaultBranch}
                onChange={(e) => setDefaultBranch(e.target.value)}
                className="mt-1 h-9 w-full rounded-lg border border-slate-200 px-3 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Branch Patterns
              </label>
              <input
                type="text"
                value={branchPatternsText}
                onChange={(e) => setBranchPatternsText(e.target.value)}
                className="mt-1 h-9 w-full rounded-lg border border-slate-200 px-3 font-mono text-xs focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">
              Include Path Globs (comma-separated)
            </label>
            <input
              type="text"
              value={includePathsText}
              onChange={(e) => setIncludePathsText(e.target.value)}
              className="mt-1 h-9 w-full rounded-lg border border-slate-200 px-3 font-mono text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">
              Exclude Path Globs (comma-separated)
            </label>
            <input
              type="text"
              value={excludePathsText}
              onChange={(e) => setExcludePathsText(e.target.value)}
              className="mt-1 h-9 w-full rounded-lg border border-slate-200 px-3 font-mono text-xs focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>

        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={savingConfig}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-4 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            {savingConfig ? 'Saving...' : 'Save Scan Settings'}
          </button>
        </div>
      </form>
    </div>
  );
}

export function RepositoryConfigPage() {
  const {
    repositories,
    selectedRepoId,
    selectedRepo,
    setSelectedRepoId,
    refreshRepositories,
    refreshVersions,
    backendError,
  } = useRepository();

  const [remoteUrl, setRemoteUrl] = useState('');
  const [githubToken, setGithubToken] = useState(() => getStoredGitHubToken());
  const [validationResult, setValidationResult] = useState(null);
  const [validating, setValidating] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [notice, setNotice] = useState(null);
  const [errorMsg, setErrorMsg] = useState(null);

  const showNotice = (msg) => {
    setErrorMsg(null);
    setNotice(msg);
  };

  const showError = (msg) => {
    setNotice(null);
    setErrorMsg(msg);
  };

  const handleSaveToken = () => {
    setStoredGitHubToken(githubToken);
    showNotice(
      githubToken.trim()
        ? 'GitHub token saved in browser storage for API requests.'
        : 'GitHub token cleared.'
    );
  };

  const handleValidate = async (e) => {
    e.preventDefault();
    if (!remoteUrl.trim()) return;
    setValidating(true);
    setValidationResult(null);
    try {
      const res = await validateRepositorySource(remoteUrl.trim());
      setValidationResult(res);
      showNotice(`Validated ${res.full_name} (${res.provider}).`);
    } catch (err) {
      showError(err.message);
    } finally {
      setValidating(false);
    }
  };

  const handleRegister = async () => {
    if (!remoteUrl.trim()) return;
    setRegistering(true);
    try {
      const created = await createRepository({ remoteUrl: remoteUrl.trim() });
      await refreshRepositories();
      setSelectedRepoId(created.id);
      setRemoteUrl('');
      setValidationResult(null);
      showNotice(`Registered ${created.owner}/${created.name}. Select a tag or branch below to run analysis.`);
    } catch (err) {
      showError(err.message);
    } finally {
      setRegistering(false);
    }
  };

  const handleRefreshRepo = async (repoId) => {
    await refreshRepositories();
    await refreshVersions(repoId);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Repository Validation, Tags & Analysis"
        description="Paste a GitHub repository URL or local Git path, validate it, retrieve tags, and run metric collection on selected versions."
      />

      {backendError && (
        <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{backendError}</span>
        </div>
      )}

      {errorMsg && (
        <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{errorMsg}</span>
        </div>
      )}

      {notice && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
          <span>{notice}</span>
        </div>
      )}

      {/* Validate & Connect Repository Card */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <form onSubmit={handleValidate} className="space-y-3 lg:col-span-8">
            <label className="block text-xs font-semibold uppercase tracking-wider text-slate-600">
              GitHub Repository URL or Local Git Path
            </label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                type="text"
                required
                value={remoteUrl}
                onChange={(e) => {
                  setRemoteUrl(e.target.value);
                  setValidationResult(null);
                }}
                placeholder="https://github.com/owner/repository  or  C:\path\to\local\repo"
                className="h-10 flex-1 rounded-lg border border-slate-200 px-3 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
              />
              <button
                type="submit"
                disabled={validating || !remoteUrl.trim()}
                className="inline-flex h-10 items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-4 text-xs font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50"
              >
                {validating ? 'Validating...' : 'Validate'}
              </button>
              <button
                type="button"
                disabled={registering || !remoteUrl.trim()}
                onClick={handleRegister}
                className="inline-flex h-10 items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-4 text-xs font-medium text-white shadow-xs hover:bg-indigo-700 disabled:opacity-50"
              >
                <Plus className="h-4 w-4" />
                {registering ? 'Adding...' : 'Add Repository'}
              </button>
            </div>
          </form>

          <div className="space-y-3 lg:col-span-4">
            <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-600">
              <KeyRound className="h-3.5 w-3.5" />
              Optional GitHub Token (Higher Rate Limit)
            </label>
            <div className="flex gap-2">
              <input
                type="password"
                value={githubToken}
                onChange={(e) => setGithubToken(e.target.value)}
                placeholder="ghp_... (optional)"
                className="h-10 flex-1 rounded-lg border border-slate-200 px-3 text-xs focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="button"
                onClick={handleSaveToken}
                className="h-10 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Save
              </button>
            </div>
          </div>
        </div>

        {validationResult && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-indigo-200 bg-indigo-50/50 px-4 py-3 text-xs text-slate-700">
            <div className="space-y-0.5">
              <p className="font-semibold text-slate-900">
                {validationResult.full_name} ({validationResult.provider})
              </p>
              <p className="text-slate-600">
                Default branch: <code>{validationResult.default_branch}</code>
                {validationResult.primary_language && (
                  <> • Primary language: {validationResult.primary_language}</>
                )}
                {validationResult.description && (
                  <> • {validationResult.description}</>
                )}
              </p>
            </div>
            <Badge variant="success">Reachable & Valid</Badge>
          </div>
        )}
      </div>

      {/* Tracked Repositories + Active Repo Details */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-4">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Registered Repositories ({repositories.length})
          </h2>

          {repositories.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 bg-white p-6 text-center text-xs text-slate-500">
              No repositories added yet. Paste a GitHub URL or local path above to begin.
            </div>
          ) : (
            repositories.map((repo) => {
              const isSelected = repo.id === selectedRepoId;
              return (
                <button
                  key={repo.id}
                  type="button"
                  onClick={() => setSelectedRepoId(repo.id)}
                  className={`w-full rounded-xl border p-4 text-left transition-all ${
                    isSelected
                      ? 'border-indigo-500 bg-indigo-50/30 ring-1 ring-indigo-500/30'
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                        <FolderGit2 className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-slate-900">
                          {repo.owner}/{repo.name}
                        </p>
                        <p className="truncate text-xs text-slate-500">
                          {repo.provider} • {repo.primaryLanguage}
                        </p>
                      </div>
                    </div>
                  </div>
                  <div className="mt-2.5 flex items-center gap-1.5 text-xs text-slate-500">
                    <GitBranch className="h-3.5 w-3.5" />
                    <span>{repo.defaultBranch}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>

        <div className="lg:col-span-8">
          {selectedRepo && (
            <RepositorySettingsPanel
              key={selectedRepo.id}
              repo={selectedRepo}
              onRefresh={handleRefreshRepo}
              onNotice={showNotice}
              onError={showError}
            />
          )}
        </div>
      </div>
    </div>
  );
}
