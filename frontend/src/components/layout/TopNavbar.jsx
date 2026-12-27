import { Link } from 'react-router-dom';
import {
  FolderGit2,
  GitBranch,
  Menu,
  PlusCircle,
  Tag,
} from 'lucide-react';
import { useRepository } from '../../context/useRepository';
import { Badge } from '../common/Badge';

export function TopNavbar({ onOpenSidebar }) {
  const {
    repositories,
    selectedRepoId,
    selectedRepo,
    setSelectedRepoId,
    versions,
    selectedVersionId,
    setSelectedVersionId,
    backendError,
  } = useRepository();

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur-xs sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenSidebar}
          className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        <div className="flex items-center gap-2">
          <div className="hidden h-8 w-8 items-center justify-center rounded-lg bg-slate-100 text-slate-600 sm:flex">
            <FolderGit2 className="h-4 w-4" />
          </div>
          {repositories.length > 0 ? (
            <select
              aria-label="Active Repository"
              value={selectedRepoId}
              onChange={(e) => setSelectedRepoId(e.target.value)}
              className="h-9 max-w-[180px] rounded-lg border border-slate-200 bg-white px-2.5 text-sm font-medium text-slate-800 shadow-2xs focus:border-indigo-500 focus:outline-none sm:max-w-[230px]"
            >
              {repositories.map((repo) => (
                <option key={repo.id} value={repo.id}>
                  {repo.owner}/{repo.name}
                </option>
              ))}
            </select>
          ) : (
            <span className="text-sm font-medium text-slate-500">
              No repositories registered
            </span>
          )}
        </div>

        {versions.length > 0 && (
          <div className="flex items-center gap-1.5">
            <Tag className="hidden h-3.5 w-3.5 text-slate-400 sm:block" />
            <select
              aria-label="Active Version"
              value={selectedVersionId}
              onChange={(e) => setSelectedVersionId(e.target.value)}
              className="h-9 max-w-[160px] rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-xs font-medium text-slate-700 focus:border-indigo-500 focus:outline-none sm:max-w-[200px]"
            >
              {versions.map((ver) => (
                <option key={ver.id} value={ver.id}>
                  {ver.label}
                </option>
              ))}
            </select>
          </div>
        )}

        {selectedRepo && (
          <div className="hidden items-center gap-2 xl:flex">
            <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-600">
              <GitBranch className="h-3 w-3" />
              {selectedRepo.defaultBranch}
            </span>
            <Badge variant="indigo">{selectedRepo.provider}</Badge>
          </div>
        )}
      </div>

      <div className="flex items-center gap-2.5">
        {backendError ? (
          <Badge variant="danger">Backend Offline</Badge>
        ) : (
          <Badge variant="success" className="hidden md:inline-flex">
            FastAPI Connected
          </Badge>
        )}

        <Link
          to="/repositories"
          className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-indigo-600 px-3 text-xs font-medium text-white shadow-2xs transition-colors hover:bg-indigo-700"
        >
          <PlusCircle className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Add / Analyze Repo</span>
        </Link>
      </div>
    </header>
  );
}
