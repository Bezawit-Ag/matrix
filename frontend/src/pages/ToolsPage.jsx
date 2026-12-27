import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  CloudDownload,
  Upload,
  Wrench,
} from 'lucide-react';
import { Badge } from '../components/common/Badge';
import { EmptyState } from '../components/common/EmptyState';
import { PageHeader } from '../components/common/PageHeader';
import { useRepository } from '../context/useRepository';
import {
  getAggregatedToolMetrics,
  getWrappedToolsCatalog,
  importExternalToolReport,
  syncSonarQubeMetrics,
} from '../services/toolsService';

const MODE_LABELS = {
  cli_wrapper: 'Wrapped CLI',
  api_sync: 'Live REST API',
  report_import: 'Report Importer',
};

export function ToolsPage() {
  const { selectedRepoId, selectedRepo, selectedVersionId } = useRepository();

  const [catalog, setCatalog] = useState([]);
  const [aggregated, setAggregated] = useState(null);
  const [loading, setLoading] = useState(false);

  const [sonarUrl, setSonarUrl] = useState('http://localhost:9000');
  const [sonarKey, setSonarKey] = useState('');
  const [sonarToken, setSonarToken] = useState('');
  const [syncingSonar, setSyncingSonar] = useState(false);

  const [importTool, setImportTool] = useState('ckjm');
  const [importContent, setImportContent] = useState('');
  const [importing, setImporting] = useState(false);

  const [notice, setNotice] = useState(null);
  const [errorMsg, setErrorMsg] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const toolsPromise = getWrappedToolsCatalog().catch(() => []);
      const aggPromise = selectedRepoId
        ? getAggregatedToolMetrics(selectedRepoId, selectedVersionId)
        : Promise.resolve(null);
      const [toolsList, aggData] = await Promise.all([toolsPromise, aggPromise]);
      setCatalog(toolsList);
      setAggregated(aggData);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedRepoId, selectedVersionId]);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      getWrappedToolsCatalog().catch(() => []),
      selectedRepoId
        ? getAggregatedToolMetrics(selectedRepoId, selectedVersionId)
        : Promise.resolve(null),
    ])
      .then(([toolsList, aggData]) => {
        if (cancelled) return;
        setCatalog(toolsList);
        setAggregated(aggData);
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
  }, [selectedRepoId, selectedVersionId]);

  const handleFileUpload = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setImportContent(String(reader.result || ''));
    };
    reader.readAsText(file);
  };

  const handleSonarSync = async (e) => {
    e.preventDefault();
    if (!selectedRepoId) return;
    setSyncingSonar(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      await syncSonarQubeMetrics(selectedRepoId, {
        baseUrl: sonarUrl,
        projectKey: sonarKey,
        token: sonarToken,
        versionRef: selectedVersionId || null,
      });
      await loadData();
      setNotice(`Synced SonarQube measures for project "${sonarKey}".`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setSyncingSonar(false);
    }
  };

  const handleImportSubmit = async (e) => {
    e.preventDefault();
    if (!selectedRepoId || !importContent.trim()) return;
    setImporting(true);
    setErrorMsg(null);
    setNotice(null);
    try {
      await importExternalToolReport(selectedRepoId, {
        toolName: importTool,
        rawContent: importContent,
        versionRef: selectedVersionId || null,
      });
      setImportContent('');
      await loadData();
      setNotice(`Imported and aggregated "${importTool}" report successfully.`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setImporting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Tool Wrappers & Result Aggregator"
        description="Wrap real static analyzers (Lizard, Radon, Git) and aggregate external outputs from SonarQube, CodeClimate, CKJM, MetricsReloaded, and JaCoCo/JUnit."
        badge={
          selectedRepo && (
            <Badge variant="indigo">
              {selectedRepo.name} • {selectedVersionId || selectedRepo.defaultBranch}
            </Badge>
          )
        }
      />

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

      {/* Wrapped Tools Catalog */}
      <section className="space-y-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          Integrated Analysis Tools ({catalog.length})
        </h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          {catalog.map((tool) => (
            <div
              key={tool.tool_id}
              className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Wrench className="h-4 w-4 text-indigo-600" />
                    <span className="text-sm font-semibold text-slate-900">
                      {tool.name}
                    </span>
                  </div>
                  <Badge variant={tool.available ? 'success' : 'warning'}>
                    {MODE_LABELS[tool.mode] || tool.mode}
                  </Badge>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-600">
                  {tool.description}
                </p>
              </div>
              <div className="mt-3 flex flex-wrap gap-1 border-t border-slate-100 pt-2.5">
                {tool.capabilities.map((cap) => (
                  <span
                    key={cap}
                    className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600"
                  >
                    {cap}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Cross-Tool Aggregation Matrix */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Cross-Tool Aggregated Metrics Matrix
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Side-by-side results from built-in analyzers, wrapped Lizard/Radon CLI tools, and external tool syncs/imports
            </p>
          </div>
          {aggregated?.available && (
            <div className="flex flex-wrap gap-1.5">
              {aggregated.wrapped_tools_active.map((t) => (
                <Badge key={t} variant="success">
                  {t}
                </Badge>
              ))}
              {aggregated.external_tools_synced.map((t) => (
                <Badge key={t} variant="indigo">
                  {t}
                </Badge>
              ))}
            </div>
          )}
        </div>

        {!selectedRepoId || (aggregated && !aggregated.available) ? (
          <EmptyState
            title="Run analysis first to view cross-tool aggregations"
            description={
              aggregated?.message ||
              'Analyze a repository version in Repository & Tags so Lizard, Radon, and built-in metrics can be aggregated.'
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
        ) : loading || !aggregated ? (
          <div className="h-48 animate-pulse rounded-lg bg-slate-100" />
        ) : (
          <div className="overflow-x-auto rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3 text-left">Metric</th>
                  <th className="px-4 py-3 text-right">Built-in Analyzer</th>
                  <th className="px-4 py-3 text-right">Lizard (CLI)</th>
                  <th className="px-4 py-3 text-right">Radon (Py)</th>
                  <th className="px-4 py-3 text-right">SonarQube / CI</th>
                  <th className="px-4 py-3 text-right">CKJM / MetricsReloaded</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {aggregated.comparison_rows.map((row) => (
                  <tr key={row.metric} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-medium text-slate-900">
                      {row.metric}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                      {row.builtin ?? '—'}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-indigo-700 font-medium">
                      {row.lizard ?? '—'}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                      {row.radon ?? '—'}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-emerald-700 font-medium">
                      {row.sonarqube ?? '—'}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-slate-700">
                      {row.ckjm ?? '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* External Tool Sync & Import Forms */}
      {selectedRepoId && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* SonarQube Live API Sync */}
          <form
            onSubmit={handleSonarSync}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4"
          >
            <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
              <CloudDownload className="h-4 w-4 text-indigo-600" />
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Sync Live SonarQube Server
                </h3>
                <p className="text-xs text-slate-500">
                  Pulls real measures from <code>/api/measures/component</code>
                </p>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700">
                SonarQube Server URL
              </label>
              <input
                type="url"
                required
                value={sonarUrl}
                onChange={(e) => setSonarUrl(e.target.value)}
                placeholder="http://localhost:9000"
                className="mt-1 h-9 w-full rounded-lg border border-slate-200 px-3 text-sm focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Project Key
                </label>
                <input
                  type="text"
                  required
                  value={sonarKey}
                  onChange={(e) => setSonarKey(e.target.value)}
                  placeholder="openhospital-core"
                  className="mt-1 h-9 w-full rounded-lg border border-slate-200 px-3 text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Auth Token (Optional)
                </label>
                <input
                  type="password"
                  value={sonarToken}
                  onChange={(e) => setSonarToken(e.target.value)}
                  placeholder="squ_..."
                  className="mt-1 h-9 w-full rounded-lg border border-slate-200 px-3 text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={syncingSonar}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-indigo-600 px-4 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                <CloudDownload className="h-3.5 w-3.5" />
                {syncingSonar ? 'Syncing...' : 'Fetch SonarQube Measures'}
              </button>
            </div>
          </form>

          {/* CKJM / CodeClimate / MetricsReloaded / JaCoCo / JUnit Importer */}
          <form
            onSubmit={handleImportSubmit}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs space-y-4"
          >
            <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
              <Upload className="h-4 w-4 text-indigo-600" />
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Import External Tool Output
                </h3>
                <p className="text-xs text-slate-500">
                  Aggregate CKJM, CodeClimate JSON, IntelliJ MetricsReloaded, JaCoCo, or JUnit XML
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Source Tool Format
                </label>
                <select
                  value={importTool}
                  onChange={(e) => setImportTool(e.target.value)}
                  className="mt-1 h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm focus:border-indigo-500 focus:outline-none"
                >
                  <option value="ckjm">CKJM (Text or XML)</option>
                  <option value="codeclimate">CodeClimate (JSON)</option>
                  <option value="metricsreloaded">IntelliJ MetricsReloaded (XML / CSV)</option>
                  <option value="jacoco">JaCoCo / Cobertura (XML)</option>
                  <option value="junit">JUnit / Surefire (XML)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Load from File
                </label>
                <input
                  type="file"
                  accept=".xml,.json,.csv,.txt"
                  onChange={handleFileUpload}
                  className="mt-1 block w-full text-xs text-slate-600 file:mr-2 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-slate-700 hover:file:bg-slate-200"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700">
                Tool Output Payload
              </label>
              <textarea
                rows={4}
                required
                value={importContent}
                onChange={(e) => setImportContent(e.target.value)}
                placeholder="Paste tool output here or choose a file above..."
                className="mt-1 w-full rounded-lg border border-slate-200 p-2.5 font-mono text-xs focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={importing || !importContent.trim()}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-indigo-600 px-4 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                <Upload className="h-3.5 w-3.5" />
                {importing ? 'Importing...' : 'Parse & Aggregate'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
