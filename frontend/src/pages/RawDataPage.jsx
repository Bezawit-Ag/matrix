import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Database,
  Download,
  Eye,
  FileText,
  RefreshCw,
  X,
} from 'lucide-react';
import { Badge } from '../components/common/Badge';
import { DataTable } from '../components/common/DataTable';
import { EmptyState } from '../components/common/EmptyState';
import { KpiCard } from '../components/common/KpiCard';
import { PageHeader } from '../components/common/PageHeader';
import {
  getRawDownloadUrl,
  getRawFilePreview,
  getRawFiles,
} from '../services/gqmService';

function formatBytes(bytes) {
  if (bytes === null || bytes === undefined) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function RawDataPage() {
  const [rawData, setRawData] = useState(null);
  const [activeFolder, setActiveFolder] = useState('ALL');
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState(null);

  const [previewFile, setPreviewFile] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState(null);

  const loadFiles = useCallback(() => {
    setLoading(true);
    setErrorMsg(null);
    getRawFiles()
      .then((res) => {
        setRawData(res);
      })
      .catch((err) => {
        setErrorMsg(err.message || 'Failed to list raw output files.');
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    let cancelled = false;
    getRawFiles()
      .then((res) => {
        if (cancelled) return;
        setErrorMsg(null);
        setRawData(res);
      })
      .catch((err) => {
        if (!cancelled) setErrorMsg(err.message || 'Failed to list raw output files.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handlePreview = async (relativePath) => {
    setPreviewLoading(true);
    setPreviewError(null);
    try {
      const res = await getRawFilePreview(relativePath, 150);
      setPreviewFile(res);
    } catch (err) {
      setPreviewError(err.message || 'Could not preview file.');
      setPreviewFile({ relative_path: relativePath, content: '', line_count_returned: 0 });
    } finally {
      setPreviewLoading(false);
    }
  };

  const folders = useMemo(() => ['ALL', ...(rawData?.folders || [])], [rawData]);

  const filteredFiles = useMemo(() => {
    const files = rawData?.files || [];
    const scoped =
      activeFolder === 'ALL'
        ? files
        : files.filter((f) => f.folder === activeFolder);
    return scoped.map((f) => ({
      ...f,
      id: f.relative_path,
    }));
  }, [rawData, activeFolder]);

  const columns = [
    {
      key: 'relative_path',
      header: 'File Path',
      sortable: true,
      render: (row) => (
        <span className="font-mono text-xs font-semibold text-slate-900">
          {row.relative_path}
        </span>
      ),
    },
    {
      key: 'folder',
      header: 'Folder',
      sortable: true,
      render: (row) => <Badge variant="indigo">{row.folder || 'root'}</Badge>,
    },
    {
      key: 'size_bytes',
      header: 'Size',
      align: 'right',
      sortable: true,
      render: (row) => (
        <span className="tabular-nums text-xs text-slate-700">
          {formatBytes(row.size_bytes)}
        </span>
      ),
    },
    {
      key: 'modified_at',
      header: 'Captured (UTC)',
      sortable: true,
      render: (row) => (
        <span className="text-xs text-slate-500">
          {row.modified_at ? row.modified_at.slice(0, 19).replace('T', ' ') : '—'}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => handlePreview(row.relative_path)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Eye className="h-3.5 w-3.5 text-slate-500" />
            Preview
          </button>
          <a
            href={getRawDownloadUrl(row.relative_path)}
            download={row.name}
            className="inline-flex items-center gap-1 rounded-md bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-700"
          >
            <Download className="h-3.5 w-3.5" />
            Download
          </a>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Raw Tool & API Outputs"
        description="Untouched collector outputs in raw/ (Lizard, 100-token CPD, Jira OP cache, GitHub PRs, git logs, and FP scan CSVs)."
        badge={
          rawData && <Badge variant="neutral">{rawData.total_files} files</Badge>
        }
        actions={
          <button
            type="button"
            onClick={loadFiles}
            disabled={loading}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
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
            onClick={loadFiles}
            className="rounded-lg border border-rose-300 bg-white px-3 py-1 text-xs font-medium text-rose-700"
          >
            Retry
          </button>
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {Array.from({ length: 3 }).map((_, idx) => (
            <div
              key={idx}
              className="h-28 animate-pulse rounded-xl border border-slate-200 bg-white p-5"
            />
          ))}
        </div>
      ) : rawData ? (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <KpiCard
              label="Raw Deliverable Files"
              value={rawData.total_files}
              subtitle="Untouched logs, CSVs, and API caches"
              icon={FileText}
            />
            <KpiCard
              label="Total Size on Disk"
              value={formatBytes(rawData.total_size_bytes)}
              subtitle="Served directly from raw/ directory"
              icon={Database}
            />
            <KpiCard
              label="Dataset Folders"
              value={rawData.folders?.length || 0}
              subtitle={(rawData.folders || []).join(' • ') || 'None'}
              icon={Database}
            />
          </div>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
            <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Raw Artifacts Explorer
                </h2>
                <p className="mt-0.5 text-xs text-slate-500">
                  Download raw deliverables or inspect the first 150 lines in-browser
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {folders.map((folder) => (
                  <button
                    key={folder}
                    type="button"
                    onClick={() => setActiveFolder(folder)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                      activeFolder === folder
                        ? 'bg-indigo-600 text-white'
                        : 'border border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                    }`}
                  >
                    {folder === 'ALL' ? 'All Folders' : folder}
                  </button>
                ))}
              </div>
            </div>

            {filteredFiles.length > 0 ? (
              <DataTable
                columns={columns}
                data={filteredFiles}
                searchable
                searchPlaceholder="Filter raw filenames..."
                initialSortKey="relative_path"
                initialSortDir="asc"
              />
            ) : (
              <EmptyState
                icon={FileText}
                title="No raw files found in this folder"
                description="Run the collector scripts to generate raw tool outputs."
              />
            )}
          </section>

          {previewFile && (
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-mono text-sm font-semibold text-slate-900">
                    {previewFile.relative_path}
                  </h3>
                  <p className="text-xs text-slate-500">
                    Showing {previewFile.line_count_returned} lines
                    {previewFile.truncated ? ' (truncated — download for full file)' : ''}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={getRawDownloadUrl(previewFile.relative_path)}
                    download
                    className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download Full File
                  </a>
                  <button
                    type="button"
                    onClick={() => setPreviewFile(null)}
                    className="rounded-lg border border-slate-200 p-1.5 text-slate-500 hover:bg-slate-50"
                    aria-label="Close preview"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {previewError && (
                <p className="mb-2 text-xs text-rose-700">{previewError}</p>
              )}

              {previewLoading ? (
                <div className="h-48 animate-pulse rounded-lg bg-slate-100" />
              ) : (
                <pre className="max-h-96 overflow-auto rounded-lg bg-slate-900 p-4 font-mono text-xs leading-relaxed text-slate-100">
                  {previewFile.content || '(empty file)'}
                </pre>
              )}
            </section>
          )}
        </>
      ) : null}
    </div>
  );
}
